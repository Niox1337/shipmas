import difflib
import json
import math
import os
import re
import threading
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta
from functools import lru_cache
from zoneinfo import ZoneInfo

from opening_hours import OpeningHours, State

USER_AGENT = "blind-bite/0.1 (https://github.com/Niox1337/shipmas)"
NOMINATIM = "https://nominatim.openstreetmap.org/search"
OVERPASS = (
    "https://overpass.kumi.systems/api/interpreter",
    "https://overpass-api.de/api/interpreter",
)
RADIUS_M = 1200
WALK_M_PER_MIN = 80
DETOUR_FACTOR = 1.3
OVERPASS_BUDGET_S = 5
RETRY_PAUSE_S = 0.7
MEAL_MINUTES = 45
YES_TAGS = {"yes", "only"}
NOMINATIM_INTERVAL_S = 1.0
CACHE_SIZE = 500
FSA = "https://api.ratings.food.gov.uk/Establishments"
FSA_METRES = 120
FSA_PAGE = 100
FSA_TIMEOUT_S = 4
FSA_MIN_SCORE = 0.88
FSA_RATINGS = {"0", "1", "2", "3", "4", "5"}
NAME_STOP = {
    "the", "a", "an", "and", "ltd", "limited", "uk", "restaurant", "restaurants",
    "cafe", "bar", "kitchen", "london", "co", "company", "shop", "takeaway", "barbecue",
}
NAME_CLEAN = re.compile(r"[^a-z0-9 ]+")

_nominatim_lock = threading.Lock()
_nominatim_next = 0.0


class LookupFailed(Exception):
    """A map service could not be reached or returned unusable data."""


def _fetch_json(req: urllib.request.Request, timeout: float):
    req.add_header("User-Agent", USER_AGENT)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.load(resp)


def _nominatim(**params) -> list:
    """Search Nominatim, starting at most one request per interval across all users."""
    global _nominatim_next
    query = urllib.parse.urlencode({"format": "jsonv2", "accept-language": "en", **params})
    with _nominatim_lock:
        time.sleep(max(0.0, _nominatim_next - time.monotonic()))
        _nominatim_next = time.monotonic() + NOMINATIM_INTERVAL_S
    try:
        data = _fetch_json(urllib.request.Request(f"{NOMINATIM}?{query}"), 5)
    except Exception as exc:
        raise LookupFailed("Nominatim failed") from exc
    if not isinstance(data, list):
        raise LookupFailed("Nominatim returned unexpected data")
    return data


@lru_cache(CACHE_SIZE)
def geocode(address: str) -> tuple[float, float, str] | None:
    """Return (lat, lon, display name) or None when nothing matches."""
    data = _nominatim(q=address, limit=1)
    if not data:
        return None
    hit = data[0]
    return float(hit["lat"]), float(hit["lon"]), str(hit.get("display_name", address))


def _distance_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = (
        math.sin((p2 - p1) / 2) ** 2
        + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lon2 - lon1) / 2) ** 2
    )
    return 6371000 * 2 * math.asin(math.sqrt(a))


def _overpass_worker(url: str, query: str, deadline: float, stop: threading.Event) -> list:
    """Query one server, retrying after a failure while the time budget lasts."""
    while True:
        remaining = deadline - time.monotonic()
        if remaining < 1 or stop.is_set():
            raise TimeoutError(url)
        try:
            body = urllib.parse.urlencode({"data": query}).encode()
            data = _fetch_json(urllib.request.Request(url, data=body), remaining)
            elements = data["elements"]
            if isinstance(elements, list):
                return elements
        except Exception:
            pass
        time.sleep(RETRY_PAUSE_S)


def _first_overpass(query: str) -> list:
    """Query both servers at once and return the first valid answer without waiting for the other."""
    deadline = time.monotonic() + OVERPASS_BUDGET_S
    stop = threading.Event()
    pool = ThreadPoolExecutor(max_workers=len(OVERPASS))
    try:
        futures = [pool.submit(_overpass_worker, url, query, deadline, stop) for url in OVERPASS]
        for future in as_completed(futures):
            try:
                return future.result()
            except Exception:
                continue
    finally:
        stop.set()
        pool.shutdown(wait=False, cancel_futures=True)
    raise LookupFailed("restaurant lookup failed")


def _open_for_meal(
    hours: str | None, lat: float, lon: float, walk_minutes: float, now: datetime | None = None
) -> bool | None:
    """True if the place is open when the person arrives and stays open for a meal.

    False means it is closed on arrival or closes before they could finish eating.
    None means the opening hours are missing or cannot be read.
    """
    if not hours:
        return None
    arrival = (now or datetime.now(ZoneInfo("UTC"))) + timedelta(minutes=walk_minutes)
    try:
        opening = OpeningHours(hours, coords=(lat, lon))
        state, _ = opening.state(arrival)
        if state == State.CLOSED:
            return False
        if state != State.OPEN:
            return None
        leave = arrival + timedelta(minutes=MEAL_MINUTES)
        change = opening.next_change(arrival)
        while change is not None and change < leave:
            if opening.state(change)[0] == State.CLOSED:
                return False
            change = opening.next_change(change)
    except Exception:
        return None
    return True


