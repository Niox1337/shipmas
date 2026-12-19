import asyncio
import re
import urllib.parse

from . import places as osm
from .recommend import (
    choose,
    describe_taste,
    learn_complaints,
    learn_more,
    learn_pick,
    new_prefs,
    save_preferences,
    unchecked_diets,
)
from .understand import ALLERGENS, Wishes, keywords, understand

DEADLINE_SECONDS = 14
MAX_PLACES = 100
MENTION = re.compile(r"^(?:\s*(?:@\S+|agent1q\w+)[\s,:]*)+", re.I)
GREETING = re.compile(r"^(?:hi|hello|hey|hiya|help|start|menu|what can you do|who are you|\?)\W*$")
FORGET = re.compile(r"^(?:forget me|forget everything|delete my data|delete everything)\W*$")
TASTE = re.compile(r"^(?:my taste|my preferences|what do you know(?: about me)?|what have you learned)\W*$")
MORE = re.compile(
    r"^(?:show me |give me |i want |can i have |let'?s see )?"
    r"(?:more|again|next|another|something else|something different|other options|different ones|new ones|none of these)"
    r"(?: please| pls)?\W*$"
)
ORDINALS = {"first": 1, "one": 1, "second": 2, "two": 2, "third": 3, "three": 3}
PICK = re.compile(
    r"^(?:i'?ll (?:take|have|go with)|let'?s (?:go with|do)|go with|option|number|no\.?|pick|choice|dish|the)?\s*#?\s*"
    r"([123]|first|second|third|one|two|three)(?:\s+one)?\s*(?:please|pls|thanks|thank you)?\W*$"
)
PRICE_WORDS = {1: "inexpensive", 2: "moderately priced", 3: "on the pricey side"}

INTRO = (
    "Hi, I am Blind Bite. Send me an address and I will suggest 3 dishes from places nearby, "
    "without telling you where they come from. Pick one and I will reveal the restaurant.\n\n"
    "Example: I'm at 10 Example Street, London. Something warm, not too expensive."
)
HINT = 'Reply 1, 2 or 3 to reveal a restaurant, say "more" for new dishes, or send a new address.'
TIMEOUT = "Sorry, that took too long. Please try again in a moment."
MAP_DOWN = "I could not reach the map service just now. Please try again in a moment."
NOT_FOUND = (
    "I could not find that address. Please check the spelling and add the city, "
    "for example: 10 Example Street, London."
)


def _walk_words(minutes: float) -> str:
    if minutes < 5:
        return "under 5 min walk"
    if minutes < 10:
        return "5 to 10 min walk"
    if minutes < 15:
        return "10 to 15 min walk"
    return "15 to 20 min walk"


def _numbers(count: int) -> str:
    numbers = [str(n) for n in range(1, count + 1)]
    return numbers[0] if count == 1 else ", ".join(numbers[:-1]) + " or " + numbers[-1]


def _label(display_name: str) -> str:
    return ", ".join(part.strip() for part in display_name.split(",")[:3])


def _suggestion(session: dict, picks, prefs: dict) -> str:
    opening = "Here is 1 dish" if len(picks) == 1 else f"Here are {len(picks)} dishes"
    lines = [f"{opening} near {session['label']}:", ""]
    for number, pick in enumerate(picks, 1):
        place = session["places"][pick.place]
        hours = "open now" if place["open"] else "hours unknown"
        lines.append(
            f"{number}. {pick.dish.name} ({PRICE_WORDS[pick.dish.price]}, "
            f"{_walk_words(place['walk_minutes'])}, {hours})"
        )
    lines += [
        "",
        f"Reply {_numbers(len(picks))} "
        'to reveal the restaurant, say "more" for new dishes, or tell me what to change, '
        'for example "too far" or "too expensive".',
        "",
        "These are typical dishes for that kind of place, so the real menu may differ. "
        "Places © OpenStreetMap contributors.",
        "",
    ]
    if prefs["allergies"] or prefs["diets"]:
        lines.append(
            "I left out dishes that usually conflict with what you told me, "
            "but please confirm allergies and diets with the restaurant before you order."
        )
    if prefs["allergies"] or prefs["allergy_mentioned"]:
        lines.append(
            f"I can only screen for {', '.join(sorted(ALLERGENS))}. "
            "Any other allergy is not checked, so please ask the restaurant."
        )
    for diet in unchecked_diets(prefs["diets"]):
        lines.append(f"I cannot check {diet} from my data, so please ask the restaurant.")
    return "\n".join(lines)


def _map_links(place: dict, origin) -> list[str]:
    """Links to the place on a map and, when the start is known, walking directions to it."""
    here = f"{place['lat']:.6f},{place['lon']:.6f}"
    lines = [
        "Map: https://www.google.com/maps/search/"
        f"{urllib.parse.quote(place['name'], safe='')}/@{here},18z"
    ]
    if origin:
        start = f"{origin[0]:.6f},{origin[1]:.6f}"
        lines.append(
            "Walking directions: https://www.google.com/maps/dir/?api=1"
            f"&origin={start}&destination={here}&travelmode=walking"
        )
    return lines


