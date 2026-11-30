"""Unit test cho report: giá trị 0 phải được giữ nguyên."""
import csv
import io
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from src.report import (
    daily_csv_bytes,
    first_not_none,
    hourly_csv_bytes,
    text_report_str,
)


def parse(data: bytes):
    return list(csv.DictReader(io.StringIO(data.decode("utf-8-sig"))))


def test_first_not_none_keeps_zero():
    assert first_not_none({"a": 0, "b": 5}, "a", "b") == 0
    assert first_not_none({"a": None, "b": 5}, "a", "b") == 5
    assert first_not_none({}, "a", default="-") == "-"


def test_hourly_csv_keeps_zero_values():
    rows = parse(hourly_csv_bytes([{"ts": "2026-11-28T00:00", "temp_c": 0, "precip_mm": 0,
                                    "humidity": 0, "precip_prob": 0, "wind_ms": 0}]))
    assert rows[0]["temp_c"] == "0"
    assert rows[0]["precip_mm"] == "0"
    assert rows[0]["humidity_%"] == "0"
    assert rows[0]["wind_ms"] == "0"


def test_hourly_csv_limits_to_48_rows():
    data = [{"ts": f"t{i}", "temp_c": i} for i in range(100)]
    assert len(parse(hourly_csv_bytes(data))) == 48


def test_visibility_converted_from_metres():
    rows = parse(hourly_csv_bytes([{"ts": "x", "visibility": 5000}]))
    assert float(rows[0]["visibility_km"]) == 5.0


def test_daily_csv_keeps_zero_rain():
    rows = parse(daily_csv_bytes([{"date": "2026-11-28", "tmax_c": 0, "tmin_c": 0, "rain_mm": 0}]))
    assert rows[0]["rain_mm"] == "0" and rows[0]["tmax_c"] == "0"


def test_csv_opens_in_excel_with_vietnamese():
    raw = hourly_csv_bytes([{"ts": "x"}])
    assert raw.startswith(b"\xef\xbb\xbf")        # BOM utf-8


def test_markdown_report_contains_alerts_and_zero():
    md = text_report_str("Hà Nội", {"temperature": 0, "windspeed": 0},
                         [{"date": "2026-11-28", "tmax_c": 0, "rain_mm": 0}],
                         [{"icon": "X", "label": "Mưa", "severity": "warn", "description": "d"}])
    assert "Hà Nội" in md and "Mưa" in md and "| 2026-11-28 | 0 |" in md
