"""
AtmosData Lakehouse — Transform Tests.

Tests for Bronze→Silver cleaning/deduplication and Silver→Gold aggregation/extreme events.
"""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import pytest
from pandas import DataFrame

from transform.bronze_to_silver import clean_and_normalize, write_silver
from transform.silver_to_gold import (
    build_daily_summary,
    build_extreme_events,
    build_hourly_trends,
    silver_to_gold,
)


@pytest.fixture
def sample_bronze_df() -> DataFrame:
    """Create a sample Bronze-layer DataFrame for testing."""
    return DataFrame(
        {
            "city": ["London", "London", "Tokyo", "Tokyo"],
            "country": ["GB", "GB", "JP", "JP"],
            "observed_at": [
                datetime(2024, 5, 1, 12, 0, 0, tzinfo=timezone.utc),
                datetime(2024, 5, 1, 12, 0, 0, tzinfo=timezone.utc),  # Duplicate
                datetime(2024, 5, 1, 15, 0, 0, tzinfo=timezone.utc),
                datetime(2024, 5, 2, 15, 0, 0, tzinfo=timezone.utc),
            ],
            "temp_celsius": [15.3, 15.3, 22.1, 21.8],
            "feels_like_celsius": [14.2, 14.2, 21.0, 20.5],
            "temp_min_celsius": [13.8, 13.8, 20.5, 20.1],
            "temp_max_celsius": [16.7, 16.7, 23.0, 22.5],
            "pressure_hpa": [1012, 1012, 1009, 1010],
            "humidity_pct": [72, 72, 65, 68],
            "wind_speed_ms": [3.6, 3.6, 5.2, 4.8],
            "wind_deg": [240, 240, 180, 190],
            "wind_gust_ms": [5.1, 5.1, 7.0, 6.5],
            "cloud_cover_pct": [20, 20, 60, 55],
            "visibility_m": [10000, 10000, 8000, 9000],
            "weather_main": ["Clear", "Clear", "Clouds", "Clouds"],
            "weather_description": ["clear sky", "clear sky", "broken clouds", "scattered clouds"],
            "precipitation_prob": [0.0, 0.0, 0.3, 0.2],
            "source": ["openweathermap", "openweathermap", "openweathermap", "openweathermap"],
        }
    )


@pytest.fixture
def sample_silver_df() -> DataFrame:
    """Create a clean Silver-layer DataFrame for Gold transformation tests."""
    base = datetime(2024, 5, 1, tzinfo=timezone.utc)
    return DataFrame(
        {
            "city": ["London", "London", "Tokyo", "Tokyo", "Mumbai", "Sydney"],
            "country": ["GB", "GB", "JP", "JP", "IN", "AU"],
            "observed_at": [
                base,
                base.replace(hour=6),
                base,
                base.replace(hour=12),
                base.replace(hour=3),
                base.replace(hour=9),
            ],
            "temp_celsius": [36.0, 15.0, 22.0, 25.0, 38.0, 28.0],
            "feels_like_celsius": [35.0, 14.0, 21.0, 24.0, 40.0, 27.0],
            "temp_min_celsius": [34.0, 13.0, 20.0, 23.0, 36.0, 26.0],
            "temp_max_celsius": [37.0, 16.0, 23.0, 26.0, 39.0, 29.0],
            "pressure_hpa": [1012, 1013, 1009, 1010, 1005, 1015],
            "humidity_pct": [96, 72, 65, 68, 55, 70],
            "wind_speed_ms": [2.5, 3.6, 5.2, 4.8, 8.0, 15.0],
            "wind_deg": [240, 250, 180, 190, 200, 160],
            "wind_gust_ms": [4.0, 5.1, 7.0, 6.5, 12.0, 22.0],
            "cloud_cover_pct": [90, 20, 60, 55, 30, 40],
            "visibility_m": [8000, 10000, 8000, 9000, 6000, 10000],
            "weather_main": ["Rain", "Clear", "Clouds", "Clouds", "Clear", "Clouds"],
            "weather_description": [
                "heavy rain",
                "clear sky",
                "broken clouds",
                "scattered clouds",
                "clear",
                "overcast",
            ],
            "precipitation_prob": [0.9, 0.1, 0.3, 0.2, 0.0, 0.4],
            "source": ["openweathermap"] * 6,
            "temp_celsius_rounded": [36.0, 15.0, 22.0, 25.0, 38.0, 28.0],
            "wind_speed_kmh": [9.0, 13.0, 18.7, 17.3, 28.8, 54.0],
        }
    )


