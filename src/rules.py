"""
src/rules.py
Bộ luật cảnh báo thời tiết. Đánh giá dữ liệu theo giờ + theo ngày và trả về
danh sách cảnh báo đã sắp xếp theo mức độ.

Sửa so với bản cũ:
  - "12h/24h tới" tính từ GIỜ HIỆN TẠI (trước đây tính từ 00:00 hôm nay).
  - Luật lỗi được ghi log thay vì bị nuốt im lặng.
"""
import datetime as dt
import logging
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

log = logging.getLogger(__name__)


@dataclass
class AlertRule:
    code: str
    label: str
    description: str
    condition: Callable
    severity: str          # 'info' | 'warn' | 'critical'
    icon: str


DEFAULT_RULES: list[AlertRule] = [
    AlertRule(
        code="RAIN_SOON", label="Rain Expected Soon",
        description="Precipitation probability ≥ 60 % in next 12 h",
        condition=lambda h, d: any((x or 0) >= 60 for x in h.get("precip_prob_next_12h", [])),
        severity="warn", icon="🌧️",
    ),
    AlertRule(
        code="HEAVY_RAIN", label="Heavy Rain Alert",
        description="Accumulated rain ≥ 10 mm in next 24 h",
        condition=lambda h, d: sum(x or 0 for x in h.get("precip_next_24h", [])) >= 10,
        severity="critical", icon="⛈️",
    ),
    AlertRule(
        code="HEAT_WAVE", label="Heat Wave Warning",
        description="Maximum temperature ≥ 40 °C tomorrow",
        condition=lambda h, d: (d.get("tmax_c_tomorrow") or 0) >= 40,
        severity="critical", icon="🌡️",
    ),
    AlertRule(
        code="HIGH_TEMP", label="High Temperature",
        description="Maximum temperature ≥ 35 °C tomorrow",
        condition=lambda h, d: (d.get("tmax_c_tomorrow") or 0) >= 35,
        severity="warn", icon="☀️",
    ),
    AlertRule(
        code="COLD_WAVE", label="Cold Wave Warning",
        description="Minimum temperature ≤ 5 °C tomorrow",
        condition=lambda h, d: d.get("tmin_c_tomorrow") is not None and d["tmin_c_tomorrow"] <= 5,
        severity="warn", icon="🥶",
    ),
    AlertRule(
        code="WIND_HIGH", label="High Wind Alert",
        description="Wind gusts ≥ 15 m/s (54 km/h) within next 24 h",
        condition=lambda h, d: any((x or 0) >= 15 for x in h.get("gust_next_24h", [])),
        severity="warn", icon="💨",
    ),
    AlertRule(
        code="WIND_STORM", label="Storm Wind Warning",
        description="Wind gusts ≥ 25 m/s (90 km/h) within next 24 h",
        condition=lambda h, d: any((x or 0) >= 25 for x in h.get("gust_next_24h", [])),
        severity="critical", icon="🌪️",
    ),
    AlertRule(
        code="UV_HIGH", label="High UV Index",
        description="UV index ≥ 8 today — use sunscreen",
        condition=lambda h, d: (d.get("uv_max_today") or 0) >= 8,
        severity="warn", icon="🕶️",
    ),
    AlertRule(
        code="UV_EXTREME", label="Extreme UV Index",
        description="UV index ≥ 11 today — stay indoors at midday",
        condition=lambda h, d: (d.get("uv_max_today") or 0) >= 11,
        severity="critical", icon="🔆",
    ),
    AlertRule(
        code="HIGH_HUMIDITY", label="High Humidity",
        description="Relative humidity ≥ 85 % in next 12 h",
        condition=lambda h, d: any((x or 0) >= 85 for x in h.get("humidity_next_12h", [])),
        severity="info", icon="💧",
    ),
    AlertRule(
        code="LOW_VISIBILITY", label="Low Visibility",
        description="Visibility < 1 km (fog/mist) in next 12 h",
        condition=lambda h, d: any(x is not None and 0 < x < 1 for x in h.get("vis_next_12h", [])),
        severity="warn", icon="🌫️",
    ),
]

SEVERITY_ORDER = {"critical": 0, "warn": 1, "info": 2}
SEVERITY_RANK = {"info": 0, "warn": 1, "critical": 2}   # số lớn = nghiêm trọng hơn


def severity_at_least(severity: str, minimum: str) -> bool:
    """True nếu `severity` có mức >= `minimum`."""
    return SEVERITY_RANK.get(severity, 0) >= SEVERITY_RANK.get(minimum, 0)


def _parse_ts(value) -> dt.datetime | None:
    if value is None:
        return None
    if isinstance(value, dt.datetime):
        return value
    try:
        return dt.datetime.fromisoformat(str(value))
    except ValueError:
        return None


