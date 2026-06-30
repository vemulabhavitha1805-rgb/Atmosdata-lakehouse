"""
AtmosData Lakehouse — Historical / Air Pollution Fetcher.

Since the free OpenWeatherMap tier does not expose the Time Machine API,
this module fetches air pollution data (/air_pollution) as a complementary
historical-style data source. Air pollution readings serve as a
dimension-enrichment layer in the medallion pipeline.
"""

from __future__ import annotations

import logging
import time
from typing import Any, Dict, List, Optional

import requests

from config import API_KEY, BACKOFF_BASE, BASE_URL, MAX_RETRIES
from ingestion.schemas import AirPollutionResponse

logger = logging.getLogger(__name__)


def fetch_air_pollution(
    lat: float,
    lon: float,
    api_key: Optional[str] = None,
) -> Optional[AirPollutionResponse]:
    """
    Fetch current air pollution data for a given coordinate.

    Args:
        lat: Latitude.
        lon: Longitude.
        api_key: Override API key; defaults to config value.

    Returns:
        Validated AirPollutionResponse or None on failure.
    """
    api_key = api_key or API_KEY
    url = f"{BASE_URL}air_pollution"
    params: Dict[str, Any] = {
        "lat": lat,
        "lon": lon,
        "appid": api_key,
    }

    last_exception: Optional[Exception] = None

    for attempt in range(1, MAX_RETRIES + 1):
        try:
            response = requests.get(url, params=params, timeout=10)
            logger.debug(
                "Air pollution API response for lat=%.2f lon=%.2f: HTTP %d (attempt %d/%d)",
                lat,
                lon,
                response.status_code,
                attempt,
                MAX_RETRIES,
            )

            if response.status_code == 200:
                data: Dict[str, Any] = response.json()
                validated = AirPollutionResponse(**data)
                logger.info(
                    "Fetched air pollution for (%.2f, %.2f): AQI=%d",
                    lat,
                    lon,
                    validated.list[0].main.aqi if validated.list else -1,
                )
                return validated

            if response.status_code == 401:
                logger.error("Invalid API key for air pollution — aborting.")
                return None

            if response.status_code == 429:
                wait = BACKOFF_BASE ** attempt
                logger.warning("Rate limited for air pollution. Retrying in %.1fs...", wait)
                time.sleep(wait)
                continue

            if response.status_code >= 500:
                wait = BACKOFF_BASE ** attempt
                logger.warning(
                    "Server error %d for air pollution. Retrying in %.1fs...",
                    response.status_code,
                    wait,
                )
                time.sleep(wait)
                continue

            logger.error(
                "Unexpected HTTP %d for air pollution: %s",
                response.status_code,
                response.text[:200],
            )
            return None

        except requests.RequestException as exc:
            last_exception = exc
            wait = BACKOFF_BASE ** attempt
            logger.warning(
                "Network error fetching air pollution (attempt %d/%d): %s. Retrying in %.1fs...",
                attempt,
                MAX_RETRIES,
                exc,
                wait,
            )
            time.sleep(wait)

    logger.error(
        "Failed to fetch air pollution for (%.2f, %.2f) after %d attempts.",
        lat,
        lon,
        MAX_RETRIES,
    )
    if last_exception:
        raise last_exception
    return None


def fetch_air_pollution_for_cities(
    cities_coords: Dict[str, tuple[float, float]],
) -> Dict[str, AirPollutionResponse]:
    """
    Fetch air pollution for multiple cities given their coordinates.

    Args:
        cities_coords: Mapping of city name → (lat, lon).

    Returns:
        Dict of city → AirPollutionResponse.
    """
    results: Dict[str, AirPollutionResponse] = {}
    for city, (lat, lon) in cities_coords.items():
        result = fetch_air_pollution(lat, lon)
        if result is not None:
            results[city] = result
        time.sleep(0.5)
    logger.info("Fetched air pollution for %d/%d cities.", len(results), len(cities_coords))
    return results
