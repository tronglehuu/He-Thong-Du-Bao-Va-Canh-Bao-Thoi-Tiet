-- Weather Forecast & Alert Application - Database Schema

CREATE TABLE IF NOT EXISTS locations (
    id      INTEGER PRIMARY KEY,
    name    TEXT,
    lat     REAL,
    lon     REAL,
    tz      TEXT,
    UNIQUE(lat, lon)
);

CREATE TABLE IF NOT EXISTS weather_raw (
    id          INTEGER PRIMARY KEY,
    location_id INTEGER,
    fetched_at  TEXT,
    scope       TEXT,
    provider    TEXT,
    payload     TEXT,
    FOREIGN KEY(location_id) REFERENCES locations(id)
);

CREATE TABLE IF NOT EXISTS weather_hourly (
    location_id  INTEGER,
    ts           TEXT,
    temp_c       REAL,
    feels_c      REAL,
    humidity     REAL,
    wind_ms      REAL,
    wind_gust_ms REAL,
    precip_mm    REAL,
    precip_prob  REAL,
    cloud_pct    REAL,
    uv           REAL,
    pressure_hpa REAL,
    visibility_km REAL,
    weather_code INTEGER,
    PRIMARY KEY(location_id, ts)
);

CREATE TABLE IF NOT EXISTS weather_daily (
    location_id INTEGER,
    date        TEXT,
    tmax_c      REAL,
    tmin_c      REAL,
    rain_mm     REAL,
    rain_prob   REAL,
    wind_max_ms REAL,
    uv_max      REAL,
    sunrise     TEXT,
    sunset      TEXT,
    PRIMARY KEY(location_id, date)
);

CREATE TABLE IF NOT EXISTS alert_log (
    id          INTEGER PRIMARY KEY,
    location_id INT,
    code        TEXT,
    sent_at     TEXT,
    channel     TEXT DEFAULT 'any',
    severity    TEXT
);

-- Người đăng ký nhận cảnh báo / bản tin theo từng thành phố
CREATE TABLE IF NOT EXISTS subscriptions (
    id            INTEGER PRIMARY KEY,
    email         TEXT NOT NULL,
    location_id   INTEGER NOT NULL,
    min_severity  TEXT NOT NULL DEFAULT 'warn',
    daily_digest  INTEGER NOT NULL DEFAULT 0,
    active        INTEGER NOT NULL DEFAULT 1,
    created_at    TEXT,
    UNIQUE(email, location_id),
    FOREIGN KEY(location_id) REFERENCES locations(id)
);

-- Lịch sử mọi thông báo đã gửi (hoặc thất bại)
CREATE TABLE IF NOT EXISTS notification_log (
    id          INTEGER PRIMARY KEY,
    kind        TEXT,          -- 'alert' | 'digest' | 'test'
    channel     TEXT,          -- 'email' | 'telegram'
    recipient   TEXT,
    location_id INTEGER,
    subject     TEXT,
    status      TEXT,          -- 'sent' | 'failed' | 'dry_run'
    error       TEXT,
    sent_at     TEXT
);
