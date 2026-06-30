-- AtmosData Lakehouse — Mart: Extreme Events
-- All extreme weather events with severity classification based on
-- configured thresholds. Severity levels are computed in SQL for
-- dbt-side analytics alongside the Python-side computation.

{{ config(
    materialized='table',
    schema='analytics'
) }}

WITH extreme_data AS (
    SELECT
        city,
        observed_at,
        temp_celsius,
        wind_speed_ms,
        humidity_pct,
        severity,
        condition,
        weather_main,
        weather_description
    FROM {{ source('lakehouse', 'weather_extreme_events') }}
    WHERE city IS NOT NULL
)

SELECT
    city,
    observed_at,
    DATE(observed_at) AS event_date,
    ROUND(temp_celsius, 1) AS temp_celsius,
    ROUND(wind_speed_ms, 1) AS wind_speed_ms,
    humidity_pct,
    weather_main,
    weather_description,
    severity,
    condition AS condition_type,
    CASE severity
        WHEN 'SEVERE' THEN 1
        WHEN 'MODERATE' THEN 2
        WHEN 'WATCH' THEN 3
        ELSE 4
    END AS severity_rank
FROM extreme_data
ORDER BY severity_rank, event_date DESC, city

-- {% docs mart_extreme_events %}
-- All extreme weather events with severity classification.
-- SEVERE: temp > 40°C or wind > 25 m/s
-- MODERATE: temp > 35°C or wind > 20 m/s
-- WATCH: temp > 30°C or humidity > 90%
-- Use this model for the Extreme Events dashboard tab and alerting systems.
-- {% enddocs %}
