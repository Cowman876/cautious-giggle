"""Local Flask dashboard that displays the most recent `golf-dashboard refresh`
output. Run with `golf-dashboard serve`.
"""

from __future__ import annotations

import json
from datetime import datetime

from flask import Flask, render_template

from .cli import CACHE_FILE
from .config import PROJECT_ROOT


def _friendly_dt(iso_string: str) -> str:
    """Portable 'Sat Aug 22, 8:00 AM' formatting (avoids %-d / %#d)."""
    dt = datetime.fromisoformat(iso_string)
    hour = dt.hour % 12 or 12
    weekday_month = dt.strftime("%a %b")
    return f"{weekday_month} {dt.day}, {hour}:{dt.minute:02d} {'AM' if dt.hour < 12 else 'PM'}"


def create_app() -> Flask:
    app = Flask(__name__, template_folder=str(PROJECT_ROOT / "templates"))
    app.jinja_env.filters["friendly_dt"] = _friendly_dt

    @app.route("/")
    def dashboard():
        if not CACHE_FILE.exists():
            return render_template("dashboard.html", data=None)
        data = json.loads(CACHE_FILE.read_text())
        return render_template("dashboard.html", data=data)

    return app
