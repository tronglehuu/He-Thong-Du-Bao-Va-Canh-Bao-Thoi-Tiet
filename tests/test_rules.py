"""Unit test cho bộ luật cảnh báo."""
import datetime as dt
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from src.ingest import generate_simulated_data
from src.rules import evaluate, evaluate_from_raw, severity_at_least


def hourly(n=48, start=dt.datetime(2026, 11, 28, 0, 0), **over):
    rows = []
    for i in range(n):
        row = {"ts": (start + dt.timedelta(hours=i)).strftime("%Y-%m-%dT%H:00"),
               "precip_prob": 0, "precip_mm": 0, "wind_gust_ms": 3,
               "humidity": 60, "visibility_km": 20}
        row.update({k: (v(i) if callable(v) else v) for k, v in over.items()})
        rows.append(row)
    return rows


def daily(tmax=30, tmin=22, uv=5):
    return [{"tmax_c": tmax, "tmin_c": tmin, "uv_max": uv}] * 3


def codes(alerts):
    return {a["code"] for a in alerts}


def test_no_alerts_in_calm_weather():
    assert evaluate(hourly(), daily()) == []


def test_empty_input():
    assert evaluate([], daily()) == []


def test_rain_soon():
    rows = hourly(precip_prob=lambda i: 80 if i == 5 else 0)
    assert "RAIN_SOON" in codes(evaluate(rows, daily()))


def test_heavy_rain_sums_24h():
    rows = hourly(precip_mm=0.5)          # 24 giờ x 0.5 = 12 mm
    assert "HEAVY_RAIN" in codes(evaluate(rows, daily()))


def test_wind_unit_is_ms_not_kmh():
    # 15 km/h = 4.2 m/s: KHÔNG được báo gió mạnh
    assert "WIND_HIGH" not in codes(evaluate(hourly(wind_gust_ms=4.2), daily()))
    assert "WIND_HIGH" in codes(evaluate(hourly(wind_gust_ms=16), daily()))


def test_storm_replaces_high_wind():
    c = codes(evaluate(hourly(wind_gust_ms=26), daily()))
    assert "WIND_STORM" in c and "WIND_HIGH" not in c


def test_heat_and_cold_use_tomorrow():
    assert "HEAT_WAVE" in codes(evaluate(hourly(), daily(tmax=41)))
    c = codes(evaluate(hourly(), daily(tmax=36)))
    assert "HIGH_TEMP" in c and "HEAT_WAVE" not in c
    assert "COLD_WAVE" in codes(evaluate(hourly(), daily(tmin=4)))


def test_cold_wave_boundary_and_missing_data():
    assert "COLD_WAVE" in codes(evaluate(hourly(), daily(tmin=5)))       # = 5 được tính
    assert "COLD_WAVE" not in codes(evaluate(hourly(), daily(tmin=5.1)))
    rows = [{"tmax_c": None, "tmin_c": None, "uv_max": None}] * 3
    assert evaluate(hourly(), rows) == []                                   # thiếu dữ liệu: không lỗi


def test_uv_levels():
    assert "UV_HIGH" in codes(evaluate(hourly(), daily(uv=8)))
    c = codes(evaluate(hourly(), daily(uv=11)))
    assert "UV_EXTREME" in c and "UV_HIGH" not in c


def test_low_visibility_ignores_missing():
    assert "LOW_VISIBILITY" in codes(evaluate(hourly(visibility_km=0.5), daily()))
    assert "LOW_VISIBILITY" not in codes(evaluate(hourly(visibility_km=None), daily()))


def test_window_starts_from_now_not_midnight():
    # Mưa chỉ xảy ra lúc 03:00. Lúc 10:00 đã qua rồi nên không được báo.
    rows = hourly(precip_prob=lambda i: 90 if i == 3 else 0)
    assert "RAIN_SOON" in codes(evaluate(rows, daily(), now=dt.datetime(2026, 11, 28, 1, 30)))
    assert "RAIN_SOON" not in codes(evaluate(rows, daily(), now=dt.datetime(2026, 11, 28, 10, 0)))


def test_window_is_12h_for_rain_probability():
    rows = hourly(precip_prob=lambda i: 90 if i == 14 else 0)    # giờ thứ 14: ngoài 12h đầu
    assert "RAIN_SOON" not in codes(evaluate(rows, daily(), now=dt.datetime(2026, 11, 28, 0, 0)))


def test_results_sorted_critical_first():
    alerts = evaluate(hourly(wind_gust_ms=30, humidity=90, precip_prob=80), daily(uv=12))
    order = {"critical": 0, "warn": 1, "info": 2}
    ranks = [order[a["severity"]] for a in alerts]
    assert ranks == sorted(ranks)


def test_severity_at_least():
    assert severity_at_least("critical", "warn")
    assert severity_at_least("warn", "warn")
    assert not severity_at_least("info", "warn")


def test_simulation_scenarios():
    storm = codes(evaluate_from_raw(generate_simulated_data(21, 105, scenario="storm", seed=3)))
    assert storm & {"HEAVY_RAIN", "WIND_STORM"}
    heat = codes(evaluate_from_raw(generate_simulated_data(21, 105, scenario="heat", seed=3)))
    assert heat & {"HEAT_WAVE", "HIGH_TEMP", "UV_EXTREME"}
    cold = codes(evaluate_from_raw(generate_simulated_data(21, 105, scenario="cold", seed=3)))
    assert "COLD_WAVE" in cold


def test_normal_scenario_is_mostly_quiet():
    quiet = sum(1 for s in range(60)
                if not evaluate_from_raw(generate_simulated_data(21, 105, scenario="normal", seed=s)))
    assert quiet >= 40      # trước đây gần như luôn báo động
