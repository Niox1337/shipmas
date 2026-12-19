import asyncio
import re
import time
import urllib.parse
from datetime import datetime

from . import edits
from . import places as osm
from .recommend import (
    choose,
    count_shown,
    describe_taste,
    learn_complaints,
    learn_more,
    learn_pick,
    learn_rating,
    load_prefs,
    pending_meal,
    save_preferences,
    unchecked_diets,
)
from .understand import ALLERGENS, Wishes, is_vague, keywords, understand

DEADLINE_SECONDS = 14
NOTIFY_SECONDS = 3
MEAL_QUESTION_AFTER_SECONDS = 3600
MAX_PLACES = 100
MENTION = re.compile(r"^(?:\s*(?:@\S+|agent1q\w+)[\s,:]*)+", re.I)
GREETING = re.compile(r"^(?:hi|hello|hey|hiya|help|start|menu|what can you do|who are you|\?)\W*$")
FORGET = re.compile(r"^(?:please\s+)?(?:forget|delete|remove|erase)\s+(?:me|everything(?: about me)?|(?:all (?:of )?)?my data)\W*$")
TASTE = re.compile(r"^(?:my taste|my preferences|what do you know(?: about me)?|what have you learned)\W*$")
MORE = re.compile(
    r"^(?:show me |give me |i want |can i have |let'?s see )?"
    r"(?:more|again|next|another|something else|something different|other options|different ones|new ones|none of these)"
    r"(?: please| pls)?\W*$"
)
ORDINALS = {
    "first": 1, "one": 1, "second": 2, "two": 2, "third": 3, "three": 3,
    "fourth": 4, "four": 4, "fifth": 5, "five": 5, "sixth": 6, "six": 6,
}
PICK = re.compile(
    r"^(?:i'?ll (?:take|have|go with)|let'?s (?:go with|do)|go with|option|number|no\.?|pick|choice|dish|the)?\s*#?\s*"
    r"([1-6]|first|second|third|fourth|fifth|sixth|one|two|three|four|five|six)(?:\s+one)?\s*(?:please|pls|thanks|thank you)?\W*$"
)
PRICE_WORDS = {1: "inexpensive", 2: "moderately priced", 3: "on the pricey side"}

INTRO = (
    "Hi, I am Blind Bite. Send me an address and I will suggest 6 dishes from places nearby, "
    "without telling you where they come from. Pick one and I will reveal the restaurant.\n\n"
    "Example: I'm at 10 Example Street, London. Something warm, not too expensive."
)
HINT = 'Reply with the number of a dish to reveal a restaurant, say "more" for new dishes, or send a new address.'
TIMEOUT = "Sorry, that took too long. Please try again in a moment."
NO_SAVED = (
    'I have no saved {place} address yet. Say for example "my {place} is 10 Example Street, London" '
    "and I will remember it, or send an address now."
)
NO_LOCATION = (
    "I cannot see your location, so please send an address or a landmark, "
    "for example: 10 Example Street, London."
)
NO_LAST = (
    "I do not have an address to save yet. Send an address first, "
    "or say for example: my home is 10 Example Street, London."
)
HOW_TO_SAVE = 'To save a place, send the full address, for example: "my home is 10 Example Street, London".'
RATE_HINT = (
    'After your meal, tell me how it was, for example "loved it", "it was ok" or "it was awful", '
    "and I will learn from it."
)
AFTER_RATING = "Send me an address whenever you want another suggestion."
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


def _user_label(address: str) -> str:
    """What the person typed, trimmed, instead of the map service's long display name."""
    parts = [part.strip() for part in address.split(",") if part.strip()]
    return ", ".join(parts[:2])[:60].strip(" ,")


def _reason(pick, used: set) -> str:
    """The strongest reason for a pick that this round has not used for another dish."""
    for text in (pick.reason,) + tuple(text for _, text in getattr(pick, "reasons", ())):
        if text and text not in used:
            used.add(text)
            return text
    return pick.reason


