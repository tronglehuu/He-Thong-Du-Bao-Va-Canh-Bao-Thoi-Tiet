"""
notify/alert.py
Gửi cảnh báo và bản tin qua email (Gmail SMTP).

Quy tắc:
  - Mỗi người nhận một thư riêng; mỗi thư gộp tất cả cảnh báo của 1 thành phố.
  - Người nhận lấy từ bảng `subscriptions`; thành phố chưa ai đăng ký thì dùng
    ALERT_EMAIL trong .env.
  - Chống gửi lặp theo (thành phố, mã cảnh báo, người nhận): trong N giờ không gửi
    lại, trừ khi cảnh báo được NÂNG MỨC.
  - Chỉ ghi "đã gửi" khi email thực sự gửi được; mọi lần gửi đều ghi notification_log.
"""
import datetime as dt
import logging
import sqlite3
from collections.abc import Callable
from typing import Any

from db.init_db import DB_PATH
from notify import subscriptions as subs
from notify.email_service import (
    EmailConfig,
    EmailSendError,
    build_alert_message,
    build_digest_message,
    load_email_config,
    mask_email,
    send_email,
)
from src.rules import SEVERITY_RANK, severity_at_least

log = logging.getLogger(__name__)


def _now_utc() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def _connect(db: str | None) -> sqlite3.Connection:
    con = sqlite3.connect(db or DB_PATH)
    con.row_factory = sqlite3.Row
    return con


def log_notification(con: sqlite3.Connection, kind: str, channel: str, recipient: str,
                     location_id: int | None, subject: str, status: str,
                     error: str = ""):
    con.execute(
        "INSERT INTO notification_log(kind, channel, recipient, location_id, subject, status, error, sent_at)"
        " VALUES (?,?,?,?,?,?,?,?)",
        (kind, channel, mask_email(recipient) if channel == "email" else recipient,
         location_id, subject, status, error[:300], _now_utc()),
    )


# ── Debounce ──────────────────────────────────────────────────────────────────
def _should_send(con: sqlite3.Connection, location_id: int, alert: dict[str, Any],
                 recipient: str, channel: str, debounce_hours: int) -> bool:
    """True nếu cảnh báo này nên gửi cho người nhận: chưa gửi trong N giờ,
    hoặc lần trước gửi ở mức thấp hơn (nâng mức)."""
    row = con.execute(
        "SELECT severity FROM alert_log WHERE location_id=? AND code=? AND channel=?"
        " AND sent_at >= datetime('now', ?) ORDER BY id DESC LIMIT 1",
        (location_id, alert["code"], f"{channel}:{recipient}", f"-{int(debounce_hours)} hours"),
    ).fetchone()
    if row is None:
        return True
    prev = row["severity"] or "info"
    return SEVERITY_RANK.get(alert["severity"], 0) > SEVERITY_RANK.get(prev, 0)


def _record_sent(con: sqlite3.Connection, location_id: int, alerts: list[dict[str, Any]],
                 recipient: str, channel: str):
    for a in alerts:
        con.execute(
            "INSERT INTO alert_log(location_id, code, sent_at, channel, severity)"
            " VALUES (?,?,datetime('now'),?,?)",
            (location_id, a["code"], f"{channel}:{recipient}", a["severity"]),
        )


