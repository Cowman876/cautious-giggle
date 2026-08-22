"""Finds free time windows on your Google Calendar within golfable hours.

Uses the OAuth "installed app" flow: the first run opens a browser for you to
authorize, then caches a refresh token in GOOGLE_CALENDAR_TOKEN_FILE so later
runs don't prompt again.
"""

from __future__ import annotations

from datetime import date, datetime, time, timedelta

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build

from .models import TimeWindow

SCOPES = ["https://www.googleapis.com/auth/calendar.readonly"]


def get_credentials(credentials_file: str, token_file: str) -> Credentials:
    creds = None
    token_path = token_file
    if _path_exists(token_path):
        creds = Credentials.from_authorized_user_file(token_path, SCOPES)

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            flow = InstalledAppFlow.from_client_secrets_file(credentials_file, SCOPES)
            creds = flow.run_local_server(port=0)
        with open(token_path, "w") as f:
            f.write(creds.to_json())

    return creds


def _path_exists(path: str) -> bool:
    from pathlib import Path

    return Path(path).exists()


def get_busy_windows(
    creds: Credentials, calendar_id: str, start: datetime, end: datetime
) -> list[TimeWindow]:
    """Busy blocks on the calendar between start and end, merged and sorted."""
    service = build("calendar", "v3", credentials=creds)
    # start/end are naive local datetimes (the convention used throughout this
    # app). The freebusy API requires RFC3339 timestamps with a timezone
    # offset, so attach the system's local offset just for the request.
    body = {
        "timeMin": start.astimezone().isoformat(),
        "timeMax": end.astimezone().isoformat(),
        "items": [{"id": calendar_id}],
    }
    result = service.freebusy().query(body=body).execute()
    busy_raw = result["calendars"][calendar_id]["busy"]

    # Convert the (timezone-aware) response back to naive local datetimes so
    # they compare cleanly against the naive day_start/day_end below.
    windows = [
        TimeWindow(
            start=datetime.fromisoformat(b["start"]).astimezone().replace(tzinfo=None),
            end=datetime.fromisoformat(b["end"]).astimezone().replace(tzinfo=None),
        )
        for b in busy_raw
    ]
    return _merge_windows(sorted(windows, key=lambda w: w.start))


def _merge_windows(windows: list[TimeWindow]) -> list[TimeWindow]:
    if not windows:
        return []
    merged = [windows[0]]
    for window in windows[1:]:
        last = merged[-1]
        if window.start <= last.end:
            merged[-1] = TimeWindow(last.start, max(last.end, window.end))
        else:
            merged.append(window)
    return merged


def free_windows_for_day(
    creds: Credentials,
    calendar_id: str,
    day: date,
    earliest_hour: int,
    latest_hour: int,
    min_duration_minutes: int,
) -> list[TimeWindow]:
    """Free windows on a single day, clipped to [earliest_hour, latest_hour)."""
    day_start = datetime.combine(day, time(hour=earliest_hour))
    day_end = datetime.combine(day, time(hour=latest_hour))

    busy = get_busy_windows(creds, calendar_id, day_start, day_end)

    free: list[TimeWindow] = []
    cursor = day_start
    for block in busy:
        if block.start > cursor:
            free.append(TimeWindow(cursor, min(block.start, day_end)))
        cursor = max(cursor, block.end)
    if cursor < day_end:
        free.append(TimeWindow(cursor, day_end))

    return [w for w in free if w.duration_minutes >= min_duration_minutes]


def free_windows_for_range(
    creds: Credentials,
    calendar_id: str,
    start_day: date,
    end_day: date,
    earliest_hour: int,
    latest_hour: int,
    min_duration_minutes: int,
) -> list[TimeWindow]:
    """Free windows across each day in [start_day, end_day], inclusive."""
    windows = []
    day = start_day
    while day <= end_day:
        windows.extend(
            free_windows_for_day(
                creds,
                calendar_id,
                day,
                earliest_hour,
                latest_hour,
                min_duration_minutes,
            )
        )
        day += timedelta(days=1)
    return windows
