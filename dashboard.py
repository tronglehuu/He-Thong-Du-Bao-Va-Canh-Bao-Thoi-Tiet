"""
dashboard.py
Weather Forecast & Alert Application - Streamlit Dashboard (tiếng Việt)
===================================================================
  - Chọn thành phố (10 thành phố VN trong DB) hoặc nhập tọa độ tùy chỉnh
  - Dữ liệu thật (Open-Meteo) hoặc giả lập (có kịch bản để demo)
  - Thẻ thời tiết hiện tại, banner cảnh báo gọn, 5 biểu đồ Plotly
  - Tải CSV / Markdown (tạo trong bộ nhớ, không ghi file mỗi lần render)
  - Tab Email: đăng ký theo thành phố, gửi thử, gửi cảnh báo, lịch sử
Chạy:
    streamlit run dashboard.py
"""
import datetime as dt
import os
import sqlite3
import sys

import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from dotenv import load_dotenv
from plotly.subplots import make_subplots

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)
load_dotenv(os.path.join(ROOT, ".env"))

from db.init_db import DB_PATH, init_db
from notify import subscriptions as subs
from notify.alert import dispatch_if_new
from notify.email_service import (
    EmailSendError,
    is_valid_email,
    load_email_config,
    mask_email,
    send_test_email,
)
from src.i18n_vi import SEVERITY_TAG_VI, alerts_vi, format_date_vi, weather_vi
from src.ingest import SCENARIOS, fetch_and_store
from src.report import daily_csv_bytes, hourly_csv_bytes, text_report_str
from src.rules import evaluate_from_raw

st.set_page_config(page_title="Dự báo & Cảnh báo thời tiết", page_icon="⛅",
                   layout="wide", initial_sidebar_state="expanded")

# ── CSS: chỉ dùng màu cố định cho thẻ/banner (chữ trắng trên nền đậm) nên đọc được
#    ở cả giao diện sáng lẫn tối; phần còn lại theo theme của Streamlit. ──────────
st.markdown("""
<style>
.stDeployButton, [data-testid="stAppDeployButton"], [data-testid="stToolbarActions"] { display: none !important; }
.main .block-container { padding-top: 1.5rem; max-width: 1200px; }
.metrics-grid {
    display: grid;
    grid-template-columns: repeat(6, minmax(0, 1fr));
    gap: .55rem;
    margin: .35rem 0 .75rem 0;
}
@media (max-width: 1024px) {
    .metrics-grid { grid-template-columns: repeat(3, minmax(0, 1fr)); }
}
@media (max-width: 640px) {
    .metrics-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}
.metric-card {
    background: rgba(127,140,160,.12);
    border: 1px solid rgba(127,140,160,.25); border-top: 3px solid #3b82f6;
    border-radius: 10px; padding: .65rem .4rem; text-align: center;
    min-height: 105px;
    display: flex; flex-direction: column; justify-content: center; align-items: center;
    box-sizing: border-box; overflow: hidden;
}
.metric-card .label { font-size: .8rem; opacity: .85; margin-bottom: .25rem; white-space: nowrap; text-overflow: ellipsis; overflow: hidden; max-width: 100%; }
.metric-card .value { font-size: clamp(1.15rem, 1.6vw, 1.55rem); font-weight: 700; line-height: 1.2; white-space: nowrap; max-width: 100%; overflow: hidden; text-overflow: ellipsis; }
.metric-card .value.value-pair { font-size: clamp(0.95rem, 1.15vw, 1.25rem); font-weight: 600; letter-spacing: -0.3px; }
.metric-card .t-sep { opacity: .45; font-size: .85em; margin: 0 2px; }
.metric-card .t-high { color: #f87171; font-weight: 700; }
.metric-card .t-low  { color: #60a5fa; font-weight: 700; }
.metric-card .t-rise { color: #fbbf24; font-weight: 600; }
.metric-card .t-set  { color: #fb923c; font-weight: 600; }
.metric-card .unit  { font-size: .75rem; opacity: .65; margin-top: .15rem; white-space: nowrap; text-overflow: ellipsis; overflow: hidden; max-width: 100%; }
.alert-box { border-radius: 8px; padding: .7rem 1.1rem; color: #fff; margin-bottom: .45rem; }
.alert-critical { background: linear-gradient(90deg,#c0392b,#e74c3c); border-left: 5px solid #922b21; }
.alert-warn     { background: linear-gradient(90deg,#d35400,#e67e22); border-left: 5px solid #a04000; }
.alert-info     { background: linear-gradient(90deg,#1a5276,#2980b9); border-left: 5px solid #154360; }
.alert-ok       { background: rgba(34,197,94,.14); border: 1px solid rgba(34,197,94,.45);
                  border-left: 5px solid #22c55e; border-radius: 8px; padding: .7rem 1.1rem; }
.info-row { display: flex; flex-wrap: wrap; gap: .5rem; margin: .25rem 0 .5rem; }
.chip { display: inline-block; padding: .3rem .75rem; border-radius: 999px; font-size: .9rem;
        background: rgba(127,140,160,.16); border: 1px solid rgba(127,140,160,.35); white-space: nowrap; }
.alert-title { font-weight: 700; }
.alert-desc  { font-size: .85rem; opacity: .95; margin-top: .15rem; }
</style>
""", unsafe_allow_html=True)

