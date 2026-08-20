"""Loads settings from .env / the environment into a single Settings object."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent

load_dotenv(PROJECT_ROOT / ".env")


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

    google_maps_api_key: str

    google_calendar_credentials_file: str
    google_calendar_token_file: str
    google_calendar_id: str

    teeon_login_url: str
    teeon_username: str
    teeon_password: str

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
            google_maps_api_key=_require("GOOGLE_MAPS_API_KEY"),
            google_calendar_credentials_file=os.environ.get(
                "GOOGLE_CALENDAR_CREDENTIALS_FILE", "credentials.json"
            ),
            google_calendar_token_file=os.environ.get(
                "GOOGLE_CALENDAR_TOKEN_FILE", "token.json"
            ),
            google_calendar_id=os.environ.get("GOOGLE_CALENDAR_ID", "primary"),
            teeon_login_url=_require("TEEON_LOGIN_URL"),
            teeon_username=_require("TEEON_USERNAME"),
            teeon_password=_require("TEEON_PASSWORD"),
            mcd_stop_buffer_minutes=int(os.environ.get("MCD_STOP_BUFFER_MINUTES", 10)),
            round_duration_minutes=int(os.environ.get("ROUND_DURATION_MINUTES", 240)),
            earliest_tee_hour=int(os.environ.get("EARLIEST_TEE_HOUR", 6)),
            latest_tee_hour=int(os.environ.get("LATEST_TEE_HOUR", 17)),
            post_round_buffer_minutes=int(
                os.environ.get("POST_ROUND_BUFFER_MINUTES", 30)
            ),
        )
