"""
AtmosData Lakehouse — Bronze Layer Writer.

Converts validated API response objects into pandas DataFrames and writes
them as Parquet files to the Bronze layer. Each write is append-only and
enriches the data with ingestion metadata.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from config import LAKE_BASE_PATH
from ingestion.schemas import (
    AirPollutionResponse,
    CurrentWeatherResponse,
    ForecastResponse,
)
from lake.storage import ensure_path

logger = logging.getLogger(__name__)


def current_to_dataframe(records: List[CurrentWeatherResponse]) -> pd.DataFrame:
    """Convert a list of current weather responses to a flat DataFrame."""
    rows: List[Dict[str, Any]] = []
    now = datetime.now(timezone.utc)
    for r in records:
        rows.append(
            {
                "city": r.name,
                "country": r.sys.country or "",
                "observed_at": datetime.fromtimestamp(r.dt, tz=timezone.utc),
                "temp_celsius": r.main.temp,
                "feels_like_celsius": r.main.feels_like,
                "temp_min_celsius": r.main.temp_min,
                "temp_max_celsius": r.main.temp_max,
                "pressure_hpa": r.main.pressure,
                "humidity_pct": r.main.humidity,
                "wind_speed_ms": r.wind.speed,
                "wind_deg": r.wind.deg,
                "wind_gust_ms": r.wind.gust,
                "cloud_cover_pct": r.clouds.all,
                "visibility_m": r.visibility,
                "weather_main": r.weather[0].main if r.weather else "",
                "weather_description": r.weather[0].description if r.weather else "",
                "source": "openweathermap",
                "ingested_at": now,
            }
        )
    return pd.DataFrame(rows)


def forecast_to_dataframe(records: List[ForecastResponse]) -> pd.DataFrame:
    """Convert a list of forecast responses to a flat DataFrame."""
    rows: List[Dict[str, Any]] = []
    now = datetime.now(timezone.utc)
    for r in records:
        city_name = r.city.name
        country = r.city.country
        for item in r.list:
            rows.append(
                {
                    "city": city_name,
                    "country": country,
                    "observed_at": datetime.fromtimestamp(item.dt, tz=timezone.utc),
                    "temp_celsius": item.main.temp,
                    "feels_like_celsius": item.main.feels_like,
                    "temp_min_celsius": item.main.temp_min,
                    "temp_max_celsius": item.main.temp_max,
                    "pressure_hpa": item.main.pressure,
                    "humidity_pct": item.main.humidity,
                    "wind_speed_ms": item.wind.speed,
                    "wind_deg": item.wind.deg,
                    "wind_gust_ms": item.wind.gust,
                    "cloud_cover_pct": item.clouds.all,
                    "visibility_m": item.visibility,
                    "weather_main": item.weather[0].main if item.weather else "",
                    "weather_description": item.weather[0].description if item.weather else "",
                    "precipitation_prob": item.pop,
                    "source": "openweathermap",
                    "ingested_at": now,
                }
            )
    return pd.DataFrame(rows)


def air_pollution_to_dataframe(
    records: Dict[str, AirPollutionResponse],
) -> pd.DataFrame:
    """Convert a dict of city → air pollution responses to a flat DataFrame."""
    rows: List[Dict[str, Any]] = []
    now = datetime.now(timezone.utc)
    for city, response in records.items():
        for item in response.list:
            rows.append(
                {
                    "city": city,
                    "observed_at": datetime.fromtimestamp(item.dt, tz=timezone.utc),
                    "aqi": item.main.aqi,
                    "co": item.components.co,
                    "no": item.components.no,
                    "no2": item.components.no2,
                    "o3": item.components.o3,
                    "so2": item.components.so2,
                    "pm2_5": item.components.pm2_5,
                    "pm10": item.components.pm10,
                    "nh3": item.components.nh3,
                    "source": "openweathermap",
                    "ingested_at": now,
                }
            )
    return pd.DataFrame(rows)


def write_bronze_current(
    records: List[CurrentWeatherResponse],
    base_path: Optional[str] = None,
) -> None:
    """
    Write current weather data to the Bronze Parquet layer.

    Partition path: lake/bronze/current/city={city}/year={YYYY}/month={MM}/day={DD}/
    """
    base = base_path or str(LAKE_BASE_PATH)
    df = current_to_dataframe(records)
    if df.empty:
        logger.warning("No current weather records to write.")
        return

    df["year"] = df["ingested_at"].dt.year
    df["month"] = df["ingested_at"].dt.month
    df["day"] = df["ingested_at"].dt.day

    output_dir = f"{base}/bronze/current"
    ensure_path(output_dir)

    table = pa.Table.from_pandas(df)
    pq.write_to_dataset(
        table,
        root_path=output_dir,
        partition_cols=["city", "year", "month", "day"],
        existing_data_behavior="overwrite_or_ignore",
    )
    logger.info(
        "Wrote %d current-weather rows to Bronze at %s",
        len(df),
        output_dir,
    )


def write_bronze_forecast(
    records: List[ForecastResponse],
    base_path: Optional[str] = None,
) -> None:
    """Write forecast data to the Bronze Parquet layer."""
    base = base_path or str(LAKE_BASE_PATH)
    df = forecast_to_dataframe(records)
    if df.empty:
        logger.warning("No forecast records to write.")
        return

    df["year"] = df["ingested_at"].dt.year
    df["month"] = df["ingested_at"].dt.month
    df["day"] = df["ingested_at"].dt.day

    output_dir = f"{base}/bronze/forecast"
    ensure_path(output_dir)

    table = pa.Table.from_pandas(df)
    pq.write_to_dataset(
        table,
        root_path=output_dir,
        partition_cols=["city", "year", "month", "day"],
        existing_data_behavior="overwrite_or_ignore",
    )
    logger.info("Wrote %d forecast rows to Bronze at %s", len(df), output_dir)


def write_bronze_air_pollution(
    records: Dict[str, AirPollutionResponse],
    base_path: Optional[str] = None,
) -> None:
    """Write air pollution data to the Bronze Parquet layer."""
    base = base_path or str(LAKE_BASE_PATH)
    df = air_pollution_to_dataframe(records)
    if df.empty:
        logger.warning("No air pollution records to write.")
        return

    df["year"] = df["ingested_at"].dt.year
    df["month"] = df["ingested_at"].dt.month
    df["day"] = df["ingested_at"].dt.day

    output_dir = f"{base}/bronze/air_pollution"
    ensure_path(output_dir)

    table = pa.Table.from_pandas(df)
    pq.write_to_dataset(
        table,
        root_path=output_dir,
        partition_cols=["city", "year", "month", "day"],
        existing_data_behavior="overwrite_or_ignore",
    )
    logger.info("Wrote %d air pollution rows to Bronze at %s", len(df), output_dir)
