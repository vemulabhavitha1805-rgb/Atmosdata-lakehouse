"""
AtmosData Lakehouse — Pydantic Schemas for OpenWeatherMap API Responses.

Defines validated data models for current weather, 5-day forecast,
and air pollution API responses.
"""

from __future__ import annotations

from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, Field


# ── Current Weather ──────────────────────────────────────────────────────────


class Coord(BaseModel):
    """Geographic coordinates."""

    lon: float
    lat: float


class WeatherCondition(BaseModel):
    """Weather condition code and description."""

    id: int
    main: str
    description: str
    icon: str


class MainWeather(BaseModel):
    """Core weather metrics."""

    temp: float
    feels_like: float
    temp_min: float
    temp_max: float
    pressure: int
    humidity: int
    sea_level: Optional[int] = None
    grnd_level: Optional[int] = None


class Wind(BaseModel):
    """Wind speed and direction."""

    speed: float
    deg: Optional[int] = None
    gust: Optional[float] = None


class Clouds(BaseModel):
    """Cloud cover percentage."""

    all: int


class SysInfo(BaseModel):
    """System metadata (country, sunrise, sunset)."""

    country: Optional[str] = None
    sunrise: Optional[int] = None
    sunset: Optional[int] = None


class CurrentWeatherResponse(BaseModel):
    """Validated model for GET /weather response."""

    coord: Coord
    weather: List[WeatherCondition]
    base: str
    main: MainWeather
    visibility: Optional[int] = None
    wind: Wind
    clouds: Clouds
    dt: int
    sys: SysInfo
    timezone: int
    id: int
    name: str
    cod: int

    model_config = {"extra": "ignore"}


# ── Forecast (5-day / 3-hour) ────────────────────────────────────────────────


class ForecastItem(BaseModel):
    """A single 3-hour forecast entry."""

    dt: int
    main: MainWeather
    weather: List[WeatherCondition]
    clouds: Clouds
    wind: Wind
    visibility: Optional[int] = None
    pop: float = Field(description="Probability of precipitation (0–1)")
    dt_txt: str = Field(description="ISO-formatted forecast timestamp")


class CityInfo(BaseModel):
    """City metadata within forecast responses."""

    id: int
    name: str
    coord: Coord
    country: str
    timezone: int
    sunrise: int
    sunset: int


class ForecastResponse(BaseModel):
    """Validated model for GET /forecast response."""

    cod: str
    message: int
    cnt: int
    list: List[ForecastItem]
    city: CityInfo

    model_config = {"extra": "ignore"}


# ── Air Pollution ────────────────────────────────────────────────────────────


class AirComponents(BaseModel):
    """Concentration of various air pollutants (μg/m³)."""

    co: float = Field(description="Carbon monoxide")
    no: float = Field(description="Nitrogen monoxide")
    no2: float = Field(description="Nitrogen dioxide")
    o3: float = Field(description="Ozone")
    so2: float = Field(description="Sulphur dioxide")
    pm2_5: float = Field(description="Fine particulate matter", alias="pm2_5")
    pm10: float = Field(description="Coarse particulate matter")
    nh3: float = Field(description="Ammonia")


class AirQualityIndex(BaseModel):
    """Air Quality Index (1–5 scale, 1=Good, 5=Very Poor)."""

    aqi: int


class AirPollutionItem(BaseModel):
    """A single air pollution reading."""

    dt: int
    main: AirQualityIndex
    components: AirComponents


class AirPollutionResponse(BaseModel):
    """Validated model for GET /air_pollution response."""

    coord: Coord
    list: List[AirPollutionItem]

    model_config = {"extra": "ignore"}


# ── Unified Observation (used in Silver layer) ───────────────────────────────


class WeatherObservation(BaseModel):
    """Normalised weather observation for the Silver layer."""

    city: str
    country: Optional[str] = None
    observed_at: datetime
    temp_celsius: float
    feels_like_celsius: float
    temp_min_celsius: float
    temp_max_celsius: float
    pressure_hpa: int
    humidity_pct: int
    wind_speed_ms: float
    wind_deg: Optional[int] = None
    wind_gust_ms: Optional[float] = None
    cloud_cover_pct: int
    visibility_m: Optional[int] = None
    weather_main: str
    weather_description: str
    precipitation_prob: Optional[float] = None
    source: str = "openweathermap"
