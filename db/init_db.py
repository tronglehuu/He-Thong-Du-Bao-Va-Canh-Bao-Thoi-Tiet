"""
db/init_db.py
Khởi tạo SQLite, migrate DB cũ và nạp sẵn các thành phố Việt Nam.
"""
import os
import sqlite3

DB_PATH = os.path.join(os.path.dirname(__file__), "weather.db")
SCHEMA_PATH = os.path.join(os.path.dirname(__file__), "schema.sql")

# (tên, vĩ độ, kinh độ, múi giờ) - Đủ 63 tỉnh/thành phố trực thuộc Trung ương của Việt Nam
DEFAULT_LOCATIONS = [
    # 5 thành phố trực thuộc Trung ương
    ("Hà Nội",              21.0285, 105.8542, "Asia/Ho_Chi_Minh"),
    ("TP. Hồ Chí Minh",     10.8231, 106.6297, "Asia/Ho_Chi_Minh"),
    ("Hải Phòng",           20.8449, 106.6881, "Asia/Ho_Chi_Minh"),
    ("Đà Nẵng",             16.0544, 108.2022, "Asia/Ho_Chi_Minh"),
    ("Cần Thơ",             10.0452, 105.7469, "Asia/Ho_Chi_Minh"),
    # 58 tỉnh thành (xếp A-Z)
    ("An Giang",            10.3833, 105.4167, "Asia/Ho_Chi_Minh"),
    ("Bà Rịa - Vũng Tàu",   10.4961, 107.1685, "Asia/Ho_Chi_Minh"),
    ("Bắc Giang",           21.2731, 106.1946, "Asia/Ho_Chi_Minh"),
    ("Bắc Kạn",             22.1469, 105.8344, "Asia/Ho_Chi_Minh"),
    ("Bạc Liêu",            9.2941,  105.7278, "Asia/Ho_Chi_Minh"),
    ("Bắc Ninh",            21.1861, 106.0763, "Asia/Ho_Chi_Minh"),
    ("Bến Tre",             10.2433, 106.3756, "Asia/Ho_Chi_Minh"),
    ("Bình Định",           13.7820, 109.2197, "Asia/Ho_Chi_Minh"),
    ("Bình Dương",          10.9805, 106.6519, "Asia/Ho_Chi_Minh"),
    ("Bình Phước",          11.5333, 106.8833, "Asia/Ho_Chi_Minh"),
    ("Bình Thuận",          10.9289, 108.1022, "Asia/Ho_Chi_Minh"),
    ("Cà Mau",              9.1769,  105.1500, "Asia/Ho_Chi_Minh"),
    ("Cao Bằng",            22.6667, 106.2500, "Asia/Ho_Chi_Minh"),
    ("Đắk Lắk",             12.6667, 108.0500, "Asia/Ho_Chi_Minh"),
    ("Đắk Nông",            12.0042, 107.6908, "Asia/Ho_Chi_Minh"),
    ("Điện Biên",           21.3833, 103.0167, "Asia/Ho_Chi_Minh"),
    ("Đồng Nai",            10.9575, 106.8427, "Asia/Ho_Chi_Minh"),
    ("Đồng Tháp",           10.4578, 105.6322, "Asia/Ho_Chi_Minh"),
    ("Gia Lai",             13.9833, 108.0000, "Asia/Ho_Chi_Minh"),
    ("Hà Giang",            22.8233, 104.9836, "Asia/Ho_Chi_Minh"),
    ("Hà Nam",              20.5411, 105.9139, "Asia/Ho_Chi_Minh"),
    ("Hà Tĩnh",             18.3428, 105.9058, "Asia/Ho_Chi_Minh"),
    ("Hải Dương",           20.9372, 106.3147, "Asia/Ho_Chi_Minh"),
    ("Hậu Giang",           9.7844,  105.4700, "Asia/Ho_Chi_Minh"),
    ("Hòa Bình",            20.8172, 105.3375, "Asia/Ho_Chi_Minh"),
    ("Hưng Yên",            20.6464, 106.0511, "Asia/Ho_Chi_Minh"),
    ("Khánh Hòa",           12.2388, 109.1967, "Asia/Ho_Chi_Minh"),
    ("Kiên Giang",          10.0139, 105.0808, "Asia/Ho_Chi_Minh"),
    ("Kon Tum",             14.3500, 108.0000, "Asia/Ho_Chi_Minh"),
    ("Lai Châu",            22.3964, 103.4686, "Asia/Ho_Chi_Minh"),
    ("Lâm Đồng",            11.9404, 108.4583, "Asia/Ho_Chi_Minh"),
    ("Lạng Sơn",            21.8536, 106.7619, "Asia/Ho_Chi_Minh"),
    ("Lào Cai",             22.4856, 103.9708, "Asia/Ho_Chi_Minh"),
    ("Long An",             10.5361, 106.4139, "Asia/Ho_Chi_Minh"),
    ("Nam Định",            20.4200, 106.1683, "Asia/Ho_Chi_Minh"),
    ("Nghệ An",             18.6796, 105.6813, "Asia/Ho_Chi_Minh"),
    ("Ninh Bình",           20.2506, 105.9744, "Asia/Ho_Chi_Minh"),
    ("Ninh Thuận",          11.5667, 108.9833, "Asia/Ho_Chi_Minh"),
    ("Phú Thọ",             21.3228, 105.4019, "Asia/Ho_Chi_Minh"),
    ("Phú Yên",             13.0881, 109.3081, "Asia/Ho_Chi_Minh"),
    ("Quảng Bình",          17.4833, 106.6000, "Asia/Ho_Chi_Minh"),
    ("Quảng Nam",           15.5667, 108.4833, "Asia/Ho_Chi_Minh"),
    ("Quảng Ngãi",          15.1206, 108.7922, "Asia/Ho_Chi_Minh"),
    ("Quảng Ninh",          20.9500, 107.0833, "Asia/Ho_Chi_Minh"),
    ("Quảng Trị",           16.8167, 107.1000, "Asia/Ho_Chi_Minh"),
    ("Sóc Trăng",           9.6033,  105.9800, "Asia/Ho_Chi_Minh"),
    ("Sơn La",              21.3281, 103.9147, "Asia/Ho_Chi_Minh"),
    ("Tây Ninh",            11.3100, 106.0983, "Asia/Ho_Chi_Minh"),
    ("Thái Bình",           20.4464, 106.3364, "Asia/Ho_Chi_Minh"),
    ("Thái Nguyên",         21.5942, 105.8481, "Asia/Ho_Chi_Minh"),
    ("Thanh Hóa",           19.8000, 105.7667, "Asia/Ho_Chi_Minh"),
    ("Thừa Thiên Huế",      16.4637, 107.5909, "Asia/Ho_Chi_Minh"),
    ("Tiền Giang",          10.3538, 106.3639, "Asia/Ho_Chi_Minh"),
    ("Trà Vinh",            9.9347,  106.3453, "Asia/Ho_Chi_Minh"),
    ("Tuyên Quang",         21.8236, 105.2181, "Asia/Ho_Chi_Minh"),
    ("Vĩnh Long",           10.2536, 105.9722, "Asia/Ho_Chi_Minh"),
    ("Vĩnh Phúc",           21.3089, 105.6044, "Asia/Ho_Chi_Minh"),
    ("Yên Bái",             21.7167, 104.8667, "Asia/Ho_Chi_Minh"),
]


