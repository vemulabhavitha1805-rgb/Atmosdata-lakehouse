"""
AtmosData Lakehouse — Bronze → Silver Transformation.

Cleans, normalises, and deduplicates raw Bronze-layer Parquet data,
writing the result to the Silver layer.
"""

from __future__ import annotations

import logging
from datetime import date, datetime, timezone
from pathlib import Path
from typing import List, Optional

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
from pandas import DataFrame

from config import LAKE_BASE_PATH
from lake.storage import ensure_path

logger = logging.getLogger(__name__)

# Columns present in Bronze current/forecast data that map to Silver schema
SILVER_COLUMNS: List[str] = [
    "city",
    "country",
    "observed_at",
    "temp_celsius",
    "feels_like_celsius",
    "temp_min_celsius",
    "temp_max_celsius",
    "pressure_hpa",
    "humidity_pct",
    "wind_speed_ms",
    "wind_deg",
    "wind_gust_ms",
    "cloud_cover_pct",
    "visibility_m",
    "weather_main",
    "weather_description",
    "precipitation_prob",
    "source",
]


def read_bronze_for_date_range(
    layer: str = "current",
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    base_path: Optional[str] = None,
) -> DataFrame:
    """
    Read Bronze Parquet data for an optional date range.

    Args:
        layer: Bronze subdirectory ("current" or "forecast").
        start_date: Inclusive start date (default: today).
        end_date: Inclusive end date (default: today).
        base_path: Override lake base path.

    Returns:
        DataFrame with raw Bronze data.
    """
    base = Path(base_path or str(LAKE_BASE_PATH))
    bronze_dir = base / "bronze" / layer

    if not bronze_dir.exists():
        logger.warning("Bronze directory does not exist: %s", bronze_dir)
        return DataFrame()

    # Read the entire partitioned directory tree — PyArrow automatically
    # injects Hive partition columns (e.g., city) into the DataFrame.
    logger.info("Reading partitioned Parquet from %s", bronze_dir)

    try:
        combined = pd.read_parquet(str(bronze_dir))
        logger.info("Read %d rows from %s", len(combined), bronze_dir)
    except Exception as exc:
        logger.warning("Failed to read Bronze Parquet %s: %s", bronze_dir, exc)
        return DataFrame()

    if combined.empty:
        logger.warning("No data found in %s", bronze_dir)
        return DataFrame()

    # Filter by date range if observed_at is available
    if "observed_at" in combined.columns:
        combined["observed_at"] = pd.to_datetime(combined["observed_at"], utc=True)
        if start_date:
            combined = combined[combined["observed_at"] >= pd.Timestamp(start_date, tz="UTC")]
        if end_date:
            combined = combined[combined["observed_at"] <= pd.Timestamp(end_date, tz="UTC")]

    return combined


def clean_and_normalize(df: DataFrame) -> DataFrame:
    """
    Apply cleaning and normalisation rules for Silver layer.

    Steps:
        - Rename columns to snake_case (already done in writer)
        - Cast temperature columns to float
        - Ensure observed_at is datetime64[UTC]
        - Drop rows with missing critical fields
        - Deduplicate on (city, observed_at)
        - Add derived columns

    Args:
        df: Raw Bronze DataFrame.

    Returns:
        Cleaned, deduplicated DataFrame.
    """
    if df.empty:
        return df

    # Ensure required columns exist
    required = ["city", "observed_at"]
    for col in required:
        if col not in df.columns:
            logger.error("Missing required column: %s", col)
            return DataFrame()

    # Drop rows missing city or observed_at
    before = len(df)
    df = df.dropna(subset=["city", "observed_at"])
    dropped = before - len(df)
    if dropped:
        logger.info("Dropped %d rows with missing city/observed_at.", dropped)

    # Cast temperatures to float
    temp_cols = [c for c in df.columns if "temp" in c or "celsius" in c]
    for col in temp_cols:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")

    # Cast wind speed to float
    if "wind_speed_ms" in df.columns:
        df["wind_speed_ms"] = pd.to_numeric(df["wind_speed_ms"], errors="coerce")

    # Cast humidity to int
    if "humidity_pct" in df.columns:
        df["humidity_pct"] = pd.to_numeric(df["humidity_pct"], errors="coerce").fillna(0).astype(int)

    # Ensure observed_at is datetime with UTC
    df["observed_at"] = pd.to_datetime(df["observed_at"], utc=True)

    # Deduplicate on (city, observed_at) — keep first occurrence
    before_dedup = len(df)
    df = df.drop_duplicates(subset=["city", "observed_at"], keep="first")
    deduped = before_dedup - len(df)
    if deduped:
        logger.info("Removed %d duplicate rows.", deduped)

    # Derived columns
    if "temp_celsius" in df.columns:
        df["temp_celsius_rounded"] = df["temp_celsius"].round(1)

    if "wind_speed_ms" in df.columns:
        df["wind_speed_kmh"] = (df["wind_speed_ms"] * 3.6).round(1)

    # Fill missing precipitation_prob with 0
    if "precipitation_prob" in df.columns:
        df["precipitation_prob"] = df["precipitation_prob"].fillna(0.0)

    # Add processed_at timestamp
    df["processed_at"] = datetime.now(timezone.utc)

    return df


def write_silver(
    df: DataFrame,
    base_path: Optional[str] = None,
) -> None:
    """
    Write cleaned DataFrame to the Silver Parquet layer.

    Partition path: lake/silver/city={city}/year={YYYY}/month={MM}/

    Args:
        df: Cleaned Silver DataFrame.
        base_path: Override lake base path.
    """
    if df.empty:
        logger.warning("No Silver data to write.")
        return

    base = base_path or str(LAKE_BASE_PATH)
    output_dir = f"{base}/silver"
    ensure_path(output_dir)

    # Add partition columns
    df["year"] = df["observed_at"].dt.year
    df["month"] = df["observed_at"].dt.month

    # Select only Silver schema columns + derived + partitions
    write_columns = [c for c in df.columns if c not in ("year", "month")] + ["year", "month"]
    # Remove any duplicate columns
    write_columns = list(dict.fromkeys(write_columns))

    # Ensure only columns that exist in df
    write_columns = [c for c in write_columns if c in df.columns]

    table = pa.Table.from_pandas(df[write_columns])
    pq.write_to_dataset(
        table,
        root_path=output_dir,
        partition_cols=["city", "year", "month"],
        existing_data_behavior="overwrite_or_ignore",
    )
    logger.info("Wrote %d Silver rows to %s", len(df), output_dir)


def bronze_to_silver(
    layer: str = "current",
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    base_path: Optional[str] = None,
) -> None:
    """
    Run the full Bronze → Silver transformation for a given layer and date range.

    Args:
        layer: Bronze subdirectory ("current" or "forecast").
        start_date: Inclusive start date.
        end_date: Inclusive end date.
        base_path: Override lake base path.
    """
    logger.info("Starting Bronze → Silver for layer=%s", layer)

    raw_df = read_bronze_for_date_range(layer, start_date, end_date, base_path)
    if raw_df.empty:
        logger.info("No Bronze data found for layer=%s. Skipping Silver write.", layer)
        return

    silver_df = clean_and_normalize(raw_df)
    write_silver(silver_df, base_path)

    logger.info("Bronze → Silver complete for layer=%s (%d rows written)", layer, len(silver_df))
