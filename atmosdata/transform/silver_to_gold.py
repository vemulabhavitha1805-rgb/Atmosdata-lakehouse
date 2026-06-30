"""
AtmosData Lakehouse — Silver → Gold Transformation.

Aggregates cleaned Silver-layer data into three analytics-ready Gold tables:
    - daily_summary:   Daily min/max/avg temp, avg humidity, precipitation
    - hourly_trends:   Hourly average temperature and wind speed per city
    - extreme_events:  Records where weather conditions exceed configured thresholds
"""

from __future__ import annotations

import logging
from datetime import date
from pathlib import Path
from typing import Optional

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
from pandas import DataFrame

from config import LAKE_BASE_PATH, THRESHOLDS
from lake.storage import ensure_path
from lake.partitioner import silver_partition_path, gold_partition_path

logger = logging.getLogger(__name__)


def read_silver(base_path: Optional[str] = None) -> DataFrame:
    """
    Read all Silver-layer Parquet data.

    Reads the entire partitioned directory tree so that partition columns
    (e.g., ``city``, ``year``, ``month``) are automatically included.

    Args:
        base_path: Override lake base path.

    Returns:
        Combined Silver DataFrame.
    """
    base = Path(base_path or str(LAKE_BASE_PATH))
    silver_dir = base / "silver"

    if not silver_dir.exists():
        logger.warning("Silver directory does not exist: %s", silver_dir)
        return DataFrame()

    try:
        # Read the entire partitioned tree — partition columns are
        # automatically injected by PyArrow/pandas.
        combined = pd.read_parquet(str(silver_dir))
        logger.info("Read %d rows from Silver layer.", len(combined))

        # Ensure datetime
        if "observed_at" in combined.columns:
            combined["observed_at"] = pd.to_datetime(combined["observed_at"], utc=True)

        return combined
    except Exception as exc:
        logger.warning("Failed to read Silver Parquet %s: %s", silver_dir, exc)
        return DataFrame()


def build_daily_summary(df: DataFrame) -> DataFrame:
    """
    Aggregate Silver data into daily summaries per city.

    Returns:
        DataFrame with columns: city, date, temp_min, temp_max, temp_avg,
        humidity_avg, total_precipitation_prob, observation_count.
    """
    if df.empty:
        return DataFrame()

    df["date"] = df["observed_at"].dt.date

    # Helper: most common value (mode) — returns first mode or 0
    def _mode_or_zero(s):
        m = s.mode()
        return m.iloc[0] if not m.empty else 0

    grouped = df.groupby(["city", "date"]).agg(
        temp_min_celsius=("temp_celsius", "min"),
        temp_max_celsius=("temp_celsius", "max"),
        temp_avg_celsius=("temp_celsius", "mean"),
        humidity_avg_pct=("humidity_pct", "mean"),
        pressure_avg_hpa=("pressure_hpa", "mean"),
        wind_speed_avg_ms=("wind_speed_ms", "mean"),
        wind_deg_mode=("wind_deg", _mode_or_zero),
        total_precipitation_prob=("precipitation_prob", "sum"),
        observation_count=("observed_at", "count"),
    ).reset_index()

    # Round numeric columns
    numeric_cols = grouped.select_dtypes(include="float64").columns
    grouped[numeric_cols] = grouped[numeric_cols].round(1)

    logger.info("Built daily_summary: %d rows", len(grouped))
    return grouped


def build_hourly_trends(df: DataFrame) -> DataFrame:
    """
    Aggregate Silver data into hourly trends per city.

    Returns:
        DataFrame with columns: city, hour, temp_avg, wind_speed_avg, humidity_avg, count.
    """
    if df.empty:
        return DataFrame()

    df["hour"] = df["observed_at"].dt.floor("h")

    grouped = df.groupby(["city", "hour"]).agg(
        temp_avg_celsius=("temp_celsius", "mean"),
        wind_speed_avg_ms=("wind_speed_ms", "mean"),
        humidity_avg_pct=("humidity_pct", "mean"),
        observation_count=("observed_at", "count"),
    ).reset_index()

    numeric_cols = grouped.select_dtypes(include="float64").columns
    grouped[numeric_cols] = grouped[numeric_cols].round(1)

    logger.info("Built hourly_trends: %d rows", len(grouped))
    return grouped


