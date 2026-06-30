"""
AtmosData Dashboard — Formatting Utilities.

Helper functions for consistent number formatting, date formatting,
and severity badge rendering across the Streamlit UI.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, Optional


def format_temperature(temp_celsius: Optional[float], decimals: int = 1) -> str:
    """Format a temperature value with degree symbol."""
    if temp_celsius is None:
        return "—"
    return f"{temp_celsius:.{decimals}f}°C"


def format_percentage(value: Optional[float], decimals: int = 0) -> str:
    """Format a value as percentage."""
    if value is None:
        return "—"
    return f"{value:.{decimals}f}%"


def format_speed(speed_ms: Optional[float], decimals: int = 1) -> str:
    """Format wind speed in m/s or km/h."""
    if speed_ms is None:
        return "—"
    return f"{speed_ms:.{decimals}f} m/s"


def format_pressure(pressure_hpa: Optional[float]) -> str:
    """Format atmospheric pressure."""
    if pressure_hpa is None:
        return "—"
    return f"{pressure_hpa:.0f} hPa"


def format_aqi(aqi: Optional[int]) -> str:
    """Format Air Quality Index with a label."""
    if aqi is None:
        return "—"

    labels = {1: "Good", 2: "Fair", 3: "Moderate", 4: "Poor", 5: "Very Poor"}
    label = labels.get(aqi, "Unknown")
    return f"{aqi} — {label}"


def format_datetime(dt: Optional[Any]) -> str:
    """Format a datetime value for display."""
    if dt is None:
        return "—"
    if isinstance(dt, str):
        try:
            dt = datetime.fromisoformat(dt)
        except (ValueError, TypeError):
            return dt
    if isinstance(dt, datetime):
        return dt.strftime("%Y-%m-%d %H:%M UTC")
    return str(dt)


def format_date(dt: Optional[Any]) -> str:
    """Format a date value for display."""
    if dt is None:
        return "—"
    if isinstance(dt, str):
        return dt[:10]
    return str(dt)[:10]


def severity_color(severity: str) -> str:
    """Return a hex color for the given severity level."""
    colors = {
        "SEVERE": "#E03E3E",
        "MODERATE": "#F5A623",
        "WATCH": "#FFD700",
        "OBSERVE": "#8899AA",
    }
    return colors.get(severity.upper(), "#8899AA")


def severity_badge_html(severity: str) -> str:
    """Return an HTML badge snippet for severity display."""
    color = severity_color(severity)
    return (
        f'<span style="'
        f'background-color: {color}20;'
        f'color: {color};'
        f'padding: 2px 8px;'
        f'border-radius: 3px;'
        f'font-size: 11px;'
        f'font-weight: 600;'
        f'font-family: "JetBrains Mono", monospace;'
        f'border: 1px solid {color}40;'
        f'">{severity}</span>'
    )


def metric_delta(current: Optional[float], previous: Optional[float]) -> str:
    """Compute a delta indicator string."""
    if current is None or previous is None or previous == 0:
        return "—"
    delta = current - previous
    pct = (delta / abs(previous)) * 100
    direction = "↑" if delta > 0 else "↓" if delta < 0 else "→"
    return f"{direction} {abs(delta):.1f} ({abs(pct):.1f}%)"


def kpi_card_html(
    label: str,
    value: str,
    delta: str = "",
    color: str = "#00C2E0",
) -> str:
    """Generate HTML for a KPI card."""
    return f"""
    <div style="
        background: #111720;
        border: 1px solid #1E2D3D;
        border-radius: 6px;
        padding: 16px 20px;
        margin: 4px 0;
    ">
        <div style="
            font-family: 'Inter', sans-serif;
            font-size: 11px;
            font-weight: 600;
            letter-spacing: 0.12em;
            text-transform: uppercase;
            color: #8899AA;
        ">{label}</div>
        <div style="
            font-family: 'JetBrains Mono', monospace;
            font-size: 32px;
            font-weight: 600;
            color: {color};
            letter-spacing: -0.02em;
            margin: 4px 0;
        ">{value}</div>
        <div style="
            font-family: 'Inter', sans-serif;
            font-size: 11px;
            color: #667788;
        ">{delta}</div>
    </div>
    """
