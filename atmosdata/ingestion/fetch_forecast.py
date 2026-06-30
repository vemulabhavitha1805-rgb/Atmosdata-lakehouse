"""
AtmosData Lakehouse — Forecast Fetcher.

Retrieves 5-day / 3-hour forecast data from the OpenWeatherMap /forecast endpoint.
Implements the same retry and validation pattern as fetch_current.
"""

from __future__ import annotations

import logging
import time
from typing import Any, Dict, List, Optional

import requests

from config import API_KEY, BACKOFF_BASE, BASE_URL, MAX_RETRIES
from ingestion.schemas import ForecastResponse

logger = logging.getLogger(__name__)


def fetch_forecast(
    city: str,
    api_key: Optional[str] = None,
) -> Optional[ForecastResponse]:
    """
    Fetch 5-day / 3-hour forecast for a single city.

    Args:
        city: City name to query.
        api_key: Override API key; defaults to config value.

    Returns:
        Validated ForecastResponse or None on repeated failure.
    """
    api_key = api_key or API_KEY
    url = f"{BASE_URL}forecast"
    params: Dict[str, Any] = {
        "q": city,
        "appid": api_key,
        "units": "metric",
    }

    last_exception: Optional[Exception] = None

    for attempt in range(1, MAX_RETRIES + 1):
        try:
            response = requests.get(url, params=params, timeout=10)
            logger.debug(
                "Forecast API response for %s: HTTP %d (attempt %d/%d)",
                city,
                response.status_code,
                attempt,
                MAX_RETRIES,
            )

            if response.status_code == 200:
                data: Dict[str, Any] = response.json()
                validated = ForecastResponse(**data)
                logger.info(
                    "Fetched forecast for %s: %d entries",
                    city,
                    len(validated.list),
                )
                return validated

            if response.status_code == 401:
                logger.error("Invalid API key for forecast %s — aborting.", city)
                return None

            if response.status_code == 404:
                logger.warning("City not found for forecast: %s — skipping.", city)
                return None

            if response.status_code == 429:
                wait = BACKOFF_BASE ** attempt
                logger.warning("Rate limited for forecast %s. Retrying in %.1fs...", city, wait)
                time.sleep(wait)
                continue

            if response.status_code >= 500:
                wait = BACKOFF_BASE ** attempt
                logger.warning(
                    "Server error %d for forecast %s. Retrying in %.1fs...",
                    response.status_code,
                    city,
                    wait,
                )
                time.sleep(wait)
                continue

            logger.error(
                "Unexpected HTTP %d for forecast %s: %s",
                response.status_code,
                city,
                response.text[:200],
            )
            return None

        except requests.RequestException as exc:
            last_exception = exc
            wait = BACKOFF_BASE ** attempt
            logger.warning(
                "Network error fetching forecast %s (attempt %d/%d): %s. Retrying in %.1fs...",
                city,
                attempt,
                MAX_RETRIES,
                exc,
                wait,
            )
            time.sleep(wait)

    logger.error(
        "Failed to fetch forecast for %s after %d attempts.",
        city,
        MAX_RETRIES,
    )
    if last_exception:
        raise last_exception
    return None


def fetch_all_forecasts(cities: List[str]) -> List[ForecastResponse]:
    """
    Fetch 5-day forecasts for a list of cities.

    Args:
        cities: List of city names.

    Returns:
        List of validated ForecastResponse objects.
    """
    results: List[ForecastResponse] = []
    for city in cities:
        result = fetch_forecast(city)
        if result is not None:
            results.append(result)
        time.sleep(0.5)
    logger.info("Fetched forecasts for %d/%d cities.", len(results), len(cities))
    return results
