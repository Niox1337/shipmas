import json
import math
import threading
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta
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
OVERPASS_BUDGET_S = 9
OVERPASS_TIMEOUT_S = 7
RETRY_PAUSE_S = 0.7
MEAL_MINUTES = 45
YES_TAGS = {"yes", "only"}


class LookupFailed(Exception):
    """A map service could not be reached or returned unusable data."""


def _fetch_json(req: urllib.request.Request, timeout: float):
    req.add_header("User-Agent", USER_AGENT)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.load(resp)


def geocode(address: str) -> tuple[float, float, str] | None:
    """Return (lat, lon, display name) or None when nothing matches."""
    query = urllib.parse.urlencode(
        {"q": address, "format": "jsonv2", "limit": 1, "accept-language": "en"}
    )
    try:
        data = _fetch_json(urllib.request.Request(f"{NOMINATIM}?{query}"), 5)
    except Exception as exc:
        raise LookupFailed("geocoding failed") from exc
    if not isinstance(data, list):
        raise LookupFailed("geocoding returned unexpected data")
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
            data = _fetch_json(urllib.request.Request(url, data=body), min(OVERPASS_TIMEOUT_S, remaining))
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
        change = opening.next_change(arrival)
    except Exception:
        return None
    return not (change is not None and change < arrival + timedelta(minutes=MEAL_MINUTES))


def _halal(tags: dict) -> bool | None:
    """True or False when OSM says so, None when the place has no diet:halal tag."""
    value = (tags.get("diet:halal") or "").strip().lower()
    if not value:
        return None
    return value in YES_TAGS


def _address(tags: dict) -> str | None:
    street = " ".join(
        part for part in (tags.get("addr:housenumber"), tags.get("addr:street")) if part
    )
    town = " ".join(
        part for part in (tags.get("addr:postcode"), tags.get("addr:city")) if part
    )
    return ", ".join(part for part in (street, town) if part) or None


def nearby(lat: float, lon: float) -> list[dict]:
    """Return restaurants within walking range. An empty list means none were found."""
    query = (
        f"[out:json][timeout:8];nwr(around:{RADIUS_M},{lat},{lon})"
        '[amenity~"^(restaurant|fast_food|cafe)$"][name][cuisine];out center tags 300;'
    )
    places = []
    for element in _first_overpass(query):
        tags = element.get("tags") or {}
        center = element.get("center") or element
        if "lat" not in center or "lon" not in center:
            continue
        plat, plon = float(center["lat"]), float(center["lon"])
        walk_minutes = _distance_m(lat, lon, plat, plon) * DETOUR_FACTOR / WALK_M_PER_MIN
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
