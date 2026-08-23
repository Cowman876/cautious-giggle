from datetime import date, datetime

from golf_dashboard.briefing import build_week_briefing
from golf_dashboard.models import Recommendation, TeeTimeSlot, TimeWindow, WeatherPoint


def _rec(day, hour, score, condition="Clear", rain=0):
    t = datetime(day.year, day.month, day.day, hour)
    wx = WeatherPoint(
        time=t,
        temperature_c=18,
        wind_speed_kmh=8,
        precipitation_probability_pct=rain,
        condition=condition,
    )
    return Recommendation(
        tee_time=TeeTimeSlot(time=t),
        calendar_window=TimeWindow(t.replace(hour=6), t.replace(hour=17)),
        weather=wx,
        leave_home_by=t.replace(hour=hour - 1),
        drive_minutes_home_to_mcd=7,
        drive_minutes_mcd_to_course=48,
        score=score,
        notes=[],
    )


def test_week_briefing_picks_the_play_day():
    monday = date(2026, 8, 24)
    tuesday = date(2026, 8, 25)
    recs = [
        _rec(monday, 8, 92),
        _rec(tuesday, 8, 55, condition="Rain", rain=80),
    ]
    brief = build_week_briefing([monday, tuesday], recs, {})
    assert brief["pick"]["date"] == "2026-08-24"
    assert brief["days"][0]["verdict"] == "play"
    assert brief["days"][1]["verdict"] == "sit"
    assert "McMuffin" in brief["pick"]["detail"]
    assert brief["ritual"]["mcd"] == "Nantucket McD"
