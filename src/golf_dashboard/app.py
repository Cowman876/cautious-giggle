"""Local Flask dashboard that displays the most recent `golf-dashboard refresh`
output. Run with `golf-dashboard serve`.
"""

from __future__ import annotations

import atexit
import json
import threading
from collections import OrderedDict
from datetime import datetime

from flask import Flask, jsonify, render_template

from .cli import CACHE_FILE, refresh as refresh_cache
from .config import DEFAULT_LOOKAHEAD_DAYS, PROJECT_ROOT, clamp_lookahead_days
from .weather import compass_label

_refresh_lock = threading.Lock()
_refresh_state: dict = {
    "running": False,
    "last_error": None,
    "last_started_at": None,
    "last_finished_at": None,
}


def _friendly_dt(iso_string: str) -> str:
    """Portable 'Sat Aug 22, 8:00 AM' formatting (avoids %-d / %#d)."""
    dt = datetime.fromisoformat(iso_string)
    hour = dt.hour % 12 or 12
    weekday_month = dt.strftime("%a %b")
    return f"{weekday_month} {dt.day}, {hour}:{dt.minute:02d} {'AM' if dt.hour < 12 else 'PM'}"


def _friendly_clock(iso_string: str) -> str:
    dt = datetime.fromisoformat(iso_string)
    hour = dt.hour % 12 or 12
    return f"{hour}:{dt.minute:02d} {'AM' if dt.hour < 12 else 'PM'}"


def _friendly_day(iso_string: str) -> str:
    dt = datetime.fromisoformat(iso_string)
    return f"{dt.strftime('%A, %b')} {dt.day}"


def _score_class(score: float) -> str:
    if score >= 80:
        return "good"
    if score >= 50:
        return "mid"
    return "low"


def time_of_day_bucket(dt: datetime) -> str:
    """before 10am / 10am–1pm / after 1pm. 1:00 PM counts as after 1pm."""
    if dt.hour < 10:
        return "morning"
    if dt.hour < 13:
        return "midday"
    return "afternoon"


WEEKDAYS = (
    ("sun", "Sun"),
    ("mon", "Mon"),
    ("tue", "Tue"),
    ("wed", "Wed"),
    ("thu", "Thu"),
    ("fri", "Fri"),
    ("sat", "Sat"),
)


def weekday_bucket(dt: datetime) -> str:
    """Sunday-first weekday key: sun, mon, ... sat."""
    return WEEKDAYS[int(dt.strftime("%w"))][0]


def weather_icon(condition: str | None) -> str:
    text = (condition or "").lower()
    if "thunder" in text:
        return "⛈"
    if "snow" in text:
        return "❄"
    if "rain" in text or "drizzle" in text or "shower" in text:
        return "🌧"
    if "fog" in text:
        return "🌫"
    if "overcast" in text or "cloud" in text:
        return "☁"
    if "clear" in text:
        return "☀"
    return "🌤"


def _run_refresh(days: int) -> None:
    with _refresh_lock:
        _refresh_state["running"] = True
        _refresh_state["last_error"] = None
        _refresh_state["last_started_at"] = datetime.now().isoformat()
        try:
            refresh_cache(days)
        except Exception as exc:
            _refresh_state["last_error"] = str(exc)
            print(f"Refresh failed: {exc}")
        finally:
            _refresh_state["running"] = False
            _refresh_state["last_finished_at"] = datetime.now().isoformat()


