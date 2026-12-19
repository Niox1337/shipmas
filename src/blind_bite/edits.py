import re

from .recommend import ALLERGEN_NAMES, cuisine_name, join_words
from .understand import ALLERGEN_WORDS, CUISINE_WORDS, DIET_WORDS, INGREDIENT_WORDS, STREET_TYPES

FORGET_ITEM = re.compile(r"^(?:please\s+)?(?:forget|remove|delete|drop|clear|erase)\s+(.+?)\W*$")
NO_LONGER = re.compile(r"^i(?:'m| am)\s+(?:no longer\s+(.+?)|not\s+(.+?)\s+any\s?more)\W*$")
SAVE_NAMED = re.compile(
    r"^(?:please\s+)?(?:(?:save|set|store|remember|update)\s+)?my\s+(home|work)(?:\s+(?:address|place|location))?"
    r"\s+(?:is|as|to)\s+(.+?)\W*$",
    re.I,
)
SAVE_LAST = re.compile(
    r"^(?:please\s+)?(?:save|set|store|remember)\s+(?:this|that|the same|my last|the last|current)"
    r"(?:\s+(?:place|address|location|spot))?\s+as\s+(?:my\s+)?(home|work)(?:\s+address)?\W*$",
    re.I,
)
STRIP = re.compile(
    r"\b(?:my|the|about|saved|any|all|a|an|of|preferences?|dislikes?|likes?|diet|food|cuisine|ingredient|to|"
    r"allerg\w*|intoleran\w*|dishes|dish)\b"
)
HOME_WORDS = {"home": "home", "home address": "home", "work": "work", "work address": "work", "office": "work"}
ADDRESS_WORDS = {"address", "last address", "location", "last place", "place", "last location"}


def looks_like_address(address: str) -> bool:
    """True for text with a digit, a street word or a capitalised place before a comma."""
    return bool(
        re.search(r"\d", address)
        or re.search(rf"\b(?:{STREET_TYPES})\b", address, re.I)
        or ("," in address and address[0].isupper())
    )


def parse_save(text: str) -> tuple[str, str | None] | None:
    """A request to save home or work as (name, address), with None as the address for the last one."""
    text = text.replace("\u2019", "'")
    if match := SAVE_LAST.match(text):
        return match.group(1).lower(), None
    if match := SAVE_NAMED.match(text):
        return match.group(1).lower(), match.group(2).strip()
    return None


def _items(target: str) -> list[str]:
    items = (" ".join(STRIP.sub(" ", part).split()) for part in re.split(r",|&|\band\b|\bor\b", target))
    return [item for item in items if item]


def _holders_remove(holders: list[dict], key: str, names: set) -> bool:
    removed = False
    for holder in holders:
        if key in holder:
            kept = [n for n in holder[key] if n not in names]
            removed |= len(kept) != len(holder[key])
            holder[key] = kept
    return removed


def _forget_one(item: str, allergic: bool, prefs: dict, holders: list[dict]) -> tuple[list[str], list[str]]:
    """Remove one named item. Returns what was removed and any allergies that were kept."""
    removed: list[str] = []
    kept: list[str] = []
    if item in HOME_WORDS:
        place = HOME_WORDS[item]
        if prefs["saved"].pop(place, None):
            removed.append(f"your saved {place} address")
        return removed, kept
    if item in ADDRESS_WORDS:
        if prefs["last_address"]:
            prefs["last_address"] = None
            removed.append("your last address")
        return removed, kept
    if allergic:
        for pattern, names in ALLERGEN_WORDS:
            if re.fullmatch(pattern, item):
                gone = [a for a in prefs["allergies"] if a in names]
                prefs["allergies"] = [a for a in prefs["allergies"] if a not in names]
                removed += [f"your {ALLERGEN_NAMES.get(a, a)} allergy" for a in gone]
                break
        return removed, kept
    for pattern, name in CUISINE_WORDS:
        if re.fullmatch(pattern, item):
            for key, label in (("likes", "your liking of"), ("avoids", "your avoiding of")):
                if name in prefs[key]:
                    prefs[key] = [c for c in prefs[key] if c != name]
                    removed.append(f"{label} {cuisine_name(name)}")
            learned = prefs["affinity"].pop(name, None), prefs["shown"].pop(name, None)
            if learned != (None, None):
                removed.append(f"what I learned about {cuisine_name(name)}")
            if _holders_remove(holders, "now_likes", {name}) | _holders_remove(holders, "now_avoids", {name}):
                removed.append(f"your wish about {cuisine_name(name)} for this meal")
    for pattern, name in INGREDIENT_WORDS:
        if re.fullmatch(pattern, item):
            if name in prefs["ingredients"]:
                prefs["ingredients"] = [i for i in prefs["ingredients"] if i != name]
                removed.append(f"your dislike of {name}")
            if _holders_remove(holders, "now_ingredients", {name}):
                removed.append(f"your wish to skip {name} for this meal")
    for pattern, name in DIET_WORDS:
        if re.fullmatch(pattern, item) and name in prefs["diets"]:
            prefs["diets"] = [d for d in prefs["diets"] if d != name]
            removed.append(f"your {name} diet")
    for pattern, names in ALLERGEN_WORDS:
        if re.fullmatch(pattern, item):
            kept += [ALLERGEN_NAMES.get(a, a) for a in prefs["allergies"] if a in names]
    return removed, kept


def forget(text: str, prefs: dict, holders: list[dict]) -> str | None:
    """Remove exactly the items a "forget" style message names. Returns the reply, or None for other messages."""
    low = text.lower().replace("\u2019", "'")
    target = None
    if match := FORGET_ITEM.match(low):
        target = match.group(1)
    elif match := NO_LONGER.match(low):
        target = match.group(1) or match.group(2)
    if not target:
        return None
    allergic = re.search(r"allerg|intoleran", target) is not None
    removed: list[str] = []
    kept: list[str] = []
    missing: list[str] = []
    for item in _items(target):
        gone, safe = _forget_one(item, allergic, prefs, holders)
        removed += gone
        kept += safe
        if not gone and not safe:
            missing.append(item)
    lines = []
    if removed:
        lines.append("Done. I removed " + join_words(removed) + ".")
        if any(r.endswith("allergy") for r in removed):
            lines.append("I will no longer screen dishes for it.")
    if kept:
        lines.append(
            f"I kept your {join_words(kept)} allergy. To remove an allergy, say for example "
            '"remove my nut allergy".'
        )
    if missing and (removed or kept):
        lines.append("I did not find " + join_words(missing) + ".")
    if not lines:
        lines.append(
            "I did not find anything to remove, so nothing changed. "
            'Say for example "forget sushi", "remove my nut allergy" or "forget home".'
        )
        if re.search(r"\b(?:home|work)\b", target) and prefs["last_address"]:
            lines.append('Your last address is still stored. Say "forget my address" to remove it.')
    return "\n\n".join(lines)