WMO_EMOJI = {
    0: "☀️", 1: "🌤️", 2: "⛅", 3: "☁️", 45: "🌫️", 48: "🌫️", 51: "🌦️", 53: "🌧️",
    55: "🌧️", 61: "🌦️", 63: "🌧️", 65: "🌧️", 71: "❄️", 73: "🌨️", 75: "🌨️",
    80: "🌦️", 81: "🌧️", 82: "⛈️", 95: "⛈️", 96: "⛈️", 99: "⛈️",
}
SCENARIO_VI = {
    "normal": "Bình thường", "storm": "Bão / mưa lớn",
    "heat": "Nắng nóng", "cold": "Rét đậm",
}
CUSTOM = "Tùy chỉnh (nhập tọa độ)…"


# ── Dữ liệu ───────────────────────────────────────────────────────────────────
@st.cache_data(ttl=60, show_spinner=False)
def load_cities() -> dict:
    init_db()
    con = sqlite3.connect(DB_PATH)
    rows = con.execute("SELECT id, name, lat, lon, tz FROM locations").fetchall()
    con.close()
    top5 = ["Hà Nội", "TP. Hồ Chí Minh", "Hải Phòng", "Đà Nẵng", "Cần Thơ"]
    top_rows = [r for r in rows if r[1] in top5]
    top_rows.sort(key=lambda r: top5.index(r[1]))
    other_rows = [r for r in rows if r[1] not in top5]
    other_rows.sort(key=lambda r: r[1])
    sorted_rows = top_rows + other_rows
    return {name: (lid, lat, lon, tz) for lid, name, lat, lon, tz in sorted_rows}


def get_or_create_location(name: str, lat: float, lon: float, tz: str) -> int:
    con = sqlite3.connect(DB_PATH)
    row = con.execute("SELECT id FROM locations WHERE lat=? AND lon=?", (lat, lon)).fetchone()
    if row:
        loc_id = row[0]
    else:
        cur = con.execute("INSERT INTO locations(name,lat,lon,tz) VALUES (?,?,?,?)",
                          (name, lat, lon, tz))
        con.commit()
        loc_id = cur.lastrowid
    con.close()
    return loc_id


@st.cache_data(ttl=900, show_spinner=False)
def load_weather(loc_id: int, lat: float, lon: float, tz: str,
                 simulate: bool, scenario: str, nonce: int) -> dict:
    """`nonce` đổi khi người dùng bấm Làm mới để bỏ cache."""
    return fetch_and_store(loc_id=loc_id, lat=lat, lon=lon, tz=tz,
                           simulate=simulate, db=DB_PATH, scenario=scenario)


