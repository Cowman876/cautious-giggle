"""Hourly weather forecast for the course, via the free Open-Meteo API
(no API key required). https://open-meteo.com/en/docs
"""

from __future__ import annotations

from datetime import date, datetime

import requests

from .models import WeatherPoint

_WEATHER_CODES = {
    0: "Clear",
    1: "Mostly clear",
    2: "Partly cloudy",
    3: "Overcast",
    45: "Fog",
    48: "Fog",
    51: "Light drizzle",
    53: "Drizzle",
    55: "Heavy drizzle",
    61: "Light rain",
    63: "Rain",
    65: "Heavy rain",
    71: "Light snow",
    73: "Snow",
    75: "Heavy snow",
    80: "Rain showers",
    81: "Rain showers",
    82: "Violent rain showers",
    95: "Thunderstorm",
}


def _describe(code: int) -> str:
    return _WEATHER_CODES.get(code, "Unknown")


def get_hourly_forecast(
    latitude: float, longitude: float, day: date
) -> list[WeatherPoint]:
    """Fetch hourly forecast points for a single day at the given coordinates."""
    response = requests.get(
        "https://api.open-meteo.com/v1/forecast",
        params={
            "latitude": latitude,
            "longitude": longitude,
            "hourly": "temperature_2m,wind_speed_10m,precipitation_probability,weather_code",
            "timezone": "auto",
            "start_date": day.isoformat(),
            "end_date": day.isoformat(),
        },
        timeout=10,
    )
    response.raise_for_status()
    data = response.json()["hourly"]

    points = []
    for i, time_str in enumerate(data["time"]):
        points.append(
            WeatherPoint(
                time=datetime.fromisoformat(time_str),
                temperature_c=data["temperature_2m"][i],
                wind_speed_kmh=data["wind_speed_10m"][i],
                precipitation_probability_pct=data["precipitation_probability"][i],
                condition=_describe(data["weather_code"][i]),
            )
        )
    return points


def closest_point(points: list[WeatherPoint], at: datetime) -> WeatherPoint | None:
    """Pick the forecast hour closest to a given tee time."""
    if not points:
        return None
    return min(points, key=lambda p: abs((p.time - at).total_seconds()))
