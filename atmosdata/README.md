# AtmosData Lakehouse

**API-Driven Weather Analytics System** — A production-quality end-to-end data engineering project that ingests weather data from OpenWeatherMap, processes it through a Medallion (Bronze → Silver → Gold) data lake architecture, transforms it with dbt, and surfaces insights through a Streamlit dashboard.

---

## Architecture

```
                         ┌──────────────────┐
                         │  OpenWeatherMap   │
                         │     API           │
                         └────────┬─────────┘
                                  │
                         ┌────────▼─────────┐
                         │   Ingestion      │
                         │  (fetch_current, │
                         │   fetch_forecast) │
                         └────────┬─────────┘
                                  │
                         ┌────────▼─────────┐
                         │   Bronze Layer   │
                         │  (Raw Parquet)   │
                         │  Append-only     │
                         └────────┬─────────┘
                                  │
                         ┌────────▼─────────┐
                         │   Silver Layer   │
                         │  (Cleaned, dedup)│
                         │  Typecast + deriv│
                         └────────┬─────────┘
                                  │
                         ┌────────▼─────────┐
                         │   Gold Layer     │
                         │  (Aggregations)  │
                         │  daily_summary,  │
                         │  hourly_trends,  │
                         │  extreme_events  │
                         └────┬────┬────┬───┘
                              │    │    │
                    ┌─────────┘    │    └──────────┐
                    ▼              ▼                ▼
            ┌────────────┐ ┌───────────┐ ┌──────────────────┐
            │  DuckDB    │ │  dbt      │ │   Streamlit      │
            │  Warehouse │ │  Models   │ │   Dashboard      │
            │  (OLAP)    │ │  (SQL)    │ │   (Visualization)│
            └────────────┘ └───────────┘ └──────────────────┘
```

## Prerequisites

