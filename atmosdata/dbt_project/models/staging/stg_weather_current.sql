-- AtmosData Lakehouse — Staging: Daily Weather Summary
-- Reads daily aggregated weather data from the Gold-layer DuckDB table.
-- The Python ETL pipeline computes daily aggregates from Silver data
-- and loads them into the warehouse.

{{ config(materialized='view') }}

SELECT
    city,
    date,
    temp_min_celsius,
    temp_max_celsius,
    temp_avg_celsius,
    humidity_avg_pct,
    pressure_avg_hpa,
    wind_speed_avg_ms,
    total_precipitation_prob,
    observation_count
FROM {{ source('lakehouse', 'weather_daily_summary') }}
WHERE city IS NOT NULL
