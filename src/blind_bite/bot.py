import asyncio
import json
import re
import time
import urllib.parse
from datetime import datetime
from uuid import uuid4

from . import edits
from . import places as osm
from .photos import PHOTOS
from .recommend import (
    ALLERGEN_NAMES,
    choose,
    count_shown,
    cuisine_name,
    describe_taste,
    join_words,
    learn_complaints,
    learn_more,
    learn_pick,
    learn_rating,
    load_prefs,
    pending_meal,
    save_preferences,
    unchecked_diets,
)
from .understand import Wishes, is_vague, keywords, understand

DEADLINE_SECONDS = 14
NOTIFY_SECONDS = 3
SLOW_ACK_SECONDS = 2.5
SLOW_ACK = "Still checking…"
# The note that a search has started waits this long, so a fast search answers without it.
EARLY_ACK_SECONDS = 1.2
MEAL_QUESTION_AFTER_SECONDS = 3600
MAX_PLACES = 100
POOR_HYGIENE = 2
HYGIENE_ROUNDS = 3
MENTION = re.compile(r"^(?:\s*(?:@\S+|agent1q\w+)[\s,:]*)+", re.I)
GREETING = re.compile(r"^(?:hi|hello|hey|hiya|help|start|menu|what can you do|who are you|\?)\W*$")
FORGET = re.compile(r"^(?:please\s+)?(?:forget|delete|remove|erase)\s+(?:me|everything(?: about me)?|(?:all (?:of )?)?my data)\W*$")
TASTE = re.compile(r"^(?:my taste|my preferences|what do you know(?: about me)?|what have you learned)\W*$")
MORE = re.compile(
    r"^(?:show me |give me |i want |can i have |let'?s see )?"
    r"(?:more|again|next|another|something else|something different|other options|other dishes|different ones|new ones|none of these)"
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
CARD_PICK = re.compile(r"\bdish[_ ]number\b\W*(?:is\W+)?([1-6])\b", re.I)
CARD_ACTION = re.compile(r"\b(more_dishes|walking_directions|show_names|spicier|cheaper)\b", re.I)
CARD_ROUND = re.compile(r"\bround[_ ]id\b\W*(?:is\W+)?(\w+)", re.I)

INTRO = (
    "Send an address or landmark, like Covent Garden, London. "
    "Pick a photo to see the restaurant."
)
HINT = 'Send a number, "list" for names, "more" for other dishes or a new address.'
TIMEOUT = "That took too long. Please try again."
NO_SAVED = 'No {place} address saved. Try "my {place} is 10 Example Street, London".'
NO_LOCATION = "I can’t see your location. Send an address or landmark."
OLD_CARD = "That card has expired. Please use the latest one."
NO_LAST = "Send an address first so I can save it."
HOW_TO_SAVE = 'Try "my home is 10 Example Street, London".'
MAP_DOWN = "Maps are unavailable. Please try again."
NOT_FOUND = "I couldn’t find that address. Check the spelling and add the city."
CREDIT = (
    'Photos show typical dishes. Tap "Show names" for their names. '
)
# Abroad the photos are a sample of the cuisine, not of the kitchen, so say that instead.
CREDIT_ABROAD = (
    'Photos show a typical dish for each cuisine, not that kitchen\'s menu. Tap "Show names" for their names. '
)
ENJOY = "Enjoy your meal! Tell me how it was afterwards."


def _label(display_name: str) -> str:
    return ", ".join(part.strip() for part in display_name.split(",")[:3])


def _user_label(address: str) -> str:
    """What the person typed, trimmed, instead of the map service's long display name."""
    parts = [part.strip() for part in address.split(",") if part.strip()]
    return ", ".join(parts[:2])[:60].strip(" ,")


def _safety(prefs: dict, unchecked) -> str:
    allergy = prefs["allergies"] or prefs["allergy_mentioned"]
    unknown = unchecked_diets(prefs["diets"]) + sorted(unchecked)
    if not (allergy or prefs["diets"] or unknown):
        return ""
    notes = ["Confirm dietary needs with the restaurant."]
    if prefs["allergies"]:
        names = [ALLERGEN_NAMES.get(a, a) for a in prefs["allergies"]]
        notes.append(f"Allergy checks cover {join_words(names)} only.")
    elif prefs["allergy_mentioned"]:
        notes.append("I couldn’t check your allergy.")
    if unknown:
        notes.append(f"I can’t check {join_words(unknown)}.")
    return " ".join(notes)


def _group(children: list, direction: str = "column") -> dict:
    return {"type": "group", "direction": direction, "gap": 8, "children": children}


def _button(session: dict, label: str, redirect: str | None = None, **selection) -> dict:
    action = {"selection": {"round_id": session["round_id"], **selection}}
    if redirect:
        action["redirect"] = redirect
    return {"type": "button", "label": label, "action": action, "primary": bool(redirect)}


def _card(session: dict, children: list, *tweaks: dict) -> dict:
    more = _button(session, "Other dishes", action="more_dishes")
    if not tweaks:
        return {"root": _group([*children, more])}
    # The photo round also offers the names, because a typed "list" is easy to miss.
    names = _button(session, "Show names", action="show_names")
    # Two buttons per row keep the labels on one line on a narrow phone screen.
    return {"root": _group([*children, _group(list(tweaks), "row"), _group([more, names], "row")])}


def _choices(session: dict) -> dict:
    cells = [
        _group([
            {"type": "image", "src": PHOTOS[item["dish"]], "aspect_ratio": "1:1", "alt": f"Option {n}"},
            _button(session, f"Pick {n}", dish_number=str(n)),
        ])
        for n, item in enumerate(session["shown"], 1)
    ]
    width = 2 if len(cells) == 4 else 3
    rows = [_group(cells[i:i + width], "row") for i in range(0, len(cells), width)]
    tweaks = [_button(session, label, action=label.lower()) for label in ("Spicier", "Cheaper")]
    return _card(session, rows, *tweaks)


def _card_choice(text: str, session: dict | None) -> str | None:
    """Return a button reply, an empty string for stale taps or None for ordinary text."""
    try:
        chosen = json.loads(text)
    except ValueError:
        chosen = None
    if isinstance(chosen, dict):
        if isinstance(chosen.get("selection"), dict):
            chosen = chosen["selection"]
        round_id = chosen.get("round_id")
        number = str(chosen.get("dish_number", ""))
        action = chosen.get("action")
    else:
        pick = CARD_PICK.search(text)
        command = CARD_ACTION.search(text)
        token = CARD_ROUND.search(text)
        if not (pick or command or token):
            return None
        number = pick.group(1) if pick else ""
        action = command.group(1).lower() if command else None
        round_id = token.group(1) if token else None
    if not session or (round_id or isinstance(chosen, dict)) and round_id != session.get("round_id"):
        return ""
    if action == "more_dishes":
        return "more"
    if action == "show_names":
        return "list"
    if action == "walking_directions":
        return "directions"
    if action in ("spicier", "cheaper"):
        return action
    if re.fullmatch("[1-6]", number) and int(number) <= len(session["shown"]):
        return number
    return ""


async def _poor_hygiene(places: list, picks) -> list[int]:
    """Indexes of picked places whose matched hygiene rating is POOR_HYGIENE or lower."""
    found = await asyncio.gather(
        *(asyncio.to_thread(osm.hygiene, places[p.place]["name"], places[p.place]["lat"], places[p.place]["lon"])
          for p in picks),
        return_exceptions=True,
    )
    return [p.place for p, info in zip(picks, found) if isinstance(info, dict) and info["rating"] <= POOR_HYGIENE]


def _hygiene_label(info: dict) -> str:
    label = f"FSA hygiene {info['rating']}/5"
    try:
        day = datetime.strptime(info["date"], "%Y-%m-%d")
        return f"{label} · {day.day} {day.strftime('%b %Y')}"
    except (KeyError, TypeError, ValueError):
        return label


async def _reveal(state: dict, session: dict, index: int) -> str:
    shown = session["shown"][index]
    place = session["places"][shown["place"]]
    name, lat, lon = place["name"], place["lat"], place["lon"]
    hygiene, photo = await asyncio.gather(
        asyncio.to_thread(osm.hygiene, name, lat, lon),
        asyncio.to_thread(osm.google_photo, name, lat, lon),
        return_exceptions=True,
    )
    here = f"{lat:.6f},{lon:.6f}"
    map_url = f"https://www.google.com/maps/search/{urllib.parse.quote(name, safe='')}/@{here},18z"
    directions = f"https://www.google.com/maps/dir/?api=1&destination={here}&travelmode=walking"
    detail = f"{shown['dish']} · {max(1, round(place['walk_minutes']))} min on foot"
    address = f", {place['address']}" if place["address"] else ""
    lines = [f"[{name}]({map_url}){address}", f"{detail} · [Walking directions]({directions})"]
    children = []
    if isinstance(photo, dict):
        children.extend([
            {"type": "image", "src": photo["url"], "alt": name, "aspect_ratio": "16:9"},
            {"type": "text", "style": "muted", "value": f"Photo: {photo['author']} · Google Maps"},
        ])
    children.extend([
        {"type": "heading", "level": 2, "value": name},
        {"type": "text", "style": "muted", "value": detail},
    ])
    if isinstance(hygiene, dict):
        label = _hygiene_label(hygiene)
        children.append({"type": "badge", "label": label, "variant": "info"})
        lines[1] += f" · {label}"
    if place["open"] is None:
        lines.append("Check the menu, allergens and opening hours.")
    else:
        lines.append("Check the menu and allergens.")
    if isinstance(photo, dict):
        lines.append(f"Photo: [{photo['author']}]({photo['author_url']}) · Google Maps")
    children.append(_button(session, "Walking directions", directions, action="walking_directions"))
    state["card"] = _card(session, children)
    return _paragraphs(*lines)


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
    unchecked = set(holder.get("unchecked", ())) | wishes.unchecked
    for key, names in (
        ("now_likes", likes), ("now_avoids", avoids), ("now_ingredients", ingredients), ("unchecked", unchecked)
    ):
        if names:
            holder[key] = sorted(names)
        else:
            holder.pop(key, None)


async def _notify(notify, text: str, delay: float = 0) -> None:
    """Send an early message, after a delay if asked. A failure is ignored so the reply is never lost."""
    if notify is None:
        return
    try:
        if delay:
            await asyncio.sleep(delay)
        await asyncio.wait_for(notify(text), NOTIFY_SECONDS)
    except Exception:
        pass


async def _new_session(address: str) -> dict | str:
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
        return f"No restaurants found near {_label(name)}. Try another address."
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
        return "No more matches nearby. Try another address."
    if "halal" in prefs["diets"]:
        return "No matches nearby. I only use places marked halal. Try another address."
    return "No matches nearby. Try another address or change your request."


def _paragraphs(*parts: str) -> str:
    return "\n\n".join(part for part in parts if part)


async def _save_place(prefs: dict, session: dict | None, place: str, address: str | None) -> str:
    """Save home or work after the address was looked up, or save the last found address."""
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
    prefs["saved"][place] = address
    return f'Saved {address} as {place}. Say "near {place}" to search or "forget {place}" to delete.'


async def _reply(text: str, state: dict, notify) -> str:
    text = MENTION.sub("", text).strip()
    state.pop("card", None)
    choice = _card_choice(text, state.get("session"))
    if choice == "":
        return OLD_CARD
    if choice == "directions":
        return ENJOY
    tweak = choice if choice in ("spicier", "cheaper") else None
    text = "more" if tweak else choice or text
    low = text.lower()
    if FORGET.match(low):
        state.clear()
        return "I’ve deleted your saved data."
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
    if low == "list":
        if not session or not session["shown"]:
            return INTRO
        return "\n".join(f"{n}. {item['dish']}" for n, item in enumerate(session["shown"], 1))
    pick = PICK.match(low)
    if pick and session and session["shown"]:
        index = ORDINALS.get(pick.group(1)) or int(pick.group(1))
        if index > len(session["shown"]):
            count = len(session["shown"])
            return "Pick 1." if count == 1 else f"Pick a number from 1 to {count}."
        if not session["picked"]:
            learn_pick(prefs, session["shown"], index - 1, now)
            session["picked"] = True
        session.setdefault("round_id", uuid4().hex)
        return await _reveal(state, session, index - 1)

    is_more = bool(MORE.match(low))
    wishes = keywords(text) if is_more else await understand(text)
    if tweak == "spicier":
        wishes.spicy = True
    elif tweak == "cheaper":
        wishes.too_expensive = True
    rated = (learn_rating(prefs, wishes.rating) or "") if wishes.rating else ""
    save_preferences(prefs, wishes.likes, wishes.avoids, wishes.diets, wishes.allergies, wishes.ingredients)
    prefs["allergy_mentioned"] = prefs["allergy_mentioned"] or wishes.allergy_mentioned

    address, blocked = wishes.address, ""
    if not address and wishes.place:
        address = prefs["saved"].get(wishes.place)
        if not address:
            blocked = NO_SAVED.format(place=wishes.place)
    elif not address and wishes.reuse and not wishes.too_far:
        address = prefs["last_address"] or (session or {}).get("address")
        if not address:
            blocked = NO_LOCATION
    if _has_temporary(wishes):
        _remember(state.setdefault("wait", {}) if address or session is None else session, wishes)
    if not state.get("wait"):
        state.pop("wait", None)
    if blocked:
        return _paragraphs(rated, blocked)
    if rated and not (address or _has_wishes(wishes)):
        return rated

    if address:
        early = "Looking nearby…"
        meal = pending_meal(prefs)
        if notify and meal and not meal["asked"] and now - meal["at"] >= MEAL_QUESTION_AFTER_SECONDS:
            early += " How was your last meal?"
            meal["asked"] = True
        await _notify(notify, early)
        fresh = await _new_session(address)
        if isinstance(fresh, str):
            return _paragraphs(rated, fresh)
        fresh.update(state.pop("wait", {}))
        session = state["session"] = fresh
        prefs["last_address"] = address
    elif session is None:
        if _has_wishes(wishes):
            return _paragraphs(rated, "Got it.", _safety(prefs, wishes.unchecked), INTRO)
        return _paragraphs(rated, INTRO)
    elif not (is_more or wishes.too_far or wishes.too_expensive or _has_wishes(wishes)):
        return _paragraphs(rated, HINT)
    elif session["shown"] and not session["picked"]:
        learn_more(prefs, session["shown"])

    learn_complaints(prefs, wishes.too_far, wishes.too_expensive)
    daypart = None
    british = True
    if session.get("origin"):
        daypart = await asyncio.to_thread(osm.daypart, *session["origin"])
        british = osm.in_britain(*session["origin"])
    label = " ".join(part for part in (session.get("label", ""), session.get("found", "")) if part)
    for _ in range(HYGIENE_ROUNDS):
        picks = choose(
            session["places"], session["seen"] + session.setdefault("poor", []),
            prefs, session, label, now, daypart, uk_menu=british,
        )
        poor = await _poor_hygiene(session["places"], picks)
        if not poor:
            break
        session["poor"] += poor
        picks = [p for p in picks if p.place not in poor]
    if not picks:
        return _paragraphs(rated, _no_dishes(session, prefs))
    session["shown"] = [
        {"place": p.place, "cuisine": p.cuisine, "dish": p.dish.name} for p in picks
    ]
    session["round_id"] = uuid4().hex
    state["card"] = _choices(session)
    count_shown(prefs, picks)
    session["seen"] += [p.place for p in picks]
    session["seen_dishes"] += [p.dish.name for p in picks]
    session["picked"] = False
    lines = [f"Pick a photo near {session['label']}."]
    if missing := set(session.get("now_likes", ())) - {p.cuisine for p in picks}:
        lines.append(f"No {join_words(sorted(cuisine_name(c) for c in missing))} match nearby.")
    if safety := _safety(prefs, session.get("unchecked", ())):
        lines.append(safety)
    if not prefs["credit_shown"]:
        lines.append(CREDIT if british else CREDIT_ABROAD)
        prefs["credit_shown"] = True
    if rated:
        lines[0] = "Rating saved. " + lines[0]
    return _paragraphs(*lines)


def _has_temporary(wishes: Wishes) -> bool:
    return any(
        (
            wishes.likes,
            wishes.avoids,
            wishes.now_likes,
            wishes.now_avoids,
            wishes.now_ingredients,
            wishes.unchecked,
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

    The optional async callback notify(text) sends an early message when a place search starts,
    and one line if the answer is slow enough that silence would look like a stall.
    Choices and reveals leave their card in state["card"].
    """
    heard = False
    pending = set()

    async def say(early: str) -> None:
        nonlocal heard
        heard = True
        await _notify(notify, early)

    async def say_soon(early: str) -> None:
        """Start the early note a beat later, so a fast answer keeps one clean bubble."""
        nonlocal heard
        heard = True
        task = asyncio.create_task(_notify(notify, early, EARLY_ACK_SECONDS))
        pending.add(task)
        task.add_done_callback(pending.discard)

    async def watchdog() -> None:
        await asyncio.sleep(SLOW_ACK_SECONDS)
        if not heard:
            await say(SLOW_ACK)

    task = asyncio.create_task(watchdog()) if notify is not None else None
    try:
        return await asyncio.wait_for(
            _reply(text, state, say_soon if notify is not None else None), DEADLINE_SECONDS
        )
    except asyncio.TimeoutError:
        return TIMEOUT
    finally:
        if task is not None:
            task.cancel()
        for early in list(pending):
            early.cancel()