class TestBronzeToSilver:
    """Tests for Bronze → Silver transformations."""

    def test_deduplication(self, sample_bronze_df: DataFrame):
        """Test that duplicate (city, observed_at) rows are removed."""
        result = clean_and_normalize(sample_bronze_df)
        assert len(result) == 3  # 4 original - 1 duplicate = 3

        # Verify London only appears once
        london_rows = result[result["city"] == "London"]
        assert len(london_rows) == 1

    def test_derived_columns(self, sample_bronze_df: DataFrame):
        """Test that derived columns are added."""
        result = clean_and_normalize(sample_bronze_df)
        assert "temp_celsius_rounded" in result.columns
        assert "wind_speed_kmh" in result.columns
        assert "processed_at" in result.columns

    def test_temperature_rounding(self, sample_bronze_df: DataFrame):
        """Test that temp_celsius_rounded is correct."""
        result = clean_and_normalize(sample_bronze_df)
        tokyo_row = result[result["city"] == "Tokyo"].iloc[0]
        assert tokyo_row["temp_celsius_rounded"] == 22.1

    def test_wind_conversion(self, sample_bronze_df: DataFrame):
        """Test wind speed conversion to kmh."""
        result = clean_and_normalize(sample_bronze_df)
        london_row = result[result["city"] == "London"].iloc[0]
        assert abs(london_row["wind_speed_kmh"] - 13.0) < 0.1

    def test_humidity_cast(self, sample_bronze_df: DataFrame):
        """Test humidity is cast to int."""
        result = clean_and_normalize(sample_bronze_df)
        assert result["humidity_pct"].dtype in ("int64", "int32", "int")

    def test_missing_critical_fields(self):
        """Test that rows missing city are dropped."""
        df = DataFrame({"city": [None, "London"], "observed_at": [datetime.now(timezone.utc)] * 2, "temp_celsius": [20.0, 22.0]})
        result = clean_and_normalize(df)
        assert len(result) == 1

    def test_write_silver(self, sample_bronze_df: DataFrame, temp_lake_dir: Path):
        """Test writing Silver Parquet files."""
        silver_df = clean_and_normalize(sample_bronze_df)
        write_silver(silver_df, base_path=str(temp_lake_dir))

        silver_dir = temp_lake_dir / "silver"
        assert silver_dir.exists()
        parquet_files = list(silver_dir.rglob("*.parquet"))
        assert len(parquet_files) > 0


class TestSilverToGold:
    """Tests for Silver → Gold transformations."""

    def test_daily_summary(self, sample_silver_df: DataFrame):
        """Test daily summary aggregation."""
        result = build_daily_summary(sample_silver_df)
        assert "city" in result.columns
        assert "date" in result.columns
        assert "temp_avg_celsius" in result.columns
        assert "temp_min_celsius" in result.columns
        assert "temp_max_celsius" in result.columns

        # London should have 2 observations
        london = result[result["city"] == "London"]
        assert len(london) == 1
        # temp_avg should be between min and max
        assert london["temp_min_celsius"].values[0] < london["temp_avg_celsius"].values[0] < london["temp_max_celsius"].values[0]

    def test_hourly_trends(self, sample_silver_df: DataFrame):
        """Test hourly trend aggregation."""
        result = build_hourly_trends(sample_silver_df)
        assert "city" in result.columns
        assert "hour" in result.columns
        assert "temp_avg_celsius" in result.columns
        assert "observation_count" in result.columns

    def test_extreme_events_high_temp(self, sample_silver_df: DataFrame):
        """Test that rows with temp > 35 appear as extreme events."""
        result = build_extreme_events(sample_silver_df)
        # Mumbai (38°C) and London (36°C) should be extreme
        extreme_cities = result["city"].unique()
        assert "Mumbai" in extreme_cities
        assert "London" in extreme_cities  # 36°C > 35°C threshold

        # Check severity: 38°C > 35°C -> MODERATE (SEVERE requires >40°C)
        mumbai = result[result["city"] == "Mumbai"].iloc[0]
        assert mumbai["severity"] == "MODERATE"

    def test_extreme_events_high_wind(self, sample_silver_df: DataFrame):
        """Test that rows with high humidity appear as extreme events."""
        result = build_extreme_events(sample_silver_df)
        # London has humidity=96, which exceeds threshold of 95
        extreme_cities = result["city"].unique()
        assert "London" in extreme_cities

    def test_no_extreme_events(self):
        """Test that normal data returns empty extreme events."""
        df = DataFrame(
            {
                "city": ["London"],
                "observed_at": [datetime(2024, 5, 1, 12, 0, 0, tzinfo=timezone.utc)],
                "temp_celsius": [20.0],
                "humidity_pct": [50],
                "wind_speed_ms": [5.0],
            }
        )
        result = build_extreme_events(df)
        assert len(result) == 0

    def test_silver_to_gold_full(self, sample_silver_df: DataFrame, temp_lake_dir: Path):
        """Test the full silver_to_gold pipeline writes all three datasets."""
        # Write silver data first
        write_silver(sample_silver_df, base_path=str(temp_lake_dir))

        # Run silver → gold
        results = silver_to_gold(base_path=str(temp_lake_dir))

        # Check all datasets were produced
        assert results["daily_summary"] > 0
        assert results["hourly_trends"] > 0
        assert results["extreme_events"] > 0

        # Verify Parquet files exist
        gold_dir = temp_lake_dir / "gold"
        for dataset in ["daily_summary", "hourly_trends", "extreme_events"]:
            dataset_dir = gold_dir / dataset
            assert dataset_dir.exists(), f"Gold directory {dataset_dir} does not exist"
            parquet_files = list(dataset_dir.rglob("*.parquet"))
            assert len(parquet_files) > 0, f"No Parquet files in {dataset_dir}"
