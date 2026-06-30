"""
AtmosData Dashboard — Temperature Chart Component.

Renders Plotly line charts for temperature trends and city comparisons.
Uses a dark terminal-instrument aesthetic consistent with the design system.
"""

from __future__ import annotations

from typing import List, Optional

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from dashboard.utils.formatters import format_temperature

# Plotly dark terminal theme
PLOTLY_TEMPLATE = {
    "layout": {
        "paper_bgcolor": "#111720",
        "plot_bgcolor": "#0A0D12",
        "font": {"color": "#F0EDE0", "family": "JetBrains Mono, monospace"},
        "xaxis": {
            "gridcolor": "#1E2D3D",
            "zerolinecolor": "#243447",
            "tickfont": {"size": 10},
        },
        "yaxis": {
            "gridcolor": "#1E2D3D",
            "zerolinecolor": "#243447",
            "tickfont": {"size": 10},
        },
        "legend": {
            "bgcolor": "#111720",
            "bordercolor": "#1E2D3D",
            "font": {"size": 11},
        },
        "margin": {"l": 60, "r": 20, "t": 30, "b": 40},
    }
}

CITY_COLORS = [
    "#00C2E0",  # Signal Cyan
    "#FF9A3C",  # Moderate Warm
    "#2ECC8A",  # Safe Green
    "#7B61FF",  # Pressure Purple
    "#E03E3E",  # Danger Red
    "#F5A623",  # Alert Amber
]


def render_7day_temperature_chart(
    df: Optional[pd.DataFrame] = None,
    title: str = "7-Day Temperature Trend",
) -> None:
    """
    Render a 7-day temperature line chart with min/max bands.

    Args:
        df: DataFrame with columns: city, date, daily_avg_temp, daily_min_temp, daily_max_temp.
        title: Chart title.
    """
    if df is None or df.empty:
        st.info("No temperature data available for chart.")
        return

    fig = go.Figure()

    for i, city in enumerate(df["city"].unique()):
        city_df = df[df["city"] == city].sort_values("date")
        color = CITY_COLORS[i % len(CITY_COLORS)]

        # Average temperature line
        fig.add_trace(
            go.Scatter(
                x=city_df["date"],
                y=city_df["daily_avg_temp"],
                mode="lines+markers",
                name=city,
                line=dict(color=color, width=2),
                marker=dict(size=4, color=color),
                hovertemplate=f"<b>{city}</b><br>%{{x}}<br>Avg: %{{y:.1f}}°C<extra></extra>",
            )
        )

    fig.update_layout(
        title=dict(
            text=title,
            font=dict(size=13, color="#F0EDE0", family="Inter, sans-serif"),
        ),
        **PLOTLY_TEMPLATE["layout"],
        hovermode="x unified",
        showlegend=True,
    )

    fig.update_xaxes(title_text="Date")
    fig.update_yaxes(title_text="Temperature (°C)")

    st.plotly_chart(fig, use_container_width=True)


def render_city_comparison_bar(
    df: Optional[pd.DataFrame] = None,
    title: str = "30-Day Average Temperature by City",
) -> None:
    """
    Render a bar chart comparing average temperatures across cities.

    Args:
        df: DataFrame with columns: city, avg_temp_30d, max_temp_30d, min_temp_30d.
        title: Chart title.
    """
    if df is None or df.empty:
        st.info("No comparison data available.")
        return

    fig = go.Figure()

    fig.add_trace(
        go.Bar(
            x=df["city"],
            y=df["avg_temp_30d"],
            name="Avg Temp",
            marker_color="#00C2E0",
            marker_line_color="#006677",
            marker_line_width=1,
            hovertemplate="%{x}<br>Avg: %{y:.1f}°C<extra></extra>",
        )
    )

    # Add min/max range as error bars
    if "min_temp_30d" in df.columns and "max_temp_30d" in df.columns:
        error_y = {
            "type": "data",
            "array": df["max_temp_30d"] - df["avg_temp_30d"],
            "arrayminus": df["avg_temp_30d"] - df["min_temp_30d"],
            "color": "#8899AA",
            "thickness": 1,
            "width": 3,
        }
        fig.data[0].error_y = error_y

    fig.update_layout(
        title=dict(
            text=title,
            font=dict(size=13, color="#F0EDE0", family="Inter, sans-serif"),
        ),
        **PLOTLY_TEMPLATE["layout"],
        hovermode="x",
        showlegend=False,
        bargap=0.4,
    )

    fig.update_xaxes(title_text="City")
    fig.update_yaxes(title_text="Temperature (°C)")

    st.plotly_chart(fig, use_container_width=True)