def _halal(tags: dict) -> bool | None:
    """True or False when OSM says so, None when the place has no diet:halal tag."""
    value = (tags.get("diet:halal") or "").strip().lower()
    if not value:
        return None
    return value in YES_TAGS


DAYPARTS = (
    ("breakfast", "06:00-11:00"),
    ("lunch", "11:00-15:00"),
    ("dinner", "17:00-22:00"),
    ("late", "22:00-24:00,00:00-05:00"),
)


def daypart(lat: float, lon: float, when: datetime | None = None) -> str | None:
    """Meal of the day at the local time of a point, or None in between meals or when the zone is unknown."""
    when = when or datetime.now(ZoneInfo("UTC"))
    try:
        for name, hours in DAYPARTS:
            if OpeningHours(hours, coords=(lat, lon)).state(when)[0] == State.OPEN:
                return name
    except Exception:
        return None
    return None


def _address(tags: dict) -> str | None:
    street = " ".join(
        part for part in (tags.get("addr:housenumber"), tags.get("addr:street")) if part
    )
    town = " ".join(
        part for part in (tags.get("addr:postcode"), tags.get("addr:city")) if part
    )
    return ", ".join(part for part in (street, town) if part) or None


def _nominatim_elements(lat: float, lon: float) -> list:
    """Restaurants and fast food around a point, in the shape of Overpass elements."""
    dlat = math.degrees(RADIUS_M / 6371000)
    dlon = dlat / math.cos(math.radians(lat))
    elements = []
    for amenity in ("restaurant", "fast_food"):
        for hit in _nominatim(
            amenity=amenity,
            limit=40,
            bounded=1,
            viewbox=f"{lon - dlon},{lat + dlat},{lon + dlon},{lat - dlat}",
            extratags=1,
            addressdetails=1,
        ):
            tags = hit.get("extratags") or {}
            address = hit.get("address") or {}
            here = float(hit["lat"]), float(hit["lon"])
            if not (hit.get("name") and tags.get("cuisine")) or _distance_m(lat, lon, *here) > RADIUS_M:
                continue
            elements.append(
                {
                    "lat": here[0],
                    "lon": here[1],
                    "tags": {
                        "name": hit["name"],
                        "cuisine": tags["cuisine"],
                        "opening_hours": tags.get("opening_hours"),
                        "diet:halal": tags.get("diet:halal"),
                        "addr:housenumber": address.get("house_number"),
                        "addr:street": address.get("road"),
                        "addr:postcode": address.get("postcode"),
                        "addr:city": address.get("city") or address.get("town"),
                    },
                }
            )
    return elements


@lru_cache(CACHE_SIZE)
def _elements(lat: float, lon: float) -> list:
    """Raw restaurant data from Overpass, or from Nominatim when Overpass fails."""
    query = (
        f"[out:json][timeout:8];nwr(around:{RADIUS_M},{lat},{lon})"
        '[amenity~"^(restaurant|fast_food|cafe)$"][name][cuisine];out center tags 300;'
    )
    try:
        return _first_overpass(query)
    except LookupFailed:
        return _nominatim_elements(lat, lon)


def nearby(lat: float, lon: float) -> list[dict]:
    """Return restaurants within walking range. An empty list means none were found."""
    places = []
    for element in _elements(lat, lon):
        tags = element.get("tags") or {}
        center = element.get("center") or element
        if "lat" not in center or "lon" not in center:
            continue
        plat, plon = float(center["lat"]), float(center["lon"])
        distance = _distance_m(lat, lon, plat, plon)
        if distance > RADIUS_M:
            continue
        walk_minutes = distance * DETOUR_FACTOR / WALK_M_PER_MIN
        cuisines = [c.strip().lower() for c in tags.get("cuisine", "").split(";")]
        places.append(
            {
                "name": tags["name"],
                "cuisines": [c for c in cuisines if c],
                "lat": plat,
                "lon": plon,
                "walk_minutes": walk_minutes,
                "address": _address(tags),
                "open": _open_for_meal(tags.get("opening_hours"), plat, plon, walk_minutes),
                "halal": _halal(tags),
            }
        )
    return places


def _name_tokens(name: str) -> tuple:
    """The name without the words that do not tell two businesses apart."""
    text = name.lower().replace("&", " and ").replace("'", "").replace("\u2019", "")
    text = NAME_CLEAN.sub(" ", text)
    return tuple(word for word in text.split() if word and word not in NAME_STOP)


