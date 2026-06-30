"""
AtmosData Dashboard — Humidity Heatmap Component.

Renders a city × day heatmap of average humidity using Plotly.
"""

from __future__ import annotations

from typing import Optional

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st


def render_humidity_heatmap(
    df: Optional[pd.DataFrame] = None,
    title: str = "Average Humidity — City × Day",
) -> None:
    """
    Render a humidity heatmap with city on y-axis and date on x-axis.

    Args:
        df: DataFrame with columns: city, date, avg_humidity.
        title: Chart title.
    """
    if df is None or df.empty:
        st.info("No humidity data available.")
        return

    # Pivot: cities as rows, dates as columns
    pivot = df.pivot_table(
        index="city",
        columns="date",
        values="avg_humidity",
        aggfunc="mean",
    )

    # Sort cities by average humidity
    pivot["_avg"] = pivot.mean(axis=1)
    pivot = pivot.sort_values("_avg", ascending=False).drop(columns="_avg")

    # Prepare numeric matrix
    cities = pivot.index.tolist()
    dates = pivot.columns.tolist()
    z = pivot.values.astype(float)

    # Custom colorscale: low humidity → high humidity
    colorscale = [
        [0.0, "#1A6EFF"],      # Low humidity (blue)
        [0.25, "#4FA8FF"],     # Moderate low
        [0.5, "#8899AA"],      # Neutral
        [0.75, "#FF9A3C"],     # Moderate high
        [1.0, "#E03E3E"],      # High humidity (red)
    ]

    fig = go.Figure(
        data=go.Heatmap(
            z=z,
            x=[str(d)[:10] for d in dates],
            y=cities,
            colorscale=colorscale,
            zmin=0,
            zmax=100,
            hovertemplate="<b>%{y}</b><br>%{x}<br>Humidity: %{z:.0f}%<extra></extra>",
            colorbar=dict(
                title="%",
                title_font=dict(size=10, color="#8899AA"),
                tickfont=dict(size=9, color="#8899AA"),
                len=0.85,
            ),
        )
    )

    fig.update_layout(
        title=dict(
            text=title,
            font=dict(size=13, color="#F0EDE0", family="Inter, sans-serif"),
        ),
        paper_bgcolor="#111720",
        plot_bgcolor="#0A0D12",
        font=dict(color="#F0EDE0", family="JetBrains Mono, monospace"),
        xaxis=dict(
            gridcolor="#1E2D3D",
            tickfont=dict(size=9),
            side="top",
        ),
        yaxis=dict(
            gridcolor="#1E2D3D",
            tickfont=dict(size=10),
            autorange="reversed",
        ),
        margin=dict(l=60, r=20, t=60, b=20),
        height=max(300, len(cities) * 50),
    )

    st.plotly_chart(fig, use_container_width=True)
