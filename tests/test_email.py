"""Unit test cho email: nội dung, đăng ký, debounce, retry, bản tin. Không gửi thư thật."""
import os
import smtplib
import sqlite3
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from db import init_db as dbmod
from notify import alert as alertmod
from notify import email_service as es
from notify import subscriptions as subs
from notify.email_service import EmailConfig, EmailSendError

# Giá trị giả dùng cho test, KHÔNG phải thông tin đăng nhập thật.
FAKE_USER = "demo@gmail.com"
FAKE_SECRET = "fake-secret-for-tests"

ALERTS = [
    {"code": "HEAVY_RAIN", "label": "x", "description": "x", "severity": "critical", "icon": "⛈️"},
    {"code": "RAIN_SOON", "label": "x", "description": "x", "severity": "warn", "icon": "🌧️"},
    {"code": "HIGH_HUMIDITY", "label": "x", "description": "x", "severity": "info", "icon": "💧"},
]


def make_cfg(**over):
    base = dict(enabled=True, user=FAKE_USER, debounce_hours=12)
    base["password"] = FAKE_SECRET
    base.update(over)
    return EmailConfig(**base)


@pytest.fixture()
def db(tmp_path):
    path = str(tmp_path / "t.db")
    dbmod.init_db(path)
    return path


@pytest.fixture()
def cfg():
    return make_cfg()


class Recorder:
    def __init__(self):
        self.sent = []

    def __call__(self, cfg, msg):
        self.sent.append((msg["To"], str(msg["Subject"])))


# ── cấu hình & tiện ích ────────────────────────────────────────────────────────
def test_mask_email():
    assert es.mask_email("nguyen@gmail.com") == "n***@gmail.com"
    assert es.mask_email("bad") == "***"


def test_email_validation():
    assert es.is_valid_email("a@b.co")
    assert not es.is_valid_email("a@b")
    assert not es.is_valid_email("")


def test_config_missing_and_ready():
    assert set(EmailConfig(enabled=True).missing()) == {"SMTP_USER", "SMTP_PASS"}
    assert make_cfg().ready
    assert not make_cfg(enabled=False).ready


def test_load_config_strips_spaces_in_app_password(monkeypatch):
    monkeypatch.setenv("SMTP_USER", "a@gmail.com")
    monkeypatch.setenv("SMTP_PASS", "abcd efgh ijkl mnop")
    monkeypatch.setenv("ALERT_EMAIL", "x@y.com, bad, z@w.org")
    c = es.load_email_config()
    assert c.password == "abcdefghijklmnop"
    assert c.default_recipients == ["x@y.com", "z@w.org"]


# ── nội dung thư ──────────────────────────────────────────────────────────────
def test_message_is_vietnamese_html_and_text(cfg):
    msg = es.build_alert_message(cfg, "a@gmail.com", "Hà Nội", ALERTS)
    assert str(msg["Subject"]).startswith("[NGHIÊM TRỌNG] 3 cảnh báo thời tiết")
    assert "Hà Nội" in str(msg["Subject"])
    text = msg.get_body(("plain",)).get_content()
    html = msg.get_body(("html",)).get_content()
    assert "Mưa lớn" in text and "Mưa lớn" in html
    assert "<table" in html and 'lang="vi"' in html


def test_html_escapes_city_name(cfg):
    msg = es.build_alert_message(cfg, "a@gmail.com", "<script>x</script>", ALERTS[:1])
    html = msg.get_body(("html",)).get_content()
    assert "<script>" not in html


def test_digest_groups_cities_in_one_mail(cfg):
    secs = [{"location_name": n, "current": {"temperature": 25, "weathercode": 1},
             "daily_rows": [{"date": "2026-11-28", "tmax_c": 30, "tmin_c": 22,
                             "rain_mm": 0, "rain_prob": 10, "uv_max": 6}], "alerts": []}
            for n in ("Hà Nội", "Đà Nẵng")]
    msg = es.build_digest_message(cfg, "a@gmail.com", secs)
    assert "Hà Nội" in str(msg["Subject"]) and "Đà Nẵng" in str(msg["Subject"])
    assert msg.get_body(("html",)).get_content().count("📍") == 2


# ── gửi & retry ───────────────────────────────────────────────────────────────
def test_retry_then_success(monkeypatch, cfg):
    calls = {"n": 0}

    def flaky(c, m):
        calls["n"] += 1
        if calls["n"] < 3:
            raise smtplib.SMTPServerDisconnected("tạm thời")

    monkeypatch.setattr(es, "_smtp_send_once", flaky)
    msg = es.build_alert_message(cfg, "a@gmail.com", "Hà Nội", ALERTS)
    es.send_email(cfg, msg, sleep=lambda s: None)
    assert calls["n"] == 3


