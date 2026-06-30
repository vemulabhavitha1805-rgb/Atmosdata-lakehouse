"""
AtmosData Dashboard — Wind Rose Component.

Renders a polar bar chart (wind rose) showing wind speed and direction distribution
using Plotly.
"""

from __future__ import annotations

from typing import Optional

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

WIND_DIRECTIONS = [
    "N", "NNE", "NE", "ENE",
    "E", "ESE", "SE", "SSE",
    "S", "SSW", "SW", "WSW",
    "W", "WNW", "NW", "NNW",
]

# Wind speed ranges (m/s) for categorisation
WIND_BINS = [0, 2, 5, 10, 15, 20, 30]
WIND_LABELS = ["0–2", "2–5", "5–10", "10–15", "15–20", "20+"]
WIND_COLORS = ["#1A6EFF", "#4FA8FF", "#00C2E0", "#2ECC8A", "#FF9A3C", "#E03E3E"]


def _deg_to_direction(deg: float) -> str:
    """Convert wind degrees (0–360) to compass direction label."""
    if deg is None or pd.isna(deg):
        return "N"
    idx = round(deg / 22.5) % 16
    return WIND_DIRECTIONS[idx]


def render_wind_rose(
    df: Optional[pd.DataFrame] = None,
    city: Optional[str] = None,
    title: str = "Wind Distribution",
) -> None:
    """
    Render a wind rose polar chart.

    Args:
        df: DataFrame with wind_speed_ms and wind_deg columns.
        city: Optional city filter.
        title: Chart title.
    """
    if df is None or df.empty:
        st.info("No wind data available.")
        return

    if city:
        df = df[df["city"] == city]

    if df.empty:
        st.info(f"No wind data for {city}.")
        return

    # Bin wind directions and speeds
    df = df.copy()
    df["direction"] = df["wind_deg"].apply(_deg_to_direction)
    df["speed_bin"] = pd.cut(
        df["wind_speed_ms"],
        bins=WIND_BINS,
        labels=WIND_LABELS,
        right=False,
    )

    # Build frequency table
    freq_table = pd.crosstab(
        df["direction"],
        df["speed_bin"],
        normalize="columns",
    ) * 100

    # Ensure all directions present
    for d in WIND_DIRECTIONS:
        if d not in freq_table.index:
            freq_table.loc[d] = 0

    freq_table = freq_table.reindex(WIND_DIRECTIONS)

    fig = go.Figure()

    for i, label in enumerate(WIND_LABELS):
        if label in freq_table.columns:
            fig.add_trace(
                go.Barpolar(
                    r=freq_table[label].values,
                    theta=WIND_DIRECTIONS,
                    name=label,
                    marker_color=WIND_COLORS[i],
                    hovertemplate="Direction: %{theta}<br>Frequency: %{r:.1f}%<extra></extra>",
                )
            )

    fig.update_layout(
        title=dict(
            text=title if not city else f"{title} — {city}",
            font=dict(size=13, color="#F0EDE0", family="Inter, sans-serif"),
        ),
        paper_bgcolor="#111720",
        plot_bgcolor="#0A0D12",
        font=dict(color="#F0EDE0", family="JetBrains Mono, monospace"),
        polar=dict(
            bgcolor="#0A0D12",
            angularaxis=dict(
                direction="clockwise",
                tickfont=dict(size=10, color="#8899AA"),
                gridcolor="#1E2D3D",
            ),
            radialaxis=dict(
                ticksuffix="%",
                gridcolor="#1E2D3D",
                tickfont=dict(size=9, color="#8899AA"),
                angle=90,
            ),
        ),
        legend=dict(
            bgcolor="#111720",
            bordercolor="#1E2D3D",
            font=dict(size=11, color="#F0EDE0"),
            title="Wind Speed (m/s)",
        ),
        margin=dict(l=60, r=60, t=60, b=40),
        height=500,
    )

    st.plotly_chart(fig, use_container_width=True)
