"""
main.py
Weather Forecast & Alert Application — Command-Line Entry Point

Usage:
    python main.py dashboard                       # mở dashboard Streamlit
    python main.py fetch [--simulate] [--scenario storm] [--alerts] [--dry-run]
    python main.py current --city "Hà Nội"         # thời tiết hiện tại trong terminal
    python main.py locations                       # danh sách thành phố

    # Email
    python main.py notify-test --to ban@gmail.com  # gửi thư thử
    python main.py subscribe --email a@gmail.com --city "Hà Nội" [--min warn] [--digest]
    python main.py unsubscribe --email a@gmail.com [--city "Hà Nội"]
    python main.py subscriptions                   # liệt kê đăng ký
    python main.py digest [--dry-run] [--to EMAIL] [--force] [--simulate]
"""
import argparse
import logging
import os
import sqlite3
import subprocess
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)

from dotenv import load_dotenv

load_dotenv(os.path.join(ROOT, ".env"))

from db.init_db import DB_PATH, init_db

BANNER = """
+------------------------------------------------------+
|   Weather Forecast & Alert Application               |
|   Python | Open-Meteo | Streamlit | SQLite | Gmail    |
+------------------------------------------------------+
"""


def _print(text: str = ""):
    """In an toàn với console Windows (không crash khi gặp ký tự lạ)."""
    try:
        print(text)
    except UnicodeEncodeError:
        print(text.encode("ascii", "replace").decode("ascii"))


def cmd_dashboard():
    _print(BANNER)
    _print("Đang mở dashboard Streamlit ... http://localhost:8501")
    subprocess.run([sys.executable, "-m", "streamlit", "run", os.path.join(ROOT, "dashboard.py"),
                    "--browser.gatherUsageStats=false", "--server.headless=true"],
                   check=False)


def cmd_fetch(simulate: bool, dispatch_alerts: bool, dry_run: bool, scenario: str):
    _print(BANNER)
    from jobs.refresh import refresh_all
    refresh_all(simulate=simulate, dispatch_alerts=dispatch_alerts,
                dry_run=dry_run, scenario=scenario)


def cmd_current(city: str):
    _print(BANNER)
    from src.i18n_vi import alerts_vi, weather_vi
    from src.ingest import fetch_and_store
    from src.rules import evaluate_from_raw

    init_db()
    con = sqlite3.connect(DB_PATH)
    row = con.execute(
        "SELECT id, lat, lon, tz FROM locations WHERE lower(name)=lower(?)", (city,)
    ).fetchone()
    con.close()
    if not row:
        _print(f"[LỖI] Không tìm thấy thành phố '{city}'. Chạy 'python main.py locations'.")
        sys.exit(1)

    loc_id, lat, lon, tz = row
    _print(f"Đang lấy thời tiết {city} ...")
    data = fetch_and_store(loc_id, lat, lon, tz, simulate=False)
    cw, d = data["current_weather"], data["daily"]

    _print("\n" + "=" * 50)
    _print(f"  {city}")
    _print(f"  Nhiệt độ : {cw['temperature']} °C  ({weather_vi(cw.get('weathercode'))})")
    _print(f"  Gió      : {cw['windspeed']} m/s")
    _print(f"  Thời điểm: {cw['time']}")
    _print("\n  Hôm nay:")
    _print(f"    Cao nhất: {d['temperature_2m_max'][0]} °C   Thấp nhất: {d['temperature_2m_min'][0]} °C")
    _print(f"    Mưa: {d['precipitation_sum'][0]} mm   UV tối đa: {d['uv_index_max'][0]}")
    _print(f"    Mặt trời mọc: {d['sunrise'][0]}   lặn: {d['sunset'][0]}")

    alerts = alerts_vi(evaluate_from_raw(data))
    if alerts:
        _print(f"\n  CẢNH BÁO ({len(alerts)}):")
        for a in alerts:
            _print(f"    [{a['severity_vi']}] {a['label']}: {a['description']}")
    else:
        _print("\n  Không có cảnh báo.")
    _print("=" * 50)


def cmd_locations():
    init_db()
    con = sqlite3.connect(DB_PATH)
    rows = con.execute("SELECT id, name, lat, lon, tz FROM locations ORDER BY id").fetchall()
    con.close()
    _print(BANNER)
    _print(f"{'ID':<4} {'Thành phố':<20} {'Vĩ độ':>8} {'Kinh độ':>9}  Múi giờ")
    _print("-" * 62)
    for loc_id, name, lat, lon, tz in rows:
        _print(f"{loc_id:<4} {name:<20} {lat:>8.4f} {lon:>9.4f}  {tz}")


def cmd_notify_test(to: str):
    from notify.email_service import (
        EmailSendError,
        load_email_config,
        mask_email,
        send_test_email,
    )
    cfg = load_email_config()
    if not cfg.enabled:
        _print("[LỖI] EMAIL_ENABLED=false trong .env.")
        sys.exit(1)
    missing = cfg.missing()
    if missing:
        _print(f"[LỖI] Thiếu cấu hình trong .env: {', '.join(missing)}")
        sys.exit(1)
    target = to or (cfg.default_recipients[0] if cfg.default_recipients else cfg.user)
    try:
        send_test_email(cfg, target)
    except EmailSendError as e:
        _print(f"[LỖI] {e}")
        sys.exit(1)
    _print(f"Đã gửi thư thử tới {mask_email(target)}. Hãy kiểm tra hộp thư (kể cả Spam).")


