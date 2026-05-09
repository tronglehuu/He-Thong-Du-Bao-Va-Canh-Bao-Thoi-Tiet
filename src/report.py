"""
src/report.py
Generate CSV + text weather forecast reports and save them to outputs/.
"""
import os
import csv
import datetime as dt
from typing import List, Dict, Any

OUTPUTS_DIR = os.path.join(os.path.dirname(__file__), "..", "outputs")
REPORTS_DIR = os.path.join(os.path.dirname(__file__), "..", "reports")

os.makedirs(OUTPUTS_DIR, exist_ok=True)
os.makedirs(REPORTS_DIR, exist_ok=True)


# ── CSV Report ────────────────────────────────────────────────────────────────
def save_hourly_csv(hourly_data: list, location_name: str) -> str:
    """Save hourly forecast to CSV. Returns file path."""
    stamp = dt.datetime.now().strftime("%Y%m%d_%H%M%S")
    safe_name = location_name.replace(",", "").replace(" ", "_")
    filename = f"{safe_name}_hourly_{stamp}.csv"
    path = os.path.join(OUTPUTS_DIR, filename)

    fieldnames = [
        "timestamp", "temp_c", "humidity_%", "precip_mm",
        "precip_prob_%", "wind_ms", "wind_gust_ms", "cloud_%",
        "uv_index", "pressure_hpa", "visibility_km"
    ]

    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for row in hourly_data[:48]:   # next 48 h
            writer.writerow({
                "timestamp":      row.get("ts") or row.get("time", ""),
                "temp_c":         row.get("temp_c") or row.get("temperature_2m", ""),
                "humidity_%":     row.get("humidity") or row.get("relative_humidity_2m", ""),
                "precip_mm":      row.get("precip_mm") or row.get("precipitation", ""),
                "precip_prob_%":  row.get("precip_prob") or row.get("precipitation_probability", ""),
                "wind_ms":        row.get("wind_ms") or row.get("wind_speed_10m", ""),
                "wind_gust_ms":   row.get("wind_gust_ms") or row.get("wind_gusts_10m", ""),
                "cloud_%":        row.get("cloud_pct") or row.get("cloud_cover", ""),
                "uv_index":       row.get("uv") or row.get("uv_index", ""),
                "pressure_hpa":   row.get("pressure_hpa") or row.get("pressure_msl", ""),
                "visibility_km":  row.get("visibility_km") or
                                  ((row.get("visibility", 0) or 0) / 1000.0),
            })
    return path


def save_daily_csv(daily_data: list, location_name: str) -> str:
    """Save 7-day forecast to CSV. Returns file path."""
    stamp = dt.datetime.now().strftime("%Y%m%d_%H%M%S")
    safe_name = location_name.replace(",", "").replace(" ", "_")
    filename = f"{safe_name}_daily_{stamp}.csv"
    path = os.path.join(OUTPUTS_DIR, filename)

    fieldnames = [
        "date", "tmax_c", "tmin_c", "rain_mm",
        "rain_prob_%", "wind_max_ms", "uv_max", "sunrise", "sunset"
    ]

    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for row in daily_data:
            writer.writerow({
                "date":        row.get("date") or row.get("time", ""),
                "tmax_c":      row.get("tmax_c") or row.get("temperature_2m_max", ""),
                "tmin_c":      row.get("tmin_c") or row.get("temperature_2m_min", ""),
                "rain_mm":     row.get("rain_mm") or row.get("precipitation_sum", ""),
                "rain_prob_%": row.get("rain_prob") or row.get("precipitation_probability_max", ""),
                "wind_max_ms": row.get("wind_max_ms") or row.get("wind_speed_10m_max", ""),
                "uv_max":      row.get("uv_max") or row.get("uv_index_max", ""),
                "sunrise":     row.get("sunrise", ""),
                "sunset":      row.get("sunset", ""),
            })
    return path


# ── Text / Markdown Report ─────────────────────────────────────────────────────
def save_text_report(
    location_name: str,
    current: dict,
    daily_data: list,
    alerts: List[Dict[str, Any]],
) -> str:
    """Save a human-readable markdown report. Returns file path."""
    stamp = dt.datetime.now().strftime("%Y%m%d_%H%M%S")
    safe_name = location_name.replace(",", "").replace(" ", "_")
    filename = f"{safe_name}_report_{stamp}.md"
    path = os.path.join(REPORTS_DIR, filename)

    lines = [
        f"# Weather Report — {location_name}",
        f"_Generated: {dt.datetime.now().strftime('%Y-%m-%d %H:%M')} UTC_\n",
        "---",
        "## Current Conditions",
        f"- 🌡️  Temperature : **{current.get('temperature', 'N/A')} °C**",
        f"- 💨  Wind Speed  : **{current.get('windspeed', 'N/A')} km/h**",
        f"- 🕐  Time        : {current.get('time', 'N/A')}",
        "",
        "---",
        "## 7-Day Forecast",
        "",
        "| Date | Max °C | Min °C | Rain mm | Rain% | Wind m/s | UV |",
        "|------|--------|--------|---------|-------|----------|----|",
    ]

    for row in daily_data:
        date      = row.get("date") or row.get("time", "N/A")
        tmax      = row.get("tmax_c") or row.get("temperature_2m_max", "N/A")
        tmin      = row.get("tmin_c") or row.get("temperature_2m_min", "N/A")
        rain      = row.get("rain_mm") or row.get("precipitation_sum", "N/A")
        rain_prob = row.get("rain_prob") or row.get("precipitation_probability_max", "N/A")
        wind      = row.get("wind_max_ms") or row.get("wind_speed_10m_max", "N/A")
        uv        = row.get("uv_max") or row.get("uv_index_max", "N/A")
        lines.append(f"| {date} | {tmax} | {tmin} | {rain} | {rain_prob} | {wind} | {uv} |")

    lines += ["", "---", "## Active Alerts", ""]

    if alerts:
        for a in alerts:
            sev_badge = {"critical": "🔴", "warn": "🟡", "info": "🔵"}.get(a["severity"], "⚪")
            lines.append(f"- {a['icon']} **{a['label']}** {sev_badge} `{a['severity'].upper()}`")
            lines.append(f"  _{a['description']}_")
    else:
        lines.append("✅ No active weather alerts.")

    lines += [
        "",
        "---",
        "_Report generated by Weather Forecast & Alert Application_",
    ]

    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))

    return path


if __name__ == "__main__":
    print("Report module ready.")
