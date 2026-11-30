"""
src/report.py
Tạo báo cáo CSV + Markdown. Có hai kiểu dùng:
  - save_*  : ghi file vào outputs/ và reports/ (dùng cho CLI)
  - *_bytes : tạo nội dung trong bộ nhớ (dùng cho nút tải của dashboard,
              không ghi file mỗi lần Streamlit render lại)

Sửa so với bản cũ: dùng first_not_none() thay vì `a or b`, nên giá trị 0
(0 °C, 0 mm mưa...) không còn bị thay bằng chuỗi rỗng.
"""
import csv
import datetime as dt
import io
import os
from typing import Any

OUTPUTS_DIR = os.path.join(os.path.dirname(__file__), "..", "outputs")
REPORTS_DIR = os.path.join(os.path.dirname(__file__), "..", "reports")


def first_not_none(row: dict, *keys, default=""):
    """Trả về giá trị đầu tiên khác None trong các key (giữ nguyên số 0)."""
    for k in keys:
        v = row.get(k)
        if v is not None:
            return v
    return default


def _safe_name(location_name: str) -> str:
    keep = [c if c.isalnum() else "_" for c in location_name]
    return "".join(keep).strip("_") or "location"


def _stamp() -> str:
    return dt.datetime.now().strftime("%Y%m%d_%H%M%S")


# ── CSV (trong bộ nhớ) ─────────────────────────────────────────────────────────
HOURLY_FIELDS = [
    "timestamp", "temp_c", "humidity_%", "precip_mm", "precip_prob_%",
    "wind_ms", "wind_gust_ms", "cloud_%", "uv_index", "pressure_hpa",
    "visibility_km",
]
DAILY_FIELDS = [
    "date", "tmax_c", "tmin_c", "rain_mm", "rain_prob_%",
    "wind_max_ms", "uv_max", "sunrise", "sunset",
]


def _hourly_row(row: dict) -> dict:
    vis = first_not_none(row, "visibility_km", default=None)
    if vis is None:
        raw = row.get("visibility")
        vis = "" if raw is None else raw / 1000.0
    return {
        "timestamp":     first_not_none(row, "ts", "time"),
        "temp_c":        first_not_none(row, "temp_c", "temperature_2m"),
        "humidity_%":    first_not_none(row, "humidity", "relative_humidity_2m"),
        "precip_mm":     first_not_none(row, "precip_mm", "precipitation"),
        "precip_prob_%": first_not_none(row, "precip_prob", "precipitation_probability"),
        "wind_ms":       first_not_none(row, "wind_ms", "wind_speed_10m"),
        "wind_gust_ms":  first_not_none(row, "wind_gust_ms", "wind_gusts_10m"),
        "cloud_%":       first_not_none(row, "cloud_pct", "cloud_cover"),
        "uv_index":      first_not_none(row, "uv", "uv_index"),
        "pressure_hpa":  first_not_none(row, "pressure_hpa", "pressure_msl"),
        "visibility_km": vis,
    }


def _daily_row(row: dict) -> dict:
    return {
        "date":        first_not_none(row, "date", "time"),
        "tmax_c":      first_not_none(row, "tmax_c", "temperature_2m_max"),
        "tmin_c":      first_not_none(row, "tmin_c", "temperature_2m_min"),
        "rain_mm":     first_not_none(row, "rain_mm", "precipitation_sum"),
        "rain_prob_%": first_not_none(row, "rain_prob", "precipitation_probability_max"),
        "wind_max_ms": first_not_none(row, "wind_max_ms", "wind_speed_10m_max"),
        "uv_max":      first_not_none(row, "uv_max", "uv_index_max"),
        "sunrise":     first_not_none(row, "sunrise"),
        "sunset":      first_not_none(row, "sunset"),
    }


def _csv_bytes(fieldnames: list, rows: list) -> bytes:
    buf = io.StringIO(newline="")
    writer = csv.DictWriter(buf, fieldnames=fieldnames)
    writer.writeheader()
    writer.writerows(rows)
    # utf-8-sig để Excel mở đúng tiếng Việt
    return buf.getvalue().encode("utf-8-sig")


def hourly_csv_bytes(hourly_data: list, hours: int = 48) -> bytes:
    return _csv_bytes(HOURLY_FIELDS, [_hourly_row(r) for r in hourly_data[:hours]])


def daily_csv_bytes(daily_data: list) -> bytes:
    return _csv_bytes(DAILY_FIELDS, [_daily_row(r) for r in daily_data])


# ── Markdown (trong bộ nhớ) ────────────────────────────────────────────────────
def text_report_str(location_name: str, current: dict,
                    daily_data: list, alerts: list[dict[str, Any]]) -> str:
    lines = [
        f"# Weather Report — {location_name}",
        f"_Generated: {dt.datetime.now().strftime('%Y-%m-%d %H:%M')}_\n",
        "---",
        "## Current Conditions",
        f"- 🌡️  Temperature : **{current.get('temperature', 'N/A')} °C**",
        f"- 💨  Wind Speed  : **{current.get('windspeed', 'N/A')} m/s**",
        f"- 🕐  Time        : {current.get('time', 'N/A')}",
        "",
        "---",
        "## 7-Day Forecast",
        "",
        "| Date | Max °C | Min °C | Rain mm | Rain% | Wind m/s | UV |",
        "|------|--------|--------|---------|-------|----------|----|",
    ]
    for row in daily_data:
        r = _daily_row(row)
        date = str(r["date"])[:10]
        lines.append(
            f"| {date} | {r['tmax_c']} | {r['tmin_c']} | {r['rain_mm']} | "
            f"{r['rain_prob_%']} | {r['wind_max_ms']} | {r['uv_max']} |"
        )

    lines += ["", "---", "## Active Alerts", ""]
    if alerts:
        for a in alerts:
            badge = {"critical": "🔴", "warn": "🟡", "info": "🔵"}.get(a["severity"], "⚪")
            lines.append(f"- {a['icon']} **{a['label']}** {badge} `{a['severity'].upper()}`")
            lines.append(f"  _{a['description']}_")
    else:
        lines.append("✅ No active weather alerts.")

    lines += ["", "---", "_Report generated by Weather Forecast & Alert Application_"]
    return "\n".join(lines)


# ── Ghi file (CLI) ─────────────────────────────────────────────────────────────
def _write(directory: str, filename: str, data: bytes) -> str:
    os.makedirs(directory, exist_ok=True)
    path = os.path.join(directory, filename)
    with open(path, "wb") as f:
        f.write(data)
    return path


def save_hourly_csv(hourly_data: list, location_name: str) -> str:
    name = f"{_safe_name(location_name)}_hourly_{_stamp()}.csv"
    return _write(OUTPUTS_DIR, name, hourly_csv_bytes(hourly_data))


def save_daily_csv(daily_data: list, location_name: str) -> str:
    name = f"{_safe_name(location_name)}_daily_{_stamp()}.csv"
    return _write(OUTPUTS_DIR, name, daily_csv_bytes(daily_data))


def save_text_report(location_name: str, current: dict, daily_data: list,
                     alerts: list[dict[str, Any]]) -> str:
    name = f"{_safe_name(location_name)}_report_{_stamp()}.md"
    text = text_report_str(location_name, current, daily_data, alerts)
    return _write(REPORTS_DIR, name, text.encode("utf-8"))


if __name__ == "__main__":
    print("Report module ready.")