def _suggestion(session: dict, picks, prefs: dict, unchecked) -> str:
    opening = "Here is 1 dish" if len(picks) == 1 else f"Here are {len(picks)} dishes"
    lines = [f"{opening} near {session['label']}:", ""]
    used: set = set()
    unlisted = 0
    for number, pick in enumerate(picks, 1):
        place = session["places"][pick.place]
        parts = [PRICE_WORDS[pick.dish.price], _walk_words(place["walk_minutes"])]
        if place["open"]:
            parts.append("open now")
        else:
            unlisted += 1
        parts.append(_reason(pick, used))
        lines.append(f"{number}. {pick.dish.name} ({', '.join(parts)})")
    lines.append("")
    if unlisted:
        lines += [
            "Opening hours are not on OpenStreetMap for "
            f"{'this place' if unlisted == 1 else f'{unlisted} of these places'}, so check before you go.",
            "",
        ]
    lines += [
        'Reply with the number of a dish to reveal the restaurant, say "more" for new dishes, or tell me what to change, '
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
    for food in sorted(unchecked):
        lines.append(f"I cannot check {food} from my data, so please ask the restaurant.")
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


def _hygiene_line(info: dict | None) -> str:
    """The official hygiene rating in one sentence, or nothing when there is none."""
    if not info:
        return ""
    when = ""
    try:
        day = datetime.strptime(str(info["date"]), "%Y-%m-%d")
        when = f", inspected {day.day} {day.strftime('%B %Y')}"
    except (KeyError, TypeError, ValueError):
        pass
    return f"Hygiene rating: {info['rating']} out of 5{when} (Food Standards Agency)."


def _reveal(session: dict, index: int, rate_hint: bool = False, hygiene: dict | None = None) -> str:
    shown = session["shown"][index]
    place = session["places"][shown["place"]]
    lines = [f"Your {shown['dish'].lower()} is from {place['name']}."]
    if place["address"]:
        lines.append(f"Address: {place['address']}")
    minutes = max(1, round(place["walk_minutes"]))
    lines.append(f"About {minutes} min walk from {session['label']}.")
    if rated := _hygiene_line(hygiene):
        lines.append(rated)
    lines += [
        *_map_links(place, session.get("origin")),
        "The dish is typical for this kind of place, so please check the menu and ask about allergens.",
        'Want something else? Say "more" or send a new address.',
    ]
    if rate_hint:
        lines.append(RATE_HINT)
    return "\n\n".join(lines)


def _remember(holder: dict, wishes: Wishes) -> None:
    """Keep the wishes that last for one meal on the session, or on the waiting list before a search."""
    for key in ("budget", "warm", "spicy", "light"):
        value = getattr(wishes, key)
        if value is not None:
            holder[key] = value
    if wishes.too_expensive:
        holder["budget"] = max(1, (holder.get("budget") or 3) - 1)
    likes = (set(holder.get("now_likes", ())) | wishes.now_likes) - wishes.now_avoids - wishes.avoids
    avoids = (set(holder.get("now_avoids", ())) | wishes.now_avoids) - wishes.now_likes - wishes.likes
    ingredients = set(holder.get("now_ingredients", ())) | wishes.now_ingredients
    for key, names in (("now_likes", likes), ("now_avoids", avoids), ("now_ingredients", ingredients)):
        if names:
            holder[key] = sorted(names)
        else:
            holder.pop(key, None)


async def _notify(notify, text: str) -> None:
    """Send an early message. A failure is ignored so that the reply is never lost."""
    if notify is None:
        return
    try:
        await asyncio.wait_for(notify(text), NOTIFY_SECONDS)
    except Exception:
        pass


async def _new_session(address: str, notify) -> dict | str:
    """Look up the address and its surroundings, or return a message explaining the failure."""
    await _notify(notify, f"Checking places near {_label(address)}...")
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
        "label": _user_label(address) or _label(name),
        "found": _label(name),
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


def _paragraphs(*parts: str) -> str:
    return "\n\n".join(part for part in parts if part)


async def _save_place(prefs: dict, session: dict | None, place: str, address: str | None) -> str:
    """Save home or work after the address was looked up, or save the last found address."""
    label = ""
    if address is None or is_vague(address):
        address = prefs["last_address"] or (session or {}).get("address")
        if not address:
            return NO_LAST
    elif not edits.looks_like_address(address) or len(address) > 150:
        return HOW_TO_SAVE
    else:
        try:
            found = await asyncio.to_thread(osm.geocode, address)
        except osm.LookupFailed:
            return MAP_DOWN
        if found is None:
            return NOT_FOUND
        label = f" I found it as {_label(found[2])}."
    prefs["saved"][place] = address
    return (
        f"Saved your {place} address as {address}.{label} "
        f'Say "near {place}" to search there, or "forget {place}" to delete it.'
    )


async def _reply(text: str, state: dict, notify) -> str:
    text = MENTION.sub("", text).strip()
    low = text.lower()
    if FORGET.match(low):
        state.clear()
        return "Done. I deleted everything I had stored about you."
    if TASTE.match(low):
        return describe_taste(load_prefs(state.get("prefs")))
    if GREETING.match(low):
        return INTRO
    prefs = state["prefs"] = load_prefs(state.get("prefs"))
    session = state.get("session")
    now = time.time()
    if (answer := edits.forget(text, prefs, [session or {}, state.get("wait") or {}])) is not None:
        return answer
    if save := edits.parse_save(text):
        return await _save_place(prefs, session, *save)
    pick = PICK.match(low)
    if pick and session and session["shown"]:
        index = ORDINALS.get(pick.group(1)) or int(pick.group(1))
        if index > len(session["shown"]):
            return f"That number is not on the list. Please reply {_numbers(len(session['shown']))}."
        first = not session["picked"]
        if first:
            learn_pick(prefs, session["shown"], index - 1, now)
            session["picked"] = True
        where = session["places"][session["shown"][index - 1]["place"]]
        try:
            rating = await asyncio.to_thread(osm.hygiene, where["name"], where["lat"], where["lon"])
        except Exception:
            rating = None
        return _reveal(session, index - 1, first, rating)

    is_more = bool(MORE.match(low))
    wishes = keywords(text) if is_more else await understand(text)
    rated = (learn_rating(prefs, wishes.rating) or "") if wishes.rating else ""
    save_preferences(prefs, wishes.likes, wishes.avoids, wishes.diets, wishes.allergies, wishes.ingredients)
    prefs["allergy_mentioned"] = prefs["allergy_mentioned"] or wishes.allergy_mentioned

    address, note, blocked = wishes.address, "", ""
    if not address and wishes.place:
        saved = prefs["saved"].get(wishes.place)
        if saved:
            address, note = saved, f"Searching near your saved {wishes.place} address, {saved}."
        else:
            blocked = NO_SAVED.format(place=wishes.place)
    elif not address and wishes.reuse and not wishes.too_far:
        last = prefs["last_address"] or (session or {}).get("address")
        if last:
            address, note = last, f"Using your last address, {last}. Send a new address if you have moved."
        else:
            blocked = NO_LOCATION
    if _has_temporary(wishes):
        _remember(state.setdefault("wait", {}) if address or session is None else session, wishes)
    if not state.get("wait"):
        state.pop("wait", None)
    if blocked:
        return _paragraphs(rated, blocked)
    if rated and not (address or _has_wishes(wishes)):
        return _paragraphs(rated, AFTER_RATING)

    if address:
        fresh = await _new_session(address, notify)
        if isinstance(fresh, str):
            return _paragraphs(rated, fresh)
        fresh.update(state.pop("wait", {}))
        session = state["session"] = fresh
        prefs["last_address"] = address
    elif session is None:
        if _has_wishes(wishes):
            return _paragraphs(rated, _noted(wishes), INTRO)
        return _paragraphs(rated, INTRO)
    elif not (is_more or wishes.too_far or wishes.too_expensive or _has_wishes(wishes)):
        return _paragraphs(rated, HINT)
    elif session["shown"] and not session["picked"]:
        learn_more(prefs, session["shown"])

    learn_complaints(prefs, wishes.too_far, wishes.too_expensive)
    daypart = None
    if session.get("origin"):
        daypart = await asyncio.to_thread(osm.daypart, *session["origin"])
    picks = choose(
        session["places"], session["seen"], prefs, session,
        " ".join(part for part in (session.get("label", ""), session.get("found", "")) if part),
        now, daypart,
    )
    if not picks:
        return _paragraphs(rated, _no_dishes(session, prefs))
    session["shown"] = [
        {"place": p.place, "cuisine": p.cuisine, "dish": p.dish.name} for p in picks
    ]
    count_shown(prefs, picks)
    session["seen"] += [p.place for p in picks]
    session["seen_dishes"] += [p.dish.name for p in picks]
    session["picked"] = False
    question = ""
    meal = pending_meal(prefs)
    if address and meal and not meal["asked"] and now - meal["at"] >= MEAL_QUESTION_AFTER_SECONDS:
        meal["asked"] = True
        question = (
            f"By the way, how was the {meal['dish'].lower()} you picked earlier? "
            'You can say "loved it", "it was ok" or "it was awful".'
        )
    return _paragraphs(rated, note, _suggestion(session, picks, prefs, wishes.unchecked), question)


def _noted(wishes: Wishes) -> str:
    note = ""
    if wishes.allergy_mentioned:
        note = f" I can only screen for {', '.join(sorted(ALLERGENS))}, so please ask the restaurant about anything else."
    for food in sorted(wishes.unchecked):
        note += f" I cannot check {food} from my data, so please ask the restaurant."
    return f"Got it, I will remember that.{note}"


def _has_temporary(wishes: Wishes) -> bool:
    return any(
        (
            wishes.likes,
            wishes.avoids,
            wishes.now_likes,
            wishes.now_avoids,
            wishes.now_ingredients,
            wishes.budget,
            wishes.too_expensive,
            wishes.warm is not None,
            wishes.spicy is not None,
            wishes.light is not None,
        )
    )


def _has_wishes(wishes: Wishes) -> bool:
    return any(
        (
            wishes.budget,
            wishes.likes,
            wishes.avoids,
            wishes.now_likes,
            wishes.now_avoids,
            wishes.ingredients,
            wishes.now_ingredients,
            wishes.unchecked,
            wishes.diets,
            wishes.allergies,
            wishes.allergy_mentioned,
            wishes.warm is not None,
            wishes.spicy is not None,
            wishes.light is not None,
        )
    )


async def reply(text: str, state: dict, notify=None) -> str:
    """Answer one user message and update the JSON-serialisable state in place.

    The optional async callback notify(text) sends an early message when a place search starts.
    """
    try:
        return await asyncio.wait_for(_reply(text, state, notify), DEADLINE_SECONDS)
    except asyncio.TimeoutError:
        return TIMEOUT
