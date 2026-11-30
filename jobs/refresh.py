"""
jobs/refresh.py
Làm mới dữ liệu cho mọi thành phố, gửi cảnh báo email và bản tin hằng ngày.

Cách dùng:
    python -m jobs.refresh                    # lấy dữ liệu thật (Open-Meteo)
    python -m jobs.refresh --simulate         # giả lập, không cần mạng
    python -m jobs.refresh --alerts           # lấy dữ liệu + gửi email cảnh báo
    python -m jobs.refresh --alerts --dry-run # chỉ in email, không gửi
    python -m jobs.refresh --simulate --scenario storm --alerts   # ép kịch bản để demo
"""
import argparse
import logging
import os
import sqlite3
import sys
from typing import Any

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from dotenv import load_dotenv

load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))

from db.init_db import DB_PATH, init_db
from notify.alert import dispatch_if_new, send_digests
from src.ingest import SCENARIOS, fetch_and_store, purge_old_raw
from src.rules import evaluate_from_raw

log = logging.getLogger(__name__)


def get_locations(db: str) -> list:
    con = sqlite3.connect(db)
    rows = con.execute("SELECT id, name, lat, lon, tz FROM locations ORDER BY id").fetchall()
    con.close()
    return rows


def _daily_rows(data: dict) -> list:
    d = data.get("daily", {})
    n = len(d.get("time", []))

    def g(key):
        return d.get(key) or [None] * n

    return [
        {
            "date": d["time"][i],
            "tmax_c": g("temperature_2m_max")[i],
            "tmin_c": g("temperature_2m_min")[i],
            "rain_mm": g("precipitation_sum")[i],
            "rain_prob": g("precipitation_probability_max")[i],
            "uv_max": g("uv_index_max")[i],
        }
        for i in range(n)
    ]


def refresh_all(simulate: bool = False, dispatch_alerts: bool = False,
                dry_run: bool = False, scenario: str = "normal") -> dict[int, dict]:
    """Làm mới mọi thành phố. Trả về {location_id: data} để dùng cho bản tin."""
    init_db()
    locations = get_locations(DB_PATH)
    print(f"[Refresh] {len(locations)} thành phố.")
    results: dict[int, dict] = {}

    for loc_id, name, lat, lon, tz in locations:
        print(f"  -> {name} (lat={lat}, lon={lon})", end=" ... ")
        try:
            data = fetch_and_store(
                loc_id=loc_id, lat=lat, lon=lon, tz=tz,
                simulate=simulate, db=DB_PATH, scenario=scenario,
            )
            results[loc_id] = data
            tag = "giả lập" if data.get("_simulated") else "dữ liệu thật"
            print(f"OK ({tag})")

            if dispatch_alerts:
                alerts = evaluate_from_raw(data, loc_id)
                if not alerts:
                    print("     Không có cảnh báo.")
                    continue
                sent = dispatch_if_new(
                    loc_id, name, alerts,
                    current=data.get("current_weather"),
                    daily_rows=_daily_rows(data),
                    dry_run=dry_run,
                )
                print(f"     {len(alerts)} cảnh báo; email gửi tới: {sent or 'không ai (đã gửi gần đây / chưa đăng ký)'}")
        except Exception as e:
            print(f"LỖI: {e}")
            log.exception("Lỗi khi xử lý %s", name)

    removed = purge_old_raw(DB_PATH, keep_days=7)
    if removed:
        print(f"[Refresh] Đã dọn {removed} bản ghi weather_raw cũ.")
    print("[Refresh] Xong.")
    return results


def build_section(loc_id: int, simulate: bool = False,
                  cache: dict[int, dict] | None = None,
                  scenario: str = "normal") -> dict[str, Any] | None:
    """Dữ liệu cho một mục trong bản tin hằng ngày."""
    con = sqlite3.connect(DB_PATH)
    row = con.execute("SELECT id, name, lat, lon, tz FROM locations WHERE id=?", (loc_id,)).fetchone()
    con.close()
    if not row:
        return None
    _id, name, lat, lon, tz = row
    data = (cache or {}).get(loc_id)
    if data is None:
        try:
            data = fetch_and_store(_id, lat, lon, tz, simulate=simulate, db=DB_PATH, scenario=scenario)
        except Exception as e:
            log.error("Không lấy được dữ liệu cho %s: %s", name, e)
            return None
    return {
        "location_name": name,
        "current": data.get("current_weather"),
        "daily_rows": _daily_rows(data),
        "alerts": evaluate_from_raw(data, loc_id),
    }


def run_digest(simulate: bool = False, dry_run: bool = False, only_to: str | None = None,
               force: bool = False, scenario: str = "normal"):
    init_db()
    cache: dict[int, dict] = {}
    result = send_digests(
        lambda lid: build_section(lid, simulate=simulate, cache=cache, scenario=scenario),
        only_to=only_to, dry_run=dry_run, force=force,
    )
    if not result:
        print("[Digest] Không có ai đăng ký bản tin (hoặc email đang tắt / thiếu cấu hình).")
    for who, status in result.items():
        print(f"[Digest] {who}: {status}")
    return result


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    parser = argparse.ArgumentParser(description="Làm mới dữ liệu thời tiết")
    parser.add_argument("--simulate", action="store_true", help="Dùng dữ liệu giả lập")
    parser.add_argument("--scenario", choices=SCENARIOS, default="normal",
                        help="Kịch bản giả lập (chỉ có tác dụng với --simulate)")
    parser.add_argument("--alerts", action="store_true", help="Đánh giá và gửi email cảnh báo")
    parser.add_argument("--dry-run", action="store_true", help="Chỉ in email, không gửi")
    args = parser.parse_args()
    refresh_all(simulate=args.simulate, dispatch_alerts=args.alerts,
                dry_run=args.dry_run, scenario=args.scenario)