def parse_to_df(data: dict):
    h, d = data["hourly"], data["daily"]
    n = len(h["time"])

    def hg(key):
        return h.get(key) or [None] * n

    df_h = pd.DataFrame({
        "time": pd.to_datetime(h["time"]),
        "temp_c": hg("temperature_2m"),
        "humidity": hg("relative_humidity_2m"),
        "precip_mm": hg("precipitation"),
        "precip_prob": hg("precipitation_probability"),
        "wind_ms": hg("wind_speed_10m"),
        "wind_gust": hg("wind_gusts_10m"),
        "cloud": hg("cloud_cover"),
        "uv": hg("uv_index"),
        "pressure": hg("pressure_msl"),
        "visibility_km": [None if v is None else v / 1000 for v in hg("visibility")],
    })
    nd = len(d["time"])

    def dg(key):
        return d.get(key) or [None] * nd

    df_d = pd.DataFrame({
        "date": pd.to_datetime(d["time"]),
        "tmax_c": dg("temperature_2m_max"), "tmin_c": dg("temperature_2m_min"),
        "rain_mm": dg("precipitation_sum"), "rain_prob": dg("precipitation_probability_max"),
        "wind_max": dg("wind_speed_10m_max"), "uv_max": dg("uv_index_max"),
        "sunrise": dg("sunrise"), "sunset": dg("sunset"),
    })
    return df_h, df_d


def local_now(data: dict) -> dt.datetime:
    """Giờ địa phương của thành phố (lấy từ dữ liệu, đã theo múi giờ thành phố)."""
    t = (data.get("current_weather") or {}).get("time")
    try:
        return dt.datetime.fromisoformat(str(t))
    except (TypeError, ValueError):
        return dt.datetime.now()


def upcoming(df_h: pd.DataFrame, now: dt.datetime, hours: int) -> pd.DataFrame:
    floor = pd.Timestamp(now).floor("h")
    out = df_h[df_h["time"] >= floor]
    return (out if not out.empty else df_h).head(hours)


# ── Biểu đồ (không ép màu nền: theo theme sáng/tối của Streamlit) ───────────────
def _is_dark() -> bool:
    try:
        return (st.get_option("theme.base") or "").lower() == "dark"
    except Exception:
        return False


def _layout(title: str, **extra):
    base = dict(
        title=title, template="plotly_dark" if _is_dark() else "plotly_white",
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        margin=dict(l=10, r=10, t=45, b=10),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
        hovermode="x unified",
    )
    base.update(extra)
    return base


def chart_24h(df_h, now):
    d = upcoming(df_h, now, 24)
    fig = make_subplots(specs=[[{"secondary_y": True}]])
    fig.add_trace(go.Scatter(x=d["time"], y=d["temp_c"], name="Nhiệt độ (°C)",
                             mode="lines+markers", line=dict(color="#e74c3c", width=2.5),
                             hovertemplate="%{y} °C"), secondary_y=False)
    fig.add_trace(go.Bar(x=d["time"], y=d["precip_mm"], name="Mưa (mm)",
                         marker_color="rgba(52,152,219,.6)", hovertemplate="%{y} mm"),
                  secondary_y=True)
    fig.update_layout(**_layout("24 giờ tới: nhiệt độ và lượng mưa"))
    fig.update_yaxes(title_text="°C", secondary_y=False)
    fig.update_yaxes(title_text="mm", secondary_y=True)
    return fig


