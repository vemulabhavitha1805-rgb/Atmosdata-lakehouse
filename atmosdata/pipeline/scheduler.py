"""
AtmosData Lakehouse — Pipeline Scheduler.

Uses APScheduler to run the ETL pipeline on a recurring schedule:
    - Every 3 hours: Fetch current weather + forecast and write to Bronze
    - Daily at 01:00 UTC: Run the full pipeline (fetch → Bronze → Silver → Gold → DuckDB → dbt)

Usage:
    python -m pipeline.scheduler start           # Start the scheduler
    python -m pipeline.scheduler run-now          # Run full pipeline immediately
    python -m pipeline.scheduler run-fast         # Run fast pipeline immediately
"""

from __future__ import annotations

import argparse
import logging
import sys

from apscheduler.schedulers.blocking import BlockingScheduler

from config import CITIES, LOG_LEVEL
from pipeline.orchestrator import run_fast_pipeline, run_pipeline

logger = logging.getLogger(__name__)


def setup_logging() -> None:
    """Configure logging for the scheduler."""
    logging.basicConfig(
        level=getattr(logging, LOG_LEVEL.upper(), logging.INFO),
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )


def job_fetch_and_bronze() -> None:
    """Job: Fetch current weather + forecast, write to Bronze."""
    logger.info("Scheduled job: fetch_and_bronze START")
    try:
        run_fast_pipeline(CITIES)
        logger.info("Scheduled job: fetch_and_bronze COMPLETE")
    except Exception as exc:
        logger.exception("Scheduled job fetch_and_bronze failed: %s", exc)


def job_full_pipeline() -> None:
    """Job: Run the full ETL pipeline."""
    logger.info("Scheduled job: full_pipeline START")
    try:
        run_pipeline(CITIES)
        logger.info("Scheduled job: full_pipeline COMPLETE")
    except Exception as exc:
        logger.exception("Scheduled job full_pipeline failed: %s", exc)


def start_scheduler() -> None:
    """Start the APScheduler blocking scheduler with predefined jobs."""
    setup_logging()
    scheduler = BlockingScheduler()

    # Every 3 hours: quick fetch + bronze write
    scheduler.add_job(
        job_fetch_and_bronze,
        trigger="interval",
        hours=3,
        id="fetch_and_bronze",
        name="Fetch weather every 3 hours",
        misfire_grace_time=3600,
    )

    # Daily at 01:00 UTC: full pipeline
    scheduler.add_job(
        job_full_pipeline,
        trigger="cron",
        hour=1,
        minute=0,
        id="full_pipeline_daily",
        name="Full pipeline daily at 01:00 UTC",
        misfire_grace_time=7200,
    )

    logger.info("Scheduler started. Jobs:")
    logger.info("  - Every 3 hours: fetch + bronze write")
    logger.info("  - Daily at 01:00 UTC: full pipeline")

    try:
        scheduler.start()
    except KeyboardInterrupt:
        logger.info("Scheduler stopped by user.")


def main() -> None:
    """CLI entry point for the scheduler."""
    parser = argparse.ArgumentParser(
        description="AtmosData Lakehouse — Pipeline Scheduler",
    )
    parser.add_argument(
        "command",
        choices=["start", "run-now", "run-fast"],
        help="start: launch scheduler; run-now: run full pipeline once; run-fast: fetch+bronze once",
    )
    args = parser.parse_args()

    setup_logging()

    if args.command == "start":
        start_scheduler()
    elif args.command == "run-now":
        logger.info("Running full pipeline once...")
        run_pipeline(CITIES)
    elif args.command == "run-fast":
        logger.info("Running fast pipeline once...")
        run_fast_pipeline(CITIES)


if __name__ == "__main__":
    main()
