import json
from datetime import datetime, timedelta

from golf_dashboard.app import (
    create_app,
    time_of_day_bucket,
    weather_icon,
    weekday_bucket,
)
from golf_dashboard.weather import compass_label


FUTURE = (datetime.now() + timedelta(days=2)).replace(hour=8, minute=0, second=0, microsecond=0)


def _payload(leave_home_by=None, tee_time=None):
    tee = tee_time or FUTURE
    leave = leave_home_by or (tee - timedelta(minutes=60))
    return {
        "generated_at": datetime.now().isoformat(),
        "course_name": "Fox Hollow Golf Club",
        "recommendations": [
            {
                "tee_time": {
                    "time": tee.isoformat(),
                    "players_available": 2,
                    "price": None,
                    "booking_url": "https://www.tee-on.com/example",
                },
                "calendar_window": {
                    "start": tee.replace(hour=6).isoformat(),
                    "end": tee.replace(hour=17).isoformat(),
                },
                "weather": {
                    "time": tee.isoformat(),
                    "temperature_c": 18.2,
                    "wind_speed_kmh": 8,
                    "precipitation_probability_pct": 5,
                    "condition": "Overcast",
                },
                "leave_home_by": leave.isoformat(),
                "drive_minutes_home_to_mcd": 6,
                "drive_minutes_mcd_to_course": 48,
                "score": 95.0,
                "notes": ["Leave home by 7:00 AM."],
            }
        ],
    }


def _client(monkeypatch, tmp_path, payload=None, missing=False):
    cache = tmp_path / "recommendations.json"
    monkeypatch.setattr("golf_dashboard.app.CACHE_FILE", cache)
    if not missing:
        cache.write_text(json.dumps(payload if payload is not None else _payload()))
    return create_app().test_client()


def test_time_of_day_buckets():
    day = datetime(2026, 8, 23, 0, 0, 0)
    assert time_of_day_bucket(day.replace(hour=9, minute=59)) == "morning"
    assert time_of_day_bucket(day.replace(hour=10, minute=0)) == "midday"
    assert time_of_day_bucket(day.replace(hour=12, minute=59)) == "midday"
    assert time_of_day_bucket(day.replace(hour=13, minute=0)) == "afternoon"


def test_weekday_buckets():
    assert weekday_bucket(datetime(2026, 8, 23, 8, 0)) == "sun"
    assert weekday_bucket(datetime(2026, 8, 24, 8, 0)) == "mon"
    assert weekday_bucket(datetime(2026, 8, 22, 8, 0)) == "sat"


def test_compass_and_weather_icon():
    assert compass_label(0) == "N"
    assert compass_label(90) == "E"
    assert compass_label(None) is None
    assert weather_icon("Heavy drizzle") == "🌧"
    assert weather_icon("Clear") == "☀"


def test_empty_dashboard(monkeypatch, tmp_path):
    client = _client(monkeypatch, tmp_path, missing=True)
    res = client.get("/")
    assert res.status_code == 200
    assert b"No data yet" in res.data


def test_dashboard_shows_grouped_tee_time(monkeypatch, tmp_path):
    client = _client(monkeypatch, tmp_path)
    res = client.get("/")
    assert res.status_code == 200
    body = res.data.decode()
    assert "Fox Hollow Golf Club" in body
    assert "2" in body
    assert "spot" in body
    assert "Book on Tee-On" in body
    assert FUTURE.strftime("%A") in body
    assert 'data-tod="morning"' in body
    assert "Before 10am" in body
    assert "10am–1pm" in body
    assert "After 1pm" in body
    assert 'data-theme="dark"' in body
    assert 'id="theme-btn"' in body
    assert 'data-dow-filter="sun"' in body
    assert 'data-dow="' in body
    assert FUTURE.strftime("%a")[:3] in body
    assert "recommended" in body
    assert "Recommended tee time" in body
    assert "/100" in body
    assert "Rain" in body


def test_highest_score_is_the_recommended_tee_time(monkeypatch, tmp_path):
    low = _payload()
    high_time = FUTURE.replace(hour=11)
    low["recommendations"].append(
        {
            **low["recommendations"][0],
            "tee_time": {
                **low["recommendations"][0]["tee_time"],
                "time": high_time.isoformat(),
            },
            "leave_home_by": (high_time - timedelta(minutes=60)).isoformat(),
            "score": 40.0,
        }
    )
    body = _client(monkeypatch, tmp_path, payload=low).get("/").data.decode()
    assert "rec good recommended" in body
    assert "rec low recommended" not in body
    assert 'data-score="95.0"' in body
    assert 'data-score="40.0"' in body


def test_stale_leave_home_times_are_hidden(monkeypatch, tmp_path):
    past = datetime.now() - timedelta(hours=2)
    client = _client(
        monkeypatch,
        tmp_path,
        payload=_payload(leave_home_by=past, tee_time=past + timedelta(minutes=60)),
    )
    res = client.get("/")
    assert b"No remaining tee times" in res.data


def test_status_endpoint(monkeypatch, tmp_path):
    client = _client(monkeypatch, tmp_path)
    res = client.get("/api/status")
    assert res.status_code == 200
    data = res.get_json()
    assert data["running"] is False
    assert data["recommendation_count"] == 1


def test_refresh_endpoint_runs_in_the_background(monkeypatch, tmp_path):
    import threading

    finished = threading.Event()
    seen = {}

    def fake_refresh(days):
        seen["days"] = days
        finished.set()

    monkeypatch.setattr("golf_dashboard.app.refresh_cache", fake_refresh)
    client = _client(monkeypatch, tmp_path)
    res = client.post("/refresh")
    assert res.status_code == 200
    assert res.get_json()["ok"] is True
    assert finished.wait(timeout=2)
    assert seen["days"] == 3


def test_refresh_endpoint_respects_teeon_cooldown(monkeypatch, tmp_path):
    from golf_dashboard.teeon import record_teeon_contact

    called = []
    monkeypatch.setattr(
        "golf_dashboard.app.refresh_cache", lambda days: called.append(days)
    )
    record_teeon_contact(now=datetime.now())
    client = _client(monkeypatch, tmp_path)
    res = client.post("/refresh")
    assert res.status_code == 429
    payload = res.get_json()
    assert payload["ok"] is False
    assert payload["reason"] == "cooldown"
    assert called == []


def test_dashboard_disables_refresh_during_cooldown(monkeypatch, tmp_path):
    from golf_dashboard.teeon import record_teeon_contact

    record_teeon_contact(now=datetime.now())
    client = _client(monkeypatch, tmp_path)
    body = client.get("/").data.decode()
    assert "disabled" in body
    assert "cooldown" in body.lower()
