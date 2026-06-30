"""
AtmosData Lakehouse — DuckDB Engine.

Provides a reusable DuckDB connection context manager and query runner
for the warehouse layer. All DuckDB interactions go through this module.
"""

from __future__ import annotations

import logging
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Dict, Generator, List, Optional, Tuple

import duckdb
import pandas as pd
from pandas import DataFrame

import config

logger = logging.getLogger(__name__)


@contextmanager
def get_connection(
    db_path: Optional[Path] = None,
    read_only: bool = False,
) -> Generator[duckdb.DuckDBPyConnection, None, None]:
    """
    Context manager for a DuckDB connection.

    Args:
        db_path: Path to the DuckDB database file. Defaults to config value.
        read_only: Open in read-only mode.

    Yields:
        DuckDB connection.

    Example:
        with get_connection() as conn:
            conn.execute("SELECT 1")
    """
    path = db_path or config.DUCKDB_PATH
    try:
        # Ensure parent directory exists
        path.parent.mkdir(parents=True, exist_ok=True)

        conn = duckdb.connect(str(path), read_only=read_only)
        logger.debug("Opened DuckDB connection to %s", path)

        # Install and load any required extensions
        conn.execute("INSTALL 'parquet'")
        conn.execute("LOAD 'parquet'")

        yield conn
    finally:
        conn.close()
        logger.debug("Closed DuckDB connection to %s", path)


def run_query(
    query: str,
    params: Optional[List[Any]] = None,
    db_path: Optional[Path] = None,
) -> DataFrame:
    """
    Execute a SQL query and return results as a pandas DataFrame.

    Args:
        query: SQL query string.
        params: Optional list of parameters for parameterised queries.
        db_path: Optional override for DuckDB database path.

    Returns:
        DataFrame with query results.
    """
    with get_connection(db_path) as conn:
        if params:
            result = conn.execute(query, params)
        else:
            result = conn.execute(query)
        df = result.fetchdf()
    logger.debug("Query returned %d rows in %d columns.", *df.shape)
    return df


def run_query_with_elapsed(
    query: str,
    params: Optional[List[Any]] = None,
    db_path: Optional[Path] = None,
) -> Tuple[DataFrame, float]:
    """
    Execute a SQL query and return results with elapsed time in seconds.

    Args:
        query: SQL query string.
        params: Optional parameters list.
        db_path: Optional override for DuckDB path.

    Returns:
        Tuple of (DataFrame, elapsed_seconds).
    """
    import time

    start = time.perf_counter()
    df = run_query(query, params, db_path)
    elapsed = time.perf_counter() - start
    return df, elapsed


def table_exists(table_name: str, db_path: Optional[Path] = None) -> bool:
    """
    Check if a table exists in the DuckDB database.

    Args:
        table_name: Name of the table to check.
        db_path: Optional override for DuckDB path.

    Returns:
        True if the table exists.
    """
    result = run_query(
        "SELECT COUNT(*) as cnt FROM information_schema.tables "
        "WHERE table_name = ? AND table_schema = 'main'",
        [table_name],
        db_path,
    )
    return result["cnt"].iloc[0] > 0


def list_tables(db_path: Optional[Path] = None) -> List[str]:
    """
    List all tables in the main schema.

    Args:
        db_path: Optional override for DuckDB path.

    Returns:
        List of table names.
    """
    df = run_query(
        "SELECT table_name FROM information_schema.tables "
        "WHERE table_schema = 'main' ORDER BY table_name",
        db_path=db_path,
    )
    return df["table_name"].tolist()
