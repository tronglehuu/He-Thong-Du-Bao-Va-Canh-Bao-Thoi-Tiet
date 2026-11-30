# ⛅ Hệ thống Dự báo & Cảnh báo Thời tiết (Weather Forecast & Alert Application)

[![Python](https://img.shields.io/badge/Python-3.10+-blue.svg)](https://python.org)
[![Streamlit](https://img.shields.io/badge/Streamlit-1.52+-red.svg)](https://streamlit.io)
[![Open-Meteo](https://img.shields.io/badge/API-Open--Meteo-green.svg)](https://open-meteo.com)
[![Tests](https://img.shields.io/badge/Pytest-51%20Passed-brightgreen.svg)](tests/)

> **Đồ án cuối kỳ — Môn: Giới thiệu về Dữ liệu lớn**  
> **Trường Đại học Công nghiệp TP. Hồ Chí Minh (IUH) — Khoa Công nghệ Thông tin**

| Thông tin | Chi tiết |
|---|---|
| **Nhóm thực hiện** | **Lê Hữu Trọng** (MSSV: `22652671`) · **Nguyễn Nhất Huy** (MSSV: `23716481`) |
| **Lớp / Khóa** | `420300232901` — Khóa `K19` |
| **Giảng viên hướng dẫn** | **TS. Bùi Thanh Hùng** |

---

## 🎯 Giới thiệu

**Weather Forecast & Alert Application** là hệ thống thu thập, lưu trữ, phân tích và cảnh báo thời tiết tự động xây dựng hoàn toàn bằng **Python**. Hệ thống kết nối trực tiếp **Open-Meteo REST API** (miễn phí, không cần API Key) cho toàn bộ **63 tỉnh, thành phố Việt Nam** cùng tọa độ tùy chọn, lưu trữ vào **SQLite (7 bảng)**, đánh giá **11 quy tắc cảnh báo phân cấp**, trực quan hóa qua **Streamlit & Plotly** và chủ động gửi **email cảnh báo tiếng Việt** theo từng thành phố với cơ chế chống spam **Debounce 12 giờ**.

---

## ✨ Tính năng nổi bật

- 🌐 **Dữ liệu thời gian thực** qua Open-Meteo (12 biến theo giờ × 168 giờ và 8 biến theo ngày × 7 ngày), chuẩn hóa sẵn đơn vị gió `m/s` và tự động nhận diện múi giờ (`timezone=auto`).
- 📍 **Đầy đủ 63 tỉnh, thành phố Việt Nam** (5 TP trực thuộc TW đứng đầu) + hỗ trợ nhập tọa độ `(vĩ độ, kinh độ)` tùy chỉnh.
- 🔌 **Chế độ giả lập & chịu lỗi mềm (Graceful Degradation)**: Tự động chuyển sang bộ mô phỏng **4 kịch bản** (`Bình thường`, `Bão / mưa lớn`, `Nắng nóng`, `Rét đậm`) khi mất kết nối mạng để ứng dụng không bao giờ bị lỗi sập.
- 🚨 **Rule Engine 11 quy tắc cảnh báo**: Phân 3 cấp độ (*Nghiêm trọng*, *Cảnh báo*, *Thông tin*), lọc khung giờ từ **thời điểm địa phương hiện tại** (`_from_now`), tự khử trùng cảnh báo nhẹ khi có cảnh báo nặng cùng loại và Việt hóa hoàn toàn (kèm 28 mã thời tiết WMO).
- 📊 **Dashboard tương tác**: 6 thẻ chỉ số responsive (CSS Grid), **5 biểu đồ Plotly** hỗ trợ Light/Dark mode, bảng 48 giờ và chế độ **tự động làm mới** không chặn (`st.fragment`).
- 📥 **Xuất báo cáo trong bộ nhớ**: CSV 48 giờ, CSV 7 ngày (mã hóa `UTF-8 BOM` mở đúng tiếng Việt trên Excel, bảo toàn giá trị `0`) và báo cáo Markdown.
- 📧 **Thông báo Gmail SMTP chuyên nghiệp**: Đăng ký theo từng thành phố, gộp cảnh báo vào 1 email đa phần HTML/Plain Text tiếng Việt, **Debounce 12 giờ** (tự gửi lại ngay khi nâng mức), Retry Exponential Backoff (2s–4s–8s) và **bản tin sáng 07:00** hằng ngày.
- ✅ **Chất lượng mã nguồn**: **51 unit tests (Pytest)** đạt 100%, chuẩn PEP8 với **Ruff** và tự động kiểm tra qua **GitHub Actions CI**.

---

## 📸 Giao diện thực tế

### 1. Màn hình chính (Dữ liệu thời gian thực & Biểu đồ 24h)
![Giao diện chính Dashboard](images/dashboard_main.png)

### 2. Chế độ giả lập kịch bản Bão / mưa lớn (Cảnh báo Nghiêm trọng)
![Cảnh báo bão Nghiêm trọng](images/dashboard_storm_alert.png)

### 3. Tab Quản lý đăng ký & Thông báo Email theo thành phố
![Tab quản lý Email](images/dashboard_email_tab.png)

---

## 🏗️ Kiến trúc & Cấu trúc thư mục

```text
Weather-Forecast-Alert-Application/
├── dashboard.py              # Giao diện Web Streamlit (2 tab: Thời tiết & Email)
├── main.py                   # Điểm vào dòng lệnh CLI (9 lệnh quản trị)
├── requirements.txt          # Thư viện lõi đã ghim phiên bản
├── requirements-dev.txt      # Công cụ kiểm thử & kiểm tra tĩnh (pytest, ruff)
├── ruff.toml                 # Cấu hình chuẩn mã nguồn PEP8
├── .env.example              # Mẫu biến môi trường Gmail SMTP
├── .github/workflows/ci.yml  # GitHub Actions CI (chạy Ruff & Pytest tự động)
│
├── db/
│   ├── schema.sql            # Lược đồ 7 bảng SQLite (locations, weather_raw, weather_hourly,
│   │                         # weather_daily, alert_log, subscriptions, notification_log)
│   └── init_db.py            # Khởi tạo CSDL, tự động migration & nạp 63 tỉnh/thành VN
│
├── src/
│   ├── ingest.py             # Thu thập Open-Meteo API, fallback & bộ mô phỏng 4 kịch bản
│   ├── rules.py              # Rule Engine 11 luật, lọc giờ hiện tại & khử trùng cấp độ
│   ├── i18n_vi.py            # Việt hóa 11 cảnh báo, ngày tháng & 28 mã thời tiết WMO
│   └── report.py             # Xuất CSV (UTF-8 BOM, bảo toàn số 0) & Markdown
│
├── notify/
│   ├── alert.py              # Điều phối cảnh báo, Debounce 12h & Bản tin sáng 07:00
│   ├── email_service.py      # Đóng gói email HTML/Text tiếng Việt, SMTP SSL & Retry
│   └── subscriptions.py      # Quản lý đăng ký nhận tin theo từng thành phố
│
├── jobs/
│   └── refresh.py            # Tác vụ nền làm mới hàng loạt & dọn weather_raw quá 7 ngày
│
├── tests/                    # 51 unit tests (Pytest) + 3 smoke tests
└── images/                   # Ảnh chụp màn hình giao diện hệ thống
```

---

## 🚨 Danh sách 11 quy tắc cảnh báo

| Mã luật | Tên tiếng Việt | Điều kiện kích hoạt | Mức độ |
|---|---|---|---|
| `HEAVY_RAIN` | ⛈️ Mưa lớn | Tổng lượng mưa 24 giờ tới ≥ 10 mm | 🔴 Nghiêm trọng |
| `HEAT_WAVE` | 🌡️ Nắng nóng gay gắt | Nhiệt độ cao nhất ngày mai ≥ 40 °C | 🔴 Nghiêm trọng |
| `WIND_STORM` | 🌪️ Gió bão | Gió giật 24 giờ tới ≥ 25 m/s (90 km/h) | 🔴 Nghiêm trọng |
| `UV_EXTREME` | 🔆 Chỉ số UV cực cao | Chỉ số UV cực đại hôm nay ≥ 11 | 🔴 Nghiêm trọng |
| `RAIN_SOON` | 🌧️ Sắp có mưa | Xác suất mưa 12 giờ tới ≥ 60% | ⚠️ Cảnh báo |
| `HIGH_TEMP` | ☀️ Nhiệt độ cao | Nhiệt độ cao nhất ngày mai ≥ 35 °C | ⚠️ Cảnh báo |
| `COLD_WAVE` | 🥶 Rét đậm | Nhiệt độ thấp nhất ngày mai ≤ 5 °C | ⚠️ Cảnh báo |
| `WIND_HIGH` | 💨 Gió mạnh | Gió giật 24 giờ tới ≥ 15 m/s (54 km/h) | ⚠️ Cảnh báo |
| `UV_HIGH` | 🕶️ Chỉ số UV cao | Chỉ số UV cực đại hôm nay ≥ 8 | ⚠️ Cảnh báo |
| `LOW_VISIBILITY` | 🌫️ Tầm nhìn thấp | Tầm nhìn xa 12 giờ tới < 1 km | ⚠️ Cảnh báo |
| `HIGH_HUMIDITY` | 💧 Độ ẩm cao | Độ ẩm tương đối 12 giờ tới ≥ 85% | ℹ️ Thông tin |

---

## ⚙️ Cài đặt & Chạy ứng dụng

### 1. Tải mã nguồn
```bash
git clone https://github.com/tronglehuu/Weather-Forecast-Alert-Application.git
cd Weather-Forecast-Alert-Application
```

### 2. Tạo môi trường ảo & cài đặt thư viện
```bash
# Windows
python -m venv venv
.\venv\Scripts\activate

# Cài đặt thư viện
pip install -r requirements.txt
pip install -r requirements-dev.txt
```

### 3. Cấu hình Gmail SMTP (tùy chọn để gửi Email thật)
```bash
cp .env.example .env
# Mở file .env và điền SMTP_USER (Gmail) + SMTP_PASS (App Password 16 ký tự)
# Lưu ý: file .env đã được chặn trong .gitignore để bảo mật mật khẩu.
```

### 4. Khởi chạy Dashboard Web
```bash
python main.py dashboard
# Hoặc: streamlit run dashboard.py
```
Mở trình duyệt tại: `http://localhost:8501`

### 5. Các lệnh dòng lệnh (CLI) hữu ích
```bash
python main.py locations                                                  # Liệt kê 63 tỉnh/thành VN
python main.py current --city "Hà Nội"                                    # Xem nhanh thời tiết tại terminal
python main.py fetch --simulate --scenario storm --alerts --dry-run       # Quét & xem trước email cảnh báo
python main.py notify-test --to email_cua_ban@gmail.com                   # Gửi email kiểm tra SMTP
python main.py subscribe --email a@gmail.com --city "Hà Nội" --min warn --digest
python main.py digest --dry-run                                           # Xem trước bản tin 07:00 sáng
```

### 6. Chạy kiểm thử tự động & kiểm tra chuẩn code
```bash
python -m pytest tests -q
python -m ruff check .
```

---

## 📊 Tóm tắt kết quả thực nghiệm

- **Bộ suy luận cảnh báo (1.200 lượt mô phỏng = 300 lượt × 4 kịch bản)**: Giảm **99,3%** cảnh báo nhiễu trong điều kiện bình thường (tỷ lệ trạng thái yên tĩnh tăng từ `0,0%` lên `99,0%`), giảm **31,1% – 64,5%** cảnh báo trùng lặp ở các kịch bản cực đoan, thời gian xử lý trung bình chỉ **4,80 – 5,58 ms/lượt**.
- **Hệ thống Email chống spam (chu kỳ 24 giờ, 3 người nhận tại 2 thành phố)**: Giảm từ **144 email xuống còn 6 email** (tỷ lệ giảm spam `ESRR = 95,83%`).
- **Kiểm thử tự động**: **51 / 51 unit tests đạt (100%)** (`test_rules`: 17, `test_email`: 23, `test_report`: 7, `test_ingest`: 4).

---

## 📚 Tài liệu tham khảo

1. Bauer, P., Thorpe, A., & Brunet, G. (2015). *The quiet revolution of numerical weather prediction*. Nature, 525(7567), 47–55.
2. World Meteorological Organization – WMO (2018). *Multi-hazard Early Warning Systems: A Checklist*. Geneva, Switzerland.
3. Shi, X., Chen, Z., Wang, H., Yeung, D.-Y., Wong, W.-K., & Woo, W.-C. (2015). *Convolutional LSTM Network: A Machine Learning Approach for Precipitation Nowcasting*. NeurIPS, 28, 802–810.
4. Bi, K., Xie, L., Zhang, H., Chen, X., Gu, X., & Tian, Q. (2023). *Accurate medium-range global weather forecasting with 3D neural networks*. Nature, 619(7970), 533–538.
5. Lam, R., Sanchez-Gonzalez, A., Willson, M., et al. (2023). *Learning skillful medium-range global weather forecasting*. Science, 382(6677), 1416–1421.
6. Zippenfenig, P. (2023). *Open-Meteo.com Weather API*. Zenodo. https://doi.org/10.5281/zenodo.7970649
7. Hipp, D. R., Kennedy, D., & Mistachkin, J. (2024). *SQLite Database Engine Documentation*. https://www.sqlite.org/docs.html
8. Streamlit Inc. (2024). *Streamlit Documentation: Build and Share Data Apps in Python*. https://docs.streamlit.io
9. Klensin, J. (2008). *Simple Mail Transfer Protocol (SMTP)*, RFC 5321, IETF.
10. Freed, N., Borenstein, N., & Moore, K. (1996). *MIME & Message Header Extensions for Non-ASCII Text*, RFC 2045–2047, IETF.
11. World Meteorological Organization – WMO (2021). *WMO Guidelines on Multi-hazard Impact-based Forecast and Warning Services (Part II)*, WMO-No. 1150.
12. Cash, J. J. (2009). *Alert fatigue*. American Journal of Health-System Pharmacy, 66(23), 2098–2101.
