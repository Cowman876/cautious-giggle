# Golf Conditions Dashboard

A personal dashboard for Fox Hollow Golf Club (Stewiacke, NS) that combines:

- **Weather** — hourly forecast at the course (via the free [Open-Meteo](https://open-meteo.com) API).
- **Your Google Calendar** — finds free windows long enough to actually play a round.
- **Drive time** — home → McDonald's (breakfast stop) → Fox Hollow, via the free OSRM routing API, so you know when to leave.

It **recommends start times** from weather and your calendar. It never logs into Tee-On and never books anything. If a window looks good, you open Tee-On yourself.

## How it works

```
weather.py ─┐
calendar_google.py ─┼─> matcher.py ─> cli.py (refresh) ─> data/cache/recommendations.json ─> app.py (serve)
routing.py ─┘
```

`golf-dashboard refresh` pulls weather, calendar, and drive time, then ranks candidate start times that fit a full round. `golf-dashboard serve` shows that cache in your browser. Nothing is hosted anywhere — this all runs on your own machine.

## Setup

### 1. Install

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

### 2. Configure

```bash
cp .env.example .env
```

Fill in `.env`:

- `HOME_ADDRESS`, `MCDONALDS_ADDRESS` — your addresses. Kept local, only sent to the free OpenStreetMap-based geocoding/routing services (Nominatim + OSRM) -- no API key or account needed.
- `BOOKING_URL` — optional. A link on each card so you can go book yourself (defaults to the Fox Hollow site).

### 3. Set up Google Calendar access

1. In the [Google Cloud Console](https://console.cloud.google.com/apis/credentials), create an OAuth 2.0 Client ID of type **Desktop app**.
2. Download the JSON and save it as `credentials.json` in the project root (already gitignored).
3. First run of `golf-dashboard refresh` opens a browser to authorize; after that, a `token.json` cache means you don't need to re-auth.

### 4. Run it

```bash
golf-dashboard refresh          # next 7 days of weather + calendar
golf-dashboard refresh --days 3 # shorter lookahead
golf-dashboard serve            # dashboard at http://localhost:5000
```

The dashboard **Refresh now** button does the same weather + calendar pull. It does not touch Tee-On.

## Tests

```bash
pytest
```

Unit tests cover ranking, suggested start times, and dashboard rendering. Live weather/calendar/routing calls are exercised by running `refresh`.

## Project layout

```
src/golf_dashboard/
  config.py           # .env loading
  models.py            # shared dataclasses
  weather.py            # Open-Meteo hourly forecast
  geocode.py            # address -> lat/lon (Nominatim, cached)
  routing.py             # OSRM drive times
  calendar_google.py      # Google Calendar OAuth + free/busy
  matcher.py               # suggested start times + ranking
  cli.py                    # `golf-dashboard refresh` / `serve`
  app.py                    # Flask dashboard
templates/dashboard.html    # dashboard UI
tests/test_matcher.py       # ranking / leave-home-by / suggested times
tests/test_app.py           # dashboard empty/stale/refresh endpoints
```

## Possible next steps

- Push notifications (e.g. Pushover/ntfy) when a high-score window opens up.
- Traffic-aware drive times, if a paid routing API is worth it later.
