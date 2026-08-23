"""Loads settings from .env / the environment into a single Settings object."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent

load_dotenv(PROJECT_ROOT / ".env")

DEFAULT_LOOKAHEAD_DAYS = 7
MAX_LOOKAHEAD_DAYS = 7
TEE_INTERVAL_MINUTES = 30
DEFAULT_BOOKING_URL = "https://www.foxhollowgolfclub.ca/"


def _env_float(name: str) -> float | None:
    value = os.environ.get(name)
    return float(value) if value else None


def _require(name: str) -> str:
    value = os.environ.get(name)
    if not value:
        raise RuntimeError(
            f"Missing required setting {name!r}. Copy .env.example to .env and fill it in."
        )
    return value


@dataclass(frozen=True)
class Settings:
    home_address: str
    mcdonalds_address: str
    course_name: str
    course_address: str
    course_latitude: float | None
    course_longitude: float | None

    google_calendar_credentials_file: str
    google_calendar_token_file: str
    google_calendar_id: str

    booking_url: str

    mcd_stop_buffer_minutes: int
    round_duration_minutes: int
    earliest_tee_hour: int
    latest_tee_hour: int
    post_round_buffer_minutes: int

    @classmethod
    def load(cls) -> "Settings":
        return cls(
            home_address=_require("HOME_ADDRESS"),
            mcdonalds_address=_require("MCDONALDS_ADDRESS"),
            course_name=os.environ.get("COURSE_NAME", "Fox Hollow Golf Club"),
            course_address=_require("COURSE_ADDRESS"),
            course_latitude=_env_float("COURSE_LATITUDE"),
            course_longitude=_env_float("COURSE_LONGITUDE"),
            google_calendar_credentials_file=os.environ.get(
                "GOOGLE_CALENDAR_CREDENTIALS_FILE", "credentials.json"
            ),
            google_calendar_token_file=os.environ.get(
                "GOOGLE_CALENDAR_TOKEN_FILE", "token.json"
            ),
            google_calendar_id=os.environ.get("GOOGLE_CALENDAR_ID", "primary"),
            booking_url=os.environ.get("BOOKING_URL", DEFAULT_BOOKING_URL),
            mcd_stop_buffer_minutes=int(os.environ.get("MCD_STOP_BUFFER_MINUTES", 10)),
            round_duration_minutes=int(os.environ.get("ROUND_DURATION_MINUTES", 240)),
            earliest_tee_hour=int(os.environ.get("EARLIEST_TEE_HOUR", 6)),
            latest_tee_hour=int(os.environ.get("LATEST_TEE_HOUR", 17)),
            post_round_buffer_minutes=int(
                os.environ.get("POST_ROUND_BUFFER_MINUTES", 30)
            ),
        )


def clamp_lookahead_days(days: int) -> int:
    if days < 1:
        return 1
    if days > MAX_LOOKAHEAD_DAYS:
        print(
            f"Capping lookahead at {MAX_LOOKAHEAD_DAYS} days "
            f"(asked for {days})."
        )
        return MAX_LOOKAHEAD_DAYS
    return days
