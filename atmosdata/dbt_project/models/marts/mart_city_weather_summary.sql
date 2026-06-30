-- AtmosData Lakehouse — Mart: City Weather Summary
-- Provides the latest weather conditions per city along with 7-day trend
-- indicators (temperature change, average conditions).

{{ config(
    materialized='table',
    schema='analytics'
) }}

WITH daily_data AS (
    SELECT
        city,
        date,
        temp_avg_celsius,
        temp_min_celsius,
        temp_max_celsius,
        humidity_avg_pct,
        wind_speed_avg_ms,
        pressure_avg_hpa,
        total_precipitation_prob,
        observation_count
    FROM {{ ref('int_daily_aggregates') }}
),

latest_date AS (
    SELECT
        city,
        MAX(date) AS latest_dt
    FROM daily_data
    GROUP BY city
),

latest_conditions AS (
    SELECT
        d.city,
        d.date,
        d.temp_avg_celsius AS current_temp_celsius,
        d.temp_min_celsius,
        d.temp_max_celsius,
        d.humidity_avg_pct AS current_humidity_pct,
        d.wind_speed_avg_ms AS current_wind_speed_ms,
        d.pressure_avg_hpa AS current_pressure_hpa
    FROM daily_data d
    INNER JOIN latest_date ld
        ON d.city = ld.city AND d.date = ld.latest_dt
),

seven_day_avg AS (
    SELECT
        city,
        AVG(temp_avg_celsius) AS avg_temp_7day_celsius,
        AVG(temp_max_celsius) AS avg_max_temp_7day_celsius,
        AVG(temp_min_celsius) AS avg_min_temp_7day_celsius,
        AVG(humidity_avg_pct) AS avg_humidity_7day_pct,
        COUNT(*) AS days_with_data
    FROM daily_data
    WHERE date >= CURRENT_DATE - INTERVAL '7 days'
    GROUP BY city
)

SELECT
    l.city,
    l.date AS latest_date,
    ROUND(l.current_temp_celsius, 1) AS current_temp_celsius,
    ROUND(l.temp_min_celsius, 1) AS today_temp_min_celsius,
    ROUND(l.temp_max_celsius, 1) AS today_temp_max_celsius,
    ROUND(l.current_humidity_pct, 0) AS current_humidity_pct,
    ROUND(l.current_wind_speed_ms, 1) AS current_wind_speed_ms,
    ROUND(l.current_pressure_hpa, 0) AS current_pressure_hpa,
    ROUND(s.avg_temp_7day_celsius, 1) AS avg_temp_7day_celsius,
    ROUND(s.avg_max_temp_7day_celsius, 1) AS avg_max_temp_7day_celsius,
    ROUND(s.avg_min_temp_7day_celsius, 1) AS avg_min_temp_7day_celsius,
    ROUND(s.avg_humidity_7day_pct, 0) AS avg_humidity_7day_pct,
    ROUND(l.current_temp_celsius - s.avg_temp_7day_celsius, 1) AS temp_deviation_from_7day_avg,
    s.days_with_data
FROM latest_conditions l
LEFT JOIN seven_day_avg s ON l.city = s.city
ORDER BY l.city