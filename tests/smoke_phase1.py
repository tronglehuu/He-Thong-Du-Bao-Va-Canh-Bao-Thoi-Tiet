"""Smoke test Giai đoạn 1: simulation, DB migrate, report số 0, i18n."""
import collections
import os
import sqlite3
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from db.init_db import DB_PATH, init_db
from src.i18n_vi import alert_vi, format_date_vi
from src.ingest import generate_simulated_data as g
from src.report import daily_csv_bytes, hourly_csv_bytes
from src.rules import evaluate_from_raw as ev

N = 300
print("=== Tan suat canh bao (" + str(N) + " lan/kich ban) ===")
for sc in ("normal", "storm", "heat", "cold"):
    c = collections.Counter()
    empty = 0
    for _ in range(N):
        a = ev(g(21.03, 105.85, sc))
        c.update(x["code"] for x in a)
        empty += (not a)
    freq = {k: f"{v / N:.0%}" for k, v in sorted(c.items())}
    print(sc, "| khong canh bao:", f"{empty / N:.0%}", "|", freq)

print("=== init_db + migrate ===")
init_db()
con = sqlite3.connect(DB_PATH)
tables = [r[0] for r in con.execute("select name from sqlite_master where type='table'")]
print(sorted(tables))
print("so thanh pho:", con.execute("select count(*) from locations").fetchone()[0])
print("cot alert_log:", [r[1] for r in con.execute("pragma table_info(alert_log)")])
con.close()

print("=== report giu so 0 ===")
row = {"ts": "2026-11-28T00:00", "temp_c": 0, "precip_mm": 0, "humidity": 0}
print(hourly_csv_bytes([row]).decode("utf-8-sig").splitlines()[1])
print(daily_csv_bytes([{"date": "2026-11-28", "tmax_c": 0, "rain_mm": 0}]).decode("utf-8-sig").splitlines()[1])

print("=== i18n ===")
print(alert_vi({"code": "HEAVY_RAIN", "severity": "critical"})["label"])
print(format_date_vi("2026-11-28"))
