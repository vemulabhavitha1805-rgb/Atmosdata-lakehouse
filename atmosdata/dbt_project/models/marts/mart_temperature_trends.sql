-- AtmosData Lakehouse — Mart: Temperature Trends
-- 30-day rolling average temperature per city for trend analysis.
-- Uses a window function to compute the rolling average on daily data.

{{ config(
    materialized='table',
    schema='analytics'
) }}

WITH daily_temps AS (
    SELECT
        city,
        date,
        temp_avg_celsius,
        temp_min_celsius,
        temp_max_celsius
    FROM {{ ref('int_daily_aggregates') }}
    WHERE temp_avg_celsius IS NOT NULL
),

rolling_30day AS (
    SELECT
        city,
        date,
        ROUND(temp_avg_celsius, 1) AS daily_avg_temp,
        ROUND(temp_min_celsius, 1) AS daily_min_temp,
        ROUND(temp_max_celsius, 1) AS daily_max_temp,
        ROUND(
            AVG(temp_avg_celsius) OVER (
                PARTITION BY city
                ORDER BY date
                ROWS BETWEEN 29 PRECEDING AND CURRENT ROW
            ),
            1
        ) AS rolling_30day_avg_temp,
        ROUND(
            MIN(temp_min_celsius) OVER (
                PARTITION BY city
                ORDER BY date
                ROWS BETWEEN 29 PRECEDING AND CURRENT ROW
            ),
            1
        ) AS rolling_30day_min_temp,
        ROUND(
            MAX(temp_max_celsius) OVER (
                PARTITION BY city
                ORDER BY date
                ROWS BETWEEN 29 PRECEDING AND CURRENT ROW
            ),
            1
        ) AS rolling_30day_max_temp,
        COUNT(*) OVER (
            PARTITION BY city
            ORDER BY date
            ROWS BETWEEN 29 PRECEDING AND CURRENT ROW
        ) AS days_in_window
    FROM daily_temps
)

SELECT
    city,
    date,
    daily_avg_temp,
    daily_min_temp,
    daily_max_temp,
    -- Only emit rolling averages once we have at least 7 days of data
    CASE WHEN days_in_window >= 7 THEN rolling_30day_avg_temp ELSE NULL END
        AS rolling_30day_avg_temp,
    CASE WHEN days_in_window >= 7 THEN rolling_30day_min_temp ELSE NULL END
        AS rolling_30day_min_temp,
    CASE WHEN days_in_window >= 7 THEN rolling_30day_max_temp ELSE NULL END
        AS rolling_30day_max_temp,
    days_in_window
FROM rolling_30day
ORDER BY city, date

-- {% docs mart_temperature_trends %}
-- 30-day rolling average temperature metrics per city.
-- Use this model for trend charts and seasonal pattern analysis.
-- Rolling averages are only shown once 7+ days of data are available.
-- {% enddocs %}
