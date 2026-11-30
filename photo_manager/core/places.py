"""Media Manager: the town, state and country for a GPS position (Details › Location › From GPS), from
OpenStreetMap's Nominatim. Only the position is sent, and only when From GPS is pressed. Nominatim allows one
request a second; positions within about 100 m share one look-up."""

from __future__ import annotations

import json
import threading
import time
import urllib.parse
import urllib.request

URL = "https://nominatim.openstreetmap.org/reverse"
AGENT = "MediaManager/1.0 (desktop photo organiser)"

# Country names as the user has always typed them (From GPS uses these instead).
COUNTRY_NAMES = {"united states": "USA", "united states of america": "USA"}

_lock = threading.Lock()
_last = 0.0
_cache: dict[tuple[float, float], tuple[str, str, str] | None] = {}


def place_of(address: dict) -> tuple[str, str, str]:
    """(city, state, country) from Nominatim's address parts."""
    city = next((address[k] for k in ("city", "town", "village", "hamlet", "municipality", "suburb") if address.get(k)), "")
    if city.lower().startswith("city of "):
        city = city[8:]
    state = address.get("state") or address.get("region") or address.get("county") or ""
    country = address.get("country", "")
    country = COUNTRY_NAMES.get(country.strip().lower(), country)
    return city.lower(), state.lower(), country.lower()  # all lower case, as the user has always typed them


def lookup(lat: float, lon: float, timeout: float = 10) -> tuple[str, str, str] | None:
    """(city, state, country), or None if OpenStreetMap has no place there. Raises OSError without a connection."""
    global _last
    key = (round(lat, 3), round(lon, 3))
    if key in _cache:
        return _cache[key]
    with _lock:  # one request a second
        wait = 1.1 - (time.monotonic() - _last)
        if wait > 0:
            time.sleep(wait)
        query = urllib.parse.urlencode({"format": "jsonv2", "lat": f"{lat:.5f}", "lon": f"{lon:.5f}",
                                        "zoom": 10, "addressdetails": 1, "accept-language": "en"})
        request = urllib.request.Request(f"{URL}?{query}", headers={"User-Agent": AGENT})
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                data = json.loads(response.read().decode("utf-8"))
        finally:
            _last = time.monotonic()
    found = place_of(data["address"]) if isinstance(data, dict) and data.get("address") else None
    _cache[key] = found
    return found
