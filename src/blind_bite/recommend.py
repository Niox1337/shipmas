import math
import random
import re
from dataclasses import dataclass, replace

from .dishes import CUISINES, MEAL_FIT, Dish, canonical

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
NOW_LIKE_BONUS = 4.0
DAYPART_NUDGE = 0.6
DISH_RECENT_PENALTY = 3.0
CUISINE_RECENT_PENALTY = 0.6
RECENT_PENALTY_CAP = 1.5
RECENT_SECONDS = 4 * 86400
HISTORY_SIZE = 10
VARIETY_MARGIN = 1.25
DISHES_SHOWN = 6
EXPLORE_FROM = 4
RATING_STEPS = {"loved": (1.5, 0.5), "ok": (0.25, 0.0), "bad": (-1.5, -0.3)}
TRAIT_REASONS = {
    ("warm", True): "warm, as you asked",
    ("warm", False): "not a hot dish, as you asked",
    ("spicy", True): "spicy, as you asked",
    ("spicy", False): "not spicy, as you asked",
    ("light", True): "light, as you asked",
    ("light", False): "hearty, as you asked",
}
DAYPART_REASONS = {
    "breakfast": "good for breakfast",
    "lunch": "good for lunch",
    "dinner": "good for dinner",
    "late": "good for a late night bite",
}
FALLBACK_REASON = "a good match nearby"
NEW_REASON = "new for you"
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
    reason: str = ""
    reasons: tuple = ()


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
        "ingredients": [],
        "history": [],
        "shown": {},
        "meal": None,
        "last_address": None,
        "saved": {},
    }


def load_prefs(stored) -> dict:
    """Stored preferences with every key present, so state saved by an older version keeps working."""
    prefs = stored if isinstance(stored, dict) else {}
    fresh = new_prefs()
    for key, value in fresh.items():
        prefs.setdefault(key, value)
    for key in ("weights", "attrs"):
        for name, value in fresh[key].items():
            prefs[key].setdefault(name, value)
    return prefs


def _clamp(value: float, bounds: tuple[float, float]) -> float:
    return max(bounds[0], min(bounds[1], value))


def cuisine_name(cuisine: str) -> str:
    return CUISINE_NAMES.get(cuisine, cuisine.replace("_", " "))


def find_dish(cuisine: str, name: str) -> Dish | None:
    return next((d for d in CUISINES.get(cuisine, ()) if d.name == name), None)


def unchecked_diets(diets) -> list[str]:
    """Diets that the dish data cannot verify."""
    return sorted(set(diets) - CHECKABLE_DIETS)


def allowed(place: dict, dish: Dish, diets, allergies, ingredients=()) -> bool:
    """Hard filters: a known closed place, an unmet diet, a typical allergen or a disliked ingredient rule a dish out.

    Halal needs a place that OSM tags as halal and a dish without pork. A place with no tag is not assumed halal.
    """
    if place["open"] is False:
        return False
    blocked = set(allergies)
    if "shellfish" in blocked:
        # The word covers crustaceans and molluscs, so it blocks both even when a
        # stored preference from an older version only holds "shellfish".
        blocked.add("molluscs")
    if dish.allergens & blocked or dish.ingredients & set(ingredients):
        return False
    wanted = set(diets) & CHECKABLE_DIETS
    if "halal" in wanted and (dish.pork or place.get("halal") is not True):
        return False
    return all(d in dish.diet for d in wanted - {"halal"})


def _price_fit(price: int, budget: int | None) -> float:
    if budget is None:
        return 1 - 0.1 * (price - 1)
    return max(0.0, 1 - 0.5 * max(0, price - budget))


def _recent(prefs: dict, now: float) -> tuple[dict, dict]:
    """How strongly each recently picked dish and cuisine still counts, from 1 down to 0."""
    dishes: dict = {}
    cuisines: dict = {}
    for item in prefs["history"]:
        fade = max(0.0, min(1.0, 1 - (now - item["at"]) / RECENT_SECONDS))
        dishes[item["dish"]] = max(dishes.get(item["dish"], 0.0), fade)
        cuisines[item["cuisine"]] = cuisines.get(item["cuisine"], 0.0) + fade
    return dishes, cuisines


