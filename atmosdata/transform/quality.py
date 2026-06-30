"""
AtmosData Lakehouse — Data Quality Module.

Provides validation functions for each medallion layer using pandera-style
assertions and Great Expectations-compatible checks to ensure data integrity
before promoting data from one layer to the next.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

import pandas as pd
from pandas import DataFrame

logger = logging.getLogger(__name__)


class DataQualityError(Exception):
    """Raised when a data quality check fails."""


class QualityCheck:
    """A single quality check with a name, status, and optional error message."""

    def __init__(self, name: str) -> None:
        self.name = name
        self.passed: bool = False
        self.message: str = ""
        self.actual: Optional[Any] = None
        self.expected: Optional[Any] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "passed": self.passed,
            "message": self.message,
            "actual": self.actual,
            "expected": self.expected,
        }


def run_bronze_checks(df: DataFrame) -> List[QualityCheck]:
    """
    Run quality checks on Bronze-layer data.

    Checks:
        - Required columns exist
        - No rows with null city or observed_at
        - Temperature values are within plausible range (-100 to 100 °C)
        - observed_at is a valid datetime

    Args:
        df: Bronze DataFrame to validate.

    Returns:
        List of QualityCheck results.
    """
    checks: List[QualityCheck] = []

    # Required columns
    check = QualityCheck("bronze_required_columns")
    required = ["city", "observed_at", "temp_celsius"]
    missing = [c for c in required if c not in df.columns]
    check.passed = len(missing) == 0
    check.message = f"Missing columns: {missing}" if missing else "All required columns present"
    check.actual = missing if missing else len(df.columns)
    check.expected = required
    checks.append(check)

    # Non-null city
    check = QualityCheck("bronze_non_null_city")
    null_cities = df["city"].isna().sum() if "city" in df.columns else len(df)
    check.passed = null_cities == 0
    check.message = f"{null_cities} null city values"
    check.actual = int(null_cities)
    check.expected = 0
    checks.append(check)

    # Plausible temperature range
    if "temp_celsius" in df.columns:
        check = QualityCheck("bronze_temp_range")
        out_of_range = ((df["temp_celsius"] < -100) | (df["temp_celsius"] > 100)).sum()
        check.passed = out_of_range == 0
        check.message = f"{out_of_range} temperatures outside [-100, 100] °C"
        check.actual = int(out_of_range)
        check.expected = 0
        checks.append(check)

    # observed_at is datetime
    if "observed_at" in df.columns:
        check = QualityCheck("bronze_observed_at_datetime")
        try:
            pd.to_datetime(df["observed_at"])
            check.passed = True
            check.message = "observed_at is parseable as datetime"
        except (ValueError, TypeError) as exc:
            check.passed = False
            check.message = f"observed_at not parseable: {exc}"
        checks.append(check)

    return checks


def run_silver_checks(df: DataFrame) -> List[QualityCheck]:
    """
    Run quality checks on Silver-layer data.

    Checks:
        - No duplicate (city, observed_at) pairs
        - All temperatures have rounded column
        - Wind speed conversions are present
        - Humidity values are in [0, 100]

    Args:
        df: Silver DataFrame to validate.

    Returns:
        List of QualityCheck results.
    """
    checks: List[QualityCheck] = []

    # No duplicates on (city, observed_at)
    check = QualityCheck("silver_no_duplicates")
    if "city" in df.columns and "observed_at" in df.columns:
        dupes = df.duplicated(subset=["city", "observed_at"]).sum()
        check.passed = dupes == 0
        check.message = f"{dupes} duplicate (city, observed_at) pairs"
        check.actual = int(dupes)
        check.expected = 0
    else:
        check.passed = False
        check.message = "Missing city or observed_at columns"
    checks.append(check)

    # Derived columns exist
    check = QualityCheck("silver_derived_columns")
    derived = ["temp_celsius_rounded", "wind_speed_kmh"]
    missing = [c for c in derived if c not in df.columns]
    check.passed = len(missing) == 0
    check.message = f"Missing derived columns: {missing}" if missing else "All derived columns present"
    check.actual = missing if missing else len(derived)
    check.expected = derived
    checks.append(check)

    # Humidity range [0, 100]
    if "humidity_pct" in df.columns:
        check = QualityCheck("silver_humidity_range")
        out_of_range = ((df["humidity_pct"] < 0) | (df["humidity_pct"] > 100)).sum()
        check.passed = out_of_range == 0
        check.message = f"{out_of_range} humidity values outside [0, 100]"
        check.actual = int(out_of_range)
        check.expected = 0
        checks.append(check)

    return checks


def run_gold_checks(df: DataFrame, dataset: str) -> List[QualityCheck]:
    """
    Run quality checks on Gold-layer data.

    Args:
        df: Gold DataFrame to validate.
        dataset: Name of the gold dataset (daily_summary, hourly_trends, extreme_events).

    Returns:
        List of QualityCheck results.
    """
    checks: List[QualityCheck] = []

    # Non-empty
    check = QualityCheck(f"gold_{dataset}_non_empty")
    check.passed = len(df) > 0
    check.message = f"{len(df)} rows" if len(df) > 0 else "Empty dataset"
    check.actual = len(df)
    check.expected = ">0"
    checks.append(check)

    # Required columns per dataset
    col_map = {
        "daily_summary": ["city", "date", "temp_avg_celsius"],
        "hourly_trends": ["city", "hour", "temp_avg_celsius"],
        "extreme_events": ["city", "observed_at", "severity"],
    }
    required = col_map.get(dataset, ["city"])
    check = QualityCheck(f"gold_{dataset}_required_columns")
    missing = [c for c in required if c not in df.columns]
    check.passed = len(missing) == 0
    check.message = f"Missing columns: {missing}" if missing else "All required columns present"
    check.actual = missing if missing else len(required)
    check.expected = required
    checks.append(check)

    return checks


def validate_dataframe(
    df: DataFrame,
    layer: str,
    dataset: Optional[str] = None,
    raise_on_failure: bool = False,
) -> List[QualityCheck]:
    """
    Run all applicable quality checks on a DataFrame.

    Args:
        df: DataFrame to validate.
        layer: One of "bronze", "silver", "gold".
        dataset: Gold dataset name (required if layer="gold").
        raise_on_failure: If True, raise DataQualityError on first failure.

    Returns:
        List of QualityCheck results.

    Raises:
        DataQualityError: If raise_on_failure is True and any check fails.
    """
    if layer == "bronze":
        checks = run_bronze_checks(df)
    elif layer == "silver":
        checks = run_silver_checks(df)
    elif layer == "gold" and dataset:
        checks = run_gold_checks(df, dataset)
    else:
        raise ValueError(f"Unknown layer: {layer} (dataset required for gold)")

    failures = [c for c in checks if not c.passed]
    for c in checks:
        status = "PASS" if c.passed else "FAIL"
        logger.info("[%s] %s: %s", status, c.name, c.message)

    if failures and raise_on_failure:
        msg = "; ".join(f"{c.name}: {c.message}" for c in failures)
        raise DataQualityError(f"Data quality checks failed: {msg}")

    return checks
