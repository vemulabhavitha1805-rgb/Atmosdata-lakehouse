"""
AtmosData Dashboard — KPI Cards Component.

Renders a row of KPI metric cards showing current conditions.
"""

from __future__ import annotations

from typing import List, Optional

import pandas as pd
import streamlit as st

from dashboard.utils.formatters import (
    format_aqi,
    format_percentage,
    format_speed,
    format_temperature,
    kpi_card_html,
)


def render_kpi_cards(
    current_data: Optional[pd.DataFrame] = None,
    aqi_data: Optional[pd.DataFrame] = None,
) -> None:
    """
    Render 4 KPI cards: Current Temp, Humidity, Wind Speed, AQI.

    Args:
        current_data: DataFrame with latest conditions per city.
        aqi_data: DataFrame with air quality data (optional).
    """
    if current_data is None or current_data.empty:
        st.info("No current weather data available.")
        return

    # Aggregate across all selected cities for overview
    avg_temp = current_data["temp_celsius"].mean() if "temp_celsius" in current_data.columns else None
    avg_humidity = current_data["humidity_pct"].mean() if "humidity_pct" in current_data.columns else None
    avg_wind = current_data["wind_speed_ms"].mean() if "wind_speed_ms" in current_data.columns else None

    avg_aqi = None
    if aqi_data is not None and not aqi_data.empty and "aqi" in aqi_data.columns:
        avg_aqi = aqi_data["aqi"].mean()

    cols = st.columns(4)

    with cols[0]:
        temp_str = format_temperature(avg_temp)
        st.markdown(
            kpi_card_html(
                label="Temperature",
                value=temp_str,
                delta="Current average",
                color="#FF9A3C",
            ),
            unsafe_allow_html=True,
        )

    with cols[1]:
        hum_str = format_percentage(avg_humidity)
        st.markdown(
            kpi_card_html(
                label="Humidity",
                value=hum_str,
                delta="Current average",
                color="#00C2E0",
            ),
            unsafe_allow_html=True,
        )

    with cols[2]:
        wind_str = format_speed(avg_wind)
        st.markdown(
            kpi_card_html(
                label="Wind Speed",
                value=wind_str,
                delta="Current average",
                color="#2ECC8A",
            ),
            unsafe_allow_html=True,
        )

    with cols[3]:
        aqi_str = format_aqi(int(round(avg_aqi))) if avg_aqi is not None else "—"
        st.markdown(
            kpi_card_html(
                label="Air Quality",
                value=aqi_str,
                delta="Index (1–5)",
                color="#7B61FF",
            ),
            unsafe_allow_html=True,
        )
