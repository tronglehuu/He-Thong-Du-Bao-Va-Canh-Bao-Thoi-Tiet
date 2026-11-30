# 🌦️ Weather Forecast & Alert Application

[![Python](https://img.shields.io/badge/Python-3.11+-blue.svg)](https://python.org)
[![Streamlit](https://img.shields.io/badge/Streamlit-1.35+-red.svg)](https://streamlit.io)
[![Open-Meteo](https://img.shields.io/badge/API-Open--Meteo-green.svg)](https://open-meteo.com)
[![License](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

A complete, industry-oriented **Weather Forecast & Alert System** built in Python.
Fetches real-time and 7-day forecast data via the free Open-Meteo API (no key required),
evaluates configurable alert rules (rain, heat, wind, UV, humidity, fog), and serves
everything through a dynamic **Streamlit dashboard** with interactive Plotly charts.

---

## 🎯 Problem Statement

Users across industries — logistics, agriculture, event planning, travel, public safety —
need timely weather alerts to make operational decisions. This project automates:

- **Data ingestion** from a public weather API (or offline simulation)
- **Alert rule evaluation** (heat wave, heavy rain, high wind, UV, fog)
- **Visual dashboards** (temperature trends, 7-day outlook, wind/humidity)
- **Report generation** (CSV exports + markdown reports)
- **Notification dispatch** (Email, with 12-hour de-duplication)

---

## 🏭 Industry Relevance

| Industry | Use Case |
|----------|----------|
| 🚚 Logistics | Delay shipments before storms |
| 🌾 Agriculture | Schedule irrigation around rain forecasts |
| ⚡ Energy | Predict solar/wind generation windows |
| ✈️ Travel | Advise travellers on severe weather |
| 🏗️ Construction | Pause outdoor work during heat/wind alerts |
| 🎪 Events | Reschedule outdoor events before rain |

---

## ✨ Features

- 🌐 **Live weather** via Open-Meteo (free, no API key needed)
- 🔌 **Simulation mode** — runs fully offline with realistic random data
- 📍 **10 pre-loaded cities** + custom lat/lon input
- 🚨 **11 alert rules** — Rain, Heavy Rain, Heat Wave, High Temp, Cold Wave, High Wind, Storm, High/Extreme UV, High Humidity, Low Visibility
- 📊 **5 interactive Plotly charts** — 24h temp+rain, 7-day outlook, wind & humidity, UV & cloud, rain probability
- 📥 **3 download formats** — Hourly CSV, Daily CSV, Markdown report
- 🗄️ **SQLite persistence** — all data cached locally
- 🔔 **Notifications** — Gmail SMTP (optional, with 12h debounce)
- 🔄 **Auto-refresh** — configurable interval in dashboard

---

## 🛠️ Tech Stack

| Layer | Technology |
|-------|-----------|
| Language | Python 3.11+ |
| Dashboard | Streamlit |
| Charts | Plotly |
| Data | Pandas |
| HTTP Client | httpx, requests |
| Database | SQLite3 |
| Weather API | Open-Meteo (free) |
| Env vars | python-dotenv |
| Notifications | Gmail SMTP |

---

## 📁 Folder Structure

```
Weather-Forecast-Alert-Application/
│
├── dashboard.py          ← Streamlit dashboard (main UI)
├── main.py               ← CLI entry point
├── requirements.txt      ← Python dependencies
├── .env.example          ← Environment variable template
├── .gitignore
│
├── db/
│   ├── schema.sql        ← SQLite table definitions
│   ├── init_db.py        ← DB initialiser + default cities
│   └── weather.db        ← Generated database (gitignored)
│
├── src/
│   ├── ingest.py         ← Open-Meteo fetcher + simulation generator
│   ├── rules.py          ← Alert rule engine (11 rules)
│   └── report.py         ← CSV + Markdown report generator
│
├── jobs/
│   └── refresh.py        ← Scheduled batch refresh job
│
├── notify/
│   ├── alert.py          ← Alert dispatcher
│   ├── email_service.py  ← Gmail SMTP client (HTML/Text, retry, digest)
│   └── subscriptions.py  ← Subscription manager (per-city recipients)
│
├── src/
│   ├── i18n_vi.py        ← Vietnamese labels, descriptions, and weather translations
│   ├── ingest.py         ← Open-Meteo fetcher + simulation generator
│   ├── rules.py          ← Alert rule engine (11 rules)
│   └── report.py         ← CSV + Markdown report generator
│
├── tests/                ← Pytest test suite (51 test cases)
├── data/                 ← Sample JSON payloads (for reference)
├── outputs/              ← Generated CSV files
├── reports/              ← Generated Markdown reports
├── images/               ← Screenshots for README
└── docs/                 ← Extended documentation
```

---

## ⚙️ Installation

### 1. Clone the repository
```bash
git clone https://github.com/YOUR_USERNAME/Weather-Forecast-Alert-Application.git
cd Weather-Forecast-Alert-Application
```

### 2. Create and activate a virtual environment
```bash
# Windows
python -m venv venv
venv\Scripts\activate

# Mac / Linux
python3 -m venv venv
source venv/bin/activate
```

### 3. Install & upgrade dependencies
```bash
python -m pip install --upgrade pip
pip install -r requirements.txt --upgrade
pip install -r requirements-dev.txt
```

### 4. Set up environment variables (optional)
```bash
cp .env.example .env
# Chỉnh sửa .env — cấu hình Gmail SMTP (sử dụng Mật khẩu ứng dụng / App Password)
```

### 5. Chạy kiểm thử tự động (Unit Tests & Linter)
```bash
python -m pytest tests -q
python -m ruff check .
```

---

## 🚀 How to Run

### Option A — Streamlit Dashboard (recommended)
```bash
# Real data from Open-Meteo API
streamlit run dashboard.py

# OR via CLI
python main.py dashboard
```
Open http://localhost:8501 in your browser.

### Option B — Simulation Mode (offline, no internet needed)
Enable the **Simulation Mode** toggle in the dashboard sidebar.

### Option C — Command Line
```bash
# Fetch all cities (real API)
python main.py fetch

# Fetch with simulation scenarios (normal, storm, heat, cold)
python main.py fetch --simulate --scenario storm

# Fetch + dispatch alerts (with optional dry-run preview)
python main.py fetch --simulate --scenario storm --alerts
python main.py fetch --alerts --dry-run

# Print current weather for one city
python main.py current --city "Hà Nội"

# List all saved locations (Vietnamese cities)
python main.py locations

# Email subscriptions & test
python main.py notify-test --to you@gmail.com
python main.py subscribe --email you@gmail.com --city "Hà Nội" --min warn --digest
python main.py subscriptions
python main.py digest --dry-run
```

### Option D — Scheduled refresh (cron)
```bash
# Add to crontab (refresh every 2 hours):
0 */2 * * * cd /path/to/project && python jobs/refresh.py
```

---

## 🚨 Alert Rules

| Code | Label | Condition | Severity |
|------|-------|-----------|----------|
| RAIN_SOON | Rain Expected Soon | Precip. prob ≥ 60% in 12h | ⚠️ warn |
| HEAVY_RAIN | Heavy Rain Alert | Rain ≥ 10mm in 24h | 🔴 critical |
| HEAT_WAVE | Heat Wave Warning | Max temp ≥ 40°C tomorrow | 🔴 critical |
| HIGH_TEMP | High Temperature | Max temp ≥ 35°C tomorrow | ⚠️ warn |
| COLD_WAVE | Cold Wave Warning | Min temp ≤ 5°C tomorrow | ⚠️ warn |
| WIND_HIGH | High Wind Alert | Gusts ≥ 15 m/s in 24h | ⚠️ warn |
| WIND_STORM | Storm Wind Warning | Gusts ≥ 25 m/s in 24h | 🔴 critical |
| UV_HIGH | High UV Index | UV ≥ 8 today | ⚠️ warn |
| UV_EXTREME | Extreme UV Index | UV ≥ 11 today | 🔴 critical |
| HIGH_HUMIDITY | High Humidity | Humidity ≥ 85% in 12h | ℹ️ info |
| LOW_VISIBILITY | Low Visibility | Vis < 1 km in 12h | ⚠️ warn |

---

## 📸 Expected Outputs

When running the project you will see / can capture:

1. **Terminal output** — city names, fetch status, alert codes
2. **Streamlit dashboard** — metric cards, 5 chart tabs, alert banners
3. **Hourly CSV** — `outputs/<city>_hourly_<timestamp>.csv`
4. **Daily CSV** — `outputs/<city>_daily_<timestamp>.csv`
5. **Markdown report** — `reports/<city>_report_<timestamp>.md`
6. **SQLite DB** — `db/weather.db` (queryable with DB Browser for SQLite)

---

## 🎓 Learning Outcomes

After completing this project you will understand:

- REST API integration with `httpx` / `requests`
- JSON response parsing and normalisation
- SQLite database design and ORM-free queries
- Pandas DataFrames for time-series analysis
- Plotly interactive charts inside Streamlit
- Rule-engine pattern (data-driven alert conditions)
- Environment variable management with `.env`
- SMTP email integration
- Git workflow with meaningful commit messages
- Writing production-quality Python: modular, commented, error-handled

---

## 💼 Interview Q&A (Quick Reference)

**Q: Explain your project.**
A: I built a Python application that fetches real-time and 7-day forecast data from the Open-Meteo API (free, no key required) for any city. It parses JSON responses, stores data in SQLite, evaluates 11 configurable alert rules (rain, heat, wind, UV, etc.), and displays everything in an interactive Streamlit dashboard with Plotly charts. Users can download CSV reports and receive email alerts.

**Q: Why Open-Meteo?**
A: It's completely free, requires no API key, supports 150+ weather variables, and provides hourly + daily forecasts for any lat/lon globally — perfect for a student project.

**Q: How does your alert engine work?**
A: Each alert is a dataclass with a code, label, description, severity, and a Python lambda that evaluates a context dict derived from the fetched data. The engine iterates all rules, evaluates each condition, collects fired alerts, and sorts them by severity. Notifications are de-duplicated with a 12-hour window stored in SQLite.

---

## 🗓️ Day-wise Proof Plan (GitHub Commits)

| Day | Task | Commit Message |
|-----|------|----------------|
| 1 | Setup, DB schema, init_db | `feat: project setup and SQLite schema` |
| 2 | API integration (ingest.py) | `feat: Open-Meteo ingestion client` |
| 3 | JSON parsing, simulation mode | `feat: JSON parsing and simulation data generator` |
| 4 | Alert rules engine | `feat: 11-rule alert engine with severity levels` |
| 5 | Streamlit dashboard + charts | `feat: Streamlit dashboard with 5 Plotly charts` |
| 6 | Reports, downloads, README | `docs: CSV/Markdown reports, full README, screenshots` |

---

## 📄 License

MIT — free for educational use and GitHub portfolio projects.

---

*Built with ❤️ using Python, Streamlit, and Open-Meteo.*