def chart_7day(df_d):
    labels = [d.strftime("%d/%m") for d in df_d["date"]]
    fig = make_subplots(specs=[[{"secondary_y": True}]])
    fig.add_trace(go.Scatter(x=labels, y=df_d["tmax_c"], name="Cao nhất (°C)",
                             mode="lines+markers", line=dict(color="#e74c3c", width=2),
                             hovertemplate="%{y} °C"), secondary_y=False)
    fig.add_trace(go.Scatter(x=labels, y=df_d["tmin_c"], name="Thấp nhất (°C)",
                             mode="lines+markers", line=dict(color="#3498db", width=2, dash="dot"),
                             fill="tonexty", fillcolor="rgba(52,152,219,.10)",
                             hovertemplate="%{y} °C"), secondary_y=False)
    fig.add_trace(go.Bar(x=labels, y=df_d["rain_mm"], name="Mưa (mm)",
                         marker_color="rgba(41,128,185,.55)", hovertemplate="%{y} mm"),
                  secondary_y=True)
    fig.update_layout(**_layout("Dự báo 7 ngày: nhiệt độ và mưa"))
    fig.update_yaxes(title_text="°C", secondary_y=False)
    fig.update_yaxes(title_text="mm", secondary_y=True)
    return fig


def chart_wind_humidity(df_h, now):
    d = upcoming(df_h, now, 48)
    fig = make_subplots(rows=2, cols=1, shared_xaxes=True, vertical_spacing=.12,
                        subplot_titles=("Tốc độ gió (m/s)", "Độ ẩm tương đối (%)"))
    fig.add_trace(go.Scatter(x=d["time"], y=d["wind_ms"], name="Gió", fill="tozeroy",
                             fillcolor="rgba(155,89,182,.25)", line=dict(color="#8e44ad", width=2),
                             hovertemplate="%{y} m/s"), row=1, col=1)
    fig.add_trace(go.Scatter(x=d["time"], y=d["wind_gust"], name="Gió giật",
                             line=dict(color="#c0392b", width=1.5, dash="dot"),
                             hovertemplate="%{y} m/s"), row=1, col=1)
    fig.add_trace(go.Scatter(x=d["time"], y=d["humidity"], name="Độ ẩm", fill="tozeroy",
                             fillcolor="rgba(52,152,219,.2)", line=dict(color="#2980b9", width=2),
                             hovertemplate="%{y}%"), row=2, col=1)
    fig.update_layout(**_layout("Gió và độ ẩm: 48 giờ tới", height=420))
    return fig


def chart_uv_cloud(df_h, now):
    d = upcoming(df_h, now, 24)
    colors = ["#e74c3c" if (v or 0) >= 8 else "#f39c12" if (v or 0) >= 5 else "#27ae60" for v in d["uv"]]
    fig = make_subplots(specs=[[{"secondary_y": True}]])
    fig.add_trace(go.Bar(x=d["time"], y=d["uv"], name="Chỉ số UV", marker_color=colors,
                         hovertemplate="UV %{y}"), secondary_y=False)
    fig.add_trace(go.Scatter(x=d["time"], y=d["cloud"], name="Mây che phủ (%)", mode="lines",
                             line=dict(color="#7f8c8d", width=2), hovertemplate="%{y}%"),
                  secondary_y=True)
    fig.update_layout(**_layout("Chỉ số UV và mây: 24 giờ tới"))
    fig.update_yaxes(title_text="UV", secondary_y=False)
    fig.update_yaxes(title_text="Mây %", secondary_y=True, range=[0, 110])
    return fig


def chart_rain_prob(df_h, now):
    d = upcoming(df_h, now, 48)
    colors = ["#e74c3c" if (p or 0) >= 70 else "#e67e22" if (p or 0) >= 40 else "#3498db"
              for p in d["precip_prob"]]
    fig = go.Figure(go.Bar(x=d["time"], y=d["precip_prob"], marker_color=colors,
                           name="Xác suất mưa", hovertemplate="%{y}%"))
    fig.update_layout(**_layout("Xác suất mưa: 48 giờ tới"))
    fig.update_yaxes(range=[0, 105], title_text="%")
    return fig


# ── Hiển thị ──────────────────────────────────────────────────────────────────
def card(col, label, value, unit=""):
    col.markdown(
        f'<div class="metric-card"><div class="label">{label}</div>'
        f'<div class="value">{value}</div><div class="unit">{unit}</div></div>',
        unsafe_allow_html=True)


