"""
notify/email_service.py
Gửi email cảnh báo / bản tin thời tiết bằng tiếng Việt qua SMTP (Gmail).

  load_email_config()   đọc cấu hình từ biến môi trường (.env)
  build_alert_message() email cảnh báo cho 1 thành phố
  build_digest_message() bản tin hằng ngày (có thể gộp nhiều thành phố)
  send_email()          gửi qua SSL / STARTTLS, có retry
  send_test_email()     thư thử để kiểm tra cấu hình

Bảo mật: không bao giờ in mật khẩu; địa chỉ email được che khi ghi log.
"""
import datetime as dt
import html
import logging
import os
import re
import smtplib
import ssl
import time
from dataclasses import dataclass, field
from email.message import EmailMessage
from email.utils import formataddr, formatdate, make_msgid
from typing import Any

from src.i18n_vi import (
    SEVERITY_TAG_VI,
    alerts_vi,
    format_date_vi,
    weather_vi,
)

log = logging.getLogger(__name__)

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

SEVERITY_COLORS = {
    "critical": ("#c0392b", "#fdecea"),
    "warn":     ("#d35400", "#fff3e6"),
    "info":     ("#1a5276", "#eaf3fb"),
}


# ── Cấu hình ──────────────────────────────────────────────────────────────────
@dataclass
class EmailConfig:
    enabled: bool = False
    host: str = "smtp.gmail.com"
    port: int = 465
    security: str = "ssl"            # ssl | starttls
    user: str = ""
    password: str = ""
    from_name: str = "Cảnh báo thời tiết"
    default_recipients: list[str] = field(default_factory=list)
    min_severity: str = "warn"
    debounce_hours: int = 12
    attach_csv: bool = False
    timeout: int = 15
    retries: int = 3
    retry_base_delay: float = 2.0

    def missing(self) -> list[str]:
        """Danh sách biến còn thiếu để gửi được email."""
        out = []
        if not self.user or "your_email" in self.user:
            out.append("SMTP_USER")
        if not self.password or "your_gmail" in self.password:
            out.append("SMTP_PASS")
        return out

    @property
    def ready(self) -> bool:
        return self.enabled and not self.missing()


def _truthy(value: str, default: bool = False) -> bool:
    if value is None or value == "":
        return default
    return value.strip().lower() in ("1", "true", "yes", "on")


def _split_emails(value: str) -> list[str]:
    items = [x.strip() for x in (value or "").replace(";", ",").split(",")]
    return [x for x in items if x and EMAIL_RE.match(x) and "example.com" not in x]


def load_email_config() -> EmailConfig:
    """Đọc cấu hình từ môi trường. Nhớ gọi load_dotenv() trước đó."""
    def _int(name, default):
        try:
            return int(os.getenv(name, default))
        except (TypeError, ValueError):
            return default

    return EmailConfig(
        enabled=_truthy(os.getenv("EMAIL_ENABLED"), default=True),
        host=os.getenv("SMTP_HOST", "smtp.gmail.com"),
        port=_int("SMTP_PORT", 465),
        security=os.getenv("SMTP_SECURITY", "ssl").strip().lower(),
        user=os.getenv("SMTP_USER", "").strip(),
        password=os.getenv("SMTP_PASS", "").replace(" ", ""),  # App Password hay có dấu cách
        from_name=os.getenv("EMAIL_FROM_NAME", "Cảnh báo thời tiết"),
        default_recipients=_split_emails(os.getenv("ALERT_EMAIL", "")),
        min_severity=os.getenv("EMAIL_MIN_SEVERITY", "warn").strip().lower(),
        debounce_hours=_int("EMAIL_DEBOUNCE_HOURS", 12),
        attach_csv=_truthy(os.getenv("EMAIL_ATTACH_CSV"), default=False),
    )


def mask_email(addr: str) -> str:
    """a***@gmail.com - dùng khi ghi log."""
    if not addr or "@" not in addr:
        return "***"
    name, domain = addr.split("@", 1)
    return f"{name[:1]}***@{domain}"


def is_valid_email(addr: str) -> bool:
    return bool(addr and EMAIL_RE.match(addr.strip()))


# ── Soạn nội dung ─────────────────────────────────────────────────────────────
def _esc(x) -> str:
    return html.escape(str(x if x is not None else ""))