def score(
    place: dict, cuisine: str, dish: Dish, prefs: dict, session: dict, ctx: dict | None = None
) -> tuple[float, tuple[tuple[float, str], ...]]:
    """Weighted sum of features that are each scaled from 0 to 1, and every reason for it, strongest first.

    All the reasons are returned so that one suggestion round does not repeat the
    same sentence six times; the caller uses the best unused one.
    """
    ctx = ctx or {}
    reasons: list[tuple[float, str]] = []
    name = cuisine_name(cuisine)
    weights = prefs["weights"]
    affinity = prefs["affinity"].get(cuisine, 0.0) + (LIKE_BONUS if cuisine in prefs["likes"] else 0.0)
    total = weights["cuisine"] * (_clamp(affinity, AFFINITY_RANGE) + 3) / 6
    if cuisine in ctx.get("now_likes", ()):
        total += NOW_LIKE_BONUS
        reasons.append((5, f"{name}, as you asked"))
    elif cuisine in prefs["likes"]:
        reasons.append((3, f"you like {name}"))
    elif sum(item["cuisine"] == cuisine for item in prefs["history"]) >= 2 and affinity >= 0.75:
        reasons.append((2.5, f"you often pick {name}"))
    elif affinity >= 0.75:
        reasons.append((2, f"you picked {name} before"))
    total += weights["distance"] * max(0.0, 1 - place["walk_minutes"] / 20)
    if place["walk_minutes"] < 5:
        reasons.append((1, "a short walk away"))
    budget = session.get("budget")
    price_weight = weights["price"] if budget is None else max(weights["price"], WISH_WEIGHT)
    total += price_weight * _price_fit(dish.price, budget)
    if budget is not None and dish.price <= budget:
        reasons.append((4, "well within your budget" if dish.price < budget else "within your budget"))
    for trait in TRAITS:
        has = getattr(dish, trait)
        wish = session.get(trait)
        if wish is None:
            lean = prefs["attrs"][trait]
            total += weights[trait] * (0.5 + 0.5 * lean * (1 if has else -1))
            if has and lean >= 0.25:
                reasons.append((1.5, f"you lean toward {trait} dishes"))
        else:
            total += max(weights[trait], WISH_WEIGHT) * (1.0 if has == wish else 0.0)
            if has == wish:
                reasons.append((4, TRAIT_REASONS[(trait, wish)]))
    daypart = ctx.get("daypart")
    if daypart and dish.name in MEAL_FIT[daypart]:
        total += DAYPART_NUDGE
        reasons.append((1.2, DAYPART_REASONS[daypart]))
    if dish.name in session.get("seen_dishes", ()):
        total -= REPEAT_PENALTY
    recent = DISH_RECENT_PENALTY * ctx.get("dishes", {}).get(dish.name, 0.0)
    recent += CUISINE_RECENT_PENALTY * min(1.0, ctx.get("cuisines", {}).get(cuisine, 0.0))
    total -= min(recent, RECENT_PENALTY_CAP)
    return total, tuple(sorted(reasons, reverse=True))


def _mentions(text: str, name: str) -> bool:
    return re.search(rf"\b{re.escape(name)}\b", text.lower()) is not None


def _candidates(places, seen, prefs, session, label, ctx) -> list[Pick]:
    """Every allowed dish of every unseen place, highest score first."""
    avoids = (set(prefs["avoids"]) | set(session.get("now_avoids", ()))) - set(ctx["now_likes"])
    ingredients = set(prefs["ingredients"]) | set(session.get("now_ingredients", ()))
    picks = []
    for index, place in enumerate(places):
        if index in seen or _mentions(label, place["name"].lower()):
            continue
        for cuisine in {c for raw in place["cuisines"] if (c := canonical(raw))} - avoids:
            for dish in CUISINES[cuisine]:
                if _mentions(dish.name, place["name"].lower()):
                    continue
                if allowed(place, dish, prefs["diets"], prefs["allergies"], ingredients):
                    total, reasons = score(place, cuisine, dish, prefs, session, ctx)
                    reason = reasons[0][1] if reasons else FALLBACK_REASON
                    picks.append(Pick(index, cuisine, dish, total, reason, reasons))
    return sorted(picks, key=lambda p: p.score, reverse=True)


def _free(pool: list[Pick], chosen: list[Pick]) -> list[Pick]:
    """Picks whose place and dish are not chosen yet."""
    return [p for p in pool if all(p.place != c.place and p.dish != c.dish for c in chosen)]


def _new_cuisines(free: list[Pick], chosen: list[Pick]) -> list[Pick]:
    """The best free pick of each cuisine not chosen yet, when it is close to the best free score."""
    best: dict[str, Pick] = {}
    for pick in free:
        if pick.score >= free[0].score - VARIETY_MARGIN and all(pick.cuisine != c.cuisine for c in chosen):
            best.setdefault(pick.cuisine, pick)
    return list(best.values())


