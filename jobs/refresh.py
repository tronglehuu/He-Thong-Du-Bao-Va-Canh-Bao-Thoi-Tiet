"""
jobs/refresh.py
Scheduled refresh job — fetches weather for all saved locations and
upserts into DB. Run manually or schedule with cron / APScheduler.

Usage:
    python jobs/refresh.py               # real API (Open-Meteo)
    python jobs/refresh.py --simulate    # offline simulation mode
    python jobs/refresh.py --alerts      # fetch + dispatch alerts
"""
import sys
import os
import sqlite3
import argparse

# Allow imports from project root
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from db.init_db import init_db, DB_PATH
from src.ingest import fetch_and_store
from src.rules import evaluate_from_raw
from notify.alert import dispatch_if_new


def get_locations(db: str) -> list:
    con = sqlite3.connect(db)
    rows = con.execute("SELECT id, name, lat, lon, tz FROM locations").fetchall()
    con.close()
    return rows


def refresh_all(simulate: bool = False, dispatch_alerts: bool = False):
    init_db()
    locations = get_locations(DB_PATH)
    print(f"[Refresh] {len(locations)} location(s) found.")

    for loc_id, name, lat, lon, tz in locations:
        print(f"  → {name} (lat={lat}, lon={lon})", end=" ... ")
        try:
            data = fetch_and_store(
                loc_id=loc_id, lat=lat, lon=lon, tz=tz,
                simulate=simulate, db=DB_PATH
            )
            print("✓")

            if dispatch_alerts:
                alerts = evaluate_from_raw(data, loc_id)
                if alerts:
                    dispatched = dispatch_if_new(loc_id, name, alerts)
                    print(f"     Alerts dispatched: {dispatched or 'none (debounced)'}")
                else:
                    print("     No alerts.")
        except Exception as e:
            print(f"✗ ERROR: {e}")

    print("[Refresh] Done.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Weather data refresh job")
    parser.add_argument("--simulate", action="store_true",
                        help="Use simulated data (no real API call)")
    parser.add_argument("--alerts", action="store_true",
                        help="Evaluate and dispatch alerts after refresh")
    args = parser.parse_args()
    refresh_all(simulate=args.simulate, dispatch_alerts=args.alerts)