def _name_score(one: str, other: str) -> float:
    """How sure the two names are the same business, from 0 to 1."""
    first, second = _name_tokens(one), _name_tokens(other)
    if not first or not second:
        return 0.0
    if first == second:
        return 1.0
    shorter, longer = (
        (first, second) if len(" ".join(first)) <= len(" ".join(second)) else (second, first)
    )
    short, long = " ".join(shorter), " ".join(longer)
    if len(short) >= 4 and all(word in longer for word in shorter):
        return 0.92
    return difflib.SequenceMatcher(None, short, long).ratio()


def _hygiene_rows(lat: float, lon: float) -> list:
    """Food businesses near a point, nearest first, from the Food Standards Agency."""
    query = urllib.parse.urlencode(
        {"longitude": lon, "latitude": lat, "sortOptionKey": "distance", "pageSize": FSA_PAGE}
    )
    req = urllib.request.Request(f"{FSA}?{query}")
    req.add_header("accept", "application/json")
    req.add_header("x-api-version", "2")
    data = _fetch_json(req, FSA_TIMEOUT_S)
    rows = data.get("establishments") if isinstance(data, dict) else None
    return rows if isinstance(rows, list) else []


def _best_match(name: str, lat: float, lon: float, candidates) -> dict | None:
    """Choose the strongest name match within the distance limit."""
    best, best_score = None, 0.0
    for row, business, geo in candidates:
        try:
            metres = _distance_m(lat, lon, float(geo["latitude"]), float(geo["longitude"]))
        except (KeyError, TypeError, ValueError):
            continue
        if metres <= FSA_METRES:
            score = _name_score(name, business)
            if score > best_score:
                best, best_score = row, score
    return best if best_score >= FSA_MIN_SCORE else None


def _best_hygiene(name: str, lat: float, lon: float, rows) -> dict | None:
    candidates = ((row, str(row.get("BusinessName") or ""), row.get("geocode")) for row in rows or ())
    best = _best_match(name, lat, lon, candidates)
    if not best:
        return None
    rating = str(best.get("RatingValue") or "").strip()
    if rating not in FSA_RATINGS:
        return None
    return {"rating": int(rating), "date": str(best.get("RatingDate") or "")[:10]}


def _in_britain(lat: float, lon: float) -> bool:
    """True inside the area the Food Standards Agency covers, so no call is wasted abroad."""
    return 49.8 <= lat <= 60.9 and -8.7 <= lon <= 2.0


def in_britain(lat: float, lon: float) -> bool:
    """Public form of _in_britain, for the menu choice and the credit line."""
    return _in_britain(lat, lon)


@lru_cache(CACHE_SIZE)
def hygiene(name: str, lat: float, lon: float) -> dict | None:
    """Food hygiene rating of one restaurant, or None when it cannot be matched.

    Only 0 to 5 counts. Scotland reports pass or fail instead, so those places show nothing.
    """
    if not _in_britain(lat, lon):
        return None
    try:
        rows = _hygiene_rows(lat, lon)
    except Exception:
        return None
    return _best_hygiene(name, lat, lon, rows)


def google_photo(name: str, lat: float, lon: float) -> dict | None:
    """Fetch a credited photo for the matched restaurant without caching it."""
    key = os.environ.get("GOOGLE_MAPS_API_KEY")
    if not key:
        return None
    base = "https://places.googleapis.com/v1"
    try:
        circle = {"center": {"latitude": lat, "longitude": lon}, "radius": 150}
        query = {"textQuery": name, "pageSize": 3, "locationBias": {"circle": circle}}
        search = urllib.request.Request(
            f"{base}/places:searchText",
            data=json.dumps(query).encode(),
            headers={
                "Content-Type": "application/json",
                "X-Goog-FieldMask": "places.displayName,places.location,places.photos",
            },
        )
        search.add_unredirected_header("X-Goog-Api-Key", key)
        results = _fetch_json(search, 3)
        candidates = (
            (row, row["displayName"]["text"], row["location"])
            for row in results["places"] if row.get("photos")
        )
        best = _best_match(name, lat, lon, candidates)
        if not best:
            return None
        photo = next(p for p in best["photos"] if p.get("name") and p.get("authorAttributions"))
        credit = photo["authorAttributions"][0]
        author, author_url = credit["displayName"], credit["uri"]
        if author_url.startswith("//"):
            author_url = "https:" + author_url
        if not author.strip() or not author_url.startswith("https://"):
            return None
        media = urllib.request.Request(f"{base}/{photo['name']}/media?maxWidthPx=800&skipHttpRedirect=true")
        media.add_unredirected_header("X-Goog-Api-Key", key)
        url = _fetch_json(media, 3)["photoUri"]
        if not url.startswith("https://"):
            return None
        return {"url": url, "author": author, "author_url": author_url}
    except Exception:
        return None