def _fmt(v, suffix="", digits=1) -> str:
    if v is None or v == "":
        return "–"
    try:
        num = round(float(v), digits)
    except (TypeError, ValueError):
        return f"{v}{suffix}"
    if digits == 0 or num == int(num):
        return f"{int(num)}{suffix}"
    return f"{num}{suffix}"


def _alert_rows_html(alerts_v: list[dict[str, Any]]) -> str:
    rows = []
    for a in alerts_v:
        fg, bg = SEVERITY_COLORS.get(a["severity"], SEVERITY_COLORS["info"])
        tag = SEVERITY_TAG_VI.get(a["severity"], a["severity"].upper())
        rows.append(
            f'<tr><td style="padding:10px 12px;background:{bg};border-left:5px solid {fg};'
            f'border-bottom:6px solid #ffffff">'
            f'<div style="font-size:15px;font-weight:700;color:{fg}">'
            f'{_esc(a.get("icon", ""))} {_esc(a["label"])} '
            f'<span style="font-size:11px;font-weight:700;background:{fg};color:#fff;'
            f'padding:2px 6px;border-radius:4px;margin-left:6px">{_esc(tag)}</span></div>'
            f'<div style="font-size:14px;color:#333;margin-top:4px">{_esc(a["description"])}</div>'
            f'</td></tr>'
        )
    return "".join(rows)


def _forecast_rows_html(daily_rows: list, days: int = 4) -> str:
    rows = []
    for r in daily_rows[:days]:
        rows.append(
            '<tr>'
            f'<td style="padding:6px 8px;border-bottom:1px solid #eee">{_esc(format_date_vi(str(r.get("date", ""))[:10]))}</td>'
            f'<td style="padding:6px 8px;border-bottom:1px solid #eee;text-align:center">{_esc(_fmt(r.get("tmax_c")))}° / {_esc(_fmt(r.get("tmin_c")))}°</td>'
            f'<td style="padding:6px 8px;border-bottom:1px solid #eee;text-align:center">{_esc(_fmt(r.get("rain_mm")))} mm ({_esc(_fmt(r.get("rain_prob"), digits=0))}%)</td>'
            f'<td style="padding:6px 8px;border-bottom:1px solid #eee;text-align:center">UV {_esc(_fmt(r.get("uv_max")))}</td>'
            '</tr>'
        )
    return "".join(rows)


def _wrap_html(title: str, body: str) -> str:
    return (
        '<!DOCTYPE html><html lang="vi"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        f'<title>{_esc(title)}</title></head>'
        '<body style="margin:0;padding:0;background:#f4f6f8;font-family:Segoe UI,Arial,sans-serif">'
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr><td align="center" style="padding:16px">'
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" '
        'style="max-width:560px;background:#ffffff;border-radius:10px;overflow:hidden">'
        '<tr><td style="background:#1e3a5f;color:#ffffff;padding:16px 20px;font-size:18px;font-weight:700">'
        f'⛅ {_esc(title)}</td></tr>'
        f'<tr><td style="padding:16px 20px">{body}</td></tr>'
        '<tr><td style="padding:12px 20px;background:#fafafa;color:#888;font-size:12px">'
        'Email tự động từ Weather Forecast &amp; Alert Application. '
        'Để ngừng nhận, hãy hủy đăng ký trong ứng dụng.</td></tr>'
        '</table></td></tr></table></body></html>'
    )


def _now_local_str(now: dt.datetime | None = None) -> str:
    now = now or dt.datetime.now()
    return now.strftime("%H:%M %d/%m/%Y")


def severity_top(alerts: list[dict[str, Any]]) -> str:
    order = {"critical": 2, "warn": 1, "info": 0}
    return max((a["severity"] for a in alerts), key=lambda s: order.get(s, 0), default="info")


