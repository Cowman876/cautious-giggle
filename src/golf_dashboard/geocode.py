"""Address -> (lat, lon) via OpenStreetMap's free Nominatim geocoder, with a
tiny on-disk cache so repeated runs don't re-geocode the same fixed addresses
every time (Nominatim's usage policy caps unauthenticated use at 1 req/sec and
asks that you not hammer it -- caching keeps this well under that).
"""

from __future__ import annotations

import json
from pathlib import Path

import requests

from .config import PROJECT_ROOT

CACHE_FILE = PROJECT_ROOT / "data" / "cache" / "geocode_cache.json"

# Nominatim's usage policy requires a descriptive User-Agent identifying the
# application (not a browser UA) -- see https://operations.osmfoundation.org/policies/nominatim/
_USER_AGENT = "golf-dashboard/0.1 (personal use, github.com/Cowman876/cautious-giggle)"


def _load_cache() -> dict[str, list[float]]:
    if not CACHE_FILE.exists():
        return {}
    return json.loads(CACHE_FILE.read_text())


def _save_cache(cache: dict[str, list[float]]) -> None:
    CACHE_FILE.parent.mkdir(parents=True, exist_ok=True)
    CACHE_FILE.write_text(json.dumps(cache, indent=2))


def geocode(address: str) -> tuple[float, float]:
    """Return (latitude, longitude) for a free-form address string."""
    cache = _load_cache()
    if address in cache:
        lat, lon = cache[address]
        return lat, lon

    response = requests.get(
        "https://nominatim.openstreetmap.org/search",
        params={"q": address, "format": "json", "limit": 1},
        headers={"User-Agent": _USER_AGENT},
        timeout=10,
    )
    response.raise_for_status()
    results = response.json()

    if not results:
        raise RuntimeError(f"Geocoding failed for {address!r}: no results from Nominatim")

    lat, lon = float(results[0]["lat"]), float(results[0]["lon"])

    cache[address] = [lat, lon]
    _save_cache(cache)
    return lat, lon
