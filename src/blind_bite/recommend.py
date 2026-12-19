import re
from dataclasses import dataclass

from .dishes import CUISINES, Dish, canonical

DEFAULT_WEIGHTS = {
    "cuisine": 1.5,
    "distance": 1.0,
    "price": 1.0,
    "warm": 1.0,
    "spicy": 1.0,
    "light": 1.0,
}
WEIGHT_RANGE = (0.2, 4.0)
AFFINITY_RANGE = (-3.0, 3.0)
ATTRIBUTE_RANGE = (-1.0, 1.0)
WISH_WEIGHT = 3.0
LIKE_BONUS = 2.0
REPEAT_PENALTY = 3.0
CHECKABLE_DIETS = {"vegetarian", "vegan", "halal"}
TRAITS = ("warm", "spicy", "light")
ALLERGEN_NAMES = {"nuts": "tree nuts", "peanut": "peanuts", "egg": "eggs"}
CUISINE_NAMES = {"fish_and_chips": "fish and chips", "steak_house": "steakhouse", "coffee_shop": "cafe food"}


@dataclass(frozen=True)
class Pick:
    place: int
    cuisine: str
    dish: Dish
    score: float


def new_prefs() -> dict:
    return {
        "weights": dict(DEFAULT_WEIGHTS),
        "affinity": {},
        "attrs": {t: 0.0 for t in TRAITS},
        "likes": [],
        "avoids": [],
        "diets": [],
        "allergies": [],
        "allergy_mentioned": False,
    }


def _clamp(value: float, bounds: tuple[float, float]) -> float:
    return max(bounds[0], min(bounds[1], value))


def cuisine_name(cuisine: str) -> str:
    return CUISINE_NAMES.get(cuisine, cuisine.replace("_", " "))


def find_dish(cuisine: str, name: str) -> Dish | None:
    return next((d for d in CUISINES.get(cuisine, ()) if d.name == name), None)


def unchecked_diets(diets) -> list[str]:
    """Diets that the dish data cannot verify."""
    return sorted(set(diets) - CHECKABLE_DIETS)


def allowed(place: dict, dish: Dish, diets, allergies) -> bool:
    """Hard filters: a known closed place, an unmet diet or a typical allergen rule a dish out.

    Halal needs a place that OSM tags as halal and a dish without pork. A place with no tag is not assumed halal.
    """
    if place["open"] is False:
        return False
    if dish.allergens & set(allergies):
        return False
    wanted = set(diets) & CHECKABLE_DIETS
    if "halal" in wanted and (dish.pork or place.get("halal") is not True):
        return False
    return all(d in dish.diet for d in wanted - {"halal"})


def _price_fit(price: int, budget: int | None) -> float:
    if budget is None:
        return 1 - 0.1 * (price - 1)
    return max(0.0, 1 - 0.5 * max(0, price - budget))


def score(place: dict, cuisine: str, dish: Dish, prefs: dict, session: dict) -> float:
    """Weighted sum of features that are each scaled from 0 to 1."""
    weights = prefs["weights"]
    affinity = prefs["affinity"].get(cuisine, 0.0) + (LIKE_BONUS if cuisine in prefs["likes"] else 0.0)
    total = weights["cuisine"] * (_clamp(affinity, AFFINITY_RANGE) + 3) / 6
    total += weights["distance"] * max(0.0, 1 - place["walk_minutes"] / 20)
    budget = session.get("budget")
    price_weight = weights["price"] if budget is None else max(weights["price"], WISH_WEIGHT)
    total += price_weight * _price_fit(dish.price, budget)
    for trait in TRAITS:
        has = getattr(dish, trait)
        wish = session.get(trait)
        if wish is None:
            lean = prefs["attrs"][trait]
            total += weights[trait] * (0.5 + 0.5 * lean * (1 if has else -1))
        else:
            total += max(weights[trait], WISH_WEIGHT) * (1.0 if has == wish else 0.0)
    if dish.name in session.get("seen_dishes", ()):
        total -= REPEAT_PENALTY
    return total


def _mentions(text: str, name: str) -> bool:
    return re.search(rf"\b{re.escape(name)}\b", text.lower()) is not None


def _candidates(places, seen, prefs, session, label) -> list[Pick]:
    """Best allowed dish for every unseen place, highest score first."""
    avoids = set(prefs["avoids"])
    best = []
    for index, place in enumerate(places):
        if index in seen or _mentions(label, place["name"].lower()):
            continue
        picks = []
        for cuisine in {c for raw in place["cuisines"] if (c := canonical(raw))} - avoids:
            for dish in CUISINES[cuisine]:
                if _mentions(dish.name, place["name"].lower()):
                    continue
                if allowed(place, dish, prefs["diets"], prefs["allergies"]):
                    picks.append(Pick(index, cuisine, dish, score(place, cuisine, dish, prefs, session)))
        if picks:
            best.append(max(picks, key=lambda p: p.score))
    return sorted(best, key=lambda p: p.score, reverse=True)


