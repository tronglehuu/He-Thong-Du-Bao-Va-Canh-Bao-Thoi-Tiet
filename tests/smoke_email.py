"""Smoke test luồng email với DB tạm và hàm gửi giả (KHÔNG gửi thư thật)."""
import os
import sqlite3
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from db import init_db as dbmod

tmp = os.path.join(tempfile.mkdtemp(), "t.db")
dbmod.init_db(tmp)

from notify import alert as alertmod
from notify import subscriptions as subs
from notify.email_service import EmailConfig, EmailSendError, build_alert_message
from src.ingest import generate_simulated_data
from src.rules import evaluate_from_raw

# Cấu hình giả: KHÔNG phải mật khẩu thật, và hàm gửi bên dưới không kết nối mạng.
cfg = EmailConfig(enabled=True, user="demo@gmail.com", password="x" * 16, debounce_hours=12)
sent = []


def fake_sender(c, msg):
    sent.append((msg["To"], str(msg["Subject"])))


def failing_sender(c, msg):
    raise EmailSendError("giả lập lỗi mạng")


print("1) đăng ký")
print(subs.subscribe("a@gmail.com", "Hà Nội", "warn", True, db=tmp))
print(subs.subscribe("b@gmail.com", "Hà Nội", "critical", False, db=tmp))
print(subs.subscribe("c@gmail.com", "Đà Nẵng", "warn", False, db=tmp))
for bad in (("khong-phai-email", "Hà Nội"), ("a@gmail.com", "Thành phố không có")):
    try:
        subs.subscribe(*bad, db=tmp)
        print("LỖI: lẽ ra phải từ chối", bad)
    except ValueError as e:
        print("   từ chối đúng:", e)

hn = subs.find_location_id("hà nội", tmp)
data = generate_simulated_data(21.03, 105.85, scenario="storm", seed=7)
alerts = evaluate_from_raw(data)
print("   cảnh báo:", [(a["code"], a["severity"]) for a in alerts])

print("2) gửi lần 1: a nhận (từ warn), b nhận (chỉ critical)")
out = alertmod.dispatch_if_new(hn, "Hà Nội", alerts, db=tmp, cfg=cfg, sender=fake_sender)
print("   đã gửi tới:", out)
for to, subj in sent:
    print("  ", to, "|", subj)
assert len(sent) == 2, "phải gửi đúng 2 thư (1 thư/người, gộp cảnh báo)"
assert not any("c@gmail.com" in to for to, _ in sent), "người của Đà Nẵng không được nhận thư Hà Nội"

print("3) gửi lần 2 ngay sau đó: debounce -> không gửi gì")
sent.clear()
out = alertmod.dispatch_if_new(hn, "Hà Nội", alerts, db=tmp, cfg=cfg, sender=fake_sender)
assert out == [] and not sent, "debounce phải chặn gửi lặp"
print("   OK, không gửi lặp")

print("4) gửi lỗi: không được ghi 'đã gửi'")
con = sqlite3.connect(tmp)
con.execute("DELETE FROM alert_log")
con.commit()
con.close()
out = alertmod.dispatch_if_new(hn, "Hà Nội", alerts, db=tmp, cfg=cfg, sender=failing_sender)
con = sqlite3.connect(tmp)
n_alert = con.execute("SELECT count(*) FROM alert_log").fetchone()[0]
n_fail = con.execute("SELECT count(*) FROM notification_log WHERE status='failed'").fetchone()[0]
con.close()
assert out == [] and n_alert == 0 and n_fail == 2, (out, n_alert, n_fail)
print("   OK: alert_log trống, notification_log có 2 dòng failed")

print("5) nâng mức thì gửi lại ngay")
sent.clear()
con = sqlite3.connect(tmp)
con.execute("DELETE FROM alert_log")
con.execute("DELETE FROM notification_log")
con.commit()
con.close()
low = [dict(a, severity="warn") for a in alerts if a["severity"] == "critical"][:1]
alertmod.dispatch_if_new(hn, "Hà Nội", low, db=tmp, cfg=cfg, sender=fake_sender)
first = len(sent)
sent.clear()
high = [dict(a, severity="critical") for a in low]
alertmod.dispatch_if_new(hn, "Hà Nội", high, db=tmp, cfg=cfg, sender=fake_sender)
print(f"   lần 1 (warn): {first} thư, lần 2 (nâng lên critical): {len(sent)} thư")
assert first >= 1 and len(sent) >= 1

print("6) bản tin hằng ngày")
sent.clear()


def section(loc_id):
    d = generate_simulated_data(21.03, 105.85, scenario="normal", seed=1)
    return {"location_name": "Hà Nội", "current": d["current_weather"],
            "daily_rows": [{"date": d["daily"]["time"][i], "tmax_c": d["daily"]["temperature_2m_max"][i],
                            "tmin_c": d["daily"]["temperature_2m_min"][i],
                            "rain_mm": d["daily"]["precipitation_sum"][i],
                            "rain_prob": d["daily"]["precipitation_probability_max"][i],
                            "uv_max": d["daily"]["uv_index_max"][i]} for i in range(4)],
            "alerts": evaluate_from_raw(d)}


r1 = alertmod.send_digests(section, db=tmp, cfg=cfg, sender=fake_sender)
r2 = alertmod.send_digests(section, db=tmp, cfg=cfg, sender=fake_sender)
print("   lần 1:", r1, "| lần 2 cùng ngày:", r2)
assert list(r1.values()) == ["sent"] and list(r2.values()) == ["skipped"]
print("   tiêu đề:", sent[0][1])

print("7) nội dung thư (HTML + text, tiếng Việt)")
msg = build_alert_message(cfg, "a@gmail.com", "Hà Nội", alerts)
body_text = msg.get_body(("plain",)).get_content()
body_html = msg.get_body(("html",)).get_content()
assert "Mưa lớn" in body_html and "Mưa lớn" in body_text
print("   OK, có cả bản text và HTML, tiêu đề:", msg["Subject"])

print("\nTẤT CẢ KIỂM TRA EMAIL ĐẠT")
