"""Combines calendar free time, weather, and drive time into ranked start times.

Does not scrape or log into Tee-On. Pure functions, no network calls.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta

from .models import Recommendation, TeeTimeSlot, TimeWindow, WeatherPoint
from .weather import closest_point


def _format_time(dt) -> str:
    """Platform-independent 12-hour time formatting (avoids %-I / %#I)."""
    hour = dt.hour % 12 or 12
    return f"{hour}:{dt.minute:02d} {'AM' if dt.hour < 12 else 'PM'}"


def _fits_in_a_free_window(
    tee_time_start, round_end_with_buffer, free_windows: list[TimeWindow]
) -> TimeWindow | None:
    for window in free_windows:
        if window.start <= tee_time_start and window.end >= round_end_with_buffer:
            return window
    return None


def suggested_start_times(
    day: date,
    earliest_hour: int,
    latest_hour: int,
    interval_minutes: int = 30,
) -> list[TeeTimeSlot]:
    """Evenly spaced candidate tee-offs for a day. Not live sheet availability."""
    cursor = datetime.combine(day, datetime.min.time()).replace(hour=earliest_hour)
    end = datetime.combine(day, datetime.min.time()).replace(hour=latest_hour)
    slots: list[TeeTimeSlot] = []
    while cursor < end:
        slots.append(TeeTimeSlot(time=cursor))
        cursor += timedelta(minutes=interval_minutes)
    return slots


def _score(
    weather: WeatherPoint | None,
    players_available: int | None,
) -> tuple[float, list[str]]:
    notes: list[str] = []
    score = 100.0

    if weather is None:
        notes.append("No weather forecast available for this time yet.")
    else:
        if weather.precipitation_probability_pct >= 50:
            score -= 40
            notes.append(f"{weather.precipitation_probability_pct:.0f}% chance of rain.")
        elif weather.precipitation_probability_pct >= 20:
            score -= 15
            notes.append(f"{weather.precipitation_probability_pct:.0f}% chance of rain.")

        if weather.wind_speed_kmh >= 35:
            score -= 25
            notes.append(f"Windy: {weather.wind_speed_kmh:.0f} km/h.")
        elif weather.wind_speed_kmh >= 20:
            score -= 10
            notes.append(f"Breezy: {weather.wind_speed_kmh:.0f} km/h.")

        if weather.temperature_c < 10:
            score -= 15
            notes.append(f"Cool: {weather.temperature_c:.0f}°C.")
        elif weather.temperature_c > 28:
            score -= 10
            notes.append(f"Hot: {weather.temperature_c:.0f}°C.")
        else:
            notes.append(f"{weather.temperature_c:.0f}°C, {weather.condition.lower()}.")

    if players_available == 1:
        score -= 5
        notes.append("Only 1 spot available.")

    return max(score, 0.0), notes


def build_recommendations(
    free_windows: list[TimeWindow],
    tee_times: list[TeeTimeSlot],
    weather_points: list[WeatherPoint],
    drive_minutes_home_to_mcd: int,
    drive_minutes_mcd_to_course: int,
    mcd_stop_buffer_minutes: int,
    round_duration_minutes: int,
    post_round_buffer_minutes: int,
    now: datetime | None = None,
) -> list[Recommendation]:
    """Rank tee times that both fit your calendar and are worth playing.

    A tee time only qualifies if [tee_time, tee_time + round_duration +
    post_round_buffer] fits entirely inside one free calendar window, and you
    could still leave home in time for it (relative to `now`, which defaults
    to the actual current time -- pass it explicitly in tests).
    """
    if now is None:
        now = datetime.now()

    recommendations: list[Recommendation] = []
    total_prep_minutes = (
        drive_minutes_home_to_mcd + mcd_stop_buffer_minutes + drive_minutes_mcd_to_course
    )

    for tee_time in tee_times:
        round_end = tee_time.time + timedelta(minutes=round_duration_minutes)
        required_end = round_end + timedelta(minutes=post_round_buffer_minutes)

        window = _fits_in_a_free_window(tee_time.time, required_end, free_windows)
        if window is None:
            continue

        leave_home_by = tee_time.time - timedelta(minutes=total_prep_minutes)
        if leave_home_by < now:
            continue

        weather = closest_point(weather_points, tee_time.time)
        score, notes = _score(weather, tee_time.players_available)
        notes.insert(0, f"Leave home by {_format_time(leave_home_by)}.")

        recommendations.append(
            Recommendation(
                tee_time=tee_time,
                calendar_window=window,
                weather=weather,
                leave_home_by=leave_home_by,
                drive_minutes_home_to_mcd=drive_minutes_home_to_mcd,
                drive_minutes_mcd_to_course=drive_minutes_mcd_to_course,
                score=score,
                notes=notes,
            )
        )

    return sorted(recommendations, key=lambda r: r.score, reverse=True)
