-- AtmosData Lakehouse — Staging: Hourly Weather Trends
-- Reads hourly aggregated weather data from the Gold-layer DuckDB table.
-- The Python ETL pipeline computes hourly trends from Silver data
-- and loads them into the warehouse.

{{ config(materialized='view') }}

SELECT
    city,
    hour,
    temp_avg_celsius,
    wind_speed_avg_ms,
    humidity_avg_pct,
    observation_count
FROM {{ source('lakehouse', 'weather_hourly_trends') }}
WHERE city IS NOT NULL
