"""
AtmosData Lakehouse — Central Configuration Module.

Loads environment variables via python-dotenv and exports typed constants
for use across all pipeline modules.
"""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

# ── API ──────────────────────────────────────────────────────────────────────
API_KEY: str = os.getenv("OPENWEATHER_API_KEY", "")
BASE_URL: str = "https://api.openweathermap.org/data/2.5/"

# ── Paths ────────────────────────────────────────────────────────────────────
LAKE_BASE_PATH: Path = Path(os.getenv("LAKE_BASE_PATH", "./lake"))
DUCKDB_PATH: Path = Path(os.getenv("DUCKDB_PATH", "./lake/warehouse.duckdb"))
LOG_LEVEL: str = os.getenv("LOG_LEVEL", "INFO")

# ── Cities ───────────────────────────────────────────────────────────────────
_CITIES_RAW: str = os.getenv(
    "CITIES",
    "London,New York,Tokyo,Mumbai,Sydney,São Paulo",
)
CITIES: list[str] = [c.strip() for c in _CITIES_RAW.split(",") if c.strip()]

# ── Thresholds (extreme event detection) ────────────────────────────────────
THRESHOLDS: dict[str, float] = {
    "high_temp": 35.0,
    "low_temp": -10.0,
    "high_wind": 20.0,
    "high_humidity": 95.0,
}

# ── API Retry ────────────────────────────────────────────────────────────────
MAX_RETRIES: int = 3
BACKOFF_BASE: float = 2.0
