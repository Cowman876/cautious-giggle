"""Command-line entry point.

    golf-dashboard refresh [--days N]
    golf-dashboard serve [--port 5000] [--refresh-every MINUTES] [--days N]
"""

from __future__ import annotations

import argparse
import json
from dataclasses import asdict
from datetime import date, datetime, timedelta

from . import calendar_google, routing, teeon, weather as weather_mod
from .config import PROJECT_ROOT, Settings
from .geocode import geocode
from .matcher import build_recommendations
from .models import Recommendation

CACHE_FILE = PROJECT_ROOT / "data" / "cache" / "recommendations.json"


def _course_coordinates(settings: Settings) -> tuple[float, float]:
    if settings.course_latitude is not None and settings.course_longitude is not None:
        return settings.course_latitude, settings.course_longitude
    return geocode(settings.course_address)


def _recommendation_to_dict(rec: Recommendation) -> dict:
    d = asdict(rec)
    d["tee_time"]["time"] = rec.tee_time.time.isoformat()
    d["calendar_window"]["start"] = rec.calendar_window.start.isoformat()
    d["calendar_window"]["end"] = rec.calendar_window.end.isoformat()
    d["leave_home_by"] = rec.leave_home_by.isoformat()
    if rec.weather is not None:
        d["weather"]["time"] = rec.weather.time.isoformat()
    return d


def refresh(days: int) -> list[dict]:
    settings = Settings.load()
    lat, lon = _course_coordinates(settings)

    today = date.today()
    day_list = [today + timedelta(days=i) for i in range(days)]

    print(f"Fetching weather for {settings.course_name}...")
    weather_by_day = {
        day: weather_mod.get_hourly_forecast(lat, lon, day) for day in day_list
    }

    print("Reading Google Calendar free/busy...")
    creds = calendar_google.get_credentials(
        settings.google_calendar_credentials_file, settings.google_calendar_token_file
    )
    free_windows = calendar_google.free_windows_for_range(
        creds,
        settings.google_calendar_id,
        day_list[0],
        day_list[-1],
        settings.earliest_tee_hour,
        settings.latest_tee_hour,
        min_duration_minutes=settings.round_duration_minutes,
    )

    print("Estimating drive time (home -> McDonald's -> course)...")
    drive_home_to_mcd, drive_mcd_to_course = routing.home_to_course_via_mcdonalds(
        settings.home_address,
        settings.mcdonalds_address,
        settings.course_address,
    )

    print(f"Logging into Tee-On for {settings.course_name}...")
    all_recommendations: list[Recommendation] = []
    with teeon.TeeOnSession(
        settings.teeon_login_url, settings.teeon_username, settings.teeon_password
    ) as session:
        for day in day_list:
            tee_times = session.get_available_tee_times(day)
            if not tee_times:
                continue
            day_free_windows = [
                w for w in free_windows if w.start.date() == day
            ]
            recs = build_recommendations(
                day_free_windows,
                tee_times,
                weather_by_day[day],
                drive_home_to_mcd,
                drive_mcd_to_course,
                settings.mcd_stop_buffer_minutes,
                settings.round_duration_minutes,
                settings.post_round_buffer_minutes,
            )
            all_recommendations.extend(recs)

    all_recommendations.sort(key=lambda r: r.score, reverse=True)

    payload = {
        "generated_at": datetime.now().isoformat(),
        "course_name": settings.course_name,
        "recommendations": [_recommendation_to_dict(r) for r in all_recommendations],
    }
    CACHE_FILE.parent.mkdir(parents=True, exist_ok=True)
    CACHE_FILE.write_text(json.dumps(payload, indent=2))
    print(f"Wrote {len(all_recommendations)} recommendations to {CACHE_FILE}")
    return payload["recommendations"]


def main() -> None:
    parser = argparse.ArgumentParser(description="Fox Hollow golf conditions dashboard")
    subparsers = parser.add_subparsers(dest="command", required=True)

    refresh_parser = subparsers.add_parser("refresh", help="Pull fresh data")
    refresh_parser.add_argument("--days", type=int, default=7)

    serve_parser = subparsers.add_parser("serve", help="Run the local web dashboard")
    serve_parser.add_argument("--port", type=int, default=5000)
    serve_parser.add_argument(
        "--refresh-every",
        type=int,
        default=0,
        metavar="MINUTES",
        help=(
            "Auto-refresh the cache every N minutes while the dashboard is "
            "running (0 = off). Each refresh opens a headed Chromium window "
            "because Tee-On blocks headless browsers."
        ),
    )
    serve_parser.add_argument(
        "--days",
        type=int,
        default=7,
        help="Days to look ahead when auto-refreshing or using the dashboard Refresh button.",
    )

    args = parser.parse_args()

    if args.command == "refresh":
        refresh(args.days)
    elif args.command == "serve":
        from .app import create_app

        create_app(
            refresh_every_minutes=args.refresh_every,
            refresh_days=args.days,
        ).run(port=args.port, debug=False)


if __name__ == "__main__":
    main()
