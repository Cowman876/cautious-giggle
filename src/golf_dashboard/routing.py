"""Drive-time estimates via the Google Distance Matrix API."""

from __future__ import annotations

from datetime import datetime

import requests


def drive_minutes(
    origin: str, destination: str, api_key: str, depart_at: datetime | None = None
) -> int:
    """Real (traffic-aware, if depart_at is given) driving time in minutes."""
    params = {
        "origins": origin,
        "destinations": destination,
        "key": api_key,
        "units": "metric",
    }
    if depart_at is not None:
        params["departure_time"] = int(depart_at.timestamp())

    response = requests.get(
        "https://maps.googleapis.com/maps/api/distancematrix/json",
        params=params,
        timeout=10,
    )
    response.raise_for_status()
    data = response.json()

    if data.get("status") != "OK":
        raise RuntimeError(f"Distance Matrix request failed: {data.get('status')}")

    element = data["rows"][0]["elements"][0]
    if element.get("status") != "OK":
        raise RuntimeError(
            f"No route found from {origin!r} to {destination!r}: {element.get('status')}"
        )

    duration_seconds = element.get("duration_in_traffic", element["duration"])["value"]
    return round(duration_seconds / 60)


def home_to_course_via_mcdonalds(
    home_address: str,
    mcdonalds_address: str,
    course_address: str,
    api_key: str,
    arrive_at_course_by: datetime,
) -> tuple[int, int]:
    """Compute the two drive legs: home -> McDonald's and McDonald's -> course.

    Returns (minutes_home_to_mcd, minutes_mcd_to_course). Does not include time
    spent in the drive-thru line itself -- the matcher adds that separately as
    MCD_STOP_BUFFER_MINUTES.
    """
    minutes_mcd_to_course = drive_minutes(
        mcdonalds_address, course_address, api_key, depart_at=arrive_at_course_by
    )
    minutes_home_to_mcd = drive_minutes(
        home_address, mcdonalds_address, api_key, depart_at=arrive_at_course_by
    )
    return minutes_home_to_mcd, minutes_mcd_to_course