def _from_now(rows: list, now: dt.datetime | None, key: str = "ts") -> list:
    """Giữ các dòng có thời điểm >= giờ hiện tại (làm tròn xuống giờ).

    Nếu không có `now` hoặc dòng không có mốc thời gian thì giữ nguyên.
    """
    if now is None:
        return rows
    floor = now.replace(minute=0, second=0, microsecond=0)
    kept = []
    for r in rows:
        ts = _parse_ts(r.get(key))
        if ts is None or ts >= floor:
            kept.append(r)
    return kept


def evaluate(hourly_rows: list, daily_rows: list,
             now: dt.datetime | None = None) -> list[dict[str, Any]]:
    """
    hourly_rows: list dict (mỗi dòng có 'ts' nếu muốn lọc theo giờ hiện tại)
    daily_rows:  list dict theo ngày, phần tử 0 = hôm nay
    now: giờ địa phương hiện tại (naive). None = không lọc.
    """
    if not hourly_rows:
        return []

    upcoming = _from_now(hourly_rows, now)
    if not upcoming:
        return []

    ctx_h = {
        "precip_prob_next_12h": [r.get("precip_prob") for r in upcoming[:12]],
        "precip_next_24h":      [r.get("precip_mm") for r in upcoming[:24]],
        "gust_next_24h":        [r.get("wind_gust_ms") for r in upcoming[:24]],
        "humidity_next_12h":    [r.get("humidity") for r in upcoming[:12]],
        "vis_next_12h":         [r.get("visibility_km") for r in upcoming[:12]],
    }
    ctx_d = {
        "tmax_c_tomorrow": daily_rows[1].get("tmax_c") if len(daily_rows) > 1 else None,
        "tmin_c_tomorrow": daily_rows[1].get("tmin_c") if len(daily_rows) > 1 else None,
        "uv_max_today":    daily_rows[0].get("uv_max") if daily_rows else None,
    }

    fired = []
    for rule in DEFAULT_RULES:
        try:
            if rule.condition(ctx_h, ctx_d):
                fired.append({
                    "code": rule.code, "label": rule.label,
                    "description": rule.description,
                    "severity": rule.severity, "icon": rule.icon,
                })
        except Exception as exc:  # không nuốt lỗi âm thầm
            log.warning("Luật %s bị lỗi: %s", rule.code, exc)

    # Nếu có cả cảnh báo nặng và nhẹ cùng loại thì chỉ giữ mức nặng
    codes = {a["code"] for a in fired}
    superseded = {"WIND_HIGH": "WIND_STORM", "HIGH_TEMP": "HEAT_WAVE", "UV_HIGH": "UV_EXTREME"}
    fired = [a for a in fired if superseded.get(a["code"]) not in codes]

    fired.sort(key=lambda a: SEVERITY_ORDER.get(a["severity"], 9))
    return fired


def evaluate_from_raw(data: dict, loc_id: int = 0,
                      now: dt.datetime | None = None) -> list[dict[str, Any]]:
    """Đánh giá trực tiếp từ payload Open-Meteo / giả lập (không cần DB).

    now: giờ địa phương hiện tại của thành phố. Nếu bỏ trống, dùng giờ trong
    current_weather.time (đã theo múi giờ của thành phố); nếu cũng không có thì
    không lọc.
    """
    h = data.get("hourly", {})
    d = data.get("daily", {})
    n_h = len(h.get("time", []))
    n_d = len(d.get("time", []))

    def hget(key):
        return h.get(key) or [None] * n_h

    def dget(key):
        return d.get(key) or [None] * n_d

    if now is None:
        now = _parse_ts((data.get("current_weather") or {}).get("time"))

    hourly_rows = []
    for i in range(n_h):
        vis = hget("visibility")[i]
        hourly_rows.append({
            "ts":            h["time"][i],
            "precip_prob":   hget("precipitation_probability")[i],
            "precip_mm":     hget("precipitation")[i],
            "wind_gust_ms":  hget("wind_gusts_10m")[i],
            "humidity":      hget("relative_humidity_2m")[i],
            "visibility_km": None if vis is None else vis / 1000.0,
        })
    daily_rows = [
        {
            "tmax_c": dget("temperature_2m_max")[i],
            "tmin_c": dget("temperature_2m_min")[i],
            "uv_max": dget("uv_index_max")[i],
        }
        for i in range(n_d)
    ]
    return evaluate(hourly_rows, daily_rows, now=now)


if __name__ == "__main__":
    from src.ingest import generate_simulated_data
    for sc in ("normal", "storm", "heat", "cold"):
        alerts = evaluate_from_raw(generate_simulated_data(21.03, 105.85, scenario=sc, seed=1))
        print(f"[{sc}] {len(alerts)} cảnh báo: {[a['code'] for a in alerts]}")