def show_alerts(alerts_v: list):
    if not alerts_v:
        st.markdown('<div class="alert-ok">✅ <strong>An toàn</strong> - hiện không có cảnh báo thời tiết.</div>',
                    unsafe_allow_html=True)
        return
    n = {k: sum(1 for a in alerts_v if a["severity"] == k) for k in ("critical", "warn", "info")}
    st.markdown(f"### 🚨 Cảnh báo: {n['critical']} nghiêm trọng · {n['warn']} cảnh báo · {n['info']} thông tin")
    for a in alerts_v:
        if a["severity"] == "info":
            continue   # mức thông tin thu gọn bên dưới
        st.markdown(
            f'<div class="alert-box alert-{a["severity"]}">'
            f'<div class="alert-title">{a["icon"]} {a["label"]} - {SEVERITY_TAG_VI[a["severity"]]}</div>'
            f'<div class="alert-desc">{a["description"]}</div></div>', unsafe_allow_html=True)
    infos = [a for a in alerts_v if a["severity"] == "info"]
    if infos:
        with st.expander(f"ℹ️ {len(infos)} thông tin thêm"):
            for a in infos:
                st.write(f"{a['icon']} **{a['label']}**: {a['description']}")


def fmt_hhmm(value) -> str:
    return str(value).split("T")[-1][:5] if value not in (None, "–") else "–"


