"""
AtmosData Lakehouse — Gold Layer Loader.

Reads Gold Parquet files from the lake and upserts them into DuckDB tables.
Each table uses an INSERT OR REPLACE strategy keyed on (city, observed_at / date).
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Dict, List, Optional

import pandas as pd
from pandas import DataFrame

import config
from warehouse.duckdb_engine import get_connection, table_exists

logger = logging.getLogger(__name__)

# Mapping of Gold dataset → DuckDB table
GOLD_TABLES: Dict[str, str] = {
    "daily_summary": "weather_daily_summary",
    "hourly_trends": "weather_hourly_trends",
    "extreme_events": "weather_extreme_events",
}


def _read_gold_parquet(dataset: str, base_path: Optional[str] = None) -> DataFrame:
    """Read a Gold dataset from Parquet files.

    Reads the entire partitioned directory tree, which automatically
    includes partition columns (e.g., ``city``) in the resulting DataFrame.
    """
    base = Path(base_path or str(config.LAKE_BASE_PATH))
    gold_dir = base / "gold" / dataset

    if not gold_dir.exists():
        logger.warning("Gold directory does not exist: %s", gold_dir)
        return DataFrame()

    try:
        # Read the whole partitioned dataset — partition columns are
        # automatically injected into the DataFrame.
        combined = pd.read_parquet(str(gold_dir))
        logger.info("Read %d rows from Gold '%s'", len(combined), dataset)
        return combined
    except Exception as exc:
        logger.warning("Failed to read Gold Parquet %s: %s", gold_dir, exc)
        return DataFrame()


def _create_table_if_not_exists(
    conn,
    table_name: str,
    df: DataFrame,
) -> None:
    """Create a DuckDB table from a DataFrame schema if it doesn't exist.

    Uses CREATE OR REPLACE to ensure the schema always matches the incoming
    DataFrame. Subsequent runs will skip this step and go straight to upsert.
    """
    if table_exists(table_name, config.DUCKDB_PATH):
        logger.info("Table '%s' already exists.", table_name)
        return

    conn.register("_schema_df", df)
    conn.execute(f"CREATE TABLE {table_name} AS SELECT * FROM _schema_df")
    conn.unregister("_schema_df")
    logger.info(
        "Created and populated table '%s' with %d rows.",
        table_name,
        len(df),
    )


def _upsert_table(
    conn,
    table_name: str,
    df: DataFrame,
    unique_key: List[str],
) -> int:
    """
    Upsert DataFrame into a DuckDB table using INSERT OR REPLACE.

    Args:
        conn: DuckDB connection.
        table_name: Target table name.
        df: DataFrame to upsert.
        unique_key: Column(s) that define uniqueness (e.g., ["city", "date"]).

    Returns:
        Number of rows upserted.
    """
    if df.empty:
        return 0

    # Create a temp view for the incoming data
    conn.register("incoming_df", df)

    key_condition = " AND ".join(
        f"target.{k} = incoming.{k}" for k in unique_key
    )

    # Delete existing rows that will be replaced
    delete_sql = f"""
        DELETE FROM {table_name} target
        WHERE EXISTS (
            SELECT 1 FROM incoming_df incoming
            WHERE {key_condition}
        )
    """
    conn.execute(delete_sql)

    # Insert new rows
    insert_sql = f"INSERT INTO {table_name} SELECT * FROM incoming_df"
    conn.execute(insert_sql)

    conn.unregister("incoming_df")

    affected = len(df)
    logger.info("Upserted %d rows into '%s'", affected, table_name)
    return affected


def load_gold_to_duckdb(
    datasets: Optional[List[str]] = None,
    base_path: Optional[str] = None,
) -> Dict[str, int]:
    """
    Load specified Gold datasets into DuckDB tables.

    Args:
        datasets: List of Gold dataset names. Defaults to all.
        base_path: Override lake base path.

    Returns:
        Dict mapping table_name → rows loaded.
    """
    datasets = datasets or list(GOLD_TABLES.keys())
    results: Dict[str, int] = {}

    # Unique keys for each table
    unique_keys = {
        "daily_summary": ["city", "date"],
        "hourly_trends": ["city", "hour"],
        "extreme_events": ["city", "observed_at"],
    }

    with get_connection(config.DUCKDB_PATH) as conn:
        for dataset in datasets:
            table_name = GOLD_TABLES.get(dataset)
            if not table_name:
                logger.warning("Unknown Gold dataset: %s", dataset)
                continue

            df = _read_gold_parquet(dataset, base_path)
            if df.empty:
                logger.info("No data for Gold dataset '%s'. Skipping.", dataset)
                continue

            _create_table_if_not_exists(conn, table_name, df)

            key = unique_keys.get(dataset, ["city"])
            loaded = _upsert_table(conn, table_name, df, key)
            results[table_name] = loaded

    logger.info("Gold layer load complete: %s", results)
    return results


def load_all(base_path: Optional[str] = None) -> Dict[str, int]:
    """
    Load all Gold datasets into DuckDB.

    Convenience wrapper around load_gold_to_duckdb.

    Args:
        base_path: Override lake base path.

    Returns:
        Dict mapping table_name → rows loaded.
    """
    return load_gold_to_duckdb(base_path=base_path)
