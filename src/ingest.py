"""
src/ingest.py
Lấy dữ liệu thời tiết và lưu vào SQLite.
Hỗ trợ:
  - Open-Meteo (miễn phí, không cần key)
  - Chế độ giả lập (simulation) khi offline, có thể ép kịch bản cảnh báo để demo
"""
import datetime as dt
import json
import logging
import math
import os
import random
import sqlite3

import httpx

log = logging.getLogger(__name__)

DB_PATH = os.path.join(os.path.dirname(__file__), "..", "db", "weather.db")

# Đơn vị gió: m/s (khớp với ngưỡng trong rules.py).
# timezone=auto: Open-Meteo tự xác định múi giờ theo tọa độ.
OPEN_METEO_URL = (
    "https://api.open-meteo.com/v1/forecast"
    "?latitude={lat}&longitude={lon}"
    "&hourly=temperature_2m,apparent_temperature,relative_humidity_2m,"
    "precipitation_probability,precipitation,weather_code,wind_speed_10m,"
    "wind_gusts_10m,cloud_cover,uv_index,pressure_msl,visibility"
    "&daily=temperature_2m_max,temperature_2m_min,precipitation_sum,"
    "precipitation_probability_max,wind_speed_10m_max,uv_index_max,sunrise,sunset"
    "&current_weather=true&wind_speed_unit=ms&timezone={tz}&forecast_days=7"
)


def utcnow() -> dt.datetime:
    """UTC hiện tại (naive) - tương thích Python 3.10+."""
    return dt.datetime.now(dt.timezone.utc).replace(tzinfo=None)


# ── Open-Meteo ────────────────────────────────────────────────────────────────
def fetch_open_meteo(lat: float, lon: float, tz: str = "auto") -> dict:
    tz = tz or "auto"
    url = OPEN_METEO_URL.format(lat=lat, lon=lon, tz=tz)
    with httpx.Client(timeout=20) as client:
        r = client.get(url)
        r.raise_for_status()
        data = r.json()
    data["_wind_unit"] = "m/s"
    return data


# ── Giả lập ───────────────────────────────────────────────────────────────────
# Kịch bản: normal = thời tiết bình thường (hiếm cảnh báo),
#           storm = bão/mưa lớn, heat = nắng nóng, cold = rét đậm
SCENARIOS = ("normal", "storm", "heat", "cold")


