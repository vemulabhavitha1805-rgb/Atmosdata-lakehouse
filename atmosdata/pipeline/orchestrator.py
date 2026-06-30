"""
AtmosData Lakehouse — Pipeline Orchestrator.

Coordinates the end-to-end ETL pipeline:
  1. Fetch current weather from OpenWeatherMap
  2. Write raw data to Bronze Parquet layer
  3. Transform Bronze → Silver (clean, dedup, normalise)
  4. Transform Silver → Gold (aggregate, detect extremes)
  5. Load Gold Parquet into DuckDB warehouse
  6. Run dbt models for SQL transformations

Each step is logged with timestamps. Failures are recorded to a dead-letter
queue (JSON file) for later inspection.
"""

from __future__ import annotations

import json
import logging
import subprocess
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from config import CITIES, DUCKDB_PATH, LAKE_BASE_PATH

# Import pipeline modules
from ingestion.fetch_current import fetch_all_current
from ingestion.fetch_forecast import fetch_all_forecasts
from lake.writer import write_bronze_current, write_bronze_forecast
from transform.bronze_to_silver import bronze_to_silver
from transform.silver_to_gold import silver_to_gold
from transform.quality import validate_dataframe
from warehouse.loader import load_all

logger = logging.getLogger(__name__)

DEAD_LETTER_DIR = Path(__file__).resolve().parent / "dead_letter"


def _ensure_dead_letter_dir() -> None:
    """Ensure the dead-letter queue directory exists."""
    DEAD_LETTER_DIR.mkdir(parents=True, exist_ok=True)


def _write_dead_letter(step: str, error: str, context: Optional[Dict[str, Any]] = None) -> None:
    """Write a failed pipeline step to the dead-letter queue."""
    _ensure_dead_letter_dir()
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    filename = DEAD_LETTER_DIR / f"{step}_{timestamp}.json"
    record = {
        "step": step,
        "error": error,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "context": context or {},
    }
    with open(filename, "w") as f:
        json.dump(record, f, indent=2, default=str)
    logger.error("Dead-letter record written: %s", filename)


def run_dbt_models(profiles_dir: Optional[str] = None) -> bool:
    """
    Run dbt models via subprocess.

    Args:
        profiles_dir: Override for dbt profiles directory.
            Defaults to dbt_project/ relative to this file.

    Returns:
        True if dbt run succeeded.
    """
    dbt_project_dir = Path(__file__).resolve().parent.parent / "dbt_project"
    profiles = profiles_dir or str(dbt_project_dir)

    logger.info("Running dbt models in %s...", dbt_project_dir)
    try:
        result = subprocess.run(
            ["dbt", "run", "--profiles-dir", profiles],
            cwd=str(dbt_project_dir),
            capture_output=True,
            text=True,
            timeout=300,
        )
        if result.returncode == 0:
            logger.info("dbt run completed successfully.")
            logger.debug("dbt stdout:\n%s", result.stdout[:2000])
            return True

        logger.error("dbt run failed (rc=%d):\n%s", result.returncode, result.stderr[:2000])
        _write_dead_letter("dbt_run", result.stderr[:2000], {"returncode": result.returncode})
        return False

    except subprocess.TimeoutExpired:
        logger.error("dbt run timed out after 300s.")
        _write_dead_letter("dbt_run", "Timeout after 300s")
        return False
    except FileNotFoundError as exc:
        logger.error("dbt executable not found: %s", exc)
        _write_dead_letter("dbt_run", f"dbt not found: {exc}")
        return False