def _take(chosen: list[Pick], pool: list[Pick]) -> None:
    """Append the best pick, preferring a new cuisine and a new dish."""
    free = _free(pool, chosen) or [p for p in pool if all(p.place != c.place for c in chosen)]
    if free:
        chosen.append((_new_cuisines(free, chosen) or free)[0])


def _times_shown(prefs: dict, cuisine: str) -> int:
    """How often a cuisine was suggested, at least 1 when there is an opinion about it."""
    return max(prefs["shown"].get(cuisine, 0), int(cuisine in prefs["affinity"] or cuisine in prefs["likes"]))


def _explore(ranked: list[Pick], chosen: list[Pick], prefs: dict) -> Pick | None:
    """The best good match from a cuisine that was never shown, otherwise a random good match.

    The random draw has better odds for a higher score and fewer showings.
    """
    pool = _new_cuisines(_free(ranked, chosen), chosen)
    if not pool:
        return None
    for pick in pool:
        if not _times_shown(prefs, pick.cuisine):
            return replace(pick, reason=NEW_REASON)
    top = pool[0].score
    odds = [math.exp(p.score - top) / _times_shown(prefs, p.cuisine) for p in pool]
    return random.choices(pool, odds)[0]


def choose(
    places: list[dict], seen, prefs: dict, session: dict, label: str = "", now: float = 0.0, daypart: str | None = None
) -> list[Pick]:
    """Pick up to six dishes, the last two to explore cuisines that were rarely shown.

    Cuisines wished for this meal fill the list first.
    """
    dishes, cuisines = _recent(prefs, now)
    ctx = {"now_likes": set(session.get("now_likes", ())), "dishes": dishes, "cuisines": cuisines, "daypart": daypart}
    ranked = _candidates(places, set(seen), prefs, session, label, ctx)
    chosen: list[Pick] = []
    wished = [p for p in ranked if p.cuisine in ctx["now_likes"]]
    for slot in range(DISHES_SHOWN):
        if more := _free(wished, chosen):
            _take(chosen, more)
        elif slot >= EXPLORE_FROM and (pick := _explore(ranked, chosen, prefs)):
            chosen.append(pick)
        else:
            _take(chosen, ranked)
    return chosen


def count_shown(prefs: dict, picks: list[Pick]) -> None:
    """Count every suggested cuisine once for this round."""
    for cuisine in {p.cuisine for p in picks}:
        prefs["shown"][cuisine] = prefs["shown"].get(cuisine, 0) + 1


def learn_pick(prefs: dict, shown: list[dict], index: int, now: float) -> None:
    """A pick is a strong positive for its cuisine and traits and a weak negative shared by the rest.

    It also joins the recent history and becomes the meal that can be rated later.
    """
    chosen = shown[index]
    prefs["history"] = (prefs["history"] + [{"cuisine": chosen["cuisine"], "dish": chosen["dish"], "at": now}])[-HISTORY_SIZE:]
    prefs["meal"] = {"cuisine": chosen["cuisine"], "dish": chosen["dish"], "at": now, "rated": False, "asked": False}
    _nudge(prefs, chosen, 1.0, 0.3)
    others = shown[:index] + shown[index + 1 :]
    for other in others:
        if other["cuisine"] != chosen["cuisine"]:
            _nudge(prefs, other, -0.5 / len(others), -0.2 / len(others))


def pending_meal(prefs: dict) -> dict | None:
    """The last picked meal when it has not been rated yet."""
    meal = prefs["meal"]
    return meal if meal and not meal["rated"] else None


def learn_rating(prefs: dict, rating: str) -> str | None:
    """Apply the one rating a meal can get, the strongest signal. Returns a confirmation or None without a pending meal."""
    meal = pending_meal(prefs)
    if meal is None:
        return None
    _nudge(prefs, meal, *RATING_STEPS[rating])
    meal["rated"] = True
    meal["rating"] = rating
    dish = meal["dish"].lower()
    return {
        "loved": f"Glad you loved the {dish}, I will look for more like it.",
        "ok": f"Thanks, I noted that the {dish} was just ok.",
        "bad": f"Sorry the {dish} was not good, I will steer away from it.",
    }[rating]


def learn_more(prefs: dict, shown: list[dict]) -> None:
    """Asking for more is a weak negative shared by the cuisines that were shown."""
    for item in shown:
        _nudge(prefs, item, -0.75 / len(shown), 0.0)