def build_extreme_events(df: DataFrame) -> DataFrame:
    """
    Identify extreme weather events exceeding configured thresholds.

    Returns:
        DataFrame with columns: city, observed_at, condition, severity,
        temp_celsius, wind_speed_ms, humidity_pct.
    """
    if df.empty:
        return DataFrame()

    high_temp = THRESHOLDS.get("high_temp", 35.0)
    low_temp = THRESHOLDS.get("low_temp", -10.0)
    high_wind = THRESHOLDS.get("high_wind", 20.0)
    high_humidity = THRESHOLDS.get("high_humidity", 95.0)

    conditions = []
    conditions.append(df["temp_celsius"] > high_temp)
    conditions.append(df["temp_celsius"] < low_temp)
    conditions.append(df["wind_speed_ms"] > high_wind)
    conditions.append(df["humidity_pct"] > high_humidity)

    mask = conditions[0] | conditions[1] | conditions[2] | conditions[3]

    extreme = df[mask].copy()
    if extreme.empty:
        logger.info("No extreme events found.")
        return extreme

    # Classify severity
    def _classify_severity(row):
        temp = row.get("temp_celsius", 0) or 0
        wind = row.get("wind_speed_ms", 0) or 0
        hum = row.get("humidity_pct", 0) or 0

        if temp > 40 or wind > 25:
            return "SEVERE"
        if temp > high_temp or wind > high_wind:
            return "MODERATE"
        if temp > 30 or hum > high_humidity:
            return "WATCH"
        return "OBSERVE"

    extreme["severity"] = extreme.apply(_classify_severity, axis=1)
    extreme["condition"] = ""

    # Label the specific condition that triggered the event
    extreme.loc[extreme["temp_celsius"] > high_temp, "condition"] = "high_temperature"
    extreme.loc[extreme["temp_celsius"] < low_temp, "condition"] = "low_temperature"
    extreme.loc[extreme["wind_speed_ms"] > high_wind, "condition"] = "high_wind"
    extreme.loc[extreme["humidity_pct"] > high_humidity, "condition"] = "high_humidity"

    # If multiple conditions, label as "multiple"
    multiple_mask = (
        (extreme["temp_celsius"] > high_temp).astype(int)
        + (extreme["temp_celsius"] < low_temp).astype(int)
        + (extreme["wind_speed_ms"] > high_wind).astype(int)
        + (extreme["humidity_pct"] > high_humidity).astype(int)
    ) > 1
    extreme.loc[multiple_mask, "condition"] = "multiple"

    extreme = extreme.sort_values(["city", "observed_at"])
    logger.info("Built extreme_events: %d rows", len(extreme))
    return extreme


def _write_gold_dataset(
    df: DataFrame,
    dataset_name: str,
    base_path: Optional[str] = None,
) -> None:
    """Write a Gold dataset to Parquet partitioned by city."""
    if df.empty:
        logger.info("No data for Gold dataset '%s'. Skipping.", dataset_name)
        return

    base = base_path or str(LAKE_BASE_PATH)
    output_dir = f"{base}/gold/{dataset_name}"
    ensure_path(output_dir)

    table = pa.Table.from_pandas(df)
    pq.write_to_dataset(
        table,
        root_path=output_dir,
        partition_cols=["city"],
        existing_data_behavior="overwrite_or_ignore",
    )
    logger.info("Wrote %d rows to Gold '%s'.", len(df), dataset_name)


def silver_to_gold(
    base_path: Optional[str] = None,
    target_date: Optional[date] = None,
) -> dict[str, int]:
    """
    Run the full Silver → Gold transformation.

    Args:
        base_path: Override lake base path.
        target_date: If provided, only process data for this date.

    Returns:
        Dict mapping dataset name → row counts.
    """
    logger.info("Starting Silver → Gold transformation.")

    df = read_silver(base_path)
    if df.empty:
        logger.warning("No Silver data available. Skipping Gold generation.")
        return {"daily_summary": 0, "hourly_trends": 0, "extreme_events": 0}

    # Filter by target date if specified
    if target_date:
        target = pd.Timestamp(target_date, tz="UTC")
        df = df[df["observed_at"].dt.date == target.date()]
        logger.info("Filtered to date %s: %d rows remaining.", target_date, len(df))

    daily = build_daily_summary(df)
    hourly = build_hourly_trends(df)
    extreme = build_extreme_events(df)

    _write_gold_dataset(daily, "daily_summary", base_path)
    _write_gold_dataset(hourly, "hourly_trends", base_path)
    _write_gold_dataset(extreme, "extreme_events", base_path)

    results = {
        "daily_summary": len(daily),
        "hourly_trends": len(hourly),
        "extreme_events": len(extreme),
    }

    logger.info("Silver → Gold complete: %s", results)
    return results