def generate_simulated_data(lat: float, lon: float, scenario: str = "normal",
                            seed: int = None) -> dict:
    """Sinh dữ liệu giả lập, phân phối thực tế cho khí hậu Việt Nam.

    scenario='normal' hiếm khi kích hoạt cảnh báo; các kịch bản khác ép
    cảnh báo xuất hiện để phục vụ demo.
    """
    rng = random.Random(seed)
    now = utcnow()
    # Giờ địa phương gần đúng theo kinh độ (đủ cho dữ liệu giả lập)
    local_now = now + dt.timedelta(hours=round(lon / 15))
    start = local_now.replace(minute=0, second=0, microsecond=0)

    base_temp = rng.uniform(21, 28)
    # Mưa theo từng đợt (spell) thay vì rải ngẫu nhiên từng giờ:
    # normal: ~12% số ngày có đợt mưa; storm/others cao hơn.
    spell_chance = {"normal": 0.12, "storm": 0.9}.get(scenario, 0.15)
    rain_hours = set()
    for day_i in range(7):
        if rng.random() < spell_chance:
            begin = day_i * 24 + rng.randint(10, 20)
            length = rng.randint(3, 8) if scenario != "storm" else rng.randint(10, 18)
            rain_hours.update(range(begin, min(begin + length, 168)))
    if scenario == "heat":
        base_temp = rng.uniform(34, 37)
    elif scenario == "cold":
        base_temp = rng.uniform(4, 8)

    times, temps, feels, humidity, precip_prob = [], [], [], [], []
    precip, wind, gusts, cloud, uv, pressure, vis, wcode = [], [], [], [], [], [], [], []

    for h in range(168):
        ts_dt = start + dt.timedelta(hours=h)
        times.append(ts_dt.strftime("%Y-%m-%dT%H:00"))
        hour = ts_dt.hour
        # nhiệt độ theo chu kỳ ngày: nóng nhất ~15h, mát nhất ~3h
        diurnal = 4.5 * math.sin((hour - 9) / 24 * 2 * math.pi)
        t = round(base_temp + diurnal + rng.uniform(-1, 1), 1)
        temps.append(t)
        rainy = h in rain_hours
        rh_base = 90 if rainy else 64
        rh = round(min(100, max(35, rh_base - diurnal * 2 + rng.uniform(-5, 5))), 1)
        humidity.append(rh)
        feels.append(round(t + (rh - 60) * 0.06, 1))

        pp = rng.choice([60, 70, 80, 90]) if rainy else rng.choice([0, 0, 5, 10, 20, 30])
        precip_prob.append(pp)
        precip.append(round(rng.uniform(0.3, 2.0) if rainy else 0, 1))
        if scenario == "storm" and rainy:
            precip[-1] = round(rng.uniform(2, 8), 1)

        w = rng.uniform(1, 6)
        g = w + rng.uniform(1, 5)
        if scenario == "storm":
            w = rng.uniform(8, 18)
            g = w + rng.uniform(4, 10)
        wind.append(round(w, 1))
        gusts.append(round(g, 1))
        cloud.append(round(rng.uniform(70, 100) if rainy else rng.uniform(5, 70), 1))
        daylight = max(0.0, math.sin((hour - 6) / 12 * math.pi)) if 6 <= hour <= 18 else 0.0
        uv_peak = 12.5 if scenario == "heat" else rng.uniform(4.5, 7.5)
        uv.append(round(uv_peak * daylight * (0.4 if rainy else 1), 1))
        pressure.append(round(rng.uniform(1006, 1016) - (8 if scenario == "storm" else 0), 1))
        vis.append(round(rng.uniform(300, 900) if (scenario == "cold" and hour < 8)
                         else rng.uniform(8000, 24000), 0))
        wcode.append(65 if (rainy and scenario == "storm") else 63 if rainy
                     else rng.choice([0, 1, 2, 3]))

    daily_dates, tmax, tmin, rain_sum, rain_prob_max = [], [], [], [], []
    wind_max, uv_max, sunrise, sunset = [], [], [], []
    for d in range(7):
        day = (start + dt.timedelta(days=d)).strftime("%Y-%m-%d")
        sl = slice(d * 24, d * 24 + 24)
        daily_dates.append(day)
        tmax.append(max(temps[sl]))
        tmin.append(min(temps[sl]))
        rain_sum.append(round(sum(precip[sl]), 1))
        rain_prob_max.append(max(precip_prob[sl]))
        wind_max.append(max(wind[sl]))
        uv_max.append(max(uv[sl]))
        sunrise.append(f"{day}T05:{rng.randint(30, 59):02d}")
        sunset.append(f"{day}T17:{rng.randint(20, 49):02d}")

    return {
        "current_weather": {
            "temperature": temps[0],
            "windspeed": wind[0],
            "weathercode": wcode[0],
            "time": times[0],
        },
        "hourly": {
            "time": times,
            "temperature_2m": temps,
            "apparent_temperature": feels,
            "relative_humidity_2m": humidity,
            "precipitation_probability": precip_prob,
            "precipitation": precip,
            "weather_code": wcode,
            "wind_speed_10m": wind,
            "wind_gusts_10m": gusts,
            "cloud_cover": cloud,
            "uv_index": uv,
            "pressure_msl": pressure,
            "visibility": vis,
        },
        "daily": {
            "time": daily_dates,
            "temperature_2m_max": tmax,
            "temperature_2m_min": tmin,
            "precipitation_sum": rain_sum,
            "precipitation_probability_max": rain_prob_max,
            "wind_speed_10m_max": wind_max,
            "uv_index_max": uv_max,
            "sunrise": sunrise,
            "sunset": sunset,
        },
        "_simulated": True,
        "_scenario": scenario,
        "_wind_unit": "m/s",
    }


