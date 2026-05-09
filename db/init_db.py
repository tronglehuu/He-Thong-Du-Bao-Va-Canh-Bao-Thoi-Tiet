"""
db/init_db.py
Initialize the SQLite database and pre-load default city locations.
"""
import sqlite3
import os

DB_PATH = os.path.join(os.path.dirname(__file__), "weather.db")
SCHEMA_PATH = os.path.join(os.path.dirname(__file__), "schema.sql")

DEFAULT_LOCATIONS = [
    ("Mumbai, IN",       19.0760,  72.8777, "Asia/Kolkata"),
    ("Delhi, IN",        28.6139,  77.2090, "Asia/Kolkata"),
    ("Pune, IN",         18.5204,  73.8567, "Asia/Kolkata"),
    ("Bengaluru, IN",    12.9716,  77.5946, "Asia/Kolkata"),
    ("Chennai, IN",      13.0827,  80.2707, "Asia/Kolkata"),
    ("London, GB",       51.5074,  -0.1278, "Europe/London"),
    ("New York, US",     40.7128, -74.0060, "America/New_York"),
    ("Tokyo, JP",        35.6762, 139.6503, "Asia/Tokyo"),
    ("Sydney, AU",      -33.8688, 151.2093, "Australia/Sydney"),
    ("Dubai, AE",        25.2048,  55.2708, "Asia/Dubai"),
]


def init_db():
    con = sqlite3.connect(DB_PATH)
    with open(SCHEMA_PATH, "r") as f:
        con.executescript(f.read())
    for name, lat, lon, tz in DEFAULT_LOCATIONS:
        con.execute(
            "INSERT OR IGNORE INTO locations(name,lat,lon,tz) VALUES (?,?,?,?)",
            (name, lat, lon, tz)
        )
    con.commit()
    con.close()
    print(f"[DB] Initialised → {DB_PATH}")


if __name__ == "__main__":
    init_db()
