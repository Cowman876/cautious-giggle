from datetime import datetime

from golf_dashboard.matcher import build_recommendations
from golf_dashboard.models import TeeTimeSlot, TimeWindow, WeatherPoint

DAY = datetime(2026, 8, 22)


def _at(hour, minute=0):
    return DAY.replace(hour=hour, minute=minute)


def _recs(**overrides):
    kwargs = dict(
        free_windows=[TimeWindow(_at(6), _at(18))],
        tee_times=[TeeTimeSlot(time=_at(8), players_available=4)],
        weather_points=[],
        drive_minutes_home_to_mcd=10,
        drive_minutes_mcd_to_course=15,
        mcd_stop_buffer_minutes=10,
        round_duration_minutes=240,
        post_round_buffer_minutes=30,
        now=_at(5),
    )
    kwargs.update(overrides)
    return build_recommendations(**kwargs)


def test_tee_time_outside_free_window_is_dropped():
    recs = _recs(
        free_windows=[TimeWindow(_at(7), _at(9))],  # too short for an 8am round
    )
    assert recs == []


def test_tee_time_inside_free_window_is_kept_with_leave_home_time():
    recs = _recs(free_windows=[TimeWindow(_at(6), _at(14))])

    assert len(recs) == 1
    rec = recs[0]
    # 8:00 - (10 + 10 + 15) minutes prep = 7:25
    assert rec.leave_home_by == _at(7, 25)
    assert "Leave home by 7:25 AM." in rec.notes


def test_tee_time_you_cannot_leave_in_time_for_is_dropped():
    # leave_home_by is 7:25; if it's already 7:30, skip it
    recs = _recs(now=_at(7, 30))
    assert recs == []


def test_bad_weather_lowers_score_below_good_weather():
    recs = _recs(
        tee_times=[
            TeeTimeSlot(time=_at(8), players_available=4),
            TeeTimeSlot(time=_at(12), players_available=4),
        ],
        weather_points=[
            WeatherPoint(
                time=_at(8),
                temperature_c=18,
                wind_speed_kmh=10,
                precipitation_probability_pct=80,
                condition="Rain",
            ),
            WeatherPoint(
                time=_at(12),
                temperature_c=20,
                wind_speed_kmh=8,
                precipitation_probability_pct=0,
                condition="Clear",
            ),
        ],
    )

    assert recs[0].tee_time.time == _at(12)
    assert recs[0].score > recs[1].score


def test_single_spot_available_gets_penalized():
    recs = _recs(
        tee_times=[TeeTimeSlot(time=_at(9), players_available=1)],
        drive_minutes_home_to_mcd=0,
        drive_minutes_mcd_to_course=0,
        mcd_stop_buffer_minutes=0,
    )

    assert "Only 1 spot available." in recs[0].notes
