"""Logs into Fox Hollow's Tee-On booking site and reads available tee times.

Tee-On doesn't have a public API, so this drives the real site with Playwright
using your own login. Be polite: this is a real member account, their bot
protection already blocks headless Chrome, and hammering the tee sheet is how
you get locked out. We log in once per refresh, pause between days, cap how
many days we touch, and refuse to run again until a cooldown expires.

Defaults below are the verified Fox Hollow selectors (course code FOHO).
Override them with teeon_selectors.json (gitignored) if the site changes --
regenerate that file with `python tools/inspect_teeon.py`. See README.md.
"""

from __future__ import annotations

import json
import random
import time
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
from playwright.sync_api import sync_playwright

from .config import PROJECT_ROOT
from .models import TeeTimeSlot

SELECTORS_FILE = PROJECT_ROOT / "teeon_selectors.json"
COOLDOWN_FILE = PROJECT_ROOT / "data" / "cache" / "teeon_last_refresh.json"

# Conservative on purpose. Shorter than this looks like a scraper.
MIN_REFRESH_INTERVAL = timedelta(minutes=45)
THROTTLE_BACKOFF = timedelta(hours=6)
MIN_AUTO_REFRESH_MINUTES = 6 * 60
DEFAULT_LOOKAHEAD_DAYS = 3
MAX_LOOKAHEAD_DAYS = 5
PAGE_PAUSE_SECONDS = (2.5, 5.5)
LOGIN_TYPE_DELAY_MS = 80

_THROTTLE_SIGNALS = (
    "too many requests",
    "your session has timed out or too many requests",
)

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


class TeeOnThrottled(RuntimeError):
    """Tee-On showed a rate-limit / session-timeout page. Stop immediately."""


class TeeOnCooldown(RuntimeError):
    """A refresh was requested before the polite cooldown elapsed."""

    def __init__(self, remaining: timedelta):
        self.remaining = remaining
        super().__init__(
            f"Skipping Tee-On: last check was too recent. "
            f"Wait {format_remaining(remaining)} so we don't trip their rate limit."
        )


def format_remaining(remaining: timedelta) -> str:
    seconds = max(0, int(remaining.total_seconds()))
    minutes = max(1, (seconds + 59) // 60)
    if minutes == 1:
        return "1 minute"
    if minutes < 60:
        return f"{minutes} minutes"
    hours, mins = divmod(minutes, 60)
    if mins == 0:
        return "1 hour" if hours == 1 else f"{hours} hours"
    return f"{hours}h {mins}m"


def clamp_lookahead_days(days: int) -> int:
    if days < 1:
        return 1
    if days > MAX_LOOKAHEAD_DAYS:
        print(
            f"Capping lookahead at {MAX_LOOKAHEAD_DAYS} days "
            f"(asked for {days}) so one refresh doesn't crawl a week of sheets."
        )
        return MAX_LOOKAHEAD_DAYS
    return days


def cooldown_remaining(now: datetime | None = None) -> timedelta:
    now = now or datetime.now()
    if not COOLDOWN_FILE.exists():
        return timedelta(0)
    try:
        data = json.loads(COOLDOWN_FILE.read_text())
        last = datetime.fromisoformat(data["last_contact_at"])
        backoff = timedelta(minutes=float(data.get("backoff_minutes", 45)))
    except (KeyError, TypeError, ValueError, json.JSONDecodeError):
        return timedelta(0)
    until = last + backoff
    return until - now if until > now else timedelta(0)


def record_teeon_contact(
    now: datetime | None = None, backoff: timedelta | None = None
) -> None:
    now = now or datetime.now()
    backoff = backoff or MIN_REFRESH_INTERVAL
    COOLDOWN_FILE.parent.mkdir(parents=True, exist_ok=True)
    COOLDOWN_FILE.write_text(
        json.dumps(
            {
                "last_contact_at": now.isoformat(),
                "backoff_minutes": backoff.total_seconds() / 60,
            },
            indent=2,
        )
    )


def raise_if_cooling_down(now: datetime | None = None) -> None:
    remaining = cooldown_remaining(now)
    if remaining > timedelta(0):
        raise TeeOnCooldown(remaining)


def page_is_throttled(html: str) -> bool:
    text = html.lower()
    return any(signal in text for signal in _THROTTLE_SIGNALS)


def _pause() -> None:
    time.sleep(random.uniform(*PAGE_PAUSE_SECONDS))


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
        self._pages_fetched = 0
        self._playwright = sync_playwright().start()
        # slow_mo spaces out clicks/navigation so this looks like a person,
        # not a burst of requests. Not a stealth trick -- just slower.
        self._browser = self._playwright.chromium.launch(
            headless=self.headless, slow_mo=75
        )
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

    def _assert_not_throttled(self) -> None:
        html = self._page.content()
        if page_is_throttled(html):
            record_teeon_contact(backoff=THROTTLE_BACKOFF)
            raise TeeOnThrottled(
                "Tee-On is rate-limiting this session. Stopping immediately "
                f"and backing off for {format_remaining(THROTTLE_BACKOFF)}."
            )

    def _goto(self, url: str) -> None:
        if self._pages_fetched:
            _pause()
        self._page.goto(url, wait_until="domcontentloaded")
        self._pages_fetched += 1
        self._assert_not_throttled()

    def _login(self) -> None:
        s = self._selectors
        # Count the login itself as contact even if the next step fails --
        # retrying immediately after a timeout page is how accounts get locked.
        record_teeon_contact()
        self._goto(self.login_url)
        user = self._page.locator(s["username_input"]).first
        password = self._page.locator(s["password_input"]).first
        user.click()
        user.fill("")
        user.press_sequentially(self.username, delay=LOGIN_TYPE_DELAY_MS)
        password.click()
        password.fill("")
        password.press_sequentially(self.password, delay=LOGIN_TYPE_DELAY_MS)
        _pause()
        self._page.locator(s["login_submit"]).first.click()
        self._page.wait_for_load_state("domcontentloaded")
        self._assert_not_throttled()
        _pause()

    def get_available_tee_times(self, day: date) -> list[TeeTimeSlot]:
        s = self._selectors
        base = self.login_url.rsplit("/", 1)[0]
        url = s["tee_sheet_url_template"].format(base=base, date=day.isoformat())
        self._goto(url)
        try:
            self._page.wait_for_selector(s["tee_time_row"], timeout=15000)
        except PlaywrightTimeoutError:
            self._assert_not_throttled()
            return []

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