def run_pipeline(
    cities: Optional[List[str]] = None,
    target_date: Optional[date] = None,
    run_dbt: bool = True,
    base_path: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Execute the full AtmosData ETL pipeline.

    Args:
        cities: List of city names. Defaults to config CITIES.
        target_date: Optional date filter for transforms.
        run_dbt: Whether to run dbt models after loading.
        base_path: Override lake base path.

    Returns:
        Dict with step names as keys and boolean success indicators as values.
    """
    cities = cities or CITIES
    steps: Dict[str, Any] = {}
    logger.info("=" * 60)
    logger.info("AtmosData Pipeline START — %s", datetime.now(timezone.utc).isoformat())
    logger.info("Cities: %s", cities)
    logger.info("=" * 60)

    # ── Step 1: Ingestion ──────────────────────────────────────────────
    try:
        logger.info("[1/6] Fetching current weather...")
        start = datetime.now(timezone.utc)
        current_data = fetch_all_current(cities)
        steps["fetch_current"] = {
            "success": len(current_data) > 0,
            "rows": len(current_data),
            "duration_s": (datetime.now(timezone.utc) - start).total_seconds(),
        }
    except Exception as exc:
        logger.exception("Step 1 (fetch_current) failed.")
        _write_dead_letter("fetch_current", str(exc), {"cities": cities})
        steps["fetch_current"] = {"success": False, "error": str(exc)}

    # ── Step 2: Forecast ingestion ─────────────────────────────────────
    try:
        logger.info("[2/6] Fetching forecasts...")
        start = datetime.now(timezone.utc)
        forecast_data = fetch_all_forecasts(cities)
        steps["fetch_forecast"] = {
            "success": len(forecast_data) > 0,
            "rows": len(forecast_data),
            "duration_s": (datetime.now(timezone.utc) - start).total_seconds(),
        }
    except Exception as exc:
        logger.exception("Step 2 (fetch_forecast) failed.")
        _write_dead_letter("fetch_forecast", str(exc), {"cities": cities})
        steps["fetch_forecast"] = {"success": False, "error": str(exc)}

    # ── Step 3: Bronze write ───────────────────────────────────────────
    try:
        logger.info("[3/6] Writing Bronze layer...")
        start = datetime.now(timezone.utc)
        if current_data:
            write_bronze_current(current_data, base_path)
        if forecast_data:
            write_bronze_forecast(forecast_data, base_path)
        steps["write_bronze"] = {
            "success": True,
            "duration_s": (datetime.now(timezone.utc) - start).total_seconds(),
        }
    except Exception as exc:
        logger.exception("Step 3 (write_bronze) failed.")
        _write_dead_letter("write_bronze", str(exc))
        steps["write_bronze"] = {"success": False, "error": str(exc)}

    # ── Step 4: Bronze → Silver ────────────────────────────────────────
    try:
        logger.info("[4/6] Transforming Bronze → Silver...")
        start = datetime.now(timezone.utc)
        bronze_to_silver("current", target_date, None, base_path)
        bronze_to_silver("forecast", target_date, None, base_path)
        steps["bronze_to_silver"] = {
            "success": True,
            "duration_s": (datetime.now(timezone.utc) - start).total_seconds(),
        }
    except Exception as exc:
        logger.exception("Step 4 (bronze_to_silver) failed.")
        _write_dead_letter("bronze_to_silver", str(exc))
        steps["bronze_to_silver"] = {"success": False, "error": str(exc)}

    # ── Step 5: Silver → Gold ──────────────────────────────────────────
    try:
        logger.info("[5/6] Transforming Silver → Gold...")
        start = datetime.now(timezone.utc)
        gold_counts = silver_to_gold(base_path, target_date)
        steps["silver_to_gold"] = {
            "success": True,
            "row_counts": gold_counts,
            "duration_s": (datetime.now(timezone.utc) - start).total_seconds(),
        }
    except Exception as exc:
        logger.exception("Step 5 (silver_to_gold) failed.")
        _write_dead_letter("silver_to_gold", str(exc))
        steps["silver_to_gold"] = {"success": False, "error": str(exc)}

    # ── Step 6: Load to DuckDB ─────────────────────────────────────────
    try:
        logger.info("[6/6] Loading Gold → DuckDB...")
        start = datetime.now(timezone.utc)
        load_results = load_all(base_path)
        steps["load_duckdb"] = {
            "success": True,
            "tables_loaded": load_results,
            "duration_s": (datetime.now(timezone.utc) - start).total_seconds(),
        }
    except Exception as exc:
        logger.exception("Step 6 (load_duckdb) failed.")
        _write_dead_letter("load_duckdb", str(exc))
        steps["load_duckdb"] = {"success": False, "error": str(exc)}

    # ── Step 7: dbt (optional) ─────────────────────────────────────────
    if run_dbt:
        try:
            logger.info("[Extra] Running dbt models...")
            start = datetime.now(timezone.utc)
            dbt_success = run_dbt_models()
            steps["dbt_run"] = {
                "success": dbt_success,
                "duration_s": (datetime.now(timezone.utc) - start).total_seconds(),
            }
        except Exception as exc:
            logger.exception("Step dbt_run failed.")
            _write_dead_letter("dbt_run", str(exc))
            steps["dbt_run"] = {"success": False, "error": str(exc)}

    # ── Summary ────────────────────────────────────────────────────────
    all_success = all(
        v.get("success", False) for v in steps.values()
    )
    logger.info("=" * 60)
    logger.info("Pipeline COMPLETE — Success: %s", all_success)
    for step_name, result in steps.items():
        status = "✅" if result.get("success") else "❌"
        logger.info("  %s %s", status, step_name)
    logger.info("=" * 60)

    return steps


def run_fast_pipeline(cities: Optional[List[str]] = None) -> Dict[str, Any]:
    """
    Run a lightweight pipeline (fetch + bronze only) for quick data collection.

    Args:
        cities: List of city names.

    Returns:
        Step results dict.
    """
    cities = cities or CITIES
    logger.info("Running fast pipeline (fetch + bronze) for %s", cities)

    try:
        current_data = fetch_all_current(cities)
        if current_data:
            write_bronze_current(current_data)
        return {"fetch_current": {"success": True, "rows": len(current_data)}}
    except Exception as exc:
        logger.exception("Fast pipeline failed.")
        _write_dead_letter("fast_pipeline", str(exc))
        return {"fetch_current": {"success": False, "error": str(exc)}}
