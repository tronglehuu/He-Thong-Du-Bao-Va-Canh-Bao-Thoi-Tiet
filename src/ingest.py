"""
src/ingest.py
Provider-agnostic weather ingestion client.
Supports:
  - Open-Meteo  (free, no key required)
  - OpenWeatherMap (optional, set OWM_API_KEY in .env)
  - Simulation mode (random data when offline)
"""
import httpx
import sqlite3
import json
import datetime as dt
import os
import random

DB_PATH = os.path.join(os.path.dirname(__file__), "..", "db", "weather.db")

# ── Open-Meteo URL (free, no API key needed) ──────────────────────────────────
OPEN_METEO_URL = (
    "https://api.open-meteo.com/v1/forecast"
    "?latitude={lat}&longitude={lon}"
    "&hourly=temperature_2m,relative_humidity_2m,precipitation_probability,"
    "precipitation,wind_speed_10m,wind_gusts_10m,cloud_cover,uv_index,"
    "pressure_msl,visibility"
    "&daily=temperature_2m_max,temperature_2m_min,precipitation_sum,"
    "precipitation_probability_max,wind_speed_10m_max,uv_index_max,sunrise,sunset"
    "&current_weather=true&timezone={tz}&forecast_days=7"
)


# ── Fetch from Open-Meteo ─────────────────────────────────────────────────────
def fetch_open_meteo(lat: float, lon: float, tz: str = "Asia/Kolkata") -> dict:
    url = OPEN_METEO_URL.format(lat=lat, lon=lon, tz=tz)
    with httpx.Client(timeout=20) as client:
        r = client.get(url)
        r.raise_for_status()
        return r.json()


# ── Simulated weather data (offline / demo mode) ──────────────────────────────
def generate_simulated_data(lat: float, lon: float) -> dict:
    """Generate realistic-looking fake weather data for demonstration."""
    now = dt.datetime.utcnow()
    base_temp = random.uniform(18, 42)          # °C
    hourly_times, temps, humidity, precip_prob = [], [], [], []
    precip, wind, gusts, cloud, uv, pressure, vis = [], [], [], [], [], [], []

    for h in range(168):  # 7 days × 24 h
        ts = (now + dt.timedelta(hours=h)).strftime("%Y-%m-%dT%H:00")
        hourly_times.append(ts)
        temps.append(round(base_temp + random.uniform(-5, 8), 1))
        humidity.append(round(random.uniform(30, 95), 1))
        precip_prob.append(random.choice([0, 0, 10, 20, 40, 60, 80, 90]))
        precip.append(round(random.uniform(0, 5) if precip_prob[-1] > 50 else 0, 1))
        wind.append(round(random.uniform(1, 20), 1))
        gusts.append(round(wind[-1] + random.uniform(0, 8), 1))
        cloud.append(round(random.uniform(0, 100), 1))
        uv.append(round(random.uniform(0, 11), 1))
        pressure.append(round(random.uniform(995, 1025), 1))
        vis.append(round(random.uniform(1000, 20000), 0))

    daily_dates, tmax, tmin, rain_sum, rain_prob_max = [], [], [], [], []
    wind_max, uv_max, sunrise_list, sunset_list = [], [], [], []

    for d in range(7):
        date = (now + dt.timedelta(days=d)).strftime("%Y-%m-%d")
        daily_dates.append(date)
        tmax.append(round(base_temp + random.uniform(2, 10), 1))
        tmin.append(round(base_temp - random.uniform(2, 8), 1))
        rain_sum.append(round(random.uniform(0, 30), 1))
        rain_prob_max.append(random.choice([0, 20, 40, 60, 80, 90]))
        wind_max.append(round(random.uniform(5, 25), 1))
        uv_max.append(round(random.uniform(3, 11), 1))
        base_date = (now + dt.timedelta(days=d)).strftime("%Y-%m-%d")
        sunrise_list.append(f"{base_date}T06:{random.randint(10,30):02d}")
        sunset_list.append(f"{base_date}T18:{random.randint(30,59):02d}")

    return {
        "current_weather": {
            "temperature":  round(base_temp, 1),
            "windspeed":    round(random.uniform(2, 15), 1),
            "weathercode":  random.choice([0, 1, 2, 3, 61, 80]),
            "time":         now.strftime("%Y-%m-%dT%H:%M"),
        },
        "hourly": {
            "time":                     hourly_times,
            "temperature_2m":           temps,
            "relative_humidity_2m":     humidity,
            "precipitation_probability": precip_prob,
            "precipitation":            precip,
            "wind_speed_10m":           wind,
            "wind_gusts_10m":           gusts,
            "cloud_cover":              cloud,
            "uv_index":                 uv,
            "pressure_msl":             pressure,
            "visibility":               vis,
        },
        "daily": {
            "time":                         daily_dates,
            "temperature_2m_max":           tmax,
            "temperature_2m_min":           tmin,
            "precipitation_sum":            rain_sum,
            "precipitation_probability_max": rain_prob_max,
            "wind_speed_10m_max":           wind_max,
            "uv_index_max":                 uv_max,
            "sunrise":                      sunrise_list,
            "sunset":                       sunset_list,
        },
        "_simulated": True,
    }


