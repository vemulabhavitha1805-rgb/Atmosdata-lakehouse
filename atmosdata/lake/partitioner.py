"""
AtmosData Lakehouse — Partition Utility.

Helper functions for constructing and parsing partition paths
within the Bronze, Silver, and Gold layers.
"""

from __future__ import annotations

from datetime import date, datetime
from pathlib import Path
from typing import List, Optional

from config import LAKE_BASE_PATH


def bronze_partition_path(
    layer: str = "current",
    city: Optional[str] = None,
    dt: Optional[datetime] = None,
) -> Path:
    """
    Build a Bronze partition path.

    Args:
        layer: Data source subdirectory ("current", "forecast", "air_pollution").
        city: City name (case-sensitive).
        dt: Datetime to extract year/month/day from.

    Returns:
        Path object for the partition directory.
    """
    path = LAKE_BASE_PATH / "bronze" / layer
    if city:
        path = path / f"city={city}"
    if dt:
        path = path / f"year={dt.year}" / f"month={dt.month:02d}" / f"day={dt.day:02d}"
    return path


def silver_partition_path(
    city: Optional[str] = None,
    year: Optional[int] = None,
    month: Optional[int] = None,
) -> Path:
    """
    Build a Silver partition path.

    Partition scheme: lake/silver/city={city}/year={YYYY}/month={MM}/
    """
    path = LAKE_BASE_PATH / "silver"
    if city:
        path = path / f"city={city}"
    if year:
        path = path / f"year={year}"
    if month:
        path = path / f"month={month:02d}"
    return path


def gold_partition_path(
    dataset: str = "daily_summary",
    city: Optional[str] = None,
) -> Path:
    """
    Build a Gold partition path.

    Args:
        dataset: "daily_summary", "hourly_trends", or "extreme_events".
        city: Optional city filter.

    Returns:
        Path to the Gold dataset directory.
    """
    path = LAKE_BASE_PATH / "gold" / dataset
    if city:
        path = path / f"city={city}"
    return path


def parse_partition_filter(
    base_path: Path,
    city: Optional[str] = None,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
) -> str:
    """
    Build a glob-style filter string to read partitioned Parquet data.

    Args:
        base_path: Root path of the layer (e.g., lake/bronze/current).
        city: Optional city filter.
        start_date: Inclusive start date.
        end_date: Inclusive end date.

    Returns:
        Glob pattern string.
    """
    pattern = str(base_path)
    if city:
        pattern = f"{pattern}/city={city}"

    if start_date and end_date:
        pattern = (
            f"{pattern}/year=*/month=*/day=*/"
            f"*city={city if city else '*'}_"
            f"{start_date.isoformat()}_to_{end_date.isoformat()}*.parquet"
        )
    elif start_date:
        pattern = f"{pattern}/year={start_date.year}/month={start_date.month:02d}/day=*/"
    elif end_date:
        pattern = f"{pattern}/year={end_date.year}/month={end_date.month:02d}/day=*/"
    else:
        pattern = f"{pattern}/year=*/month=*/day=*/"

    return f"{pattern}*.parquet"


def list_bronze_layers(base_path: Optional[Path] = None) -> List[str]:
    """
    List available Bronze layer data sources.

    Returns:
        List of subdirectory names under lake/bronze/ (e.g., ["current", "forecast"]).
    """
    bronze_dir = (base_path or LAKE_BASE_PATH) / "bronze"
    if not bronze_dir.exists():
        return []
    return [p.name for p in bronze_dir.iterdir() if p.is_dir()]
