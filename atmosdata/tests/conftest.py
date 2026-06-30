"""
AtmosData Lakehouse — Test Fixtures and Configuration.

Provides shared fixtures for unit and integration tests:
    - mock_api_response: Sample OpenWeatherMap JSON responses
    - temp_lake_dir: Temporary directory for lake Parquet data
    - mock_requests: Monkey-patched requests.get
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, Generator
from unittest.mock import Mock

import pytest
import requests


@pytest.fixture
def mock_current_weather_response() -> Dict[str, Any]:
    """Return a sample current weather API JSON response for London."""
    return {
        "coord": {"lon": -0.1257, "lat": 51.5085},
        "weather": [{"id": 800, "main": "Clear", "description": "clear sky", "icon": "01d"}],
        "base": "stations",
        "main": {
            "temp": 15.3,
            "feels_like": 14.2,
            "temp_min": 13.8,
            "temp_max": 16.7,
            "pressure": 1012,
            "humidity": 72,
            "sea_level": 1012,
            "grnd_level": 1010,
        },
        "visibility": 10000,
        "wind": {"speed": 3.6, "deg": 240, "gust": 5.1},
        "clouds": {"all": 20},
        "dt": 1715000000,
        "sys": {"country": "GB", "sunrise": 1714950000, "sunset": 1715004000},
        "timezone": 0,
        "id": 2643743,
        "name": "London",
        "cod": 200,
    }


@pytest.fixture
def mock_forecast_response() -> Dict[str, Any]:
    """Return a sample 5-day forecast API JSON response for London."""
    return {
        "cod": "200",
        "message": 0,
        "cnt": 2,
        "list": [
            {
                "dt": 1715000000,
                "main": {
                    "temp": 15.3,
                    "feels_like": 14.2,
                    "temp_min": 13.8,
                    "temp_max": 16.7,
                    "pressure": 1012,
                    "humidity": 72,
                },
                "weather": [{"id": 800, "main": "Clear", "description": "clear sky", "icon": "01d"}],
                "clouds": {"all": 20},
                "wind": {"speed": 3.6, "deg": 240, "gust": 5.1},
                "visibility": 10000,
                "pop": 0.1,
                "dt_txt": "2024-05-06 12:00:00",
            },
            {
                "dt": 1715010000,
                "main": {
                    "temp": 14.8,
                    "feels_like": 13.5,
                    "temp_min": 13.2,
                    "temp_max": 15.9,
                    "pressure": 1011,
                    "humidity": 76,
                },
                "weather": [{"id": 802, "main": "Clouds", "description": "scattered clouds", "icon": "03d"}],
                "clouds": {"all": 40},
                "wind": {"speed": 4.2, "deg": 250, "gust": 5.8},
                "visibility": 10000,
                "pop": 0.2,
                "dt_txt": "2024-05-06 15:00:00",
            },
        ],
        "city": {
            "id": 2643743,
            "name": "London",
            "coord": {"lat": 51.5085, "lon": -0.1257},
            "country": "GB",
            "timezone": 0,
            "sunrise": 1714950000,
            "sunset": 1715004000,
        },
    }


@pytest.fixture
def mock_air_pollution_response() -> Dict[str, Any]:
    """Return a sample air pollution API JSON response."""
    return {
        "coord": {"lon": -0.1257, "lat": 51.5085},
        "list": [
            {
                "dt": 1715000000,
                "main": {"aqi": 2},
                "components": {
                    "co": 201.94,
                    "no": 0.18,
                    "no2": 0.77,
                    "o3": 68.66,
                    "so2": 0.64,
                    "pm2_5": 0.50,
                    "pm10": 0.54,
                    "nh3": 0.42,
                },
            }
        ],
    }


@pytest.fixture
def temp_lake_dir(tmp_path: Path) -> Generator[Path, None, None]:
    """Provide a temporary directory for lake Parquet data during tests."""
    lake_dir = tmp_path / "lake"
    lake_dir.mkdir(parents=True, exist_ok=True)
    yield lake_dir
    # Cleanup happens automatically via tmp_path


@pytest.fixture
def mock_requests_get(monkeypatch) -> Mock:
    """Mock requests.get to return controlled responses."""
    mock = Mock(spec=requests.Response)

    def _mock_get(url: str, **kwargs) -> Mock:
        # Return the mock response by default
        return mock

    monkeypatch.setattr(requests, "get", _mock_get)
    return mock


@pytest.fixture
def monkeypatch_config(monkeypatch, tmp_path: Path) -> None:
    """Override config paths to use temp directories for testing."""
    monkeypatch.setattr("config.LAKE_BASE_PATH", tmp_path / "lake")
    monkeypatch.setattr("config.DUCKDB_PATH", tmp_path / "lake" / "warehouse.duckdb")
    monkeypatch.setattr("config.API_KEY", "test_key_12345")
    monkeypatch.setattr("config.MAX_RETRIES", 1)
    monkeypatch.setattr("config.CITIES", ["London"])
