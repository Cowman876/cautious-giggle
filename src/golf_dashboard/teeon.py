"""Logs into Fox Hollow's Tee-On booking site and reads available tee times.

IMPORTANT: Tee-On doesn't have a public API, so this drives the real site with
Playwright using your own login. The exact page structure (field names,
button labels) varies by course and could not be verified from this dev
environment (outbound access to the course's site is blocked here). Run
`python tools/inspect_teeon.py` from your own machine first to confirm/adjust
the selectors below against the real login and tee-sheet pages -- see
README.md.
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

DEFAULT_SELECTORS = {
    # Login page
    "username_input": "input[name='username'], input[type='email'], #username",
    "password_input": "input[name='password'], input[type='password'], #password",
    "login_submit": "button[type='submit'], input[type='submit']",
    # Tee sheet page, once logged in. TEE_SHEET_URL_TEMPLATE gets .format(date=...)
    "tee_sheet_url_template": "{base}/teesheet?date={date}",
    "tee_time_row": ".tee-time-row, .teetime, tr.tee-sheet-row",
    "tee_time_clock": ".tee-time-clock, .time",
    "tee_time_spots": ".tee-time-spots, .available-spots",
    "tee_time_price": ".tee-time-price, .price",
}


def _load_selectors() -> dict:
    if SELECTORS_FILE.exists():
        return {**DEFAULT_SELECTORS, **json.loads(SELECTORS_FILE.read_text())}
    return DEFAULT_SELECTORS


@dataclass
class TeeOnSession:
    login_url: str
    username: str
    password: str
    headless: bool = True

    def __enter__(self) -> "TeeOnSession":
        self._selectors = _load_selectors()
        self._playwright = sync_playwright().start()
        self._browser = self._playwright.chromium.launch(headless=self.headless)
        self._page = self._browser.new_page()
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
            spots_el = row.query_selector(s["tee_time_spots"])
            price_el = row.query_selector(s["tee_time_price"])
            if clock_el is None:
                continue

            clock_text = clock_el.inner_text().strip()
            try:
                tee_time = datetime.combine(
                    day, datetime.strptime(clock_text, "%I:%M %p").time()
                )
            except ValueError:
                continue

            spots_text = spots_el.inner_text().strip() if spots_el else ""
            players_available = _parse_spots(spots_text)
            if players_available <= 0:
                continue

            slots.append(
                TeeTimeSlot(
                    time=tee_time,
                    players_available=players_available,
                    price=price_el.inner_text().strip() if price_el else None,
                    booking_url=url,
                )
            )

        return slots


def _parse_spots(text: str) -> int:
    digits = "".join(c for c in text if c.isdigit())
    return int(digits) if digits else 0