def test_auth_error_is_permanent_no_retry(monkeypatch, cfg):
    calls = {"n": 0}

    def bad(c, m):
        calls["n"] += 1
        raise smtplib.SMTPAuthenticationError(535, b"bad")

    monkeypatch.setattr(es, "_smtp_send_once", bad)
    msg = es.build_alert_message(cfg, "a@gmail.com", "Hà Nội", ALERTS)
    with pytest.raises(EmailSendError) as e:
        es.send_email(cfg, msg, sleep=lambda s: None)
    assert e.value.permanent and calls["n"] == 1
    assert FAKE_SECRET not in str(e.value)               # không lộ mật khẩu


def test_gives_up_after_retries(monkeypatch, cfg):
    def always_timeout(c, m):
        raise TimeoutError("hết giờ")

    monkeypatch.setattr(es, "_smtp_send_once", always_timeout)
    msg = es.build_alert_message(cfg, "a@gmail.com", "Hà Nội", ALERTS)
    with pytest.raises(EmailSendError):
        es.send_email(cfg, msg, sleep=lambda s: None)


# ── đăng ký ───────────────────────────────────────────────────────────────────
def test_subscribe_validation_and_update(db):
    assert subs.subscribe("A@Gmail.com", "hà nội", db=db) == "created"
    assert subs.subscribe("a@gmail.com", "Hà Nội", "critical", True, db=db) == "updated"
    assert len(subs.list_subscriptions(db)) == 1
    with pytest.raises(ValueError):
        subs.subscribe("khong-hop-le", "Hà Nội", db=db)
    with pytest.raises(ValueError):
        subs.subscribe("a@gmail.com", "Không có thành phố này", db=db)
    with pytest.raises(ValueError):
        subs.subscribe("a@gmail.com", "Hà Nội", "sieu-nghiem-trong", db=db)


def test_unsubscribe(db):
    subs.subscribe("a@gmail.com", "Hà Nội", db=db)
    subs.subscribe("a@gmail.com", "Đà Nẵng", db=db)
    assert subs.unsubscribe("a@gmail.com", "Hà Nội", db=db) == 1
    assert subs.unsubscribe("a@gmail.com", db=db) == 1
    assert subs.list_subscriptions(db) == []


# ── gửi cảnh báo theo đăng ký ─────────────────────────────────────────────────
def test_each_recipient_gets_one_merged_mail_for_own_city(db, cfg):
    subs.subscribe("a@gmail.com", "Hà Nội", "warn", db=db)
    subs.subscribe("b@gmail.com", "Hà Nội", "critical", db=db)
    subs.subscribe("c@gmail.com", "Đà Nẵng", "warn", db=db)
    rec = Recorder()
    hn = subs.find_location_id("Hà Nội", db)
    alertmod.dispatch_if_new(hn, "Hà Nội", ALERTS, db=db, cfg=cfg, sender=rec)
    to = sorted(t for t, _ in rec.sent)
    assert to == ["a@gmail.com", "b@gmail.com"]      # c ở thành phố khác: không nhận
    assert len(rec.sent) == 2                         # mỗi người đúng 1 thư dù có 3 cảnh báo


def test_min_severity_filters_per_recipient(db, cfg):
    subs.subscribe("b@gmail.com", "Hà Nội", "critical", db=db)
    rec = Recorder()
    only_warn = [a for a in ALERTS if a["severity"] == "warn"]
    hn = subs.find_location_id("Hà Nội", db)
    alertmod.dispatch_if_new(hn, "Hà Nội", only_warn, db=db, cfg=cfg, sender=rec)
    assert rec.sent == []


def test_info_alerts_not_emailed_by_default(db, cfg):
    subs.subscribe("a@gmail.com", "Hà Nội", "warn", db=db)
    rec = Recorder()
    hn = subs.find_location_id("Hà Nội", db)
    alertmod.dispatch_if_new(hn, "Hà Nội", [ALERTS[2]], db=db, cfg=cfg, sender=rec)
    assert rec.sent == []


def test_debounce_blocks_repeat(db, cfg):
    subs.subscribe("a@gmail.com", "Hà Nội", db=db)
    rec = Recorder()
    hn = subs.find_location_id("Hà Nội", db)
    alertmod.dispatch_if_new(hn, "Hà Nội", ALERTS, db=db, cfg=cfg, sender=rec)
    alertmod.dispatch_if_new(hn, "Hà Nội", ALERTS, db=db, cfg=cfg, sender=rec)
    assert len(rec.sent) == 1


def test_escalation_resends(db, cfg):
    subs.subscribe("a@gmail.com", "Hà Nội", db=db)
    rec = Recorder()
    hn = subs.find_location_id("Hà Nội", db)
    low = [dict(ALERTS[0], severity="warn")]
    high = [dict(ALERTS[0], severity="critical")]
    alertmod.dispatch_if_new(hn, "Hà Nội", low, db=db, cfg=cfg, sender=rec)
    alertmod.dispatch_if_new(hn, "Hà Nội", high, db=db, cfg=cfg, sender=rec)
    assert len(rec.sent) == 2


