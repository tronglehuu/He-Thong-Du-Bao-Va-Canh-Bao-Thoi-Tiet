"""
notify/alert.py
Notification dispatcher — Telegram (primary) with SMTP email stub.
Debounces: same alert code won't repeat within 12 h for same location.
"""
import os
import sqlite3
import datetime as dt
import smtplib
from email.mime.text import MIMEText
from typing import List, Dict, Any

DB_PATH = os.path.join(os.path.dirname(__file__), "..", "db", "weather.db")

# ── Telegram ──────────────────────────────────────────────────────────────────
def telegram_send(bot_token: str, chat_id: str, text: str) -> bool:
    try:
        import requests
        url = f"https://api.telegram.org/bot{bot_token}/sendMessage"
        r = requests.get(url, params={"chat_id": chat_id, "text": text}, timeout=10)
        return r.status_code == 200
    except Exception as e:
        print(f"[Telegram] Error: {e}")
        return False


# ── SMTP Email ────────────────────────────────────────────────────────────────
def email_send(sender: str, password: str, recipient: str,
               subject: str, body: str) -> bool:
    """Send via Gmail SMTP. Set SMTP_USER and SMTP_PASS in .env."""
    try:
        msg = MIMEText(body)
        msg["Subject"] = subject
        msg["From"] = sender
        msg["To"] = recipient
        with smtplib.SMTP_SSL("smtp.gmail.com", 465) as server:
            server.login(sender, password)
            server.sendmail(sender, recipient, msg.as_string())
        return True
    except Exception as e:
        print(f"[Email] Error: {e}")
        return False


# ── Debounce + dispatch ───────────────────────────────────────────────────────
def dispatch_if_new(
    location_id: int,
    location_name: str,
    alerts: List[Dict[str, Any]],
    db: str = None,
) -> List[str]:
    """
    For each fired alert, check if it was already sent within 12 h.
    Returns list of alert codes that were dispatched.
    """
    db = db or DB_PATH
    con = sqlite3.connect(db)

    # Ensure alert_log table exists
    con.execute("""
        CREATE TABLE IF NOT EXISTS alert_log (
            id          INTEGER PRIMARY KEY,
            location_id INT,
            code        TEXT,
            sent_at     TEXT
        )
    """)

    bot_token = os.getenv("TELEGRAM_BOT_TOKEN", "")
    chat_id   = os.getenv("TELEGRAM_CHAT_ID", "")
    smtp_user = os.getenv("SMTP_USER", "")
    smtp_pass = os.getenv("SMTP_PASS", "")
    email_to  = os.getenv("ALERT_EMAIL", "")

    dispatched = []

    for a in alerts:
        # Check debounce
        recent = con.execute(
            """SELECT 1 FROM alert_log
               WHERE location_id=? AND code=?
               AND sent_at >= datetime('now', '-12 hours')""",
            (location_id, a["code"])
        ).fetchone()

        if recent:
            continue   # already sent recently

        msg = (
            f"{a['icon']} WEATHER ALERT — {location_name}\n"
            f"[{a['severity'].upper()}] {a['label']}\n"
            f"{a['description']}"
        )

        sent = False

        # Try Telegram
        if bot_token and chat_id:
            sent = telegram_send(bot_token, chat_id, msg)

        # Try Email
        if smtp_user and smtp_pass and email_to:
            sent = email_send(
                smtp_user, smtp_pass, email_to,
                subject=f"[{a['severity'].upper()}] {a['label']} — {location_name}",
                body=msg,
            ) or sent

        if not (bot_token or smtp_user):
            # No notifier configured — just log
            print(f"[NOTIFY] {msg}")
            sent = True

        if sent:
            con.execute(
                "INSERT INTO alert_log(location_id, code, sent_at) VALUES (?,?,datetime('now'))",
                (location_id, a["code"])
            )
            dispatched.append(a["code"])

    con.commit()
    con.close()
    return dispatched
