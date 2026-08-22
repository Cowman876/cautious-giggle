from datetime import datetime, timedelta

from golf_dashboard.teeon import (
    THROTTLE_BACKOFF,
    TeeOnCooldown,
    _players_available_from_text,
    clamp_lookahead_days,
    cooldown_remaining,
    format_remaining,
    page_is_throttled,
    raise_if_cooling_down,
    record_teeon_contact,
)


def test_empty_cell_means_the_slot_is_wide_open():
    assert _players_available_from_text("") == 4
    assert _players_available_from_text("   ") == 4


def test_comma_separated_names_count_as_occupied_seats():
    assert _players_available_from_text("John Smith") == 3
    assert _players_available_from_text("Member, Golfer") == 2
    assert _players_available_from_text("Member, Golfer, Guest") == 1
    assert _players_available_from_text("A, B, C, D") == 0


def test_more_than_four_names_cannot_go_negative():
    assert _players_available_from_text("A, B, C, D, E") == 0


def test_throttle_page_is_detected():
    assert page_is_throttled("Your session has timed out or too many requests")
    assert not page_is_throttled("<table id='tee-sheet'><tr id='RowId-1'></tr></table>")


def test_lookahead_is_capped():
    assert clamp_lookahead_days(0) == 1
    assert clamp_lookahead_days(3) == 3
    assert clamp_lookahead_days(14) == 7


def test_cooldown_blocks_until_interval_passes():
    t0 = datetime(2026, 8, 22, 10, 0, 0)
    assert cooldown_remaining(now=t0) == timedelta(0)
    record_teeon_contact(now=t0)
    remaining = cooldown_remaining(now=t0 + timedelta(minutes=10))
    assert remaining == timedelta(minutes=35)
    assert cooldown_remaining(now=t0 + timedelta(minutes=45)) == timedelta(0)


def test_throttle_backoff_is_six_hours():
    t0 = datetime(2026, 8, 22, 10, 0, 0)
    record_teeon_contact(now=t0, backoff=THROTTLE_BACKOFF)
    remaining = cooldown_remaining(now=t0 + timedelta(hours=1))
    assert remaining == timedelta(hours=5)


def test_raise_if_cooling_down():
    t0 = datetime(2026, 8, 22, 10, 0, 0)
    record_teeon_contact(now=t0)
    try:
        raise_if_cooling_down(now=t0 + timedelta(minutes=1))
        raise AssertionError("expected TeeOnCooldown")
    except TeeOnCooldown as exc:
        assert "too recent" in str(exc)


def test_format_remaining():
    assert format_remaining(timedelta(seconds=20)) == "1 minute"
    assert format_remaining(timedelta(minutes=12)) == "12 minutes"
    assert format_remaining(timedelta(hours=6)) == "6 hours"
