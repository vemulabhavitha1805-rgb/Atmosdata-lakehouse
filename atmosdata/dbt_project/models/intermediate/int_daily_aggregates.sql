-- AtmosData Lakehouse — Intermediate: Daily Aggregates
-- Enriches daily staging data with rolling metrics computed in SQL.
-- The Python ETL pipeline already computes daily aggregates; this model
-- adds dbt-side window functions and joins with hourly trends.

{{ config(materialized='table') }}

WITH daily AS (
    SELECT
        city,
        date,
        temp_avg_celsius,
        temp_min_celsius,
        temp_max_celsius,
        humidity_avg_pct,
        pressure_avg_hpa,
        wind_speed_avg_ms,
        total_precipitation_prob,
        observation_count
    FROM {{ ref('stg_weather_current') }}
),

hourly_summary AS (
    SELECT
        city,
        DATE(hour) AS date,
        COUNT(*) AS hourly_observations,
        AVG(temp_avg_celsius) AS avg_hourly_temp
    FROM {{ ref('stg_weather_forecast') }}
    GROUP BY city, DATE(hour)
)

SELECT
    d.city,
    d.date,
    d.temp_avg_celsius,
    d.temp_min_celsius,
    d.temp_max_celsius,
    d.humidity_avg_pct,
    d.pressure_avg_hpa,
    d.wind_speed_avg_ms,
    d.total_precipitation_prob,
    d.observation_count,
    COALESCE(h.hourly_observations, 0) AS hourly_observations,
    h.avg_hourly_temp
FROM daily d
LEFT JOIN hourly_summary h
    ON d.city = h.city AND d.date = h.date
ORDER BY d.city, d.date
