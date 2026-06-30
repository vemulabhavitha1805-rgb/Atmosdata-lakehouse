"""
AtmosData Lakehouse — Current Weather Fetcher.

Retrieves current weather conditions from the OpenWeatherMap /weather endpoint
for a given list of cities. Validates responses using Pydantic schemas and
implements exponential backoff for rate-limiting resilience.
"""

from __future__ import annotations

import logging
import time
from typing import Any, Dict, List, Optional

import requests

from config import API_KEY, BACKOFF_BASE, BASE_URL, MAX_RETRIES
from ingestion.schemas import CurrentWeatherResponse

logger = logging.getLogger(__name__)


def fetch_current_weather(
    city: str,
    api_key: Optional[str] = None,
) -> Optional[CurrentWeatherResponse]:
    """
    Fetch current weather for a single city.

    Implements exponential backoff on 429 (rate limit) and retries on 5xx errors.

    Args:
        city: City name to query.
        api_key: Override API key; defaults to config value.

    Returns:
        Validated CurrentWeatherResponse or None on repeated failure.

    Raises:
        requests.RequestException: On network errors after all retries.
    """
    api_key = api_key or API_KEY
    url = f"{BASE_URL}weather"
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
                "API response for %s: HTTP %d (attempt %d/%d)",
                city,
                response.status_code,
                attempt,
                MAX_RETRIES,
            )

            if response.status_code == 200:
                data: Dict[str, Any] = response.json()
                validated = CurrentWeatherResponse(**data)
                logger.info("Fetched current weather for %s: %.1f°C", city, validated.main.temp)
                return validated

            if response.status_code == 401:
                logger.error("Invalid API key for city %s — aborting.", city)
                return None

            if response.status_code == 404:
                logger.warning("City not found: %s — skipping.", city)
                return None

            if response.status_code == 429:
                wait = BACKOFF_BASE ** attempt
                logger.warning("Rate limited for %s. Retrying in %.1fs...", city, wait)
                time.sleep(wait)
                continue

            # 5xx server errors
            if response.status_code >= 500:
                wait = BACKOFF_BASE ** attempt
                logger.warning(
                    "Server error %d for %s. Retrying in %.1fs...",
                    response.status_code,
                    city,
                    wait,
                )
                time.sleep(wait)
                continue

            logger.error(
                "Unexpected HTTP %d for %s: %s",
                response.status_code,
                city,
                response.text[:200],
            )
            return None

        except requests.RequestException as exc:
            last_exception = exc
            wait = BACKOFF_BASE ** attempt
            logger.warning(
                "Network error fetching %s (attempt %d/%d): %s. Retrying in %.1fs...",
                city,
                attempt,
                MAX_RETRIES,
                exc,
                wait,
            )
            time.sleep(wait)

    logger.error(
        "Failed to fetch current weather for %s after %d attempts.",
        city,
        MAX_RETRIES,
    )
    if last_exception:
        raise last_exception
    return None


def fetch_all_current(cities: List[str]) -> List[CurrentWeatherResponse]:
    """
    Fetch current weather for a list of cities.

    Args:
        cities: List of city names.

    Returns:
        List of validated CurrentWeatherResponse objects (failed cities omitted).
    """
    results: List[CurrentWeatherResponse] = []
    for city in cities:
        result = fetch_current_weather(city)
        if result is not None:
            results.append(result)
        # Brief pause between cities to avoid flooding the API
        time.sleep(0.5)
    logger.info("Fetched current weather for %d/%d cities.", len(results), len(cities))
    return results