def tab_weather(data, city, df_h, df_d, alerts_raw, alerts_v, now):
    cur = data.get("current_weather", {})
    wcode = int(cur.get("weathercode", 0) or 0)
    h0 = upcoming(df_h, now, 1)
    h0 = h0.iloc[0] if not h0.empty else {}
    d0 = df_d.iloc[0] if not df_d.empty else {}

    show_alerts(alerts_v)
    st.markdown("### 🌡️ Hiện tại")

    w_label = f"{WMO_EMOJI.get(wcode, '🌡️')} {weather_vi(wcode)}"
    w_temp = cur.get("temperature", "–")
    w_hum = h0.get("humidity", "–") if len(h0) else "–"
    w_wind = cur.get("windspeed", "–")
    uv = h0.get("uv", "–") if len(h0) else "–"

    tmax = d0.get("tmax_c", "–") if len(d0) else "–"
    tmin = d0.get("tmin_c", "–") if len(d0) else "–"
    if tmax != "–" and tmin != "–":
        pair_temp = f'<span class="t-high">{tmax}°</span><span class="t-sep">/</span><span class="t-low">{tmin}°</span>'
    else:
        pair_temp = "–"

    s_rise = fmt_hhmm(d0.get("sunrise", "–")) if len(d0) else "–"
    s_set = fmt_hhmm(d0.get("sunset", "–")) if len(d0) else "–"
    if s_rise != "–" and s_set != "–":
        pair_sun = f'<span class="t-rise">{s_rise}</span><span class="t-sep">/</span><span class="t-set">{s_set}</span>'
    else:
        pair_sun = "–"

    cards_html = f"""<div class="metrics-grid">
  <div class="metric-card"><div class="label">{w_label}</div><div class="value">{w_temp}</div><div class="unit">°C</div></div>
  <div class="metric-card"><div class="label">💧 Độ ẩm</div><div class="value">{w_hum}</div><div class="unit">%</div></div>
  <div class="metric-card"><div class="label">💨 Gió</div><div class="value">{w_wind}</div><div class="unit">m/s</div></div>
  <div class="metric-card"><div class="label">🕶️ UV</div><div class="value">{uv}</div><div class="unit">chỉ số</div></div>
  <div class="metric-card"><div class="label">☀️ Cao / thấp</div><div class="value value-pair">{pair_temp}</div><div class="unit">°C hôm nay</div></div>
  <div class="metric-card"><div class="label">🌅 Mọc / lặn</div><div class="value value-pair">{pair_sun}</div><div class="unit">giờ địa phương</div></div>
</div>"""
    st.markdown(cards_html, unsafe_allow_html=True)

    st.markdown("### 📈 Biểu đồ dự báo")
    t1, t2, t3, t4, t5 = st.tabs(["🌡️ 24h", "📅 7 ngày", "💨 Gió & ẩm", "☀️ UV & mây", "🌧️ Xác suất mưa"])
    with t1:
        st.plotly_chart(chart_24h(df_h, now), width="stretch")
    with t2:
        st.plotly_chart(chart_7day(df_d), width="stretch")
        show = df_d.copy()
        show["date"] = show["date"].map(format_date_vi)
        show["sunrise"] = show["sunrise"].map(fmt_hhmm)
        show["sunset"] = show["sunset"].map(fmt_hhmm)
        show.columns = ["Ngày", "Cao nhất °C", "Thấp nhất °C", "Mưa mm", "Xác suất mưa %",
                        "Gió max m/s", "UV max", "Mặt trời mọc", "Mặt trời lặn"]
        st.dataframe(show.reset_index(drop=True), width="stretch")
    with t3:
        st.plotly_chart(chart_wind_humidity(df_h, now), width="stretch")
    with t4:
        st.plotly_chart(chart_uv_cloud(df_h, now), width="stretch")
    with t5:
        st.plotly_chart(chart_rain_prob(df_h, now), width="stretch")

    with st.expander("📋 Bảng dữ liệu theo giờ (48 giờ tới)"):
        sh = upcoming(df_h, now, 48).copy()
        sh["time"] = sh["time"].dt.strftime("%d/%m %H:%M")
        sh.columns = ["Thời gian", "Nhiệt độ °C", "Độ ẩm %", "Mưa mm", "Xác suất mưa %", "Gió m/s",
                      "Gió giật m/s", "Mây %", "UV", "Áp suất hPa", "Tầm nhìn km"]
        st.dataframe(sh.reset_index(drop=True), width="stretch")

    st.markdown("### 📥 Tải báo cáo")
    hourly_list = upcoming(df_h, now, 48).rename(columns={
        "time": "ts", "wind_gust": "wind_gust_ms", "wind_ms": "wind_ms", "cloud": "cloud_pct",
        "pressure": "pressure_hpa"}).to_dict("records")
    daily_list = df_d.rename(columns={"wind_max": "wind_max_ms"}).to_dict("records")
    stamp = dt.datetime.now().strftime("%Y%m%d_%H%M")
    safe = "".join(c if c.isalnum() else "_" for c in city)
    c1, c2, c3 = st.columns(3)
    c1.download_button("📊 CSV theo giờ (48h)", hourly_csv_bytes(hourly_list),
                       file_name=f"{safe}_theo_gio_{stamp}.csv", mime="text/csv", width="stretch")
    c2.download_button("📅 CSV 7 ngày", daily_csv_bytes(daily_list),
                       file_name=f"{safe}_7_ngay_{stamp}.csv", mime="text/csv", width="stretch")
    c3.download_button("📄 Báo cáo Markdown",
                       text_report_str(city, cur, daily_list, alerts_raw).encode("utf-8"),
                       file_name=f"{safe}_bao_cao_{stamp}.md", mime="text/markdown", width="stretch")