def test_failed_send_is_not_marked_as_sent(db, cfg):
    subs.subscribe("a@gmail.com", "Hà Nội", db=db)
    hn = subs.find_location_id("Hà Nội", db)

    def boom(c, m):
        raise EmailSendError("mạng lỗi")

    assert alertmod.dispatch_if_new(hn, "Hà Nội", ALERTS, db=db, cfg=cfg, sender=boom) == []
    con = sqlite3.connect(db)
    assert con.execute("SELECT count(*) FROM alert_log").fetchone()[0] == 0
    assert con.execute("SELECT count(*) FROM notification_log WHERE status='failed'").fetchone()[0] == 1
    con.close()
    rec = Recorder()                                   # lần sau vẫn được thử lại
    alertmod.dispatch_if_new(hn, "Hà Nội", ALERTS, db=db, cfg=cfg, sender=rec)
    assert len(rec.sent) == 1


def test_default_recipient_used_when_nobody_subscribed(db):
    cfg = make_cfg(default_recipients=["mac-dinh@gmail.com"])
    rec = Recorder()
    hn = subs.find_location_id("Hà Nội", db)
    alertmod.dispatch_if_new(hn, "Hà Nội", ALERTS, db=db, cfg=cfg, sender=rec)
    assert [t for t, _ in rec.sent] == ["mac-dinh@gmail.com"]


def test_nothing_sent_when_not_configured(db):
    subs.subscribe("a@gmail.com", "Hà Nội", db=db)
    rec = Recorder()
    hn = subs.find_location_id("Hà Nội", db)
    unconfigured = EmailConfig(enabled=True)
    assert alertmod.dispatch_if_new(hn, "Hà Nội", ALERTS, db=db, cfg=unconfigured, sender=rec) == []
    disabled = make_cfg(enabled=False)
    assert alertmod.dispatch_if_new(hn, "Hà Nội", ALERTS, db=db, cfg=disabled, sender=rec) == []
    assert rec.sent == []


def test_dry_run_sends_nothing_but_logs(db, cfg):
    subs.subscribe("a@gmail.com", "Hà Nội", db=db)
    rec = Recorder()
    hn = subs.find_location_id("Hà Nội", db)
    alertmod.dispatch_if_new(hn, "Hà Nội", ALERTS, db=db, cfg=cfg, sender=rec, dry_run=True)
    assert rec.sent == []
    con = sqlite3.connect(db)
    assert con.execute("SELECT count(*) FROM notification_log WHERE status='dry_run'").fetchone()[0] == 1
    assert con.execute("SELECT count(*) FROM alert_log").fetchone()[0] == 0
    con.close()


# ── bản tin hằng ngày ─────────────────────────────────────────────────────────
def _section(_loc_id):
    return {"location_name": "Hà Nội", "current": {"temperature": 25, "weathercode": 1},
            "daily_rows": [{"date": "2026-11-28", "tmax_c": 30, "tmin_c": 22,
                            "rain_mm": 0, "rain_prob": 10, "uv_max": 6}], "alerts": []}


def test_digest_sent_once_per_day_and_only_to_digest_subscribers(db, cfg):
    subs.subscribe("a@gmail.com", "Hà Nội", daily_digest=True, db=db)
    subs.subscribe("b@gmail.com", "Hà Nội", daily_digest=False, db=db)
    rec = Recorder()
    r1 = alertmod.send_digests(_section, db=db, cfg=cfg, sender=rec)
    r2 = alertmod.send_digests(_section, db=db, cfg=cfg, sender=rec)
    assert list(r1.values()) == ["sent"] and list(r2.values()) == ["skipped"]
    assert [t for t, _ in rec.sent] == ["a@gmail.com"]
    r3 = alertmod.send_digests(_section, db=db, cfg=cfg, sender=rec, force=True)
    assert list(r3.values()) == ["sent"]


def test_digest_merges_multiple_cities_into_one_mail(db, cfg):
    subs.subscribe("a@gmail.com", "Hà Nội", daily_digest=True, db=db)
    subs.subscribe("a@gmail.com", "Đà Nẵng", daily_digest=True, db=db)
    rec = Recorder()
    alertmod.send_digests(_section, db=db, cfg=cfg, sender=rec)
    assert len(rec.sent) == 1


def test_digest_dry_run(db, cfg):
    subs.subscribe("a@gmail.com", "Hà Nội", daily_digest=True, db=db)
    rec = Recorder()
    r = alertmod.send_digests(_section, db=db, cfg=cfg, sender=rec, dry_run=True)
    assert list(r.values()) == ["dry_run"] and rec.sent == []