def build_alert_message(cfg: EmailConfig, to_addr: str, location_name: str,
                        alerts: list[dict[str, Any]],
                        current: dict | None = None,
                        daily_rows: list | None = None,
                        csv_attachment: bytes | None = None,
                        now: dt.datetime | None = None) -> EmailMessage:
    """Email cảnh báo cho 1 người nhận, 1 thành phố (nhiều cảnh báo gộp một thư)."""
    alerts_v = alerts_vi(alerts)
    top = severity_top(alerts)
    tag = SEVERITY_TAG_VI.get(top, top.upper())
    subject = f"[{tag}] {len(alerts)} cảnh báo thời tiết - {location_name}"
    stamp = _now_local_str(now)

    # --- bản chữ thuần ---
    lines = [f"CẢNH BÁO THỜI TIẾT - {location_name}", f"Thời điểm: {stamp}", ""]
    for a in alerts_v:
        lines.append(f"* [{SEVERITY_TAG_VI.get(a['severity'], a['severity'])}] {a['label']}")
        lines.append(f"  {a['description']}")
    if current:
        lines += ["", f"Hiện tại: {_fmt(current.get('temperature'))} °C, "
                  f"gió {_fmt(current.get('windspeed'))} m/s, "
                  f"{weather_vi(current.get('weathercode'))}"]
    lines += ["", "-- Weather Forecast & Alert Application"]
    text = "\n".join(lines)

    # --- bản HTML ---
    body = (
        f'<div style="font-size:14px;color:#555;margin-bottom:12px">'
        f'<strong>{_esc(location_name)}</strong> &middot; {_esc(stamp)}</div>'
        f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0">{_alert_rows_html(alerts_v)}</table>'
    )
    if current:
        body += (
            '<div style="margin-top:14px;padding:10px 12px;background:#f4f6f8;border-radius:6px;'
            'font-size:14px;color:#333">'
            f'<strong>Hiện tại:</strong> {_esc(_fmt(current.get("temperature")))} °C &middot; '
            f'gió {_esc(_fmt(current.get("windspeed")))} m/s &middot; '
            f'{_esc(weather_vi(current.get("weathercode")))}</div>'
        )
    if daily_rows:
        body += (
            '<div style="margin-top:16px;font-size:14px;font-weight:700;color:#1e3a5f">Dự báo các ngày tới</div>'
            '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="font-size:13px;margin-top:6px">'
            f'{_forecast_rows_html(daily_rows)}</table>'
        )
    html_body = _wrap_html(f"Cảnh báo thời tiết - {location_name}", body)

    msg = _base_message(cfg, to_addr, subject)
    msg.set_content(text)
    msg.add_alternative(html_body, subtype="html")
    if csv_attachment:
        msg.add_attachment(csv_attachment, maintype="text", subtype="csv",
                           filename="du_bao_48h.csv")
    return msg


def build_digest_message(cfg: EmailConfig, to_addr: str,
                         sections: list[dict[str, Any]],
                         now: dt.datetime | None = None) -> EmailMessage:
    """Bản tin hằng ngày. `sections`: mỗi phần tử là dict gồm
    location_name, current, daily_rows, alerts."""
    now = now or dt.datetime.now()
    date_str = format_date_vi(now.date() if hasattr(now, "date") else now)
    names = ", ".join(s["location_name"] for s in sections)
    subject = f"Bản tin thời tiết {now.strftime('%H:%M')} - {date_str} - {names}"

    text_lines = [f"BẢN TIN THỜI TIẾT - {date_str}", ""]
    body = ""
    for s in sections:
        av = alerts_vi(s.get("alerts", []))
        cur = s.get("current") or {}
        daily = s.get("daily_rows") or []
        today = daily[0] if daily else {}
        text_lines.append(f"== {s['location_name']} ==")
        text_lines.append(
            f"Hôm nay: {_fmt(today.get('tmax_c'))}°/{_fmt(today.get('tmin_c'))}°C, "
            f"mưa {_fmt(today.get('rain_mm'))} mm ({_fmt(today.get('rain_prob'), digits=0)}%), "
            f"UV {_fmt(today.get('uv_max'))}")
        if av:
            for a in av:
                text_lines.append(f"  ! [{SEVERITY_TAG_VI.get(a['severity'])}] {a['label']}: {a['description']}")
        else:
            text_lines.append("  Không có cảnh báo.")
        text_lines.append("")

        body += (
            f'<div style="font-size:16px;font-weight:700;color:#1e3a5f;margin:14px 0 6px">📍 {_esc(s["location_name"])}</div>'
            '<div style="padding:10px 12px;background:#f4f6f8;border-radius:6px;font-size:14px;color:#333">'
            f'Hiện tại <strong>{_esc(_fmt(cur.get("temperature")))} °C</strong>, {_esc(weather_vi(cur.get("weathercode")))} &middot; '
            f'Hôm nay {_esc(_fmt(today.get("tmax_c")))}° / {_esc(_fmt(today.get("tmin_c")))}° &middot; '
            f'mưa {_esc(_fmt(today.get("rain_mm")))} mm &middot; UV {_esc(_fmt(today.get("uv_max")))}</div>'
        )
        if av:
            body += f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="margin-top:8px">{_alert_rows_html(av)}</table>'
        else:
            body += '<div style="margin-top:8px;padding:8px 12px;background:#eaf7ee;color:#1e8449;border-radius:6px;font-size:14px">✅ Không có cảnh báo.</div>'
        if daily:
            body += (
                '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="font-size:13px;margin-top:8px">'
                f'{_forecast_rows_html(daily)}</table>'
            )

    html_body = _wrap_html(f"Bản tin thời tiết - {date_str}", body)
    msg = _base_message(cfg, to_addr, subject)
    msg.set_content("\n".join(text_lines))
    msg.add_alternative(html_body, subtype="html")
    return msg


