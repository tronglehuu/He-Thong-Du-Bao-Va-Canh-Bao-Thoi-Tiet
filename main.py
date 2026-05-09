"""
main.py
Weather Forecast & Alert Application — Command-Line Entry Point

Usage:
    # Run the Streamlit dashboard
    python main.py dashboard

    # Fetch weather for all cities (real API)
    python main.py fetch

    # Fetch with simulation (offline)
    python main.py fetch --simulate

    # Fetch + evaluate + dispatch alerts
    python main.py fetch --simulate --alerts

    # Print current weather for a city in terminal
    python main.py current --city "Mumbai, IN"

    # List all pre-loaded locations
    python main.py locations
"""

import sys
import os
import argparse
import sqlite3
import json

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)

from db.init_db import init_db, DB_PATH

BANNER = """
╔══════════════════════════════════════════════════════╗
║   🌦️  Weather Forecast & Alert Application          ║
║   Python | Open-Meteo | Streamlit | SQLite          ║
╚══════════════════════════════════════════════════════╝
"""


def cmd_dashboard():
    print(BANNER)
    print("Launching Streamlit dashboard …")
    print("  URL: http://localhost:8501")
    os.system("streamlit run dashboard.py")


def cmd_fetch(simulate: bool = False, dispatch_alerts: bool = False):
    print(BANNER)
    sys.path.insert(0, os.path.join(ROOT, "jobs"))
    from jobs.refresh import refresh_all
    refresh_all(simulate=simulate, dispatch_alerts=dispatch_alerts)


def cmd_current(city: str):
    print(BANNER)
    from src.ingest import fetch_and_store, generate_simulated_data
    from src.rules import evaluate_from_raw

    init_db()
    con = sqlite3.connect(DB_PATH)
    row = con.execute(
        "SELECT id, lat, lon, tz FROM locations WHERE name=?", (city,)
    ).fetchone()
    con.close()

    if not row:
        print(f"[ERROR] City '{city}' not found. Run 'python main.py locations'.")
        sys.exit(1)

    loc_id, lat, lon, tz = row
    print(f"Fetching weather for {city} …")
    data = fetch_and_store(loc_id, lat, lon, tz, simulate=False)
    cw = data["current_weather"]
    d  = data["daily"]

    print(f"\n{'='*50}")
    print(f"  📍 {city}")
    print(f"  🌡️  Temperature : {cw['temperature']} °C")
    print(f"  💨  Wind Speed  : {cw['windspeed']} km/h")
    print(f"  🕐  Time        : {cw['time']}")
    print(f"\n  Today's Forecast:")
    print(f"    Max: {d['temperature_2m_max'][0]} °C")
    print(f"    Min: {d['temperature_2m_min'][0]} °C")
    print(f"    Rain: {d['precipitation_sum'][0]} mm")
    print(f"    UV Max: {d['uv_index_max'][0]}")
    print(f"    Sunrise: {d['sunrise'][0]}")
    print(f"    Sunset : {d['sunset'][0]}")

    alerts = evaluate_from_raw(data)
    if alerts:
        print(f"\n  🚨 ALERTS ({len(alerts)}):")
        for a in alerts:
            print(f"    {a['icon']} [{a['severity'].upper()}] {a['label']}")
    else:
        print("\n  ✅ No active alerts.")
    print('='*50)


def cmd_locations():
    init_db()
    con = sqlite3.connect(DB_PATH)
    rows = con.execute(
        "SELECT id, name, lat, lon, tz FROM locations ORDER BY name"
    ).fetchall()
    con.close()
    print(BANNER)
    print(f"{'ID':<4} {'City':<22} {'Lat':>8} {'Lon':>9} {'Timezone'}")
    print("-" * 60)
    for loc_id, name, lat, lon, tz in rows:
        print(f"{loc_id:<4} {name:<22} {lat:>8.4f} {lon:>9.4f}  {tz}")


def main():
    parser = argparse.ArgumentParser(
        description="Weather Forecast & Alert Application",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    sub = parser.add_subparsers(dest="command")

    sub.add_parser("dashboard", help="Launch Streamlit dashboard")

    p_fetch = sub.add_parser("fetch", help="Fetch weather for all locations")
    p_fetch.add_argument("--simulate", action="store_true",
                         help="Use simulated data (no internet needed)")
    p_fetch.add_argument("--alerts", action="store_true",
                         help="Evaluate and dispatch alerts")

    p_cur = sub.add_parser("current", help="Print current weather for a city")
    p_cur.add_argument("--city", required=True, help='e.g. "Mumbai, IN"')

    sub.add_parser("locations", help="List all saved locations")

    args = parser.parse_args()

    if args.command == "dashboard":
        cmd_dashboard()
    elif args.command == "fetch":
        cmd_fetch(simulate=args.simulate, dispatch_alerts=args.alerts)
    elif args.command == "current":
        cmd_current(args.city)
    elif args.command == "locations":
        cmd_locations()
    else:
        print(BANNER)
        print("Usage: python main.py [dashboard|fetch|current|locations]")
        print("       python main.py --help")


if __name__ == "__main__":
    main()
