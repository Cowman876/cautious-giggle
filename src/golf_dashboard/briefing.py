"""Opinionated weekly golf call: which day to play, and why.

Built for a Fox Hollow member who can go most days, starts at 34 Frances St,
and believes a round begins with a Chicken McMuffin at the Nantucket McDonald's.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime, timedelta

from .models import Recommendation, WeatherPoint
from .weather import closest_point, compass_label


def _clock(dt: datetime) -> str:
    hour = dt.hour % 12 or 12
    return f"{hour}:{dt.minute:02d} {'AM' if dt.hour < 12 else 'PM'}"


def _verdict(score: float | None, weather: WeatherPoint | None) -> str:
    if score is None:
        return "sit"
    wet = weather and any(
        w in weather.condition.lower()
        for w in ("rain", "drizzle", "shower", "thunder", "snow")
    )
    if wet and score < 85:
        return "sit"
    if score >= 82:
        return "play"
    if score >= 60:
        return "maybe"
    return "sit"


def _headline(verdict: str, day: date, rec: Recommendation | None) -> str:
    name = day.strftime("%A")
    if verdict == "play" and rec is not None:
        return f"{name}. Go."
    if verdict == "maybe":
        return f"{name}. Only if you're itchy."
    if rec is None:
        return f"{name}. Not this one."
    return f"{name}. Stay home."


def _detail(verdict: str, rec: Recommendation | None, weather: WeatherPoint | None) -> str:
    if rec is None:
        return "Either the day's already gone or the calendar ate it."
    wx = rec.weather or weather
    if wx is None:
        return f"Tee off {_clock(rec.tee_time.time)}. Weather's a shrug."
    wind = f"{wx.wind_speed_kmh:.0f} km/h"
    direction = compass_label(wx.wind_direction_deg)
    if direction:
        wind = f"{wind} {direction}"
    if verdict == "sit":
        return (
            f"{wx.condition}. {wx.precipitation_probability_pct:.0f}% rain, {wind}. "
            "The McMuffin would be the best part of the outing, and not in a good way."
        )
    if verdict == "maybe":
        return (
            f"{wx.condition}, {wx.temperature_c:.0f}°. {wind}. "
            f"If you still go, leave Frances St by {_clock(rec.leave_home_by)}."
        )
    humid = ""
    if wx.humidity_pct is not None and wx.humidity_pct >= 88:
        humid = " Thick air — the ball won't run, take a club more."
    return (
        f"Leave Frances St at {_clock(rec.leave_home_by)} for a Chicken McMuffin "
        f"at Nantucket, then {_clock(rec.tee_time.time)} on the first tee. "
        f"{wx.temperature_c:.0f}°, {wx.condition.lower()}, {wind}.{humid}"
    )


def _best_of_day(recs: list[Recommendation]) -> Recommendation:
    return max(
        recs,
        key=lambda r: (r.score, -abs(r.tee_time.time.hour - 8)),
    )


def build_week_briefing(
    days: list[date],
    recommendations: list[Recommendation],
    weather_by_day: dict[date, list[WeatherPoint]],
) -> dict:
    grouped: dict[date, list[Recommendation]] = defaultdict(list)
    for rec in recommendations:
        grouped[rec.tee_time.time.date()].append(rec)

    stamps = []
    pick_rec: Recommendation | None = None
    pick_day: date | None = None
    for day in days:
        options = grouped.get(day, [])
        best = _best_of_day(options) if options else None
        noon = datetime.combine(day, datetime.min.time().replace(hour=9))
        wx = best.weather if best is not None else closest_point(
            weather_by_day.get(day, []), noon
        )
        score = best.score if best is not None else None
        verdict = _verdict(score, wx)
        stamps.append(
            {
                "date": day.isoformat(),
                "weekday": day.strftime("%a"),
                "dow": ("sun", "mon", "tue", "wed", "thu", "fri", "sat")[
                    int(day.strftime("%w"))
                ],
                "verdict": verdict,
                "headline": _headline(verdict, day, best),
                "detail": _detail(verdict, best, wx),
                "score": None if score is None else round(score),
                "tee_time": None if best is None else best.tee_time.time.isoformat(),
                "leave_home_by": None
                if best is None
                else best.leave_home_by.isoformat(),
            }
        )
        if best is None or verdict == "sit":
            continue
        if pick_rec is None or (best.score, -abs(best.tee_time.time.hour - 8)) > (
            pick_rec.score,
            -abs(pick_rec.tee_time.time.hour - 8),
        ):
            pick_rec = best
            pick_day = day

    pick = None
    if pick_rec is not None and pick_day is not None:
        wx = pick_rec.weather
        pick = {
            "date": pick_day.isoformat(),
            "weekday": pick_day.strftime("%A"),
            "headline": _headline("play", pick_day, pick_rec)
            if _verdict(pick_rec.score, wx) == "play"
            else _headline("maybe", pick_day, pick_rec),
            "detail": _detail(_verdict(pick_rec.score, wx), pick_rec, wx),
            "score": round(pick_rec.score),
            "tee_time": pick_rec.tee_time.time.isoformat(),
            "leave_home_by": pick_rec.leave_home_by.isoformat(),
            "mcd_at": (
                pick_rec.leave_home_by
                + timedelta(minutes=pick_rec.drive_minutes_home_to_mcd)
            ).isoformat(),
            "drive_minutes_home_to_mcd": pick_rec.drive_minutes_home_to_mcd,
            "drive_minutes_mcd_to_course": pick_rec.drive_minutes_mcd_to_course,
        }

    playable = sum(1 for s in stamps if s["verdict"] == "play")
    return {
        "kicker": "The weekly caddie",
        "question": "When should you actually go?",
        "pick": pick,
        "days": stamps,
        "playable_days": playable,
        "ritual": {
            "home": "Frances St",
            "meal": "Chicken McMuffin",
            "mcd": "Nantucket McD",
            "course": "Fox Hollow",
        },
    }
