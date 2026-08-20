"""Address -> (lat, lon) via the Google Geocoding API, with a tiny on-disk cache
so repeated runs don't re-geocode the same fixed addresses every time.
"""

from __future__ import annotations

import json
from pathlib import Path

import requests

from .config import PROJECT_ROOT

CACHE_FILE = PROJECT_ROOT / "data" / "cache" / "geocode_cache.json"


def _load_cache() -> dict[str, list[float]]:
    if not CACHE_FILE.exists():
        return {}
    return json.loads(CACHE_FILE.read_text())


def _save_cache(cache: dict[str, list[float]]) -> None:
    CACHE_FILE.parent.mkdir(parents=True, exist_ok=True)
    CACHE_FILE.write_text(json.dumps(cache, indent=2))


def geocode(address: str, api_key: str) -> tuple[float, float]:
    """Return (latitude, longitude) for a free-form address string."""
    cache = _load_cache()
    if address in cache:
        lat, lon = cache[address]
        return lat, lon

    response = requests.get(
        "https://maps.googleapis.com/maps/api/geocode/json",
        params={"address": address, "key": api_key},
        timeout=10,
    )
    response.raise_for_status()
    data = response.json()

    if data.get("status") != "OK" or not data.get("results"):
        raise RuntimeError(
            f"Geocoding failed for {address!r}: {data.get('status')} "
            f"{data.get('error_message', '')}"
        )

    location = data["results"][0]["geometry"]["location"]
    lat, lon = location["lat"], location["lng"]

    cache[address] = [lat, lon]
    _save_cache(cache)
    return lat, lon
