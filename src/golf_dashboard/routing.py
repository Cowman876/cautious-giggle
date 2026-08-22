"""Drive-time estimates via OSRM's free public routing API (router.project-osrm.org).

No API key needed. Trade-off vs. a paid provider: this isn't traffic-aware --
it's a fixed-conditions estimate, not adjusted for time of day.
"""

from __future__ import annotations

import requests

from .geocode import geocode


def drive_minutes(origin: str, destination: str) -> int:
    """Driving time in minutes between two free-form addresses."""
    origin_lat, origin_lon = geocode(origin)
    dest_lat, dest_lon = geocode(destination)

    response = requests.get(
        f"https://router.project-osrm.org/route/v1/driving/"
        f"{origin_lon},{origin_lat};{dest_lon},{dest_lat}",
        params={"overview": "false"},
        timeout=10,
    )
    response.raise_for_status()
    data = response.json()

    if data.get("code") != "Ok" or not data.get("routes"):
        raise RuntimeError(
            f"No route found from {origin!r} to {destination!r}: {data.get('code')}"
        )

    duration_seconds = data["routes"][0]["duration"]
    return round(duration_seconds / 60)


def home_to_course_via_mcdonalds(
    home_address: str,
    mcdonalds_address: str,
    course_address: str,
) -> tuple[int, int]:
    """Compute the two drive legs: home -> McDonald's and McDonald's -> course.

    Returns (minutes_home_to_mcd, minutes_mcd_to_course). Does not include time
    spent in the drive-thru line itself -- the matcher adds that separately as
    MCD_STOP_BUFFER_MINUTES.
    """
    minutes_home_to_mcd = drive_minutes(home_address, mcdonalds_address)
    minutes_mcd_to_course = drive_minutes(mcdonalds_address, course_address)
    return minutes_home_to_mcd, minutes_mcd_to_course