def tab_email(loc_id, city, alerts_raw, data, df_d):
    cfg = load_email_config()
    st.markdown("### 📧 Thông báo qua email")
    missing = cfg.missing()
    if not cfg.enabled:
        st.warning("Email đang tắt (EMAIL_ENABLED=false trong .env).")
    elif missing:
        st.warning(f"Chưa cấu hình gửi email. Thiếu trong `.env`: **{', '.join(missing)}**. "
                   "Sao chép `.env.example` thành `.env` rồi điền Gmail + App Password.")
    else:
        st.success(f"Sẵn sàng gửi từ {mask_email(cfg.user)} qua {cfg.host}:{cfg.port}.")

    # --- Đăng ký ---
    st.markdown("#### Đăng ký nhận cảnh báo theo thành phố")
    cities = load_cities()
    with st.form("sub_form", clear_on_submit=True):
        email = st.text_input("Email nhận")
        picked = st.multiselect("Thành phố", list(cities.keys()), default=[city] if city in cities else [])
        c1, c2 = st.columns(2)
        sev = c1.selectbox("Gửi từ mức", ["warn", "critical", "info"], index=0,
                           format_func=lambda s: {"warn": "Cảnh báo trở lên", "critical": "Chỉ nghiêm trọng",
                                                  "info": "Tất cả (cả thông tin)"}[s])
        digest = c2.checkbox("Nhận bản tin 07:00 hằng ngày", value=True)
        if st.form_submit_button("Đăng ký", type="primary"):
            if not is_valid_email(email):
                st.error("Email không hợp lệ.")
            elif not picked:
                st.error("Hãy chọn ít nhất một thành phố.")
            else:
                for c in picked:
                    subs.subscribe(email, c, min_severity=sev, daily_digest=digest)
                st.success(f"Đã đăng ký {email} cho {len(picked)} thành phố.")
                st.rerun()

    rows = subs.list_subscriptions()
    if rows:
        st.markdown("#### Danh sách đăng ký")
        for r in rows:
            c = st.columns([3, 2, 2, 2, 1, 1])
            c[0].write(r["email"])
            c[1].write(r["city"])
            c[2].write({"info": "Tất cả", "warn": "Từ cảnh báo", "critical": "Nghiêm trọng"}[r["min_severity"]])
            c[3].write("Có bản tin" if r["daily_digest"] else "Không bản tin")
            if c[4].button("⏸" if r["active"] else "▶", key=f"tg{r['id']}",
                           help="Tạm dừng / bật lại"):
                subs.set_active(r["id"], not r["active"])
                st.rerun()
            if c[5].button("🗑", key=f"rm{r['id']}", help="Xóa"):
                subs.delete_by_id(r["id"])
                st.rerun()
    else:
        st.info("Chưa có ai đăng ký. Nếu thành phố chưa có người đăng ký, hệ thống dùng `ALERT_EMAIL` trong .env.")

    # --- Hành động ---
    st.markdown("#### Gửi thử")
    a1, a2 = st.columns(2)
    test_to = a1.text_input("Gửi thư thử tới", value=(cfg.default_recipients[0] if cfg.default_recipients else ""))
    if a1.button("📨 Gửi email thử", disabled=bool(missing) or not cfg.enabled):
        if not is_valid_email(test_to):
            st.error("Email không hợp lệ.")
        else:
            try:
                send_test_email(cfg, test_to)
                st.success(f"Đã gửi thư thử tới {mask_email(test_to)}. Kiểm tra cả hộp Spam.")
            except EmailSendError as e:
                st.error(str(e))

    a2.write(f"Cảnh báo hiện tại của **{city}**: {len(alerts_raw)}")
    if a2.button("🚨 Gửi cảnh báo hiện tại qua email", disabled=bool(missing) or not cfg.enabled or not alerts_raw):
        from jobs.refresh import _daily_rows
        sent = dispatch_if_new(loc_id, city, alerts_raw, cfg=cfg,
                               current=data.get("current_weather"), daily_rows=_daily_rows(data))
        if sent:
            st.success(f"Đã gửi tới: {', '.join(sent)}")
        else:
            st.info("Không gửi thư nào: chưa có người nhận, hoặc cảnh báo này đã được gửi trong "
                    f"{cfg.debounce_hours} giờ qua.")

    # --- Lịch sử ---
    st.markdown("#### Lịch sử thông báo gần đây")
    con = sqlite3.connect(DB_PATH)
    hist = pd.read_sql_query(
        "SELECT sent_at AS 'Thời điểm (UTC)', kind AS 'Loại', recipient AS 'Người nhận', "
        "status AS 'Trạng thái', subject AS 'Tiêu đề', error AS 'Lỗi' "
        "FROM notification_log ORDER BY id DESC LIMIT 10", con)
    con.close()
    if hist.empty:
        st.caption("Chưa có thông báo nào.")
    else:
        st.dataframe(hist, width="stretch", hide_index=True)


