"""
AtmosData Dashboard — DuckDB Query Helpers.

Cached query functions for the Streamlit dashboard. All queries go through
DuckDB with a 5-minute TTL cache via st.cache_data.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd
import streamlit as st

from warehouse.duckdb_engine import run_query, run_query_with_elapsed


def _resolve_db_path() -> str:
    """Resolve the DuckDB database path from config or default."""
    try:
        from config import DUCKDB_PATH

        return str(DUCKDB_PATH)
    except ImportError:
        return "./lake/warehouse.duckdb"


def get_db_path() -> Path:
    """Return the resolved DuckDB path."""
    return Path(_resolve_db_path())


@st.cache_data(ttl=300)
def query_to_dataframe(query: str) -> pd.DataFrame:
    """
    Execute a SQL query against the DuckDB warehouse with caching.

    Args:
        query: SQL query string.

    Returns:
        DataFrame of results.
    """
    return run_query(query, db_path=get_db_path())


@st.cache_data(ttl=300)
def query_to_dataframe_with_elapsed(query: str) -> Tuple[pd.DataFrame, float]:
    """
    Execute a SQL query and return results with elapsed time.

    Args:
        query: SQL query string.

    Returns:
        Tuple of (DataFrame, elapsed_seconds).
    """
    return run_query_with_elapsed(query, db_path=get_db_path())


def get_available_cities() -> List[str]:
    """Get list of cities with data in the warehouse."""
    try:
        df = query_to_dataframe(
            "SELECT DISTINCT city FROM weather_daily_summary ORDER BY city"
        )
        return df["city"].tolist()
    except Exception:
        return []


def get_date_range() -> Tuple[Optional[str], Optional[str]]:
    """Get the min and max dates available in the warehouse."""
    try:
        df = query_to_dataframe(
            "SELECT MIN(date) as min_date, MAX(date) as max_date "
            "FROM weather_daily_summary"
        )
        min_date = df["min_date"].iloc[0]
        max_date = df["max_date"].iloc[0]
        return (str(min_date) if min_date else None, str(max_date) if max_date else None)
    except Exception:
        return (None, None)


def get_current_conditions(cities: Optional[List[str]] = None) -> pd.DataFrame:
    """Get latest weather conditions for selected cities."""
    query = """
        SELECT
            city,
            date as latest_date,
            temp_avg_celsius as temp_celsius,
            humidity_avg_pct as humidity_pct,
            wind_speed_avg_ms as wind_speed_ms,
            wind_deg_mode as wind_deg,
            pressure_avg_hpa as pressure_hpa
        FROM weather_daily_summary
        WHERE (city, date) IN (
            SELECT city, MAX(date)
            FROM weather_daily_summary
    """
    if cities:
        city_list = "', '".join(cities)
        query += f"            WHERE city IN ('{city_list}')\n"
    query += """            GROUP BY city
        )
    """
    if cities:
        city_list = "', '".join(cities)
        query += f"    AND city IN ('{city_list}')\n"
    query += "    ORDER BY city"
    return query_to_dataframe(query)


def get_temperature_trends(cities: Optional[List[str]] = None) -> pd.DataFrame:
    """Get temperature trend data for selected cities.

    First attempts to read from the dbt mart (analytics.mart_temperature_trends),
    then falls back to the raw DuckDB table (weather_daily_summary) if dbt
    models have not been run yet.
    """
    # Try dbt mart first
    dbt_query = """
        SELECT
            city,
            date,
            daily_avg_temp,
            daily_min_temp,
            daily_max_temp,
            rolling_30day_avg_temp
        FROM analytics.mart_temperature_trends
    """
    if cities:
        city_list = "', '".join(cities)
        dbt_query += f" WHERE city IN ('{city_list}')"
    dbt_query += " ORDER BY city, date"

    try:
        df = query_to_dataframe(dbt_query)
        if not df.empty:
            return df
    except Exception:
        pass

    # Fallback to raw table
    fallback_query = """
        SELECT
            city,
            date,
            temp_avg_celsius AS daily_avg_temp,
            temp_min_celsius AS daily_min_temp,
            temp_max_celsius AS daily_max_temp,
            NULL AS rolling_30day_avg_temp
        FROM weather_daily_summary
    """
    if cities:
        city_list = "', '".join(cities)
        fallback_query += f" WHERE city IN ('{city_list}')"
    fallback_query += " ORDER BY city, date"
    return query_to_dataframe(fallback_query)


def get_extreme_events(
    cities: Optional[List[str]] = None,
    min_severity: Optional[str] = None,
) -> pd.DataFrame:
    """Get extreme weather events with optional filtering."""
    query = "SELECT * FROM weather_extreme_events WHERE 1=1"
    if cities:
        city_list = "', '".join(cities)
        query += f" AND city IN ('{city_list}')"
    if min_severity:
        severity_order = "CASE severity WHEN 'SEVERE' THEN 1 WHEN 'MODERATE' THEN 2 WHEN 'WATCH' THEN 3 ELSE 4 END"
        rank_map = {"SEVERE": 1, "MODERATE": 2, "WATCH": 3, "OBSERVE": 4}
        rank = rank_map.get(min_severity, 4)
        query += f" AND {severity_order} <= {rank}"
    query += " ORDER BY observed_at DESC LIMIT 500"
    return query_to_dataframe(query)


def get_city_comparison(cities: Optional[List[str]] = None) -> pd.DataFrame:
    """Get 30-day average temperature comparison across cities."""
    query = """
        SELECT
            city,
            ROUND(AVG(temp_avg_celsius), 1) as avg_temp_30d,
            ROUND(MAX(temp_max_celsius), 1) as max_temp_30d,
            ROUND(MIN(temp_min_celsius), 1) as min_temp_30d,
            COUNT(*) as days_with_data
        FROM weather_daily_summary
        WHERE date >= CURRENT_DATE - INTERVAL '30 days'
    """
    if cities:
        city_list = "', '".join(cities)
        query += f" AND city IN ('{city_list}')"
    query += " GROUP BY city ORDER BY avg_temp_30d DESC"
    return query_to_dataframe(query)


def get_humidity_data(cities: Optional[List[str]] = None) -> pd.DataFrame:
    """Get humidity data for heatmap visualization."""
    query = """
        SELECT
            city,
            date,
            ROUND(AVG(humidity_avg_pct), 0) as avg_humidity
        FROM weather_daily_summary
    """
    if cities:
        city_list = "', '".join(cities)
        query += f" WHERE city IN ('{city_list}')"
    query += " GROUP BY city, date ORDER BY city, date"
    return query_to_dataframe(query)


def get_precipitation_data(cities: Optional[List[str]] = None) -> pd.DataFrame:
    """Get precipitation data."""
    query = """
        SELECT
            city,
            date,
            ROUND(AVG(total_precipitation_prob), 2) as avg_precip
        FROM weather_daily_summary
    """
    if cities:
        city_list = "', '".join(cities)
        query += f" WHERE city IN ('{city_list}')"
    query += " GROUP BY city, date ORDER BY city, date"
    return query_to_dataframe(query)


def invalidate_cache() -> None:
    """Invalidate all cached queries."""
    st.cache_data.clear()
