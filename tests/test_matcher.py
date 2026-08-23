from datetime import date, datetime

from golf_dashboard.config import clamp_lookahead_days
from golf_dashboard.matcher import build_recommendations, suggested_start_times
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


def test_unknown_availability_is_not_penalized():
    recs = _recs(tee_times=[TeeTimeSlot(time=_at(9))])
    assert recs
    assert all("spot" not in note for note in recs[0].notes)


def test_suggested_start_times_are_evenly_spaced():
    slots = suggested_start_times(date(2026, 8, 23), 6, 8, interval_minutes=30)
    assert [s.time.hour * 60 + s.time.minute for s in slots] == [6 * 60, 6 * 60 + 30, 7 * 60, 7 * 60 + 30]
    assert all(s.players_available is None for s in slots)


def test_lookahead_is_capped():
    assert clamp_lookahead_days(0) == 1
    assert clamp_lookahead_days(3) == 3
    assert clamp_lookahead_days(14) == 7


def test_named_rain_does_not_get_a_perfect_score():
    recs = _recs(
        weather_points=[
            WeatherPoint(
                time=_at(8),
                temperature_c=21,
                wind_speed_kmh=8,
                precipitation_probability_pct=16,
                condition="Heavy drizzle",
                precipitation_mm=1.1,
                humidity_pct=95,
            )
        ]
    )
    assert recs[0].score < 80


def test_mcmuffin_hour_beats_a_lunch_round_in_the_same_weather():
    recs = _recs(
        tee_times=[
            TeeTimeSlot(time=_at(8)),
            TeeTimeSlot(time=_at(12)),
        ]
    )
    assert recs[0].tee_time.time == _at(8)
    assert recs[0].score > recs[1].score