def _column_names(con, table: str) -> set:
    return {row[1] for row in con.execute(f"PRAGMA table_info({table})")}


def _migrate(con: sqlite3.Connection):
    """Bổ sung cột còn thiếu cho DB tạo từ phiên bản cũ."""
    cols = _column_names(con, "alert_log")
    if "channel" not in cols:
        con.execute("ALTER TABLE alert_log ADD COLUMN channel TEXT DEFAULT 'any'")
    if "severity" not in cols:
        con.execute("ALTER TABLE alert_log ADD COLUMN severity TEXT")


def init_db(db_path: str = None):
    path = db_path or DB_PATH
    con = sqlite3.connect(path)
    with open(SCHEMA_PATH, encoding="utf-8") as f:
        con.executescript(f.read())
    _migrate(con)
    for name, lat, lon, tz in DEFAULT_LOCATIONS:
        row = con.execute(
            "SELECT id FROM locations WHERE (abs(lat - ?) < 0.001 AND abs(lon - ?) < 0.001) OR name=?",
            (lat, lon, name),
        ).fetchone()
        if row:
            con.execute(
                "UPDATE locations SET name=?, lat=?, lon=?, tz=? WHERE id=?",
                (name, lat, lon, tz, row[0]),
            )
        else:
            con.execute(
                "INSERT INTO locations(name,lat,lon,tz) VALUES (?,?,?,?)",
                (name, lat, lon, tz),
            )
    con.commit()
    con.close()
    print(f"[DB] Initialised -> {path}")


if __name__ == "__main__":
    init_db()