# ── Lưu dữ liệu ───────────────────────────────────────────────────────────────
def persist_raw(db: str, loc_id: int, payload: dict, scope: str = "full",
                provider: str = "open-meteo"):
    con = sqlite3.connect(db)
    con.execute(
        "INSERT INTO weather_raw(location_id,fetched_at,scope,provider,payload)"
        " VALUES (?,?,?,?,?)",
        (loc_id, utcnow().isoformat(timespec="seconds"), scope, provider,
         json.dumps(payload)),
    )
    con.commit()
    con.close()


def purge_old_raw(db: str = None, keep_days: int = 7) -> int:
    """Xóa bản ghi weather_raw cũ hơn keep_days ngày. Trả về số dòng đã xóa."""
    db = db or DB_PATH
    cutoff = (utcnow() - dt.timedelta(days=keep_days)).isoformat(timespec="seconds")
    con = sqlite3.connect(db)
    cur = con.execute("DELETE FROM weather_raw WHERE fetched_at < ?", (cutoff,))
    con.commit()
    n = cur.rowcount
    con.close()
    return n


def upsert_series(db: str, loc_id: int, data: dict):
    con = sqlite3.connect(db)
    cur = con.cursor()

    h = data["hourly"]
    times = h["time"]
    n = len(times)

    def get(key):
        return h.get(key) or [None] * n

    for i, ts in enumerate(times):
        vis = get("visibility")[i]
        cur.execute(
            """INSERT OR REPLACE INTO weather_hourly
            (location_id, ts, temp_c, feels_c, humidity, wind_ms,
             wind_gust_ms, precip_mm, precip_prob, cloud_pct, uv,
             pressure_hpa, visibility_km, weather_code)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                loc_id, ts,
                get("temperature_2m")[i],
                get("apparent_temperature")[i],
                get("relative_humidity_2m")[i],
                get("wind_speed_10m")[i],
                get("wind_gusts_10m")[i],
                get("precipitation")[i],
                get("precipitation_probability")[i],
                get("cloud_cover")[i],
                get("uv_index")[i],
                get("pressure_msl")[i],
                None if vis is None else vis / 1000.0,
                get("weather_code")[i],
            ),
        )

    d = data["daily"]
    days = d["time"]
    nd = len(days)

    def dget(key):
        return d.get(key) or [None] * nd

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
            ),
        )

    con.commit()
    con.close()


# ── Fetch + lưu ───────────────────────────────────────────────────────────────
def fetch_and_store(loc_id: int, lat: float, lon: float, tz: str,
                    simulate: bool = False, db: str = None,
                    scenario: str = "normal") -> dict:
    db = db or DB_PATH
    if simulate:
        data = generate_simulated_data(lat, lon, scenario=scenario)
        provider = "simulation"
    else:
        try:
            data = fetch_open_meteo(lat, lon, tz)
            provider = "open-meteo"
        except Exception as e:
            log.warning("Open-Meteo lỗi (%s), chuyển sang giả lập.", e)
            data = generate_simulated_data(lat, lon)
            data["_fallback"] = True
            provider = "simulation"

    persist_raw(db, loc_id, data, scope="full", provider=provider)
    upsert_series(db, loc_id, data)
    return data


if __name__ == "__main__":
    from db.init_db import init_db
    init_db()
    data = fetch_and_store(1, 21.0285, 105.8542, "Asia/Ho_Chi_Minh", simulate=True)
    print("Simulated current:", data["current_weather"])