# ── Persist raw JSON payload ───────────────────────────────────────────────────
def persist_raw(db: str, loc_id: int, payload: dict, scope: str = "full",
                provider: str = "open-meteo"):
    con = sqlite3.connect(db)
    con.execute(
        "INSERT INTO weather_raw(location_id,fetched_at,scope,provider,payload)"
        " VALUES (?,?,?,?,?)",
        (loc_id, dt.datetime.utcnow().isoformat(), scope, provider,
         json.dumps(payload))
    )
    con.commit()
    con.close()


# ── Upsert normalised hourly + daily rows ─────────────────────────────────────
def upsert_series(db: str, loc_id: int, data: dict):
    con = sqlite3.connect(db)
    cur = con.cursor()

    # Hourly
    h = data["hourly"]
    times = h["time"]
    n = len(times)
    get = lambda key: h.get(key, [None] * n)

    for i, ts in enumerate(times):
        cur.execute(
            """INSERT OR REPLACE INTO weather_hourly
            (location_id, ts, temp_c, feels_c, humidity, wind_ms,
             wind_gust_ms, precip_mm, precip_prob, cloud_pct, uv,
             pressure_hpa, visibility_km, weather_code)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                loc_id, ts,
                get("temperature_2m")[i],
                None,                                    # feels_c not in Open-Meteo free
                get("relative_humidity_2m")[i],
                get("wind_speed_10m")[i],
                get("wind_gusts_10m")[i],
                get("precipitation")[i],
                get("precipitation_probability")[i],
                get("cloud_cover")[i],
                get("uv_index")[i],
                get("pressure_msl")[i],
                (get("visibility")[i] or 0) / 1000.0,
                None,
            )
        )

    # Daily
    d = data["daily"]
    days = d["time"]
    nd = len(days)
    dget = lambda key: d.get(key, [None] * nd)

    for i, date in enumerate(days):
        cur.execute(
            """INSERT OR REPLACE INTO weather_daily
            (location_id, date, tmax_c, tmin_c, rain_mm, rain_prob,
             wind_max_ms, uv_max, sunrise, sunset)
            VALUES (?,?,?,?,?,?,?,?,?,?)""",
            (
                loc_id, date,
                dget("temperature_2m_max")[i],
                dget("temperature_2m_min")[i],
                dget("precipitation_sum")[i],
                dget("precipitation_probability_max")[i],
                dget("wind_speed_10m_max")[i],
                dget("uv_index_max")[i],
                dget("sunrise")[i],
                dget("sunset")[i],
            )
        )

    con.commit()
    con.close()


# ── High-level fetch + store ──────────────────────────────────────────────────
def fetch_and_store(loc_id: int, lat: float, lon: float, tz: str,
                    simulate: bool = False,
                    db: str = None) -> dict:
    db = db or DB_PATH
    if simulate:
        data = generate_simulated_data(lat, lon)
        provider = "simulation"
    else:
        try:
            data = fetch_open_meteo(lat, lon, tz)
            provider = "open-meteo"
        except Exception as e:
            print(f"[WARN] Open-Meteo failed ({e}), falling back to simulation.")
            data = generate_simulated_data(lat, lon)
            provider = "simulation"

    persist_raw(db, loc_id, data, scope="full", provider=provider)
    upsert_series(db, loc_id, data)
    return data


if __name__ == "__main__":
    from db.init_db import init_db
    init_db()
    # Quick test with simulation
    data = fetch_and_store(1, 19.0760, 72.8777, "Asia/Kolkata", simulate=True)
    print("Simulated current:", data["current_weather"])