def _load_payload(now: datetime | None = None) -> dict | None:
    if not CACHE_FILE.exists():
        return None
    data = json.loads(CACHE_FILE.read_text())
    if now is None:
        now = datetime.now()

    still_actionable = []
    tod_counts = {"morning": 0, "midday": 0, "afternoon": 0}
    dow_counts = {key: 0 for key, _label in WEEKDAYS}
    for rec in data.get("recommendations", []):
        try:
            leave_by = datetime.fromisoformat(rec["leave_home_by"])
            tee_at = datetime.fromisoformat(rec["tee_time"]["time"])
        except (KeyError, TypeError, ValueError):
            continue
        if leave_by >= now:
            bucket = time_of_day_bucket(tee_at)
            weekday = weekday_bucket(tee_at)
            rec["time_of_day"] = bucket
            rec["weekday"] = weekday
            tod_counts[bucket] += 1
            dow_counts[weekday] += 1
            still_actionable.append(rec)

    groups: OrderedDict[str, list] = OrderedDict()
    for rec in still_actionable:
        day_key = rec["tee_time"]["time"][:10]
        groups.setdefault(day_key, []).append(rec)

    if still_actionable:
        best = max(
            still_actionable,
            key=lambda r: (
                r["score"],
                -datetime.fromisoformat(r["tee_time"]["time"]).timestamp(),
            ),
        )
        best["recommended"] = True

    data["recommendations"] = still_actionable
    briefing = data.get("briefing")
    if briefing and briefing.get("pick"):
        leave = briefing["pick"].get("leave_home_by")
        if leave and datetime.fromisoformat(leave) < now:
            fallback = None
            for stamp in briefing.get("days") or []:
                stamp_leave = stamp.get("leave_home_by")
                if (
                    stamp_leave
                    and datetime.fromisoformat(stamp_leave) >= now
                    and stamp.get("verdict") in ("play", "maybe")
                ):
                    fallback = stamp
                    break
            if fallback:
                briefing["pick"] = {
                    **briefing["pick"],
                    **{k: fallback[k] for k in fallback if k in briefing["pick"] or k in ("headline", "detail", "score", "tee_time", "leave_home_by", "date", "weekday")},
                    "headline": fallback["headline"],
                    "detail": fallback["detail"],
                    "score": fallback["score"],
                    "tee_time": fallback["tee_time"],
                    "leave_home_by": fallback["leave_home_by"],
                    "date": fallback["date"],
                    "weekday": fallback["weekday"],
                }
            else:
                briefing["pick"] = None
    data["tod_counts"] = tod_counts
    data["weekdays"] = [
        {"key": key, "label": label, "count": dow_counts[key]}
        for key, label in WEEKDAYS
    ]
    data["days"] = [
        {
            "key": key,
            "label": _friendly_day(recs[0]["tee_time"]["time"]),
            "weekday": recs[0]["weekday"],
            "recommendations": recs,
        }
        for key, recs in groups.items()
    ]
    return data


def create_app(
    refresh_every_minutes: int = 0,
    refresh_days: int = DEFAULT_LOOKAHEAD_DAYS,
) -> Flask:
    refresh_days = clamp_lookahead_days(refresh_days)

    app = Flask(__name__, template_folder=str(PROJECT_ROOT / "templates"))
    app.jinja_env.filters["friendly_dt"] = _friendly_dt
    app.jinja_env.filters["friendly_clock"] = _friendly_clock
    app.jinja_env.filters["score_class"] = _score_class
    app.jinja_env.filters["compass"] = compass_label
    app.jinja_env.filters["weather_icon"] = weather_icon

    @app.route("/")
    def dashboard():
        return render_template(
            "dashboard.html",
            data=_load_payload(),
            refresh_every_minutes=refresh_every_minutes,
            refresh_running=_refresh_state["running"],
            refresh_error=_refresh_state["last_error"],
        )

    @app.post("/refresh")
    def trigger_refresh():
        threading.Thread(
            target=_run_refresh, args=(refresh_days,), daemon=True
        ).start()
        return jsonify({"ok": True, "running": True})

    @app.get("/api/status")
    def status():
        generated_at = None
        count = 0
        if CACHE_FILE.exists():
            payload = json.loads(CACHE_FILE.read_text())
            generated_at = payload.get("generated_at")
            count = len(payload.get("recommendations", []))
        return jsonify(
            {
                "running": _refresh_state["running"],
                "last_error": _refresh_state["last_error"],
                "last_started_at": _refresh_state["last_started_at"],
                "last_finished_at": _refresh_state["last_finished_at"],
                "generated_at": generated_at,
                "recommendation_count": count,
            }
        )

    if refresh_every_minutes > 0:
        from apscheduler.schedulers.background import BackgroundScheduler

        scheduler = BackgroundScheduler()
        scheduler.add_job(
            lambda: _run_refresh(refresh_days),
            "interval",
            minutes=refresh_every_minutes,
            id="auto-refresh",
        )
        scheduler.start()
        atexit.register(lambda: scheduler.shutdown(wait=False))

    return app