def cmd_subscribe(email: str, city: str, min_severity: str, digest: bool):
    from notify.subscriptions import subscribe
    init_db()
    try:
        result = subscribe(email, city, min_severity=min_severity, daily_digest=digest)
    except ValueError as e:
        _print(f"[LỖI] {e}")
        sys.exit(1)
    verb = "Đã đăng ký" if result == "created" else "Đã cập nhật đăng ký"
    _print(f"{verb}: {email} - {city} (từ mức {min_severity}{', có bản tin 07:00' if digest else ''})")


def cmd_unsubscribe(email: str, city: str):
    from notify.subscriptions import unsubscribe
    init_db()
    n = unsubscribe(email, city)
    _print(f"Đã xóa {n} đăng ký." if n else "Không tìm thấy đăng ký nào để xóa.")


def cmd_subscriptions():
    from notify.subscriptions import list_subscriptions
    init_db()
    rows = list_subscriptions()
    if not rows:
        _print("Chưa có ai đăng ký. Dùng: python main.py subscribe --email ... --city ...")
        return
    _print(f"{'ID':<4} {'Email':<30} {'Thành phố':<18} {'Mức':<9} {'Bản tin':<8} Trạng thái")
    _print("-" * 85)
    for r in rows:
        _print(f"{r['id']:<4} {r['email']:<30} {r['city']:<18} {r['min_severity']:<9} "
               f"{'có' if r['daily_digest'] else 'không':<8} {'hoạt động' if r['active'] else 'tạm dừng'}")


def cmd_digest(dry_run: bool, to: str, force: bool, simulate: bool, scenario: str):
    from jobs.refresh import run_digest
    run_digest(simulate=simulate, dry_run=dry_run, only_to=to, force=force, scenario=scenario)


def main():
    from src.ingest import SCENARIOS

    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")
    parser = argparse.ArgumentParser(
        description="Weather Forecast & Alert Application",
        formatter_class=argparse.RawDescriptionHelpFormatter, epilog=__doc__)
    sub = parser.add_subparsers(dest="command")

    sub.add_parser("dashboard", help="Mở dashboard Streamlit")

    p = sub.add_parser("fetch", help="Lấy dữ liệu cho mọi thành phố")
    p.add_argument("--simulate", action="store_true", help="Dùng dữ liệu giả lập")
    p.add_argument("--scenario", choices=SCENARIOS, default="normal")
    p.add_argument("--alerts", action="store_true", help="Đánh giá và gửi email cảnh báo")
    p.add_argument("--dry-run", action="store_true", help="Chỉ in email, không gửi")

    p = sub.add_parser("current", help="Thời tiết hiện tại của một thành phố")
    p.add_argument("--city", required=True, help='ví dụ "Hà Nội"')

    sub.add_parser("locations", help="Danh sách thành phố")

    p = sub.add_parser("notify-test", help="Gửi email thử")
    p.add_argument("--to", default="", help="Địa chỉ nhận (mặc định: ALERT_EMAIL hoặc chính SMTP_USER)")

    p = sub.add_parser("subscribe", help="Đăng ký nhận cảnh báo")
    p.add_argument("--email", required=True)
    p.add_argument("--city", required=True)
    p.add_argument("--min", dest="min_severity", default="warn", choices=("info", "warn", "critical"))
    p.add_argument("--digest", action="store_true", help="Nhận thêm bản tin 07:00 hằng ngày")

    p = sub.add_parser("unsubscribe", help="Hủy đăng ký")
    p.add_argument("--email", required=True)
    p.add_argument("--city", default=None, help="Bỏ trống = hủy tất cả thành phố")

    sub.add_parser("subscriptions", help="Liệt kê đăng ký")

    p = sub.add_parser("digest", help="Gửi bản tin hằng ngày")
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--to", default=None, help="Chỉ gửi cho một email")
    p.add_argument("--force", action="store_true", help="Gửi lại dù hôm nay đã gửi")
    p.add_argument("--simulate", action="store_true")
    p.add_argument("--scenario", choices=SCENARIOS, default="normal")

    args = parser.parse_args()
    c = args.command

    if c == "dashboard":
        cmd_dashboard()
    elif c == "fetch":
        cmd_fetch(args.simulate, args.alerts, args.dry_run, args.scenario)
    elif c == "current":
        cmd_current(args.city)
    elif c == "locations":
        cmd_locations()
    elif c == "notify-test":
        cmd_notify_test(args.to)
    elif c == "subscribe":
        cmd_subscribe(args.email, args.city, args.min_severity, args.digest)
    elif c == "unsubscribe":
        cmd_unsubscribe(args.email, args.city)
    elif c == "subscriptions":
        cmd_subscriptions()
    elif c == "digest":
        cmd_digest(args.dry_run, args.to, args.force, args.simulate, args.scenario)
    else:
        _print(BANNER)
        parser.print_help()


if __name__ == "__main__":
    main()
