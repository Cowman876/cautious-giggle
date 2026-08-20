# Golf Conditions Dashboard

A personal dashboard for Fox Hollow Golf Club (Stewiacke, NS) that combines:

- **Weather** — hourly forecast at the course (via the free [Open-Meteo](https://open-meteo.com) API).
- **Your Google Calendar** — finds free windows long enough to actually play a round.
- **Tee-On availability** — logs into Fox Hollow's Tee-On booking site with your own credentials and reads the live tee sheet.
- **Drive time** — home → McDonald's (breakfast stop) → Fox Hollow, via Google's Distance Matrix API, so you know when to leave.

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

- `HOME_ADDRESS`, `MCDONALDS_ADDRESS` — your addresses. Kept local, only sent to the Google Maps API you configure below.
- `GOOGLE_MAPS_API_KEY` — from the [Google Cloud Console](https://console.cloud.google.com/google/maps-apis). Enable the **Distance Matrix API** and **Geocoding API**, then create an API key. Restrict it to those two APIs.
- `TEEON_LOGIN_URL`, `TEEON_USERNAME`, `TEEON_PASSWORD` — see step 3 below, this needs verifying against the real site.

### 3. Verify the Tee-On login/tee-sheet selectors

`teeon.py` automates the real Fox Hollow booking site, but this dev environment couldn't reach `foxhollowgolfclub.ca` to inspect its actual page structure, so the selectors in `teeon.py` are best-guess defaults. **Before running `refresh` for real**, from your own machine:

```bash
python tools/inspect_teeon.py
```

This opens a real (visible) browser at your configured `TEEON_LOGIN_URL`. Use "Inspect element" to confirm the field names for username/password/login button, then log in manually and inspect a row in the tee sheet (clock time, spots available, price) and note the URL pattern for a specific day. If anything differs from the defaults, create `teeon_selectors.json` in the project root (gitignored-safe to keep locally, no secrets in it) — see the docstring at the top of `tools/inspect_teeon.py` for the exact format.

### 4. Set up Google Calendar access

1. In the [Google Cloud Console](https://console.cloud.google.com/apis/credentials), create an OAuth 2.0 Client ID of type **Desktop app**.
2. Download the JSON and save it as `credentials.json` in the project root (already gitignored).
3. First run of `golf-dashboard refresh` opens a browser to authorize; after that, a `token.json` cache means you won't be prompted again.

### 5. Run it

```bash
golf-dashboard refresh          # pulls weather + calendar + tee sheet, writes the cache
golf-dashboard refresh --days 3 # only look at the next 3 days
golf-dashboard serve            # opens the dashboard at http://localhost:5000
```

Re-run `refresh` whenever you want updated data — there's no background scheduler yet, it's on-demand.

## Notes on the Tee-On integration

Tee-On doesn't expose a public booking API, so this logs into the real site as you, using credentials only you have. That's fine for your own account/personal use, but two things to keep in mind:

- Credentials live only in your local `.env` (gitignored) — never commit them.
- If Fox Hollow changes their site, the selectors in `teeon.py` / `teeon_selectors.json` will need updating — re-run `tools/inspect_teeon.py` to check.

## Tests

```bash
pytest
```

Only `matcher.py` (the recommendation-ranking logic) has unit tests — it's pure and deterministic. The weather/calendar/routing/Tee-On modules talk to live services and are exercised by actually running `refresh`.

## Project layout

```
src/golf_dashboard/
  config.py           # .env loading
  models.py            # shared dataclasses
  weather.py            # Open-Meteo hourly forecast
  geocode.py            # address -> lat/lon (Google Geocoding, cached)
  routing.py             # Google Distance Matrix drive times
  calendar_google.py      # Google Calendar OAuth + free/busy
  teeon.py                # Playwright login + tee sheet scrape
  matcher.py               # combines everything into ranked recommendations
  cli.py                    # `golf-dashboard refresh` / `serve`
  app.py                    # Flask dashboard
templates/dashboard.html    # dashboard UI
tools/inspect_teeon.py      # headed-browser helper to verify Tee-On selectors
tests/test_matcher.py       # matcher unit tests
```

## Possible next steps

- A scheduler (cron / APScheduler) to auto-refresh a few times a day.
- Push notifications (e.g. Pushover/ntfy) when a great window opens up.
- One-click "book this" once the recommend-only flow has proven reliable.
