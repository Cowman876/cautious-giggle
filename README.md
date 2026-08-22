# Golf Conditions Dashboard

A personal dashboard for Fox Hollow Golf Club (Stewiacke, NS) that combines:

- **Weather** — hourly forecast at the course (via the free [Open-Meteo](https://open-meteo.com) API).
- **Your Google Calendar** — finds free windows long enough to actually play a round.
- **Tee-On availability** — logs into Fox Hollow's Tee-On booking site with your own credentials and reads the live tee sheet.
- **Drive time** — home → McDonald's (breakfast stop) → Fox Hollow, via the free OSRM routing API, so you know when to leave.

It only **recommends** tee times — it never books anything for you. Each recommendation shows a score, the weather, and what time you need to leave home; you still click through to Tee-On to book.

## How it works

```
weather.py ─┐
calendar_google.py ─┼─> matcher.py ─> cli.py (refresh) ─> data/cache/recommendations.json ─> app.py (serve)
routing.py ─┤
teeon.py ─┘
```

`golf-dashboard refresh` pulls fresh data from all four sources and writes a JSON cache. `golf-dashboard serve` runs a small local Flask app that reads that cache and shows it in your browser. Nothing is hosted anywhere — this all runs on your own machine.

## Setup

### 1. Install

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
playwright install chromium
```

### 2. Configure

```bash
cp .env.example .env
```

Fill in `.env`:

- `HOME_ADDRESS`, `MCDONALDS_ADDRESS` — your addresses. Kept local, only sent to the free OpenStreetMap-based geocoding/routing services (Nominatim + OSRM) -- no API key or account needed.
- `TEEON_LOGIN_URL`, `TEEON_USERNAME`, `TEEON_PASSWORD` — Fox Hollow's Tee-On member login. The example URL is the live FOHO sign-in page; add your own username and password.

### 3. Tee-On selectors (already verified for Fox Hollow)

`teeon.py` logs into the real Fox Hollow booking site (course code FOHO). The default selectors were confirmed against the live tee sheet. Two quirks to know:

- **Headed Chromium only.** Tee-On's bot protection rejects headless Chrome (`Your session has timed out or too many requests`), so every refresh pops a visible browser window.
- **Occupancy, not a spots count.** Each row's player cell lists occupied seats as comma-separated names (or generic `Member`/`Golfer`/`Guest` labels). Open spots = 4 minus however many entries are listed.
- **Be polite.** One login per refresh, a pause between days, 7 days by default (the week, and the cap), a 45-minute cooldown, and an immediate stop + 6-hour backoff if Tee-On even hints at rate-limiting. Don't spam Refresh.

If Tee-On changes the page, run `python tools/inspect_teeon.py` and drop overrides in `teeon_selectors.json` at the project root (gitignored).

### 4. Set up Google Calendar access

1. In the [Google Cloud Console](https://console.cloud.google.com/apis/credentials), create an OAuth 2.0 Client ID of type **Desktop app**.
2. Download the JSON and save it as `credentials.json` in the project root (already gitignored).
3. First run of `golf-dashboard refresh` opens a browser to authorize; after that, a `token.json` cache means you won't be prompted again.

### 5. Run it

```bash
golf-dashboard refresh          # next 7 days of weather + calendar + tee sheet
golf-dashboard refresh --days 3 # shorter lookahead if you only need the weekend
golf-dashboard serve            # dashboard at http://localhost:5000
```

The dashboard has a **Refresh now** button. Leave auto-refresh off unless you really want it — if you pass `--refresh-every`, anything under 6 hours is raised to 6 hours so this doesn't log into Tee-On all day. A cooldown file in `data/cache/` blocks another Tee-On login for 45 minutes after each check (`--force` on the CLI skips that; don't).

## Notes on the Tee-On integration

Tee-On doesn't expose a public booking API, so this logs into the real site as you, using credentials only you have. Treat that login like you would in a browser:

- Credentials live only in your local `.env` (gitignored) — never commit them.
- A couple of checks a day is plenty. The cooldown exists so a stuck refresh loop can't lock the account.
- If Fox Hollow changes their site, the selectors in `teeon.py` / `teeon_selectors.json` will need updating — re-run `tools/inspect_teeon.py` to check.

## Tests

```bash
pytest
```

Unit tests cover the ranking logic (`matcher.py`), Tee-On occupancy parsing, and the dashboard's empty/stale-cache rendering. Live weather/calendar/routing/Tee-On calls are exercised by running `refresh`.

## Project layout

```
src/golf_dashboard/
  config.py           # .env loading
  models.py            # shared dataclasses
  weather.py            # Open-Meteo hourly forecast
  geocode.py            # address -> lat/lon (Nominatim, cached)
  routing.py             # OSRM drive times
  calendar_google.py      # Google Calendar OAuth + free/busy
  teeon.py                # Playwright login + tee sheet scrape
  matcher.py               # combines everything into ranked recommendations
  cli.py                    # `golf-dashboard refresh` / `serve`
  app.py                    # Flask dashboard
templates/dashboard.html    # dashboard UI
tools/inspect_teeon.py      # headed-browser helper to verify Tee-On selectors
tests/test_matcher.py       # ranking / leave-home-by filters
tests/test_teeon.py         # occupied-player cell -> spots available
tests/test_app.py           # dashboard empty/stale/refresh endpoints
```

## Possible next steps

- Push notifications (e.g. Pushover/ntfy) when a high-score window opens up — still on-demand, not a tighter scrape loop.
- One-click "book this" once the recommend-only flow has proven reliable.
- Traffic-aware drive times, if a paid routing API is worth it later.