def render_30day_rolling_trend(
    df: Optional[pd.DataFrame] = None,
    title: str = "30-Day Rolling Average Temperature",
) -> None:
    """
    Render a multi-city temperature chart.

    When 7+ days of data are available, shows the 30-day rolling average
    with daily values as faint dotted lines underneath. With less data,
    falls back to showing daily average temperatures.

    Args:
        df: DataFrame from mart_temperature_trends.
        title: Chart title.
    """
    if df is None or df.empty:
        st.info("No temperature data available yet. Data collection has started — check back after more observations are gathered.")
        return

    has_rolling_data = df["rolling_30day_avg_temp"].notna().any()

    fig = go.Figure()

    for i, city in enumerate(df["city"].unique()):
        city_df = df[df["city"] == city].sort_values("date")
        color = CITY_COLORS[i % len(CITY_COLORS)]

        if has_rolling_data:
            # Show rolling average with daily faint dots underneath
            roll_df = city_df[city_df["rolling_30day_avg_temp"].notna()]
            if roll_df.empty:
                # No rolling data for this city yet — show daily temps
                fig.add_trace(
                    go.Scatter(
                        x=city_df["date"],
                        y=city_df["daily_avg_temp"],
                        mode="lines+markers",
                        name=f"{city} (daily)",
                        line=dict(color=color, width=1.5, dash="dot"),
                        marker=dict(size=4, color=color),
                        opacity=0.6,
                        hovertemplate=f"<b>{city}</b><br>%{{x}}<br>Daily: %{{y:.1f}}°C<extra></extra>",
                    )
                )
            else:
                fig.add_trace(
                    go.Scatter(
                        x=roll_df["date"],
                        y=roll_df["rolling_30day_avg_temp"],
                        mode="lines",
                        name=city,
                        line=dict(color=color, width=2),
                        hovertemplate=f"<b>{city}</b><br>%{{x}}<br>30d Avg: %{{y:.1f}}°C<extra></extra>",
                    )
                )
                # Daily avg as faint dotted line (underneath rolling)
                fig.add_trace(
                    go.Scatter(
                        x=roll_df["date"],
                        y=roll_df["daily_avg_temp"],
                        mode="lines",
                        name=f"{city} (daily)",
                        line=dict(color=color, width=1, dash="dot"),
                        opacity=0.3,
                        showlegend=False,
                        hovertemplate=f"<b>{city}</b><br>%{{x}}<br>Daily: %{{y:.1f}}°C<extra></extra>",
                    )
                )
        else:
            # Fall back to daily average temperatures
            fig.add_trace(
                go.Scatter(
                    x=city_df["date"],
                    y=city_df["daily_avg_temp"],
                    mode="lines+markers",
                    name=city,
                    line=dict(color=color, width=2),
                    marker=dict(size=5, color=color),
                    hovertemplate=f"<b>{city}</b><br>%{{x}}<br>Daily Avg: %{{y:.1f}}°C<extra></extra>",
                )
            )

    # If no traces were added, show an info message
    if len(fig.data) == 0:
        st.info("Collecting data for rolling averages — need at least 7 days of observations per city.")
        return

    fig.update_layout(
        title=dict(
            text=title,
            font=dict(size=13, color="#F0EDE0", family="Inter, sans-serif"),
        ),
        **PLOTLY_TEMPLATE["layout"],
        hovermode="x unified",
        showlegend=True,
    )

    fig.update_xaxes(title_text="Date")
    fig.update_yaxes(title_text="Temperature (°C)")

    st.plotly_chart(fig, use_container_width=True)
