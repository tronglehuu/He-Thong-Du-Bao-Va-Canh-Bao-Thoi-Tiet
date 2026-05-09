"""
dashboard.py
Weather Forecast & Alert Application — Streamlit Dashboard
===================================================================
Features:
  • City selector (10 pre-loaded cities + custom lat/lon)
  • API mode (Open-Meteo, free) or Simulation mode (offline demo)
  • Current conditions card
  • 24-hour temperature & precipitation chart
  • 7-day forecast chart (tmax/tmin + rain bars)
  • Hourly wind & humidity charts
  • Active alert banners (critical / warn / info)
  • Download CSV report
  • Download Markdown report
  • Auto-refresh every N minutes (configurable)
===================================================================
Run:
    streamlit run dashboard.py
"""

import os
import sys
import sqlite3
import datetime as dt
import time
import json
import random

import streamlit as st
import pandas as pd
import plotly.graph_objects as go
import plotly.express as px
from plotly.subplots import make_subplots

# ── Path setup ────────────────────────────────────────────────────────────────
ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)

from db.init_db import init_db, DB_PATH
from src.ingest import fetch_and_store, generate_simulated_data
from src.rules import evaluate_from_raw
from src.report import save_hourly_csv, save_daily_csv, save_text_report

# ── Page config ───────────────────────────────────────────────────────────────
st.set_page_config(
    page_title="Weather Forecast & Alert App",
    page_icon="⛅",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ── Custom CSS ────────────────────────────────────────────────────────────────
st.markdown("""
<style>
/* General */
body { font-family: 'Segoe UI', sans-serif; }
.main .block-container { padding-top: 1rem; }

/* Metric cards */
.metric-card {
    background: linear-gradient(135deg, #1e3a5f 0%, #2d6a9f 100%);
    border-radius: 12px;
    padding: 1.2rem 1.5rem;
    color: white;
    text-align: center;
    margin-bottom: 0.5rem;
    box-shadow: 0 4px 15px rgba(0,0,0,0.2);
}
.metric-card .label { font-size: 0.8rem; opacity: 0.8; margin-bottom: 0.3rem; }
.metric-card .value { font-size: 2rem; font-weight: 700; }
.metric-card .unit  { font-size: 0.9rem; opacity: 0.7; }

/* Alert banners */
.alert-critical {
    background: linear-gradient(90deg, #c0392b, #e74c3c);
    border-left: 5px solid #922b21;
    border-radius: 8px;
    padding: 0.8rem 1.2rem;
    color: white;
    margin-bottom: 0.5rem;
    box-shadow: 0 2px 8px rgba(231,76,60,0.4);
}
.alert-warn {
    background: linear-gradient(90deg, #d35400, #e67e22);
    border-left: 5px solid #a04000;
    border-radius: 8px;
    padding: 0.8rem 1.2rem;
    color: white;
    margin-bottom: 0.5rem;
    box-shadow: 0 2px 8px rgba(230,126,34,0.4);
}
.alert-info {
    background: linear-gradient(90deg, #1a5276, #2980b9);
    border-left: 5px solid #154360;
    border-radius: 8px;
    padding: 0.8rem 1.2rem;
    color: white;
    margin-bottom: 0.5rem;
}
.alert-ok {
    background: linear-gradient(90deg, #145a32, #1e8449);
    border-left: 5px solid #0e3d22;
    border-radius: 8px;
    padding: 0.8rem 1.2rem;
    color: white;
}
.alert-title { font-weight: 700; font-size: 1rem; }
.alert-desc  { font-size: 0.85rem; opacity: 0.9; margin-top: 0.2rem; }

/* Section headers */
.section-header {
    font-size: 1.1rem;
    font-weight: 600;
    color: #2c3e50;
    border-bottom: 2px solid #3498db;
    padding-bottom: 4px;
    margin-bottom: 12px;
}

/* Sidebar */
[data-testid="stSidebar"] { background: #0d1b2a; color: white; }
[data-testid="stSidebar"] label { color: #b0c4de !important; }
[data-testid="stSidebar"] .stSelectbox label { color: #b0c4de !important; }
</style>
""", unsafe_allow_html=True)

# ── City registry ─────────────────────────────────────────────────────────────
CITIES = {
    "Mumbai, IN":     (19.0760,  72.8777, "Asia/Kolkata"),
    "Delhi, IN":      (28.6139,  77.2090, "Asia/Kolkata"),
    "Pune, IN":       (18.5204,  73.8567, "Asia/Kolkata"),
    "Bengaluru, IN":  (12.9716,  77.5946, "Asia/Kolkata"),
    "Chennai, IN":    (13.0827,  80.2707, "Asia/Kolkata"),
    "London, GB":     (51.5074,  -0.1278, "Europe/London"),
    "New York, US":   (40.7128, -74.0060, "America/New_York"),
    "Tokyo, JP":      (35.6762, 139.6503, "Asia/Tokyo"),
    "Sydney, AU":    (-33.8688, 151.2093, "Australia/Sydney"),
    "Dubai, AE":      (25.2048,  55.2708, "Asia/Dubai"),
    "Custom…":        (None, None, "UTC"),
}

WMO_CODES = {
    0: "Clear sky", 1: "Mainly clear", 2: "Partly cloudy", 3: "Overcast",
    45: "Fog", 48: "Icy fog", 51: "Light drizzle", 53: "Drizzle",
    55: "Heavy drizzle", 61: "Light rain", 63: "Rain", 65: "Heavy rain",
    71: "Light snow", 73: "Snow", 75: "Heavy snow", 77: "Snow grains",
    80: "Rain showers", 81: "Heavy showers", 82: "Violent showers",
    85: "Snow showers", 86: "Heavy snow showers",
    95: "Thunderstorm", 96: "Thunderstorm+hail", 99: "Heavy thunderstorm+hail",
}

WMO_EMOJI = {
    0: "☀️", 1: "🌤️", 2: "⛅", 3: "☁️",
    45: "🌫️", 48: "🌫️", 51: "🌦️", 53: "🌧️", 55: "🌧️",
    61: "🌦️", 63: "🌧️", 65: "🌧️", 71: "❄️", 73: "🌨️", 75: "🌨️",
    80: "🌦️", 81: "🌧️", 82: "⛈️", 95: "⛈️", 96: "⛈️", 99: "⛈️",
}

# ── Helpers ───────────────────────────────────────────────────────────────────
def wind_ms_to_kmh(ms):
    return round((ms or 0) * 3.6, 1)

def wind_direction_arrow(deg):
    if deg is None:
        return "–"
    dirs = ["N","NE","E","SE","S","SW","W","NW"]
    return dirs[int((deg + 22.5) / 45) % 8]

def uv_level(uv):
    if uv is None: return "–", ""
    if uv < 3:  return "Low",      "🟢"
    if uv < 6:  return "Moderate", "🟡"
    if uv < 8:  return "High",     "🟠"
    if uv < 11: return "V.High",   "🔴"
    return "Extreme", "🟣"

# ── Data loading ──────────────────────────────────────────────────────────────
@st.cache_data(ttl=900, show_spinner=False)   # cache 15 min
def load_weather(city: str, lat: float, lon: float, tz: str,
                 simulate: bool) -> dict:
    init_db()
    con = sqlite3.connect(DB_PATH)
    # Get or insert location
    row = con.execute(
        "SELECT id FROM locations WHERE name=?", (city,)
    ).fetchone()
    if row:
        loc_id = row[0]
    else:
        cur = con.execute(
            "INSERT OR IGNORE INTO locations(name,lat,lon,tz) VALUES (?,?,?,?)",
            (city, lat, lon, tz)
        )
        con.commit()
        loc_id = cur.lastrowid or con.execute(
            "SELECT id FROM locations WHERE name=?", (city,)
        ).fetchone()[0]
    con.close()

    data = fetch_and_store(
        loc_id=loc_id, lat=lat, lon=lon, tz=tz,
        simulate=simulate, db=DB_PATH
    )
    data["_loc_id"] = loc_id
    return data


def parse_to_df(data: dict) -> tuple[pd.DataFrame, pd.DataFrame]:
    h = data["hourly"]
    d = data["daily"]

    df_h = pd.DataFrame({
        "time":       pd.to_datetime(h["time"]),
        "temp_c":     h["temperature_2m"],
        "humidity":   h["relative_humidity_2m"],
        "precip_mm":  h["precipitation"],
        "precip_prob":h["precipitation_probability"],
        "wind_ms":    h["wind_speed_10m"],
        "wind_gust":  h.get("wind_gusts_10m", [None]*len(h["time"])),
        "cloud":      h["cloud_cover"],
        "uv":         h.get("uv_index", [None]*len(h["time"])),
        "pressure":   h.get("pressure_msl", [None]*len(h["time"])),
        "visibility_km": [(v or 0)/1000 for v in h.get("visibility", [0]*len(h["time"]))],
    })

    df_d = pd.DataFrame({
        "date":      pd.to_datetime(d["time"]),
        "tmax_c":    d["temperature_2m_max"],
        "tmin_c":    d["temperature_2m_min"],
        "rain_mm":   d["precipitation_sum"],
        "rain_prob": d.get("precipitation_probability_max", [None]*len(d["time"])),
        "wind_max":  d["wind_speed_10m_max"],
        "uv_max":    d["uv_index_max"],
        "sunrise":   d["sunrise"],
        "sunset":    d["sunset"],
    })

    return df_h, df_d

# ── Chart builders ─────────────────────────────────────────────────────────────
PLOTLY_LAYOUT = dict(
    paper_bgcolor="rgba(0,0,0,0)",
    plot_bgcolor="rgba(245,248,252,1)",
    font=dict(family="Segoe UI", size=12),
    margin=dict(l=10, r=10, t=35, b=10),
    legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
)

def chart_24h_temp(df_h: pd.DataFrame, city: str):
    next24 = df_h.head(24).copy()
    fig = make_subplots(specs=[[{"secondary_y": True}]])
    fig.add_trace(go.Scatter(
        x=next24["time"], y=next24["temp_c"],
        name="Temp (°C)", mode="lines+markers",
        line=dict(color="#e74c3c", width=2.5),
        marker=dict(size=5),
    ), secondary_y=False)
    fig.add_trace(go.Bar(
        x=next24["time"], y=next24["precip_mm"],
        name="Precip (mm)", marker_color="rgba(52,152,219,0.55)",
        yaxis="y2",
    ), secondary_y=True)
    fig.update_layout(title=f"Next 24 h — Temperature & Precipitation", **PLOTLY_LAYOUT)
    fig.update_yaxes(title_text="°C", secondary_y=False, gridcolor="#dfe6e9")
    fig.update_yaxes(title_text="mm", secondary_y=True)
    return fig


def chart_7day(df_d: pd.DataFrame):
    labels = [d.strftime("%a %d") for d in df_d["date"]]
    fig = make_subplots(specs=[[{"secondary_y": True}]])
    fig.add_trace(go.Scatter(
        x=labels, y=df_d["tmax_c"],
        name="Max °C", mode="lines+markers",
        line=dict(color="#e74c3c", width=2), marker=dict(size=7),
    ), secondary_y=False)
    fig.add_trace(go.Scatter(
        x=labels, y=df_d["tmin_c"],
        name="Min °C", mode="lines+markers",
        line=dict(color="#3498db", width=2, dash="dot"), marker=dict(size=7),
        fill="tonexty", fillcolor="rgba(52,152,219,0.08)",
    ), secondary_y=False)
    fig.add_trace(go.Bar(
        x=labels, y=df_d["rain_mm"],
        name="Rain (mm)", marker_color="rgba(41,128,185,0.55)",
    ), secondary_y=True)
    fig.update_layout(title="7-Day Forecast — Temp & Rain", **PLOTLY_LAYOUT)
    fig.update_yaxes(title_text="°C", secondary_y=False, gridcolor="#dfe6e9")
    fig.update_yaxes(title_text="mm", secondary_y=True)
    return fig


def chart_wind_humidity(df_h: pd.DataFrame):
    next48 = df_h.head(48)
    fig = make_subplots(rows=2, cols=1, shared_xaxes=True,
                        subplot_titles=("Wind Speed (m/s)", "Relative Humidity (%)"),
                        vertical_spacing=0.12)
    fig.add_trace(go.Scatter(
        x=next48["time"], y=next48["wind_ms"],
        name="Wind", fill="tozeroy", fillcolor="rgba(155,89,182,0.25)",
        line=dict(color="#8e44ad", width=2),
    ), row=1, col=1)
    fig.add_trace(go.Scatter(
        x=next48["time"], y=next48["wind_gust"],
        name="Gust", line=dict(color="#c0392b", width=1.5, dash="dot"),
    ), row=1, col=1)
    fig.add_trace(go.Scatter(
        x=next48["time"], y=next48["humidity"],
        name="Humidity", fill="tozeroy", fillcolor="rgba(52,152,219,0.2)",
        line=dict(color="#2980b9", width=2),
    ), row=2, col=1)
    fig.update_layout(height=400, **PLOTLY_LAYOUT,
                      title="Wind & Humidity — Next 48 h")
    fig.update_yaxes(gridcolor="#dfe6e9")
    return fig


def chart_uv_cloud(df_h: pd.DataFrame):
    next24 = df_h.head(24)
    fig = make_subplots(specs=[[{"secondary_y": True}]])
    fig.add_trace(go.Bar(
        x=next24["time"], y=next24["uv"],
        name="UV Index", marker_color=[
            "#e74c3c" if (v or 0) >= 8 else "#f39c12" if (v or 0) >= 5
            else "#27ae60" for v in next24["uv"]
        ],
    ), secondary_y=False)
    fig.add_trace(go.Scatter(
        x=next24["time"], y=next24["cloud"],
        name="Cloud Cover %", line=dict(color="#7f8c8d", width=2),
        mode="lines",
    ), secondary_y=True)
    fig.update_layout(title="UV Index & Cloud Cover — Next 24 h", **PLOTLY_LAYOUT)
    fig.update_yaxes(title_text="UV Index", secondary_y=False, gridcolor="#dfe6e9")
    fig.update_yaxes(title_text="Cloud %", secondary_y=True, range=[0, 110])
    return fig


def chart_rain_probability(df_h: pd.DataFrame):
    next48 = df_h.head(48)
    colors = [
        "#e74c3c" if (p or 0) >= 70 else
        "#e67e22" if (p or 0) >= 40 else
        "#3498db" for p in next48["precip_prob"]
    ]
    fig = go.Figure(go.Bar(
        x=next48["time"], y=next48["precip_prob"],
        marker_color=colors, name="Precip. Probability %",
    ))
    fig.update_layout(title="Precipitation Probability — Next 48 h", **PLOTLY_LAYOUT)
    fig.update_yaxes(range=[0, 105], title_text="%", gridcolor="#dfe6e9")
    return fig


# ═══════════════════════════════════════════════════════════════
# MAIN UI
# ═══════════════════════════════════════════════════════════════
def main():
    # ── Sidebar ───────────────────────────────────────────────
    with st.sidebar:
        st.markdown("## ⛅ Weather App")
        st.markdown("---")

        city = st.selectbox("📍 Select City", list(CITIES.keys()), index=2)

        # Custom lat/lon
        lat, lon, tz = CITIES[city]
        if city == "Custom…":
            col1, col2 = st.columns(2)
            lat = col1.number_input("Latitude",  value=18.52, format="%.4f")
            lon = col2.number_input("Longitude", value=73.86, format="%.4f")
            city = f"Custom ({lat:.2f}, {lon:.2f})"
            tz  = "UTC"

        st.markdown("---")
        simulate = st.toggle("🔌 Simulation Mode", value=False,
                             help="Use random data — no internet needed")
        auto_refresh = st.toggle("🔄 Auto-Refresh", value=False)
        if auto_refresh:
            refresh_mins = st.slider("Refresh every (min)", 5, 60, 15)

        st.markdown("---")
        st.markdown("**Data source:**")
        st.caption("🌐 Open-Meteo (free, no key)" if not simulate
                   else "🖥️ Simulation (offline demo)")

        st.markdown("---")
        if st.button("🔄 Refresh Now", use_container_width=True):
            st.cache_data.clear()

        st.markdown("---")
        st.caption("Weather Forecast & Alert Application\n\nBuilt with Python + Streamlit")

    # ── Load data ─────────────────────────────────────────────
    with st.spinner(f"Fetching weather for **{city}** …"):
        try:
            data = load_weather(city, lat, lon, tz, simulate)
        except Exception as e:
            st.error(f"❌ Failed to load weather: {e}")
            st.stop()

    current = data.get("current_weather", {})
    df_h, df_d = parse_to_df(data)
    alerts = evaluate_from_raw(data)

    # ── Header ────────────────────────────────────────────────
    mode_badge = "🔌 Simulation" if data.get("_simulated") else "🌐 Live"
    st.markdown(f"# ⛅ Weather Forecast & Alert Dashboard")
    st.markdown(
        f"**{city}** &nbsp;|&nbsp; "
        f"{mode_badge} &nbsp;|&nbsp; "
        f"Updated: {dt.datetime.now().strftime('%Y-%m-%d %H:%M')}"
    )
    st.markdown("---")

    # ── ALERTS ────────────────────────────────────────────────
    if alerts:
        st.markdown("### 🚨 Active Weather Alerts")
        for a in alerts:
            css_class = f"alert-{a['severity']}"
            st.markdown(
                f"""<div class="{css_class}">
                    <div class="alert-title">{a['icon']} {a['label']} — {a['severity'].upper()}</div>
                    <div class="alert-desc">{a['description']}</div>
                </div>""",
                unsafe_allow_html=True,
            )
    else:
        st.markdown(
            '<div class="alert-ok">✅ <strong>All Clear</strong> — No active weather alerts.</div>',
            unsafe_allow_html=True,
        )
    st.markdown("")

    # ── CURRENT CONDITIONS ────────────────────────────────────
    st.markdown("### 🌡️ Current Conditions")
    wcode = int(current.get("weathercode", 0) or 0)
    w_label = WMO_CODES.get(wcode, "Unknown")
    w_emoji = WMO_EMOJI.get(wcode, "🌡️")
    temp    = current.get("temperature", "–")
    wind_k  = wind_ms_to_kmh(current.get("windspeed", 0) / 3.6)   # API gives km/h for current
    wind_k  = current.get("windspeed", "–")   # Open-Meteo current_weather.windspeed is km/h

    # Pull more detail from first hourly row
    h0 = df_h.iloc[0] if not df_h.empty else {}
    humidity_now = h0.get("humidity", "–") if not df_h.empty else "–"
    precip_now   = h0.get("precip_mm", "–") if not df_h.empty else "–"
    uv_now       = h0.get("uv", "–") if not df_h.empty else "–"
    vis_now      = h0.get("visibility_km", "–") if not df_h.empty else "–"
    uv_lbl, uv_clr = uv_level(uv_now if uv_now != "–" else None)

    # Today's daily data
    d0 = df_d.iloc[0] if not df_d.empty else {}
    sunrise_str = str(d0.get("sunrise", "–")).split("T")[-1][:5] if not df_d.empty else "–"
    sunset_str  = str(d0.get("sunset",  "–")).split("T")[-1][:5] if not df_d.empty else "–"
    tmax_today  = d0.get("tmax_c", "–") if not df_d.empty else "–"
    tmin_today  = d0.get("tmin_c", "–") if not df_d.empty else "–"

    col1, col2, col3, col4, col5, col6 = st.columns(6)
    metrics = [
        (col1, f"{w_emoji} {w_label}", f"{temp}", "°C"),
        (col2, "💧 Humidity",          f"{humidity_now}", "%"),
        (col3, "💨 Wind",              f"{wind_k}", "km/h"),
        (col4, f"🕶️ UV  {uv_clr}",     f"{uv_now}", uv_lbl),
        (col5, "☀️🌙 Today",          f"{tmax_today}/{tmin_today}", "°C"),
        (col6, "🌅🌇 Rise/Set",       f"{sunrise_str}", f"/{sunset_str}"),
    ]
    for col, label, val, unit in metrics:
        col.markdown(
            f"""<div class="metric-card">
                <div class="label">{label}</div>
                <div class="value">{val}</div>
                <div class="unit">{unit}</div>
            </div>""",
            unsafe_allow_html=True,
        )

    st.markdown("---")

    # ── CHARTS ────────────────────────────────────────────────
    st.markdown("### 📈 Forecast Charts")

    tab1, tab2, tab3, tab4, tab5 = st.tabs([
        "🌡️ 24h Temp & Rain",
        "📅 7-Day Outlook",
        "💨 Wind & Humidity",
        "☀️ UV & Cloud",
        "🌧️ Rain Probability",
    ])

    with tab1:
        st.plotly_chart(chart_24h_temp(df_h, city), use_container_width=True)

    with tab2:
        st.plotly_chart(chart_7day(df_d), use_container_width=True)
        # 7-day table
        df_show = df_d.copy()
        df_show["date"] = df_show["date"].dt.strftime("%a, %d %b")
        df_show.columns = [
            "Date", "Max °C", "Min °C", "Rain mm",
            "Rain Prob %", "Wind Max m/s", "UV Max", "Sunrise", "Sunset"
        ]
        df_show["Sunrise"] = df_show["Sunrise"].astype(str).str.split("T").str[-1].str[:5]
        df_show["Sunset"]  = df_show["Sunset"].astype(str).str.split("T").str[-1].str[:5]
        st.dataframe(df_show.reset_index(drop=True), use_container_width=True)

    with tab3:
        st.plotly_chart(chart_wind_humidity(df_h), use_container_width=True)

    with tab4:
        st.plotly_chart(chart_uv_cloud(df_h), use_container_width=True)

    with tab5:
        st.plotly_chart(chart_rain_probability(df_h), use_container_width=True)

    st.markdown("---")

    # ── HOURLY TABLE ─────────────────────────────────────────
    with st.expander("📋 Hourly Data Table (next 48 h)", expanded=False):
        df_show_h = df_h.head(48).copy()
        df_show_h["time"] = df_show_h["time"].dt.strftime("%a %d %b %H:%M")
        df_show_h.columns = [
            "Time", "Temp °C", "Humidity %", "Precip mm",
            "Precip Prob %", "Wind m/s", "Gust m/s", "Cloud %",
            "UV", "Pressure hPa", "Visibility km"
        ]
        st.dataframe(df_show_h.reset_index(drop=True), use_container_width=True)

    # ── DOWNLOADS ─────────────────────────────────────────────
    st.markdown("### 📥 Download Reports")
    col_dl1, col_dl2, col_dl3 = st.columns(3)

    # Build hourly list for report functions
    hourly_list = df_h.rename(columns={
        "time": "ts", "temp_c": "temp_c", "humidity": "humidity",
        "precip_mm": "precip_mm", "precip_prob": "precip_prob",
        "wind_ms": "wind_ms", "wind_gust": "wind_gust_ms",
        "cloud": "cloud_pct", "uv": "uv",
        "pressure": "pressure_hpa", "visibility_km": "visibility_km",
    }).to_dict("records")

    daily_list = df_d.rename(columns={
        "date": "date", "tmax_c": "tmax_c", "tmin_c": "tmin_c",
        "rain_mm": "rain_mm", "rain_prob": "rain_prob",
        "wind_max": "wind_max_ms", "uv_max": "uv_max",
    }).to_dict("records")

    with col_dl1:
        hourly_csv_path = save_hourly_csv(hourly_list, city)
        with open(hourly_csv_path, "rb") as f:
            st.download_button(
                "📊 Hourly CSV (48 h)",
                data=f.read(),
                file_name=os.path.basename(hourly_csv_path),
                mime="text/csv",
                use_container_width=True,
            )

    with col_dl2:
        daily_csv_path = save_daily_csv(daily_list, city)
        with open(daily_csv_path, "rb") as f:
            st.download_button(
                "📅 7-Day CSV",
                data=f.read(),
                file_name=os.path.basename(daily_csv_path),
                mime="text/csv",
                use_container_width=True,
            )

    with col_dl3:
        report_path = save_text_report(city, current, daily_list, alerts)
        with open(report_path, "rb") as f:
            st.download_button(
                "📄 Markdown Report",
                data=f.read(),
                file_name=os.path.basename(report_path),
                mime="text/markdown",
                use_container_width=True,
            )

    # ── ALERT SUMMARY TABLE ───────────────────────────────────
    if alerts:
        st.markdown("### 🚨 Alert Summary")
        df_alerts = pd.DataFrame(alerts)[["icon", "label", "severity", "description"]]
        df_alerts.columns = ["Icon", "Alert", "Severity", "Description"]
        st.dataframe(df_alerts, use_container_width=True)

    # ── FOOTER ────────────────────────────────────────────────
    st.markdown("---")
    st.markdown(
        "<center>🌦️ <strong>Weather Forecast & Alert Application</strong> "
        "| Built with Python + Streamlit + Open-Meteo | "
        "GitHub Proof-of-Work Project</center>",
        unsafe_allow_html=True,
    )

    # ── Auto-refresh ─────────────────────────────────────────
    if auto_refresh:
        time.sleep(refresh_mins * 60)
        st.cache_data.clear()
        st.rerun()


if __name__ == "__main__":
    main()