def _take(chosen: list[Pick], pools: list[list[Pick]]) -> None:
    """Append the best pick, preferring a new cuisine and a new dish."""
    rules = (
        lambda p: all(p.cuisine != c.cuisine and p.dish != c.dish for c in chosen),
        lambda p: all(p.dish != c.dish for c in chosen),
        lambda p: True,
    )
    for rule in rules:
        for pool in pools:
            for pick in pool:
                if pick not in chosen and rule(pick):
                    chosen.append(pick)
                    return


def choose(places: list[dict], seen, prefs: dict, session: dict, label: str = "") -> list[Pick]:
    """Pick up to three dishes, the last one from a cuisine without history."""
    ranked = _candidates(places, set(seen), prefs, session, label)
    known = set(prefs["affinity"]) | set(prefs["likes"])
    unexplored = [p for p in ranked if p.cuisine not in known]
    chosen: list[Pick] = []
    for _ in range(2):
        _take(chosen, [ranked])
    _take(chosen, [unexplored, ranked])
    return chosen


def learn_pick(prefs: dict, shown: list[dict], index: int) -> None:
    """A pick is a strong positive for its cuisine and traits and a weak negative for the rest."""
    chosen = shown[index]
    _nudge(prefs, chosen, 1.0, 0.3)
    for other in shown[:index] + shown[index + 1 :]:
        if other["cuisine"] != chosen["cuisine"]:
            _nudge(prefs, other, -0.25, -0.1)


def learn_more(prefs: dict, shown: list[dict]) -> None:
    """Asking for more is a weak negative for the cuisines that were shown."""
    for item in shown:
        _nudge(prefs, item, -0.25, 0.0)


def _nudge(prefs: dict, item: dict, cuisine_step: float, trait_step: float) -> None:
    cuisine = item["cuisine"]
    current = prefs["affinity"].get(cuisine, 0.0)
    prefs["affinity"][cuisine] = _clamp(current + cuisine_step, AFFINITY_RANGE)
    dish = find_dish(cuisine, item["dish"])
    if dish is None:
        return
    for trait in TRAITS:
        sign = 1 if getattr(dish, trait) else -1
        prefs["attrs"][trait] = _clamp(prefs["attrs"][trait] + sign * trait_step, ATTRIBUTE_RANGE)


def learn_complaints(prefs: dict, too_far: bool, too_expensive: bool) -> None:
    """Complaints about distance or price raise the weight of that feature."""
    for flag, key in ((too_far, "distance"), (too_expensive, "price")):
        if flag:
            prefs["weights"][key] = _clamp(prefs["weights"][key] + 0.5, WEIGHT_RANGE)


def save_preferences(prefs: dict, likes, avoids, diets, allergies) -> None:
    """Store explicit cuisine opinions, diets and allergies for later meals."""
    prefs["likes"] = sorted((set(prefs["likes"]) | set(likes)) - set(avoids))
    prefs["avoids"] = sorted((set(prefs["avoids"]) | set(avoids)) - set(likes))
    prefs["diets"] = sorted(set(prefs["diets"]) | set(diets))
    prefs["allergies"] = sorted(set(prefs["allergies"]) | set(allergies))


def _join(items: list[str]) -> str:
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1]


def describe_taste(prefs: dict) -> str:
    """Describe what has been learned in plain words."""
    lines = []
    liked = [cuisine_name(c) for c, v in sorted(prefs["affinity"].items()) if v >= 0.75]
    disliked = [cuisine_name(c) for c, v in sorted(prefs["affinity"].items()) if v <= -0.5]
    if prefs["likes"]:
        lines.append("You told me you like " + _join([cuisine_name(c) for c in prefs["likes"]]) + ".")
    if prefs["avoids"]:
        lines.append("You told me to avoid " + _join([cuisine_name(c) for c in prefs["avoids"]]) + ".")
    if liked:
        lines.append("Food you tend to pick: " + _join(liked) + ".")
    if disliked:
        lines.append("Food you tend to skip: " + _join(disliked) + ".")
    for trait, words in (("warm", ("warm", "cold")), ("spicy", ("spicy", "mild")), ("light", ("light", "hearty"))):
        lean = prefs["attrs"][trait]
        if abs(lean) >= 0.25:
            lines.append(f"You lean toward {words[0] if lean > 0 else words[1]} dishes.")
    if prefs["weights"]["distance"] >= 1.5:
        lines.append("Short walks matter a lot to you.")
    if prefs["weights"]["price"] >= 1.5:
        lines.append("Keeping the price down matters a lot to you.")
    if prefs["diets"]:
        lines.append("Your diet: " + _join(prefs["diets"]) + ".")
    if prefs["allergies"]:
        lines.append("You avoid " + _join([ALLERGEN_NAMES.get(a, a) for a in prefs["allergies"]]) + ".")
    if not lines:
        return "I have not learned anything about your taste yet. Pick a dish and I will start learning."
    return "Here is what I know about you:\n" + "\n".join("- " + line for line in lines)
