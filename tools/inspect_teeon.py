"""Run this from your own machine (not this dev sandbox) to open Fox Hollow's
Tee-On login page in a real, visible browser so you can confirm the field
names/selectors that golf_dashboard/teeon.py needs.

Usage:
    python tools/inspect_teeon.py

It opens a headed Chromium window and pauses so you can use the browser's
"Inspect element" on the username field, password field, login button, and
(after logging in manually) a row in the tee sheet. Once you have the real
selectors, put any overrides in teeon_selectors.json at the project root,
e.g.:

    {
      "username_input": "#loginEmail",
      "password_input": "#loginPassword",
      "login_submit": "#loginButton",
      "tee_sheet_url_template": "{base}/booking/teetimes?date={date}",
      "tee_time_row": ".teetime-slot",
      "tee_time_clock": ".teetime-slot .time",
      "tee_time_players_cell": "td.player-names"
    }

Fox Hollow's sheet lists occupied players (not a spots-available count).
If that changes, adjust get_available_tee_times() in teeon.py too -- see
_players_available_from_text() for how occupancy is parsed.

Only keys you actually need to override are required -- anything omitted
falls back to the defaults in teeon.py.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from golf_dashboard.config import Settings  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402


def main() -> None:
    settings = Settings.load()

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=False)
        page = browser.new_page()
        page.goto(settings.teeon_login_url)

        print(
            "\nBrowser is open at the Tee-On login page.\n"
            "1. Right-click the username field -> Inspect -> note its selector.\n"
            "2. Do the same for the password field and the login/submit button.\n"
            "3. Log in manually, navigate to the tee sheet for a day with open times.\n"
            "4. Inspect one tee-time row and note the selectors for the row itself,\n"
            "   the clock time, and the occupied-players cell.\n"
            "5. Note the URL pattern for a specific day's tee sheet.\n\n"
            "Press Enter here when you're done to close the browser."
        )
        input()
        browser.close()


if __name__ == "__main__":
    main()
