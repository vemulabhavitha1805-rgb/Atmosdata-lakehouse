-- AtmosData Lakehouse — dbt Test: Not Null Temperature
-- Ensures critical temperature columns are never null in mart models.

{% test not_null_temperature(model, column_name) %}

SELECT *
FROM {{ model }}
WHERE {{ column_name }} IS NULL

{% endtest %}