def _base_message(cfg: EmailConfig, to_addr: str, subject: str) -> EmailMessage:
    msg = EmailMessage()
    msg["Subject"] = subject          # có dấu: thư viện tự mã hóa RFC 2047
    msg["From"] = formataddr((cfg.from_name, cfg.user))
    msg["To"] = to_addr
    msg["Date"] = formatdate(localtime=True)
    msg["Message-ID"] = make_msgid(domain=(cfg.user.split("@")[-1] or "localhost"))
    return msg


# ── Gửi ───────────────────────────────────────────────────────────────────────
class EmailSendError(Exception):
    def __init__(self, message: str, permanent: bool = False):
        super().__init__(message)
        self.permanent = permanent


def _smtp_send_once(cfg: EmailConfig, msg: EmailMessage):
    context = ssl.create_default_context()
    if cfg.security == "starttls":
        with smtplib.SMTP(cfg.host, cfg.port, timeout=cfg.timeout) as server:
            server.ehlo()
            server.starttls(context=context)
            server.ehlo()
            server.login(cfg.user, cfg.password)
            server.send_message(msg)
    elif cfg.security == "none":          # chỉ dùng với SMTP giả khi kiểm thử
        with smtplib.SMTP(cfg.host, cfg.port, timeout=cfg.timeout) as server:
            server.send_message(msg)
    else:
        with smtplib.SMTP_SSL(cfg.host, cfg.port, timeout=cfg.timeout, context=context) as server:
            server.login(cfg.user, cfg.password)
            server.send_message(msg)


def send_email(cfg: EmailConfig, msg: EmailMessage, sleep=time.sleep) -> None:
    """Gửi 1 thư. Retry khi lỗi tạm thời; lỗi vĩnh viễn (sai mật khẩu, địa chỉ
    bị từ chối) thì dừng ngay. Ném EmailSendError nếu thất bại."""
    to_addr = msg["To"]
    last_err = None
    for attempt in range(1, cfg.retries + 1):
        try:
            _smtp_send_once(cfg, msg)
            log.info("Đã gửi email tới %s (lần %d)", mask_email(to_addr), attempt)
            return
        except smtplib.SMTPAuthenticationError as e:
            raise EmailSendError(
                "Sai tài khoản hoặc App Password Gmail (kiểm tra SMTP_USER / SMTP_PASS).",
                permanent=True) from e
        except smtplib.SMTPRecipientsRefused as e:
            raise EmailSendError(f"Địa chỉ nhận bị từ chối: {mask_email(to_addr)}", permanent=True) from e
        except (smtplib.SMTPException, OSError, TimeoutError) as e:
            last_err = e
            log.warning("Gửi email lần %d/%d lỗi: %s", attempt, cfg.retries, type(e).__name__)
            if attempt < cfg.retries:
                sleep(cfg.retry_base_delay * (2 ** (attempt - 1)))
    raise EmailSendError(f"Không gửi được sau {cfg.retries} lần: {type(last_err).__name__}") from last_err


def send_test_email(cfg: EmailConfig, to_addr: str) -> None:
    """Gửi thư thử."""
    stamp = _now_local_str()
    msg = _base_message(cfg, to_addr, "Thư thử - Weather Forecast & Alert Application")
    msg.set_content(f"Cấu hình email hoạt động tốt.\nThời điểm: {stamp}\n")
    msg.add_alternative(
        _wrap_html("Thư thử", f'<p style="font-size:15px">✅ Cấu hình email hoạt động tốt.</p>'
                              f'<p style="color:#666">Thời điểm: {_esc(stamp)}</p>'),
        subtype="html")
    send_email(cfg, msg)