def _nudge(prefs: dict, item: dict, cuisine_step: float, trait_step: float) -> None:
    """Move the cuisine affinity, and the trait lean only for a trait the dish actually has.

    A dish that is not spicy is no evidence that the person likes mild food, so a
    missing trait never moves the lean. Only a trait the dish carries counts, for or
    against depending on the sign of trait_step.
    """
    cuisine = item["cuisine"]
    current = prefs["affinity"].get(cuisine, 0.0)
    prefs["affinity"][cuisine] = _clamp(current + cuisine_step, AFFINITY_RANGE)
    dish = find_dish(cuisine, item["dish"])
    if dish is None:
        return
    for trait in TRAITS:
        if getattr(dish, trait):
            prefs["attrs"][trait] = _clamp(prefs["attrs"][trait] + trait_step, ATTRIBUTE_RANGE)


def learn_complaints(prefs: dict, too_far: bool, too_expensive: bool) -> None:
    """Complaints about distance or price raise the weight of that feature."""
    for flag, key in ((too_far, "distance"), (too_expensive, "price")):
        if flag:
            prefs["weights"][key] = _clamp(prefs["weights"][key] + 0.5, WEIGHT_RANGE)


def save_preferences(prefs: dict, likes, avoids, diets, allergies, ingredients=()) -> None:
    """Store lasting cuisine opinions, disliked ingredients, diets and allergies for later meals."""
    prefs["ingredients"] = sorted(set(prefs["ingredients"]) | set(ingredients))
    prefs["likes"] = sorted((set(prefs["likes"]) | set(likes)) - set(avoids))
    prefs["avoids"] = sorted((set(prefs["avoids"]) | set(avoids)) - set(likes))
    prefs["diets"] = sorted(set(prefs["diets"]) | set(diets))
    prefs["allergies"] = sorted(set(prefs["allergies"]) | set(allergies))


def join_words(items: list[str]) -> str:
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1]


def describe_taste(prefs: dict) -> str:
    """Describe what has been learned and stored in plain words."""
    lines = []
    liked = [cuisine_name(c) for c, v in sorted(prefs["affinity"].items()) if v >= 0.75]
    disliked = [cuisine_name(c) for c, v in sorted(prefs["affinity"].items()) if v <= -0.5]
    if prefs["likes"]:
        lines.append("You told me you like " + join_words([cuisine_name(c) for c in prefs["likes"]]) + ".")
    if prefs["avoids"]:
        lines.append("You told me to avoid " + join_words([cuisine_name(c) for c in prefs["avoids"]]) + ".")
    if prefs["ingredients"]:
        lines.append("You dislike " + join_words(prefs["ingredients"]) + ".")
    if liked:
        lines.append("Food you tend to pick: " + join_words(liked) + ".")
    if disliked:
        lines.append("Food you tend to skip: " + join_words(disliked) + ".")
    for trait, words in (("warm", ("warm", "cold")), ("spicy", ("spicy", "mild")), ("light", ("light", "hearty"))):
        lean = prefs["attrs"][trait]
        if abs(lean) >= 0.25:
            lines.append(f"You lean toward {words[0] if lean > 0 else words[1]} dishes.")
    if prefs["weights"]["distance"] >= 1.5:
        lines.append("Short walks matter a lot to you.")
    if prefs["weights"]["price"] >= 1.5:
        lines.append("Keeping the price down matters a lot to you.")
    if prefs["diets"]:
        lines.append("Your diet: " + join_words(prefs["diets"]) + ".")
    if prefs["allergies"]:
        lines.append("You avoid " + join_words([ALLERGEN_NAMES.get(a, a) for a in prefs["allergies"]]) + ".")
    if prefs["history"]:
        recent = list(dict.fromkeys(item["dish"] for item in reversed(prefs["history"])))[:3]
        lines.append("Your recent picks: " + join_words(recent) + ".")
    meal = prefs["meal"]
    if meal and meal["rated"]:
        lines.append(f"You rated your last meal, {meal['dish'].lower()}, as {meal['rating']}.")
    elif meal:
        lines.append(f"You have not rated your last meal, {meal['dish'].lower()}, yet.")
    for place, address in sorted(prefs["saved"].items()):
        lines.append(f"Your saved {place} address: {address}.")
    if prefs["last_address"]:
        lines.append(f"Your last address: {prefs['last_address']}.")
    if not lines:
        head = "I have not learned anything about your taste yet. Pick a dish and I will start learning."
    else:
        head = "Here is what I know about you:\n" + "\n".join("- " + line for line in lines)
    return (
        head + "\n\nTo change it, say for example \"forget sushi\", \"remove my nut allergy\" "
        'or "forget home". Say "forget me" to delete everything.'
    )
