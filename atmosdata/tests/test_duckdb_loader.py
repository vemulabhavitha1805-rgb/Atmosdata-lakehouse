"""
AtmosData Lakehouse — DuckDB Loader Tests.

Tests for table creation, upsert idempotency, and data integrity
in the warehouse layer.
"""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import pytest
from pandas import DataFrame

from warehouse.duckdb_engine import get_connection, list_tables, run_query, table_exists
from warehouse.loader import GOLD_TABLES, load_all, load_gold_to_duckdb


@pytest.fixture
def sample_daily_summary_data(temp_lake_dir: Path) -> DataFrame:
    """Create sample Gold daily_summary Parquet data."""
    df = DataFrame(
        {
            "city": ["London", "London", "Tokyo", "Tokyo"],
            "date": ["2024-05-01", "2024-05-02", "2024-05-01", "2024-05-02"],
            "temp_avg_celsius": [15.3, 16.1, 22.0, 23.5],
            "temp_min_celsius": [13.8, 14.2, 20.5, 21.0],
            "temp_max_celsius": [16.7, 17.5, 23.0, 24.5],
            "humidity_avg_pct": [72, 68, 65, 63],
            "pressure_avg_hpa": [1012, 1013, 1009, 1010],
            "wind_speed_avg_ms": [3.6, 4.0, 5.2, 4.9],
            "total_precipitation_prob": [0.1, 0.3, 0.5, 0.2],
            "observation_count": [8, 8, 8, 8],
        }
    )

    # Write as flat Parquet (city included in data columns, not as partition)
    gold_dir = temp_lake_dir / "gold" / "daily_summary"
    gold_dir.mkdir(parents=True, exist_ok=True)
    import pyarrow as pa
    import pyarrow.parquet as pq

    table = pa.Table.from_pandas(df)
    pq.write_table(table, str(gold_dir / "data.parquet"))

    return df


@pytest.fixture
def sample_hourly_trends_data(temp_lake_dir: Path) -> DataFrame:
    """Create sample Gold hourly_trends Parquet data."""
    base = datetime(2024, 5, 1, 12, 0, 0, tzinfo=timezone.utc)
    df = DataFrame(
        {
            "city": ["London", "London", "Tokyo", "Tokyo"],
            "hour": [
                base,
                base.replace(hour=15),
                base,
                base.replace(hour=18),
            ],
            "temp_avg_celsius": [15.3, 14.8, 22.0, 21.5],
            "wind_speed_avg_ms": [3.6, 4.2, 5.2, 4.5],
            "humidity_avg_pct": [72.0, 74.0, 65.0, 67.0],
            "observation_count": [1, 1, 1, 1],
        }
    )

    gold_dir = temp_lake_dir / "gold" / "hourly_trends"
    gold_dir.mkdir(parents=True, exist_ok=True)
    import pyarrow as pa
    import pyarrow.parquet as pq

    table = pa.Table.from_pandas(df)
    pq.write_table(table, str(gold_dir / "data.parquet"))


class TestDuckDBLoader:
    """Tests for the DuckDB warehouse loader."""

    def test_table_creation(self, sample_daily_summary_data: DataFrame, temp_lake_dir: Path):
        """Test that tables are created after loading."""
        db_path = temp_lake_dir / "warehouse.duckdb"

        # Override config
        import config

        original_path = config.DUCKDB_PATH
        config.DUCKDB_PATH = db_path

        try:
            results = load_gold_to_duckdb(
                datasets=["daily_summary"],
                base_path=str(temp_lake_dir),
            )

            assert "weather_daily_summary" in results
            assert results["weather_daily_summary"] > 0

            # Verify table exists
            assert table_exists("weather_daily_summary", db_path)
        finally:
            config.DUCKDB_PATH = original_path

    def test_table_contents(self, sample_daily_summary_data: DataFrame, temp_lake_dir: Path):
        """Test that loaded tables contain the expected data."""
        db_path = temp_lake_dir / "warehouse.duckdb"

        import config

        original_path = config.DUCKDB_PATH
        config.DUCKDB_PATH = db_path

        try:
            load_gold_to_duckdb(
                datasets=["daily_summary"],
                base_path=str(temp_lake_dir),
            )

            df = run_query(
                "SELECT * FROM weather_daily_summary ORDER BY city, date",
                db_path=db_path,
            )

            assert len(df) == 4  # 2 cities × 2 dates
            assert set(df["city"].unique()) == {"London", "Tokyo"}
            assert "temp_avg_celsius" in df.columns
        finally:
            config.DUCKDB_PATH = original_path

    def test_upsert_idempotency(self, sample_daily_summary_data: DataFrame, temp_lake_dir: Path):
        """Test that running the loader twice doesn't increase row count."""
        db_path = temp_lake_dir / "warehouse.duckdb"

        import config

        original_path = config.DUCKDB_PATH
        config.DUCKDB_PATH = db_path

        try:
            # First load
            results_1 = load_gold_to_duckdb(
                datasets=["daily_summary"],
                base_path=str(temp_lake_dir),
            )

            df_1 = run_query(
                "SELECT COUNT(*) as cnt FROM weather_daily_summary",
                db_path=db_path,
            )
            count_1 = df_1["cnt"].iloc[0]

            # Second load (same data)
            results_2 = load_gold_to_duckdb(
                datasets=["daily_summary"],
                base_path=str(temp_lake_dir),
            )

            df_2 = run_query(
                "SELECT COUNT(*) as cnt FROM weather_daily_summary",
                db_path=db_path,
            )
            count_2 = df_2["cnt"].iloc[0]

            # Row count should be identical
            assert count_1 == count_2
            assert count_1 == len(sample_daily_summary_data)
        finally:
            config.DUCKDB_PATH = original_path

    def test_multiple_tables(self, sample_daily_summary_data: DataFrame, sample_hourly_trends_data: DataFrame, temp_lake_dir: Path):
        """Test loading multiple datasets creates multiple tables."""
        db_path = temp_lake_dir / "warehouse.duckdb"

        import config

        original_path = config.DUCKDB_PATH
        config.DUCKDB_PATH = db_path

        try:
            results = load_all(base_path=str(temp_lake_dir))

            tables = list_tables(db_path)
            assert "weather_daily_summary" in tables
            assert "weather_hourly_trends" in tables
        finally:
            config.DUCKDB_PATH = original_path

    def test_list_tables(self, temp_lake_dir: Path):
        """Test listing tables when none exist."""
        db_path = temp_lake_dir / "warehouse.duckdb"

        # Should be empty
        tables = list_tables(db_path)
        assert len(tables) == 0

    def test_run_query_with_elapsed(self, sample_daily_summary_data: DataFrame, temp_lake_dir: Path):
        """Test run_query_with_elapsed returns time."""
        from warehouse.duckdb_engine import run_query_with_elapsed

        db_path = temp_lake_dir / "warehouse.duckdb"

        import config

        original_path = config.DUCKDB_PATH
        config.DUCKDB_PATH = db_path

        try:
            load_gold_to_duckdb(
                datasets=["daily_summary"],
                base_path=str(temp_lake_dir),
            )

            df, elapsed = run_query_with_elapsed(
                "SELECT COUNT(*) as cnt FROM weather_daily_summary",
                db_path=db_path,
            )

            assert df["cnt"].iloc[0] == 4
            assert elapsed > 0
        finally:
            config.DUCKDB_PATH = original_path
