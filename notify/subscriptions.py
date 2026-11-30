"""
notify/subscriptions.py
Quản lý đăng ký nhận cảnh báo / bản tin theo từng thành phố (bảng `subscriptions`).
"""
import datetime as dt
import sqlite3
from typing import Any

from db.init_db import DB_PATH
from notify.email_service import is_valid_email

SEVERITIES = ("info", "warn", "critical")


def _con(db: str | None = None) -> sqlite3.Connection:
    con = sqlite3.connect(db or DB_PATH)
    con.row_factory = sqlite3.Row
    return con


def _now() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def find_location_id(city: str, db: str | None = None) -> int | None:
    """Tìm id thành phố theo tên (không phân biệt hoa thường)."""
    con = _con(db)
    row = con.execute(
        "SELECT id FROM locations WHERE lower(name)=lower(?)", (city.strip(),)
    ).fetchone()
    con.close()
    return row["id"] if row else None


def subscribe(email: str, city: str, min_severity: str = "warn",
              daily_digest: bool = False, db: str | None = None) -> str:
    """Đăng ký (hoặc cập nhật) một người nhận. Trả về 'created' | 'updated'.
    Ném ValueError nếu email/thành phố/mức độ không hợp lệ."""
    email = (email or "").strip().lower()
    if not is_valid_email(email):
        raise ValueError(f"Email không hợp lệ: {email!r}")
    if min_severity not in SEVERITIES:
        raise ValueError(f"Mức độ phải là một trong {SEVERITIES}")
    loc_id = find_location_id(city, db)
    if loc_id is None:
        raise ValueError(f"Không tìm thấy thành phố: {city!r}")

    con = _con(db)
    exists = con.execute(
        "SELECT id FROM subscriptions WHERE email=? AND location_id=?", (email, loc_id)
    ).fetchone()
    if exists:
        con.execute(
            "UPDATE subscriptions SET min_severity=?, daily_digest=?, active=1 WHERE id=?",
            (min_severity, int(daily_digest), exists["id"]),
        )
        result = "updated"
    else:
        con.execute(
            "INSERT INTO subscriptions(email, location_id, min_severity, daily_digest, active, created_at)"
            " VALUES (?,?,?,?,1,?)",
            (email, loc_id, min_severity, int(daily_digest), _now()),
        )
        result = "created"
    con.commit()
    con.close()
    return result


def unsubscribe(email: str, city: str | None = None, db: str | None = None) -> int:
    """Xóa đăng ký của email (một thành phố hoặc tất cả). Trả về số dòng đã xóa."""
    email = (email or "").strip().lower()
    con = _con(db)
    if city:
        loc_id = find_location_id(city, db)
        if loc_id is None:
            con.close()
            return 0
        cur = con.execute(
            "DELETE FROM subscriptions WHERE email=? AND location_id=?", (email, loc_id))
    else:
        cur = con.execute("DELETE FROM subscriptions WHERE email=?", (email,))
    con.commit()
    n = cur.rowcount
    con.close()
    return n


def set_active(sub_id: int, active: bool, db: str | None = None):
    con = _con(db)
    con.execute("UPDATE subscriptions SET active=? WHERE id=?", (int(active), sub_id))
    con.commit()
    con.close()


def delete_by_id(sub_id: int, db: str | None = None):
    con = _con(db)
    con.execute("DELETE FROM subscriptions WHERE id=?", (sub_id,))
    con.commit()
    con.close()


def list_subscriptions(db: str | None = None, only_active: bool = False) -> list[dict[str, Any]]:
    con = _con(db)
    sql = (
        "SELECT s.id, s.email, s.location_id, l.name AS city, s.min_severity,"
        " s.daily_digest, s.active, s.created_at"
        " FROM subscriptions s JOIN locations l ON l.id = s.location_id"
    )
    if only_active:
        sql += " WHERE s.active=1"
    sql += " ORDER BY l.name, s.email"
    rows = [dict(r) for r in con.execute(sql)]
    con.close()
    return rows


def recipients_for_location(location_id: int, db: str | None = None) -> list[dict[str, Any]]:
    """Người nhận cảnh báo đang hoạt động của một thành phố."""
    con = _con(db)
    rows = [dict(r) for r in con.execute(
        "SELECT email, min_severity FROM subscriptions WHERE location_id=? AND active=1",
        (location_id,))]
    con.close()
    return rows


def digest_subscribers(db: str | None = None) -> dict[str, list[int]]:
    """{email: [location_id, ...]} của những người đăng ký bản tin hằng ngày."""
    con = _con(db)
    out: dict[str, list[int]] = {}
    for r in con.execute(
            "SELECT email, location_id FROM subscriptions WHERE active=1 AND daily_digest=1"
            " ORDER BY email, location_id"):
        out.setdefault(r["email"], []).append(r["location_id"])
    con.close()
    return out
