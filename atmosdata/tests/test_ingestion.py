"""
AtmosData Lakehouse — Ingestion Tests.

Tests for API fetching, retry logic, and Pydantic schema validation.
"""

from __future__ import annotations

from unittest.mock import Mock

import pytest
import requests
from pydantic import ValidationError

from ingestion.fetch_current import fetch_all_current, fetch_current_weather
from ingestion.fetch_forecast import fetch_all_forecasts, fetch_forecast
from ingestion.schemas import (
    AirPollutionResponse,
    CurrentWeatherResponse,
    ForecastResponse,
)


class TestCurrentWeather:
    """Tests for fetch_current_weather."""

    def test_fetch_current_success(
        self,
        mock_requests_get: Mock,
        mock_current_weather_response: dict,
    ):
        """Test successful fetch returns a validated Pydantic model."""
        mock_requests_get.status_code = 200
        mock_requests_get.json.return_value = mock_current_weather_response

        result = fetch_current_weather("London", api_key="test_key")
        assert result is not None
        assert isinstance(result, CurrentWeatherResponse)
        assert result.name == "London"
        assert result.main.temp == 15.3
        assert result.main.humidity == 72

    def test_fetch_current_retry(
        self,
        mock_requests_get: Mock,
        mock_current_weather_response: dict,
    ):
        """Test retry logic: 429 then 200."""
        import time
        original_sleep = time.sleep
        time.sleep = lambda s: None  # type: ignore[assignment]

        try:
            mock_429 = Mock(spec=requests.Response)
            mock_429.status_code = 429

            mock_200 = Mock(spec=requests.Response)
            mock_200.status_code = 200
            mock_200.json.return_value = mock_current_weather_response

            # Override the fixture mock with our side_effect
            import ingestion.fetch_current as fc_module
            original_get = fc_module.requests.get
            fc_module.requests.get = Mock(side_effect=[mock_429, mock_200])

            result = fetch_current_weather("London", api_key="test_key")
            assert result is not None
            assert isinstance(result, CurrentWeatherResponse)
            assert result.name == "London"
        finally:
            time.sleep = original_sleep
            fc_module.requests.get = original_get

    def test_fetch_current_401(self, mock_requests_get: Mock):
        """Test that 401 (bad key) returns None without retry."""
        mock_requests_get.status_code = 401

        result = fetch_current_weather("London", api_key="bad_key")
        assert result is None

    def test_fetch_current_404(self, mock_requests_get: Mock):
        """Test that 404 (city not found) returns None."""
        mock_requests_get.status_code = 404

        result = fetch_current_weather("NonExistentCity", api_key="test_key")
        assert result is None

    def test_schema_validation_failure(self):
        """Test that invalid JSON raises Pydantic ValidationError."""
        bad_data = {"invalid": "data"}
        with pytest.raises(ValidationError):
            CurrentWeatherResponse(**bad_data)

    def test_fetch_all_current(
        self,
        mock_requests_get: Mock,
        mock_current_weather_response: dict,
    ):
        """Test fetching current weather for multiple cities."""
        mock_requests_get.status_code = 200
        mock_requests_get.json.return_value = mock_current_weather_response

        results = fetch_all_current(["London", "Paris"])
        assert len(results) == 2
        assert all(isinstance(r, CurrentWeatherResponse) for r in results)

    def test_network_error_retry(self, mock_requests_get: Mock):
        """Test that network errors trigger retries and eventually raise."""
        import time
        original_sleep = time.sleep
        time.sleep = lambda s: None  # type: ignore[assignment]

        try:
            import ingestion.fetch_current as fc_module
            original_get = fc_module.requests.get
            fc_module.requests.get = Mock(side_effect=requests.ConnectionError("Network error"))

            with pytest.raises(requests.ConnectionError):
                fetch_current_weather("London", api_key="test_key")
        finally:
            time.sleep = original_sleep
            fc_module.requests.get = original_get


class TestForecast:
    """Tests for forecast fetching."""

    def test_fetch_forecast_success(
        self,
        mock_requests_get: Mock,
        mock_forecast_response: dict,
    ):
        """Test successful forecast fetch returns validated model."""
        mock_requests_get.status_code = 200
        mock_requests_get.json.return_value = mock_forecast_response

        result = fetch_forecast("London", api_key="test_key")
        assert result is not None
        assert isinstance(result, ForecastResponse)
        assert result.city.name == "London"
        assert len(result.list) == 2

    def test_fetch_all_forecasts(
        self,
        mock_requests_get: Mock,
        mock_forecast_response: dict,
    ):
        """Test fetching forecasts for multiple cities."""
        mock_requests_get.status_code = 200
        mock_requests_get.json.return_value = mock_forecast_response

        results = fetch_all_forecasts(["London", "Tokyo"])
        assert len(results) == 2
        assert all(isinstance(r, ForecastResponse) for r in results)

    def test_forecast_schema_validation_failure(self):
        """Test invalid forecast data raises ValidationError."""
        with pytest.raises(ValidationError):
            ForecastResponse(**{"invalid": "data"})


class TestSchemas:
    """Tests for Pydantic schema validation."""

    def test_current_weather_extra_fields_ignored(self):
        """Test that extra fields in API response are ignored."""
        data = {
            "coord": {"lon": 0, "lat": 0},
            "weather": [{"id": 800, "main": "Clear", "description": "clear", "icon": "01d"}],
            "base": "stations",
            "main": {"temp": 20, "feels_like": 19, "temp_min": 18, "temp_max": 22, "pressure": 1013, "humidity": 60},
            "visibility": 10000,
            "wind": {"speed": 2.0, "deg": 180},
            "clouds": {"all": 10},
            "dt": 1715000000,
            "sys": {"country": "US"},
            "timezone": -18000,
            "id": 123,
            "name": "Test City",
            "cod": 200,
            "extra_field": "should_be_ignored",
        }
        result = CurrentWeatherResponse(**data)
        assert result.name == "Test City"
        assert not hasattr(result, "extra_field")

    def test_air_pollution_schema(
        self,
        mock_air_pollution_response: dict,
    ):
        """Test air pollution response schema."""
        result = AirPollutionResponse(**mock_air_pollution_response)
        assert len(result.list) == 1
        assert result.list[0].main.aqi == 2
        assert result.list[0].components.co == 201.94

    def test_weather_observation_fields(self):
        """Test WeatherObservation has expected fields."""
        from ingestion.schemas import WeatherObservation

        from datetime import datetime, timezone

        obs = WeatherObservation(
            city="London",
            country="GB",
            observed_at=datetime.now(timezone.utc),
            temp_celsius=15.0,
            feels_like_celsius=13.5,
            temp_min_celsius=12.0,
            temp_max_celsius=18.0,
            pressure_hpa=1012,
            humidity_pct=72,
            wind_speed_ms=3.6,
            wind_deg=240,
            wind_gust_ms=5.1,
            cloud_cover_pct=20,
            visibility_m=10000,
            weather_main="Clear",
            weather_description="clear sky",
        )
        assert obs.city == "London"
        assert obs.temp_celsius == 15.0
        assert obs.source == "openweathermap"
