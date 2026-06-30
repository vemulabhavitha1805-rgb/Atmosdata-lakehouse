"""
AtmosData Dashboard — Extreme Events Table Component.

Renders a filterable, severity-color-coded table of extreme weather events
using Streamlit's dataframe with custom styling.
"""

from __future__ import annotations

from typing import List, Optional

import pandas as pd
import streamlit as st

from dashboard.utils.formatters import (
    format_temperature,
    format_speed,
    format_percentage,
    format_datetime,
    severity_badge_html,
    severity_color,
)


def _style_severity_row(row: pd.Series) -> List[str]:
    """Apply styling to a row based on severity."""
    severity = row.get("severity", "")
    color = severity_color(severity)
    bg = f"{color}15"  # 15% opacity background
    return [f"background-color: {bg}; color: #F0EDE0"] * len(row)


def render_extreme_events_table(
    df: Optional[pd.DataFrame] = None,
    show_filter: bool = True,
) -> None:
    """
    Render a filterable extreme events table.

    Args:
        df: DataFrame with extreme events data.
        show_filter: Whether to show severity/city filter controls.
    """
    if df is None or df.empty:
        st.info("No extreme weather events recorded.")
        return

    # Filters
    if show_filter:
        col1, col2, _ = st.columns([2, 2, 6])

        with col1:
            severity_filter = st.multiselect(
                "Severity",
                options=["SEVERE", "MODERATE", "WATCH", "OBSERVE"],
                default=["SEVERE", "MODERATE"],
                key="extreme_severity_filter",
            )

        with col2:
            if "city" in df.columns:
                cities = sorted(df["city"].unique())
                city_filter = st.multiselect(
                    "City",
                    options=cities,
                    default=[],
                    key="extreme_city_filter",
                )
            else:
                city_filter = []

        # Apply filters
        if severity_filter:
            df = df[df["severity"].isin(severity_filter)]
        if city_filter:
            df = df[df["city"].isin(city_filter)]

    if df.empty:
        st.info("No events match the selected filters.")
        return

    # Prepare display columns
    display_cols = {
        "city": "City",
        "observed_at": "Timestamp",
        "condition": "Condition",
        "severity": "Severity",
        "temp_celsius": "Temp (°C)",
        "wind_speed_ms": "Wind (m/s)",
        "humidity_pct": "Humidity (%)",
    }

    available_cols = {k: v for k, v in display_cols.items() if k in df.columns}
    display_df = df[list(available_cols.keys())].copy()

    # Rename for display
    display_df.columns = list(available_cols.values())

    # Format values
    if "Temp (°C)" in display_df.columns:
        display_df["Temp (°C)"] = display_df["Temp (°C)"].apply(
            lambda x: format_temperature(x) if pd.notna(x) else "—"
        )
    if "Wind (m/s)" in display_df.columns:
        display_df["Wind (m/s)"] = display_df["Wind (m/s)"].apply(
            lambda x: format_speed(x) if pd.notna(x) else "—"
        )
    if "Humidity (%)" in display_df.columns:
        display_df["Humidity (%)"] = display_df["Humidity (%)"].apply(
            lambda x: format_percentage(x) if pd.notna(x) else "—"
        )
    if "Timestamp" in display_df.columns:
        display_df["Timestamp"] = display_df["Timestamp"].apply(format_datetime)

    # Render severity badges as HTML
    if "severity" in df.columns:
        display_df.insert(
            display_df.columns.get_loc("Severity") if "Severity" in display_df.columns else 0,
            " ",
            df["severity"].apply(severity_badge_html),
        )
        display_df = display_df.drop(columns=["Severity"], errors="ignore")

    # Count by severity
    sev_counts = df["severity"].value_counts()

    # Summary metrics
    c1, c2, c3, c4 = st.columns(4)
    with c1:
        st.metric("Total Events", len(df))
    for i, sev in enumerate(["SEVERE", "MODERATE", "WATCH", "OBSERVE"]):
        cols = [c1, c2, c3, c4]
        with cols[i]:
            count = sev_counts.get(sev, 0)
            color = severity_color(sev)
            st.markdown(
                f'<span style="color: {color}; font-family: monospace;">'
                f"● {sev}: {count}</span>",
                unsafe_allow_html=True,
            )

    # Render table
    st.dataframe(
        display_df,
        use_container_width=True,
        hide_index=True,
        height=min(400, 35 * len(display_df) + 40),
        column_config={
            " ": st.column_config.Column(width="small"),
        },
    )
