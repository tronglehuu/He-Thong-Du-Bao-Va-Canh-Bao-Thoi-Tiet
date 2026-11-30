"""
src/i18n_vi.py
Việt hóa phần hiển thị (nhãn, mô tả cảnh báo, mức độ, mã thời tiết).
Mã cảnh báo gốc (RAIN_SOON, HEAVY_RAIN...) giữ nguyên để logic không đổi.
"""

ALERT_VI = {
    "RAIN_SOON": (
        "Sắp có mưa",
        "Xác suất mưa từ 60% trở lên trong 12 giờ tới. Nên mang theo áo mưa/ô.",
    ),
    "HEAVY_RAIN": (
        "Mưa lớn",
        "Tổng lượng mưa từ 10 mm trở lên trong 24 giờ tới. Cẩn thận ngập úng, hạn chế di chuyển nơi trũng thấp.",
    ),
    "HEAT_WAVE": (
        "Nắng nóng gay gắt",
        "Nhiệt độ cao nhất ngày mai từ 40 °C trở lên. Uống đủ nước, tránh ra ngoài giữa trưa.",
    ),
    "HIGH_TEMP": (
        "Nhiệt độ cao",
        "Nhiệt độ cao nhất ngày mai từ 35 °C trở lên. Hạn chế hoạt động ngoài trời lúc nắng gắt.",
    ),
    "COLD_WAVE": (
        "Rét đậm",
        "Nhiệt độ thấp nhất ngày mai từ 5 °C trở xuống. Giữ ấm, chú ý người già và trẻ nhỏ.",
    ),
    "WIND_HIGH": (
        "Gió mạnh",
        "Gió giật từ 15 m/s (54 km/h) trở lên trong 24 giờ tới. Chú ý biển báo, cây cối, vật dụng ngoài trời.",
    ),
    "WIND_STORM": (
        "Gió bão",
        "Gió giật từ 25 m/s (90 km/h) trở lên trong 24 giờ tới. Ở trong nhà, tránh xa cửa kính và cây lớn.",
    ),
    "UV_HIGH": (
        "Chỉ số UV cao",
        "Chỉ số UV hôm nay từ 8 trở lên. Dùng kem chống nắng, đội mũ, đeo kính.",
    ),
    "UV_EXTREME": (
        "Chỉ số UV cực cao",
        "Chỉ số UV hôm nay từ 11 trở lên. Hạn chế ra ngoài vào giữa ngày.",
    ),
    "HIGH_HUMIDITY": (
        "Độ ẩm cao",
        "Độ ẩm từ 85% trở lên trong 12 giờ tới. Trời oi bức, dễ nồm ẩm.",
    ),
    "LOW_VISIBILITY": (
        "Tầm nhìn thấp",
        "Tầm nhìn dưới 1 km (sương mù) trong 12 giờ tới. Lái xe chậm, bật đèn sương mù.",
    ),
}

SEVERITY_VI = {"critical": "Nghiêm trọng", "warn": "Cảnh báo", "info": "Thông tin"}
SEVERITY_TAG_VI = {"critical": "NGHIÊM TRỌNG", "warn": "CẢNH BÁO", "info": "THÔNG TIN"}

WEEKDAY_VI = ["Thứ Hai", "Thứ Ba", "Thứ Tư", "Thứ Năm", "Thứ Sáu", "Thứ Bảy", "Chủ Nhật"]

WMO_VI = {
    0: "Trời quang", 1: "Ít mây", 2: "Có mây", 3: "Nhiều mây",
    45: "Sương mù", 48: "Sương mù đóng băng", 51: "Mưa phùn nhẹ", 53: "Mưa phùn",
    55: "Mưa phùn dày", 61: "Mưa nhẹ", 63: "Mưa vừa", 65: "Mưa to",
    71: "Tuyết nhẹ", 73: "Tuyết", 75: "Tuyết dày", 77: "Hạt tuyết",
    80: "Mưa rào nhẹ", 81: "Mưa rào", 82: "Mưa rào dữ dội",
    85: "Mưa tuyết nhẹ", 86: "Mưa tuyết dày",
    95: "Dông", 96: "Dông kèm mưa đá", 99: "Dông mạnh kèm mưa đá",
}


def alert_vi(alert: dict) -> dict:
    """Trả về bản sao của cảnh báo với label/description bằng tiếng Việt."""
    label, desc = ALERT_VI.get(alert.get("code"), (alert.get("label"), alert.get("description")))
    out = dict(alert)
    out["label"] = label
    out["description"] = desc
    out["severity_vi"] = SEVERITY_VI.get(alert.get("severity"), alert.get("severity", ""))
    return out


def alerts_vi(alerts: list) -> list:
    return [alert_vi(a) for a in alerts]


def format_date_vi(d) -> str:
    """'Thứ Bảy, 28/11/2026' từ date/datetime hoặc chuỗi ISO."""
    import datetime as dt
    if isinstance(d, str):
        d = dt.datetime.fromisoformat(d[:10])
    return f"{WEEKDAY_VI[d.weekday()]}, {d.strftime('%d/%m/%Y')}"


def weather_vi(code) -> str:
    try:
        return WMO_VI.get(int(code), "Không rõ")
    except (TypeError, ValueError):
        return "Không rõ"
