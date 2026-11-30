"""Test src/ingest.py: mock HTTP, fallback sang simulation, don vi gio."""
import os
import sqlite3
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest

from db.init_db import init_db
from src import ingest


@pytest.fixture()
def db(tmp_path):
    path = str(tmp_path / "t.db")
    init_db(path)
    return path


def test_url_uses_ms_wind_unit_and_auto_timezone():
    assert "wind_speed_unit=ms" in ingest.OPEN_METEO_URL
    assert "{tz}" in ingest.OPEN_METEO_URL


def test_simulation_scenarios_return_data():
    for sc in ingest.SCENARIOS:
        data = ingest.generate_simulated_data(21.0, 105.8, scenario=sc, seed=1)
        assert data["_simulated"] is True
        assert "hourly" in data and "daily" in data


def test_fetch_open_meteo_marks_wind_unit(monkeypatch):
    class Resp:
        def raise_for_status(self):
            pass

        def json(self):
            return {"hourly": {}, "daily": {}}

    class Client:
        def __init__(self, *a, **k):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def get(self, url):
            assert "wind_speed_unit=ms" in url
            return Resp()

    monkeypatch.setattr(ingest.httpx, "Client", Client)
    data = ingest.fetch_open_meteo(21.0, 105.8, "Asia/Ho_Chi_Minh")
    assert data["_wind_unit"] == "m/s"


def test_fetch_and_store_falls_back_to_simulation_on_network_error(monkeypatch, db):
    def boom(*a, **k):
        raise RuntimeError("mat mang")

    monkeypatch.setattr(ingest, "fetch_open_meteo", boom)
    data = ingest.fetch_and_store(1, 21.0, 105.8, "Asia/Ho_Chi_Minh", db=db)
    assert data.get("_fallback") is True
    assert data.get("_simulated") is True
    con = sqlite3.connect(db)
    n = con.execute("SELECT COUNT(*) FROM weather_raw").fetchone()[0]
    con.close()
    assert n == 1