def _reveal(session: dict, index: int) -> str:
    shown = session["shown"][index]
    place = session["places"][shown["place"]]
    lines = [f"Your {shown['dish'].lower()} is from {place['name']}."]
    if place["address"]:
        lines.append(f"Address: {place['address']}")
    minutes = max(1, round(place["walk_minutes"]))
    lines.append(f"About {minutes} min walk from {session['label']}.")
    lines += [
        *_map_links(place, session.get("origin")),
        "The dish is typical for this kind of place, so please check the menu and ask about allergens.",
        'Want something else? Say "more" or send a new address.',
    ]
    return "\n\n".join(lines)


def _apply_session_wishes(session: dict, wishes: Wishes) -> None:
    for key in ("budget", "warm", "spicy", "light"):
        value = getattr(wishes, key)
        if value is not None:
            session[key] = value
    if wishes.too_expensive:
        session["budget"] = max(1, (session.get("budget") or 3) - 1)


async def _new_session(address: str, wishes: Wishes) -> dict | str:
    """Look up the address and its surroundings, or return a message explaining the failure."""
    try:
        found = await asyncio.to_thread(osm.geocode, address)
        if found is None:
            return NOT_FOUND
        lat, lon, name = found
        pool = await asyncio.to_thread(osm.nearby, lat, lon)
    except osm.LookupFailed:
        return MAP_DOWN
    if not pool:
        return f"I could not find any restaurants within a short walk of {_label(name)}. Try another address."
    pool.sort(key=lambda p: p["walk_minutes"])
    return {
        "address": address,
        "label": _label(name),
        "origin": [lat, lon],
        "places": pool[:MAX_PLACES],
        "seen": [],
        "seen_dishes": [],
        "shown": [],
        "picked": False,
        "budget": None,
        "warm": None,
        "spicy": None,
        "light": None,
    }


def _no_dishes(session: dict, prefs: dict) -> str:
    if session["seen"]:
        return "That is everything I can find nearby that fits. Send a new address to start over."
    if "halal" in prefs["diets"]:
        return (
            "I found places nearby, but none had a dish that fits. I only count places marked as halal "
            "on the map, and many halal places are not marked. Try another address."
        )
    return (
        "I found places nearby, but none had a dish that fits your wishes and restrictions. "
        "Try another address or relax a wish."
    )


async def _reply(text: str, state: dict) -> str:
    text = MENTION.sub("", text).strip()
    low = text.lower()
    if FORGET.match(low):
        state.clear()
        return "Done. I deleted everything I had stored about you."
    if TASTE.match(low):
        return describe_taste(state.get("prefs") or new_prefs())
    if GREETING.match(low):
        return INTRO
    prefs = state["prefs"] = state.get("prefs") or new_prefs()
    session = state.get("session")
    pick = PICK.match(low)
    if pick and session and session["shown"]:
        index = ORDINALS.get(pick.group(1)) or int(pick.group(1))
        if index > len(session["shown"]):
            return f"That number is not on the list. Please reply {_numbers(len(session['shown']))}."
        if not session["picked"]:
            learn_pick(prefs, session["shown"], index - 1)
            session["picked"] = True
        return _reveal(session, index - 1)

    is_more = bool(MORE.match(low))
    wishes = keywords(text) if is_more else await understand(text)
    save_preferences(prefs, wishes.likes, wishes.avoids, wishes.diets, wishes.allergies)
    prefs["allergy_mentioned"] = prefs["allergy_mentioned"] or wishes.allergy_mentioned

    if wishes.address:
        fresh = await _new_session(wishes.address, wishes)
        if isinstance(fresh, str):
            return fresh
        session = state["session"] = fresh
    elif session is None:
        if wishes.likes or wishes.avoids or wishes.diets or wishes.allergies or wishes.allergy_mentioned:
            note = ""
            if wishes.allergy_mentioned:
                note = f" I can only screen for {', '.join(sorted(ALLERGENS))}, so please ask the restaurant about anything else."
            return f"Got it, I will remember that.{note}\n\n{INTRO}"
        return INTRO
    elif not (is_more or wishes.too_far or wishes.too_expensive or _has_wishes(wishes)):
        return HINT
    elif session["shown"] and not session["picked"]:
        learn_more(prefs, session["shown"])

    learn_complaints(prefs, wishes.too_far, wishes.too_expensive)
    _apply_session_wishes(session, wishes)
    picks = choose(session["places"], session["seen"], prefs, session, session["label"])
    if not picks:
        return _no_dishes(session, prefs)
    session["shown"] = [
        {"place": p.place, "cuisine": p.cuisine, "dish": p.dish.name} for p in picks
    ]
    session["seen"] += [p.place for p in picks]
    session["seen_dishes"] += [p.dish.name for p in picks]
    session["picked"] = False
    return _suggestion(session, picks, prefs)


def _has_wishes(wishes: Wishes) -> bool:
    return any(
        (
            wishes.budget,
            wishes.likes,
            wishes.avoids,
            wishes.diets,
            wishes.allergies,
            wishes.allergy_mentioned,
            wishes.warm is not None,
            wishes.spicy is not None,
            wishes.light is not None,
        )
    )


async def reply(text: str, state: dict) -> str:
    """Answer one user message and update the JSON-serialisable state in place."""
    try:
        return await asyncio.wait_for(_reply(text, state), DEADLINE_SECONDS)
    except asyncio.TimeoutError:
        return TIMEOUT