- **Python 3.11+**
- **OpenWeatherMap API key** ([free sign-up](https://openweathermap.org/appid))
- **pip** (Python package manager)

## Setup

### 1. Clone and install

```bash
git clone <repo-url> atmosdata
cd atmosdata

# Create virtual environment (recommended)
python -m venv .venv
source .venv/bin/activate  # or .venv\Scripts\activate on Windows

# Install dependencies
pip install -r requirements.txt
```

### 2. Configure environment

```bash
cp .env.example .env
```

Edit `.env` with your OpenWeatherMap API key:

```ini
OPENWEATHER_API_KEY=your_actual_key_here
LAKE_BASE_PATH=./lake
DUCKDB_PATH=./lake/warehouse.duckdb
LOG_LEVEL=INFO
CITIES=London,New York,Tokyo,Mumbai,Sydney,São Paulo
```

### 3. Run the pipeline

```bash
# Run full pipeline once
python -m pipeline.scheduler run-now

# Or run the scheduler (every 3 hours + daily at 01:00 UTC)
python -m pipeline.scheduler start

# Or just fetch + write to Bronze (fast)
python -m pipeline.scheduler run-fast
```

### 4. Launch the dashboard

```bash
streamlit run dashboard/app.py
```

### 5. Run dbt models (optional standalone)

```bash
cd dbt_project
dbt run --profiles-dir .
```

---

## Project Structure

```
atmosdata/
├── config.py                     # Central configuration (dotenv-loading)
├── .env.example                  # Environment variable template
├── .gitignore
├── requirements.txt              # Pinned Python dependencies
├── README.md                     # This file
├── docker-compose.yml            # Optional local orchestration
│
├── ingestion/                    # API data fetching
│   ├── schemas.py                # Pydantic models for API responses
│   ├── fetch_current.py          # OpenWeatherMap /weather endpoint
│   ├── fetch_forecast.py         # OpenWeatherMap /forecast endpoint
│   └── fetch_historical.py       # OpenWeatherMap /air_pollution endpoint
│
├── lake/                         # Medallion storage layer
│   ├── storage.py                # fsspec abstraction (local + S3/GCS)
│   ├── writer.py                 # Bronze Parquet writer
│   └── partitioner.py            # Partition path utilities
│
├── transform/                    # Data transformations
│   ├── bronze_to_silver.py       # Cleaning, dedup, derived columns
│   ├── silver_to_gold.py         # Aggregation + extreme event detection
│   └── quality.py                # Data quality checks
│
├── warehouse/                    # DuckDB OLAP warehouse
│   ├── duckdb_engine.py          # Connection manager + query runner
│   └── loader.py                 # Gold → DuckDB loader with upsert
│
├── dbt_project/                  # dbt SQL transformations
│   ├── dbt_project.yml
│   ├── profiles.yml              # DuckDB adapter config
│   ├── models/
│   │   ├── staging/              # Raw → typed views
│   │   ├── intermediate/         # Daily aggregates
│   │   └── marts/                # Analytics-ready tables
│   └── tests/generic/            # dbt data tests
│
├── pipeline/                     # Orchestration
│   ├── orchestrator.py           # Multi-step ETL pipeline
│   └── scheduler.py              # APScheduler recurring jobs
│
├── dashboard/                    # Streamlit UI
│   ├── app.py                    # Main dashboard entry point
│   ├── components/               # Chart and card components
│   │   ├── kpi_cards.py
│   │   ├── temperature_chart.py
│   │   ├── humidity_heatmap.py
│   │   ├── wind_rose.py
│   │   └── extreme_events_table.py
│   └── utils/
│       ├── db.py                 # Cached DuckDB queries
│       └── formatters.py         # Display formatting
│
├── tests/                        # Test suite
│   ├── conftest.py               # Fixtures
│   ├── test_ingestion.py
│   ├── test_transforms.py
│   └── test_duckdb_loader.py
│
└── notebooks/                    # Jupyter exploration
    ├── 01_exploration.ipynb
    ├── 02_bronze_silver_walkthrough.ipynb
    └── 03_analytics_queries.ipynb
```

## Key Design Decisions

### Medallion Architecture (Bronze → Silver → Gold)
- **Bronze**: Raw API JSON → Parquet. Append-only. Never mutated.
- **Silver**: Cleaned, typed, deduplicated. One row = one observation.
- **Gold**: Aggregated, analytics-ready. Three datasets for different use cases.

### DuckDB as the Warehouse
- In-process OLAP database — zero infrastructure to manage.
- Direct Parquet read/write and SQL querying.
- Perfect for local development and small-to-medium analytics workloads.
- Cloud migration path: swap to MotherDuck, Snowflake, or Trino.

### dbt for SQL Transformations
- Declarative data transformation with dependency resolution.
- Staging → Intermediate → Mart layers mirror the medallion pattern.
- DuckDB adapter keeps everything local.

### fsspec for Storage Abstraction
- Currently uses local filesystem.
- Cloud migration: change protocol to `s3://` or `gcs://` — no code changes needed.

## Cloud Readiness

The storage layer uses `fsspec`, which abstracts filesystem operations. To migrate from local to cloud storage:

1. Set up S3/GCS bucket
2. Configure AWS/GCP credentials
3. Change `LAKE_BASE_PATH` to `s3://your-bucket/lake` or `gcs://your-bucket/lake`
4. No code changes required — the pipeline will use `s3fs` or `gcsfs` transparently

## Resume Bullet Points

- **End-to-end data pipeline**: Built a complete ETL system that ingests from OpenWeatherMap API, processes through a three-layer Medallion data lake (Bronze → Silver → Gold), and surfaces insights in a real-time Streamlit dashboard.
- **Data quality framework**: Implemented Great Expectations-style validation checks at each medallion layer with automatic dead-letter queuing for pipeline failures.
- **SQL transformation layer**: Designed a dbt project with staging, intermediate, and mart models culminating in analytics-ready tables for city weather summaries, temperature trends, and extreme event classification.
- **OLAP warehouse integration**: Configured DuckDB as an in-process analytical database with upsert semantics, query caching, and support for both Python and SQL-based transformations.
- **Production-ready engineering**: Used Pydantic schemas, exponential backoff retry logic, partitioned Parquet storage, APScheduler-based orchestration, and a cloud-portable storage abstraction via fsspec.