# ── Giao diện chính ───────────────────────────────────────────────────────────
def main():
    cities = load_cities()
    if "nonce" not in st.session_state:
        st.session_state.nonce = 0

    with st.sidebar:
        st.markdown("## ⛅ Thời tiết & Cảnh báo")
        names = [*cities.keys(), CUSTOM]
        choice = st.selectbox("📍 Thành phố", names, index=0)
        if choice == CUSTOM:
            c1, c2 = st.columns(2)
            lat = c1.number_input("Vĩ độ", value=21.0285, format="%.4f")
            lon = c2.number_input("Kinh độ", value=105.8542, format="%.4f")
            city = f"Tọa độ ({lat:.2f}, {lon:.2f})"
            tz = "auto"          # Open-Meteo tự xác định múi giờ theo tọa độ
            loc_id = get_or_create_location(city, lat, lon, tz)
        else:
            loc_id, lat, lon, tz = cities[choice]
            city = choice

        st.markdown("---")
        simulate = st.toggle("🔌 Chế độ giả lập", value=False, help="Dữ liệu ngẫu nhiên, không cần mạng")
        scenario = "normal"
        if simulate:
            scenario = st.selectbox("Kịch bản", SCENARIOS, format_func=lambda s: SCENARIO_VI[s],
                                    help="Chọn 'Bão' / 'Nắng nóng' / 'Rét đậm' để có cảnh báo khi demo")
        auto = st.toggle("🔄 Tự làm mới", value=False)
        mins = st.slider("Làm mới mỗi (phút)", 5, 60, 15) if auto else 0
        st.caption("🌐 Open-Meteo (miễn phí)" if not simulate else "🖥️ Giả lập (demo offline)")
        if st.button("🔄 Làm mới ngay", width="stretch"):
            st.session_state.nonce += 1
        st.markdown("---")
        st.caption("Python · Streamlit · Open-Meteo · SQLite")

    def render():
        with st.spinner(f"Đang lấy thời tiết {city} ..."):
            try:
                data = load_weather(loc_id, lat, lon, tz, simulate, scenario, st.session_state.nonce)
            except Exception as e:
                st.error(f"❌ Không tải được thời tiết: {e}")
                return
        now = local_now(data)
        df_h, df_d = parse_to_df(data)
        alerts_raw = evaluate_from_raw(data, loc_id, now=now)
        alerts_v = alerts_vi(alerts_raw)

        badge = "🔌 Giả lập" if data.get("_simulated") else "🌐 Dữ liệu thật"
        if data.get("_fallback"):
            badge += " (mất kết nối, đã chuyển sang giả lập)"
        st.markdown("# ⛅ Dự báo & Cảnh báo thời tiết")
        st.markdown(
            '<div class="info-row">'
            f'<span class="chip">📍 {city}</span>'
            f'<span class="chip">{badge}</span>'
            f'<span class="chip">🕒 Giờ địa phương: <b>{now.strftime("%H:%M")}</b>'
            f' · {now.strftime("%d/%m/%Y")}</span>'
            '</div>', unsafe_allow_html=True)
        st.markdown("---")

        tab_w, tab_e = st.tabs(["🌤️ Thời tiết", "📧 Email"])
        with tab_w:
            tab_weather(data, city, df_h, df_d, alerts_raw, alerts_v, now)
        with tab_e:
            tab_email(loc_id, city, alerts_raw, data, df_d)

    if auto:
        st.fragment(render, run_every=f"{mins}m")()
    else:
        render()


if __name__ == "__main__":
    main()
