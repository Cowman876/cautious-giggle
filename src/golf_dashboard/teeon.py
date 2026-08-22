"""Logs into Fox Hollow's Tee-On booking site and reads available tee times.

Tee-On doesn't have a public API, so this drives the real site with Playwright
using your own login. Defaults below are the verified Fox Hollow selectors
(course code FOHO on tee-on.com). Override them with teeon_selectors.json
(gitignored) if the site changes -- regenerate that file with
`python tools/inspect_teeon.py`. See README.md.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

from playwright.sync_api import sync_playwright

from .config import PROJECT_ROOT
from .models import TeeTimeSlot

SELECTORS_FILE = PROJECT_ROOT / "teeon_selectors.json"

# Verified against Fox Hollow's live Tee-On sheet (course code FOHO).
# Override anything that drifts in teeon_selectors.json (gitignored).
DEFAULT_SELECTORS = {
    "username_input": "#Username",
    "password_input": "#Password",
    "login_submit": "#sign-in-btn",
    "tee_sheet_url_template": (
        "{base}/com.teeon.teesheet.servlets.golfersection."
        "MemberTeeSheetGolferSection?CourseCode=FOHO&Date={date}&NineCode=F"
    ),
    "tee_time_row": "#tee-sheet tr[id^='RowId-']",
    "tee_time_clock": "td.time",
    # No dedicated spots/price cell. This cell lists one comma-separated
    # entry per occupied seat (a real name, or "Member"/"Golfer"/"Guest"
    # when the name is hidden). Empty cell = slot is wide open.
    "tee_time_players_cell": "td.player-names",
}

MAX_PLAYERS_PER_SLOT = 4


def _load_selectors() -> dict:
    if SELECTORS_FILE.exists():
        return {**DEFAULT_SELECTORS, **json.loads(SELECTORS_FILE.read_text())}
    return DEFAULT_SELECTORS


@dataclass
class TeeOnSession:
    login_url: str
    username: str
    password: str
    # Fox Hollow's Tee-On site blocks headless Chromium outright (every
    # request comes back "Your session has timed out or too many requests" --
    # confirmed this isn't just the "HeadlessChrome" UA string, since a fixed
    # UA didn't help either; something deeper in their bot protection detects
    # it). Headed mode works reliably, so that's the default -- a visible
    # browser window will pop up during refresh.
    headless: bool = False

    def __enter__(self) -> "TeeOnSession":
        self._selectors = _load_selectors()
        self._playwright = sync_playwright().start()
        self._browser = self._playwright.chromium.launch(headless=self.headless)
        context = self._browser.new_context(
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
            )
        )
        self._page = context.new_page()
        self._login()
        return self

    def __exit__(self, *exc_info) -> None:
        self._browser.close()
        self._playwright.stop()

    def _login(self) -> None:
        s = self._selectors
        self._page.goto(self.login_url)
        self._page.fill(s["username_input"], self.username)
        self._page.fill(s["password_input"], self.password)
        self._page.click(s["login_submit"])
        self._page.wait_for_load_state("networkidle")

    def get_available_tee_times(self, day: date) -> list[TeeTimeSlot]:
        s = self._selectors
        base = self.login_url.rsplit("/", 1)[0]
        url = s["tee_sheet_url_template"].format(base=base, date=day.isoformat())
        self._page.goto(url)
        self._page.wait_for_load_state("networkidle")

        rows = self._page.query_selector_all(s["tee_time_row"])
        slots: list[TeeTimeSlot] = []
        for row in rows:
            clock_el = row.query_selector(s["tee_time_clock"])
            players_el = row.query_selector(s["tee_time_players_cell"])
            if clock_el is None:
                continue

            clock_text = clock_el.inner_text().strip()
            try:
                tee_time = datetime.combine(
                    day, datetime.strptime(clock_text, "%I:%M %p").time()
                )
            except ValueError:
                continue

            players_text = players_el.inner_text().strip() if players_el else ""
            players_available = _players_available_from_text(players_text)
            if players_available <= 0:
                continue

            slots.append(
                TeeTimeSlot(
                    time=tee_time,
                    players_available=players_available,
                    booking_url=url,
                )
            )

        return slots


def _players_available_from_text(text: str, max_players: int = MAX_PLAYERS_PER_SLOT) -> int:
    occupied = len([t for t in text.split(",") if t.strip()])
    return max(max_players - occupied, 0)
