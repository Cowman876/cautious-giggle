"""Shared data types passed between the weather/calendar/tee-on/matcher modules."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class TimeWindow:
    """A free block of time on the calendar."""

    start: datetime
    end: datetime

    @property
    def duration_minutes(self) -> int:
        return int((self.end - self.start).total_seconds() // 60)


@dataclass(frozen=True)
class WeatherPoint:
    """Forecast conditions for a single hour at the course."""

    time: datetime
    temperature_c: float
    wind_speed_kmh: float
    precipitation_probability_pct: float
    condition: str  # short human-readable summary, e.g. "Partly cloudy"
    feels_like_c: float | None = None
    humidity_pct: float | None = None
    precipitation_mm: float | None = None
    cloud_cover_pct: float | None = None
    wind_gusts_kmh: float | None = None
    wind_direction_deg: float | None = None
    uv_index: float | None = None


@dataclass(frozen=True)
class TeeTimeSlot:
    """A candidate start time. Availability is unknown unless scraped elsewhere."""

    time: datetime
    players_available: int | None = None
    price: str | None = None
    booking_url: str | None = None


@dataclass(frozen=True)
class Recommendation:
    """A candidate tee time worth considering, with the reasoning attached."""

    tee_time: TeeTimeSlot
    calendar_window: TimeWindow
    weather: WeatherPoint | None
    leave_home_by: datetime
    drive_minutes_home_to_mcd: int
    drive_minutes_mcd_to_course: int
    score: float
    notes: list[str]
