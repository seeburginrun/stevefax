"""Weather for page 400, from Open-Meteo (free, no key). The town is kept in ``settings.json``
in the data folder, never in the code."""

import json
import logging
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx

from stevefax import settings

log = logging.getLogger(__name__)

GEOCODE = "https://geocoding-api.open-meteo.com/v1/search"
FORECAST = "https://api.open-meteo.com/v1/forecast"

#: WMO weather codes: (words, picture)
CODES: dict[int, tuple[str, str]] = {
    0: ("Sunny", "sun"), 1: ("Mostly sunny", "sun"), 2: ("Sunny spells", "sunny-cloud"),
    3: ("Cloudy", "cloud"), 45: ("Fog", "fog"), 48: ("Freezing fog", "fog"),
    51: ("Light drizzle", "rain"), 53: ("Drizzle", "rain"), 55: ("Heavy drizzle", "rain"),
    56: ("Freezing drizzle", "rain"), 57: ("Freezing drizzle", "rain"),
    61: ("Light rain", "rain"), 63: ("Rain", "rain"), 65: ("Heavy rain", "rain"),
    66: ("Freezing rain", "rain"), 67: ("Freezing rain", "rain"),
    71: ("Light snow", "snow"), 73: ("Snow", "snow"), 75: ("Heavy snow", "snow"), 77: ("Snow grains", "snow"),
    80: ("Light showers", "rain"), 81: ("Showers", "rain"), 82: ("Heavy showers", "rain"),
    85: ("Snow showers", "snow"), 86: ("Snow showers", "snow"),
    95: ("Thunderstorms", "storm"), 96: ("Thunder, hail", "storm"), 99: ("Thunder, hail", "storm"),
}  # fmt: skip
POINTS = ("N", "NE", "E", "SE", "S", "SW", "W", "NW")


def describe(code: int | None) -> tuple[str, str]:
    return CODES.get(int(code or 0), ("Unknown", "cloud"))


def compass(degrees: float | None) -> str:
    return POINTS[round((degrees or 0) / 45) % 8]


@dataclass
class Day:
    date: str  # YYYY-MM-DD
    code: int
    high: float
    low: float
    rain: int  # chance, %


@dataclass
class Forecast:
    temp: float
    code: int
    wind: float  # mph
    wind_from: str
    is_day: bool = True
    days: list[Day] = field(default_factory=list)
    sunrise: str = ""  # HH:MM local
    sunset: str = ""
    fetched: str = ""


def parse(j: dict[str, Any]) -> Forecast:
    cur, d = j["current"], j["daily"]
    days = [
        Day(
            d["time"][i],
            int(d["weather_code"][i]),
            d["temperature_2m_max"][i],
            d["temperature_2m_min"][i],
            int(d["precipitation_probability_max"][i] or 0),
        )
        for i in range(len(d["time"]))
    ]
    hhmm = lambda s: s[11:16] if s else ""  # noqa: E731
    return Forecast(cur["temperature_2m"], int(cur["weather_code"]), cur["wind_speed_10m"],
                    compass(cur.get("wind_direction_10m")), bool(cur.get("is_day", 1)), days,
                    hhmm(d["sunrise"][0]), hhmm(d["sunset"][0]), datetime.now(UTC).isoformat())  # fmt: skip


class Weather:
    def __init__(self, data: Path) -> None:
        self.file = data / "settings.json"
        self.cache = data / "weather.json"
        s = settings.read(self.file)
        self.place: dict[str, Any] | None = s.get("weather")
        self.forecast: Forecast | None = None
        self.error = ""
        if self.cache.exists():
            try:
                c = json.loads(self.cache.read_text(encoding="utf-8"))
                self.forecast = Forecast(**{**c, "days": [Day(**x) for x in c["days"]]})
            except (ValueError, TypeError, KeyError):
                self.forecast = None

    async def set_town(self, client: httpx.AsyncClient, town: str) -> str | None:
        """Look the town up and keep it. An error message, or None."""
        town = town.strip()
        if not town:
            self.place, self.forecast = None, None
            self._save()
            return None
        try:
            r = await client.get(GEOCODE, params={"name": town, "count": 1, "language": "en"})
            r.raise_for_status()
            hits = r.json().get("results") or []
        except (httpx.HTTPError, ValueError) as e:
            return f"Couldn't look the town up ({type(e).__name__})."
        if not hits:
            return f"Couldn't find {town}. Try a bigger town nearby."
        h = hits[0]
        self.place = {"name": h["name"], "lat": round(h["latitude"], 2), "lon": round(h["longitude"], 2)}
        self.forecast = None
        self._save()
        return None

    def set_place(self, place: dict[str, Any] | None) -> None:
        """A place already looked up, from a backup."""
        if place != self.place:
            self.place, self.forecast = place, None
            self._save()

    def _save(self) -> None:
        settings.update(self.file, weather=self.place)

    async def refresh(self, client: httpx.AsyncClient) -> None:
        if not self.place:
            return
        try:
            r = await client.get(FORECAST, params={
                "latitude": self.place["lat"], "longitude": self.place["lon"], "timezone": "auto",
                "wind_speed_unit": "mph", "forecast_days": 5,
                "current": "temperature_2m,weather_code,wind_speed_10m,wind_direction_10m,is_day",
                "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max,"
                         "sunrise,sunset"})  # fmt: skip
            r.raise_for_status()
            self.forecast, self.error = parse(r.json()), ""
            c = asdict(self.forecast)
            settings.write_json(self.cache, c)
        except (httpx.HTTPError, ValueError, KeyError, TypeError) as e:
            self.error = type(e).__name__
            log.warning("weather: %s", self.error)
