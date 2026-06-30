"""
AtmosData Lakehouse — Streamlit Dashboard.

Entry point for the weather analytics dashboard.
Design language: "Raw Signal, Clean Layer" — Industrial precision meets atmospheric clarity.

Usage:
    streamlit run dashboard/app.py
"""

from __future__ import annotations

import logging
from typing import List, Optional

import pandas as pd
import streamlit as st

from config import CITIES

# Dashboard imports
from dashboard.components.kpi_cards import render_kpi_cards
from dashboard.components.temperature_chart import (
    render_7day_temperature_chart,
    render_city_comparison_bar,
    render_30day_rolling_trend,
)
from dashboard.components.humidity_heatmap import render_humidity_heatmap
from dashboard.components.wind_rose import render_wind_rose
from dashboard.components.extreme_events_table import render_extreme_events_table
from dashboard.utils.db import (
    get_available_cities,
    get_current_conditions,
    get_temperature_trends,
    get_extreme_events,
    get_city_comparison,
    get_humidity_data,
    get_precipitation_data,
    query_to_dataframe_with_elapsed,
    invalidate_cache,
)

logger = logging.getLogger(__name__)

# ── Page Configuration ───────────────────────────────────────────────────────

st.set_page_config(
    page_title="AtmosData Lakehouse",
    page_icon="🌡️",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ── Custom CSS ───────────────────────────────────────────────────────────────

st.markdown(
    """
<style>
    /* Base */
    .stApp {
        background-color: #0A0D12;
        color: #F0EDE0;
    }

    /* Sidebar */
    section[data-testid="stSidebar"] {
        background-color: #111720;
        border-right: 1px solid #1E2D3D;
    }
    section[data-testid="stSidebar"] .stMarkdown h3 {
        font-family: 'Inter', sans-serif;
        font-size: 11px;
        font-weight: 700;
        letter-spacing: 0.12em;
        text-transform: uppercase;
        color: #00C2E0;
        margin-bottom: 8px;
    }

    /* Metric cards */
    div[data-testid="stMetric"] {
        background: #111720;
        border: 1px solid #1E2D3D;
        border-radius: 6px;
        padding: 12px 16px;
    }
    div[data-testid="stMetric"] label {
        font-family: 'Inter', sans-serif !important;
        font-size: 11px !important;
        font-weight: 600 !important;
        letter-spacing: 0.12em !important;
        text-transform: uppercase !important;
        color: #8899AA !important;
    }
    div[data-testid="stMetric"] div[data-testid="stMetricValue"] {
        font-family: 'JetBrains Mono', monospace !important;
        font-size: 28px !important;
        font-weight: 600 !important;
        color: #00C2E0 !important;
        letter-spacing: -0.02em !important;
    }

    /* Tabs */
    .stTabs [data-baseweb="tab-list"] {
        background-color: #111720;
        border-bottom: 1px solid #1E2D3D;
        gap: 0;
    }
    .stTabs [data-baseweb="tab"] {
        font-family: 'Inter', sans-serif;
        font-size: 12px;
        font-weight: 500;
        letter-spacing: 0.06em;
        text-transform: uppercase;
        color: #8899AA;
        padding: 8px 24px;
        border-bottom: 2px solid transparent;
    }
    .stTabs [aria-selected="true"] {
        color: #00C2E0 !important;
        border-bottom-color: #00C2E0 !important;
    }

    /* Dataframe */
    .stDataFrame {
        background-color: #111720;
        border: 1px solid #1E2D3D;
        border-radius: 4px;
    }
    .stDataFrame thead tr th {
        font-family: 'Inter', sans-serif;
        font-size: 10px;
        font-weight: 600;
        letter-spacing: 0.08em;
        text-transform: uppercase;
        background-color: #161E2B;
        color: #8899AA;
        border-bottom: 1px solid #1E2D3D;
    }
    .stDataFrame tbody tr td {
        font-family: 'JetBrains Mono', monospace;
        font-size: 11px;
        color: #F0EDE0;
        border-bottom: 1px solid #161E2B;
    }

    /* Sidebar Widgets */
    .stSelectbox label, .stMultiSelect label {
        font-family: 'Inter', sans-serif !important;
        font-size: 10px !important;
        font-weight: 600 !important;
        letter-spacing: 0.08em !important;
        text-transform: uppercase !important;
        color: #8899AA !important;
    }
    div[data-baseweb="select"] {
        background-color: #161E2B;
        border: 1px solid #1E2D3D;
        border-radius: 4px;
    }

    /* Query input */
    .stTextArea textarea {
        background-color: #0A0D12;
        color: #00C2E0;
        font-family: 'JetBrains Mono', monospace;
        font-size: 13px;
        border: 1px solid #1E2D3D;
        border-radius: 4px;
    }

    /* Section headers */
    h1, h2, h3 {
        font-family: 'Inter', sans-serif !important;
        color: #F0EDE0 !important;
    }

    /* Info boxes */
    div[data-testid="stInfo"] {
        background-color: #111720;
        border: 1px solid #1E2D3D;
        border-radius: 4px;
        color: #8899AA;
    }
</style>
""",
    unsafe_allow_html=True,
)


# ── Sidebar ──────────────────────────────────────────────────────────────────

st.sidebar.markdown(
    """
    <div style="margin-bottom: 24px;">
        <span style="font-family: 'JetBrains Mono', monospace; font-size: 20px; font-weight: 700; color: #00C2E0;">
            ATMOSDATA
        </span>
        <br>
        <span style="font-family: 'Inter', sans-serif; font-size: 10px; font-weight: 500; letter-spacing: 0.12em; text-transform: uppercase; color: #8899AA;">
            Lakehouse Analytics
        </span>
    </div>
    """,
    unsafe_allow_html=True,
)

st.sidebar.markdown("### Controls")

# City selector
available_cities: List[str] = get_available_cities() or CITIES
selected_cities = st.sidebar.multiselect(
    "Cities",
    options=available_cities,
    default=available_cities[:3] if len(available_cities) >= 3 else available_cities,
    help="Select cities to display in charts and tables.",
)

# Refresh button
if st.sidebar.button("⟳ Refresh Data", use_container_width=True):
    invalidate_cache()
    st.rerun()

st.sidebar.markdown("---")
st.sidebar.markdown(
    """
    <div style="font-family: 'Inter', sans-serif; font-size: 10px; color: #667788; line-height: 1.6;">
        <strong style="color: #8899AA;">Data Sources:</strong><br>
        OpenWeatherMap API<br>
        DuckDB Warehouse<br><br>
        <strong style="color: #8899AA;">Architecture:</strong><br>
        Medallion (Bronze → Silver → Gold)<br>
        dbt Transformations<br><br>
        <em>Last refresh on load</em>
    </div>
    """,
    unsafe_allow_html=True,
)


# ── Main Dashboard ───────────────────────────────────────────────────────────

st.markdown(
    """
    <div style="margin-bottom: 8px;">
        <span style="font-family: 'JetBrains Mono', monospace; font-size: 32px; font-weight: 600; color: #F0EDE0; letter-spacing: -0.02em;">
            Weather Analytics
        </span>
        <span style="font-family: 'Inter', sans-serif; font-size: 11px; color: #667788; margin-left: 12px;">
            Live monitoring · Multi-city · Extreme event detection
        </span>
    </div>
    """,
    unsafe_allow_html=True,
)

# Create tabs
tab_overview, tab_trends, tab_extreme, tab_explorer = st.tabs(
    ["📊 Overview", "📈 Trends", "⚠️ Extreme Events", "🔍 Raw Explorer"]
)


# ═══════════════════════════════════════════════════════════════════════════════
# TAB 1 — Overview
# ═══════════════════════════════════════════════════════════════════════════════

with tab_overview:
    # KPI Cards
    current_df = get_current_conditions(selected_cities if selected_cities else None)
    render_kpi_cards(current_df)

    st.markdown("<br>", unsafe_allow_html=True)

    # 7-day temperature chart
    col1, col2 = st.columns([3, 2])

    with col1:
        trends_df = get_temperature_trends(selected_cities if selected_cities else None)
        if not trends_df.empty:
            # Filter to last 7 days
            trends_df["date"] = pd.to_datetime(trends_df["date"])
            last_7 = trends_df[trends_df["date"] >= pd.Timestamp.now() - pd.Timedelta(days=7)]
            render_7day_temperature_chart(last_7)
        else:
            st.info("Load data to see temperature trends.")

    with col2:
        comparison_df = get_city_comparison(selected_cities if selected_cities else None)
        render_city_comparison_bar(comparison_df)


# ═══════════════════════════════════════════════════════════════════════════════
# TAB 2 — Trends
# ═══════════════════════════════════════════════════════════════════════════════

with tab_trends:
    # 30-day rolling average
    trends_df = get_temperature_trends(selected_cities if selected_cities else None)
    render_30day_rolling_trend(trends_df)

    st.markdown("<br>", unsafe_allow_html=True)

    col1, col2 = st.columns(2)

    with col1:
        humidity_df = get_humidity_data(selected_cities if selected_cities else None)
        render_humidity_heatmap(humidity_df)

    with col2:
        precip_df = get_precipitation_data(selected_cities if selected_cities else None)
        if not precip_df.empty:
            import plotly.express as px

            fig = px.bar(
                precip_df,
                x="date",
                y="avg_precip",
                color="city",
                title="Precipitation Probability",
                labels={"avg_precip": "Precip. Prob.", "date": "Date", "city": "City"},
                color_discrete_sequence=["#00C2E0", "#FF9A3C", "#2ECC8A", "#7B61FF", "#E03E3E", "#F5A623"],
            )
            fig.update_layout(
                paper_bgcolor="#111720",
                plot_bgcolor="#0A0D12",
                font=dict(color="#F0EDE0", family="JetBrains Mono, monospace"),
                xaxis=dict(gridcolor="#1E2D3D"),
                yaxis=dict(gridcolor="#1E2D3D"),
                legend=dict(bgcolor="#111720", bordercolor="#1E2D3D"),
                title=dict(font=dict(size=13, family="Inter, sans-serif")),
            )
            st.plotly_chart(fig, use_container_width=True)

    # Wind rose (city selector)
    st.markdown("<br>", unsafe_allow_html=True)
    wind_city = st.selectbox(
        "Select city for wind rose",
        options=selected_cities if selected_cities else available_cities,
        key="wind_city_selector",
    )
    wind_df = get_current_conditions([wind_city])
    render_wind_rose(wind_df, city=wind_city)


# ═══════════════════════════════════════════════════════════════════════════════
# TAB 3 — Extreme Events
# ═══════════════════════════════════════════════════════════════════════════════

with tab_extreme:
    extreme_df = get_extreme_events(selected_cities if selected_cities else None)
    render_extreme_events_table(extreme_df)


# ═══════════════════════════════════════════════════════════════════════════════
# TAB 4 — Raw Explorer
# ═══════════════════════════════════════════════════════════════════════════════

with tab_explorer:
    st.markdown(
        """
        <div style="font-family: 'Inter', sans-serif; font-size: 11px; color: #8899AA; margin-bottom: 12px;">
            Execute raw SQL queries against the DuckDB warehouse.
            Results are cached for 5 minutes.
        </div>
        """,
        unsafe_allow_html=True,
    )

    # Query input
    default_query = "SELECT * FROM weather_daily_summary LIMIT 100"
    query = st.text_area(
        "SQL Query",
        value=default_query,
        height=100,
        help="Write a SQL query to execute against the DuckDB warehouse.",
    )

    col1, col2 = st.columns([1, 5])
    with col1:
        run_query_btn = st.button("▶ Execute", type="primary", use_container_width=True)
    with col2:
        show_tables_btn = st.button("Show Tables", use_container_width=True)

    if show_tables_btn:
        from warehouse.duckdb_engine import list_tables

        tables = list_tables()
        if tables:
            st.markdown(
                """
                <div style="font-family: 'Inter', sans-serif; font-size: 10px; color: #8899AA; letter-spacing: 0.08em; text-transform: uppercase; margin-bottom: 4px;">
                    Available Tables
                </div>
                """,
                unsafe_allow_html=True,
            )
            for t in tables:
                st.markdown(
                    f'<code style="color: #00C2E0;">{t}</code>',
                    unsafe_allow_html=True,
                )
        else:
            st.info("No tables found in the warehouse.")

    if run_query_btn and query.strip():
        try:
            df, elapsed = query_to_dataframe_with_elapsed(query.strip())
            if df is not None and not df.empty:
                st.markdown(
                    f"""
                    <div style="display: flex; justify-content: space-between; margin-top: 12px; margin-bottom: 4px;">
                        <span style="font-family: 'Inter', sans-serif; font-size: 10px; color: #8899AA;">
                            Rows: <strong style="color: #F0EDE0;">{len(df)}</strong>
                        </span>
                        <span style="font-family: 'JetBrains Mono', monospace; font-size: 10px; color: #00C2E0;">
                            {elapsed:.3f}s
                        </span>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
                st.dataframe(
                    df,
                    use_container_width=True,
                    height=min(500, 35 * len(df) + 40),
                )
            else:
                st.info("Query executed successfully but returned no results.")
        except Exception as exc:
            st.error(f"Query execution error: {exc}")
    elif run_query_btn:
        st.warning("Please enter a SQL query.")


# ── Footer ───────────────────────────────────────────────────────────────────

st.markdown("---")
st.markdown(
    """
    <div style="display: flex; justify-content: space-between; font-family: 'Inter', sans-serif; font-size: 10px; color: #667788;">
        <span>AtmosData Lakehouse · v1.0.0</span>
        <span>Bronze → Silver → Gold · DuckDB · dbt · Streamlit</span>
        <span>API: OpenWeatherMap</span>
    </div>
    """,
    unsafe_allow_html=True,
)