# ── Gửi cảnh báo ──────────────────────────────────────────────────────────────
def dispatch_if_new(
    location_id: int,
    location_name: str,
    alerts: list[dict[str, Any]],
    db: str | None = None,
    cfg: EmailConfig | None = None,
    current: dict | None = None,
    daily_rows: list | None = None,
    dry_run: bool = False,
    sender: Callable = send_email,
) -> list[str]:
    """Gửi email cảnh báo cho người đăng ký thành phố này.

    Trả về danh sách địa chỉ (đã che) nhận được thư. Với dry_run=True chỉ ghi
    log 'dry_run' và in tiêu đề, không gửi.
    """
    cfg = cfg or load_email_config()
    if not alerts:
        return []
    if not cfg.enabled:
        log.info("Email đang tắt (EMAIL_ENABLED=false).")
        return []
    if not dry_run and cfg.missing():
        log.warning("Thiếu cấu hình email: %s", ", ".join(cfg.missing()))
        return []

    con = _connect(db)
    recipients = subs.recipients_for_location(location_id, db)
    if not recipients:   # chưa ai đăng ký: dùng người nhận mặc định
        recipients = [{"email": e, "min_severity": cfg.min_severity}
                      for e in cfg.default_recipients]

    delivered: list[str] = []
    for r in recipients:
        addr = r["email"]
        floor = r.get("min_severity") or cfg.min_severity
        wanted = [a for a in alerts if severity_at_least(a["severity"], floor)]
        fresh = [a for a in wanted
                 if _should_send(con, location_id, a, addr, "email", cfg.debounce_hours)]
        if not fresh:
            continue

        msg = build_alert_message(cfg, addr, location_name, fresh,
                                  current=current, daily_rows=daily_rows)
        subject = str(msg["Subject"])
        if dry_run:
            print(f"[DRY-RUN] -> {mask_email(addr)} | {subject}")
            log_notification(con, "alert", "email", addr, location_id, subject, "dry_run")
            continue
        try:
            sender(cfg, msg)
        except EmailSendError as e:
            log_notification(con, "alert", "email", addr, location_id, subject, "failed", str(e))
            log.error("Gửi cảnh báo tới %s thất bại: %s", mask_email(addr), e)
            con.commit()
            continue
        _record_sent(con, location_id, fresh, addr, "email")
        log_notification(con, "alert", "email", addr, location_id, subject, "sent")
        delivered.append(mask_email(addr))
        con.commit()

    con.commit()
    con.close()
    return delivered


# ── Bản tin hằng ngày ─────────────────────────────────────────────────────────
def _digest_already_sent_today(con: sqlite3.Connection, recipient_masked: str) -> bool:
    row = con.execute(
        "SELECT 1 FROM notification_log WHERE kind='digest' AND channel='email'"
        " AND recipient=? AND status='sent' AND date(sent_at, '+7 hours') = date('now', '+7 hours')",
        (recipient_masked,),
    ).fetchone()
    return row is not None


def send_digests(
    section_for_location: Callable[[int], dict[str, Any] | None],
    db: str | None = None,
    cfg: EmailConfig | None = None,
    only_to: str | None = None,
    dry_run: bool = False,
    force: bool = False,
    sender: Callable = send_email,
) -> dict[str, str]:
    """Gửi bản tin hằng ngày cho mọi người đã đăng ký digest.

    section_for_location(location_id) trả về dict {location_name, current,
    daily_rows, alerts} hoặc None nếu không lấy được dữ liệu.
    Trả về {email_đã_che: 'sent' | 'failed' | 'dry_run' | 'skipped'}.
    """
    cfg = cfg or load_email_config()
    result: dict[str, str] = {}
    if not cfg.enabled:
        return result
    if not dry_run and cfg.missing():
        log.warning("Thiếu cấu hình email: %s", ", ".join(cfg.missing()))
        return result

    con = _connect(db)
    for addr, loc_ids in subs.digest_subscribers(db).items():
        if only_to and addr != only_to.strip().lower():
            continue
        masked = mask_email(addr)
        if not dry_run and not force and _digest_already_sent_today(con, masked):
            result[masked] = "skipped"      # hôm nay đã gửi rồi
            continue
        sections = [s for s in (section_for_location(i) for i in loc_ids) if s]
        if not sections:
            result[masked] = "skipped"
            continue
        msg = build_digest_message(cfg, addr, sections)
        subject = str(msg["Subject"])
        if dry_run:
            print(f"[DRY-RUN] digest -> {masked} | {subject}")
            log_notification(con, "digest", "email", addr, None, subject, "dry_run")
            result[masked] = "dry_run"
            continue
        try:
            sender(cfg, msg)
            log_notification(con, "digest", "email", addr, None, subject, "sent")
            result[masked] = "sent"
        except EmailSendError as e:
            log_notification(con, "digest", "email", addr, None, subject, "failed", str(e))
            result[masked] = "failed"
        con.commit()
    con.commit()
    con.close()
    return result
