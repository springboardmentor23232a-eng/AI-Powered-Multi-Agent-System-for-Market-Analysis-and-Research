import os
import subprocess
import sys
import uuid
from pathlib import Path

import pytest
from sqlalchemy import create_engine, inspect, select, text
from sqlalchemy.orm import sessionmaker

from app.evaluation.reference import reference_value
from app.models import SavedStock, User
from app.tools import run_tool
from app.tools.risk import max_drawdown, max_drawdown_detail

BACKEND_DIR = Path(__file__).resolve().parents[2]


def test_max_drawdown_detail_recovered_and_reference_parity():
    values = [100.0, 120.0, 90.0, 110.0, 125.0]
    dates = ["2026-01-01", "2026-01-02", "2026-01-03", "2026-01-04", "2026-01-05"]
    res = max_drawdown_detail(values, dates)
    assert res["max_drawdown"] == pytest.approx(max_drawdown(values))
    assert res["max_drawdown"] == pytest.approx(-0.25)
    assert res["peak_date"] == "2026-01-02"
    assert res["trough_date"] == "2026-01-03"
    assert res["recovery_status"] == "recovered"
    assert res["recovery_date"] == "2026-01-05"

    tool_res = run_tool("max_drawdown_detail", {"values": values, "dates": dates})
    ref_res = reference_value("max_drawdown_detail", {"values": values, "dates": dates})
    assert tool_res == ref_res


def test_max_drawdown_detail_not_recovered():
    values = [100.0, 140.0, 98.0, 115.0]
    dates = ["2026-02-10", "2026-02-11", "2026-02-12", "2026-02-13"]
    res = max_drawdown_detail(values, dates)
    assert res["max_drawdown"] == pytest.approx(-0.30)
    assert res["peak_date"] == "2026-02-11"
    assert res["trough_date"] == "2026-02-12"
    assert res["recovery_status"] == "not_recovered"
    assert res["recovery_date"] is None
    assert res == reference_value("max_drawdown_detail", {"values": values, "dates": dates})


def test_max_drawdown_detail_insufficient_data():
    for bad in ([100.0], [], [100.0, 0.0, 90.0]):
        res = max_drawdown_detail(bad)
        assert res["max_drawdown"] is None
        assert res["peak_date"] is None
        assert res["trough_date"] is None
        assert res["recovery_status"] == "insufficient_data"
        assert res["recovery_date"] is None
        assert res == reference_value("max_drawdown_detail", {"values": bad})


def test_alembic_0006_upgrade_preserves_and_backfills_sqlite(tmp_path):
    db_file = tmp_path / "mig_test.db"
    db_url = f"sqlite:///{db_file}"
    env = {**os.environ, "DATABASE_URL": db_url}

    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "0005"], check=True, cwd=BACKEND_DIR, env=env)

    eng = create_engine(db_url)
    uid = uuid.uuid4().hex
    sid = uuid.uuid4().hex
    with eng.begin() as conn:
        conn.execute(
            text("INSERT INTO users (user_id, email, password_hash, preferences, created_at) VALUES (:uid, 'legacy@test.com', 'x', '{}', CURRENT_TIMESTAMP)"),
            {"uid": uid},
        )
        conn.execute(
            text("INSERT INTO saved_stocks (saved_stock_id, user_id, ticker, created_at) VALUES (:sid, :uid, 'TCS', CURRENT_TIMESTAMP)"),
            {"sid": sid, "uid": uid},
        )

    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], check=True, cwd=BACKEND_DIR, env=env)

    eng = create_engine(db_url)
    cols = {c["name"] for c in inspect(eng).get_columns("saved_stocks")}
    assert "market" in cols
    with eng.connect() as conn:
        row = conn.execute(text("SELECT ticker, market FROM saved_stocks WHERE ticker = 'TCS'")).fetchone()
        assert row == ("TCS", "NSE")

    subprocess.run([sys.executable, "-m", "alembic", "downgrade", "0005"], check=True, cwd=BACKEND_DIR, env=env)
    eng = create_engine(db_url)
    cols_after = {c["name"] for c in inspect(eng).get_columns("saved_stocks")}
    assert "market" not in cols_after


def test_alembic_0006_downgrade_refuses_unsafe_multi_market_duplicates(tmp_path):
    db_file = tmp_path / "mig_dup.db"
    db_url = f"sqlite:///{db_file}"
    env = {**os.environ, "DATABASE_URL": db_url}

    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], check=True, cwd=BACKEND_DIR, env=env)
    eng = create_engine(db_url)
    uid = uuid.uuid4().hex
    with eng.begin() as conn:
        conn.execute(
            text("INSERT INTO users (user_id, email, password_hash, preferences, created_at) VALUES (:uid, 'dup@test.com', 'x', '{}', CURRENT_TIMESTAMP)"),
            {"uid": uid},
        )
        conn.execute(
            text("INSERT INTO saved_stocks (saved_stock_id, user_id, ticker, market, created_at) VALUES (:sid, :uid, 'RELIANCE', 'BSE', '2026-01-01 00:00:00')"),
            {"sid": uuid.uuid4().hex, "uid": uid},
        )
        conn.execute(
            text("INSERT INTO saved_stocks (saved_stock_id, user_id, ticker, market, created_at) VALUES (:sid, :uid, 'RELIANCE', 'NSE', '2026-01-02 00:00:00')"),
            {"sid": uuid.uuid4().hex, "uid": uid},
        )

    proc = subprocess.run(
        [sys.executable, "-m", "alembic", "downgrade", "0005"],
        cwd=BACKEND_DIR,
        env=env,
        capture_output=True,
        text=True,
    )
    assert proc.returncode != 0
    assert "Refusing unsafe downgrade" in (proc.stderr + proc.stdout)

    eng = create_engine(db_url)
    with eng.connect() as conn:
        rows = conn.execute(text("SELECT ticker, market FROM saved_stocks WHERE user_id = :uid ORDER BY market"), {"uid": uid}).fetchall()
        assert rows == [("RELIANCE", "BSE"), ("RELIANCE", "NSE")]


def test_multi_market_watchlist_persistence(client, db):
    r = client.post("/auth/register", json={"email": "mkt@test.com", "password": "Password123!"})
    assert r.status_code == 201
    login = client.post("/auth/login", json={"email": "mkt@test.com", "password": "Password123!"})
    assert login.status_code == 200
    csrf = login.json()["csrf_token"]
    headers = {"X-CSRF-Token": csrf}

    for ticker, market in [("TCS", "NSE"), ("RELIANCE", "BSE"), ("META", "NASDAQ"), ("JPM", "NYSE")]:
        res = client.post("/watchlist", json={"ticker": ticker, "market": market}, headers=headers)
        assert res.status_code == 201, res.text
        assert res.json()["market"] == market

    bad = client.post("/watchlist", json={"ticker": "TCS", "market": "INVALID"}, headers=headers)
    assert bad.status_code == 422

    wl = client.get("/watchlist").json()
    by_ticker = {item["ticker"]: item["market"] for item in wl}
    assert by_ticker == {"TCS": "NSE", "RELIANCE": "BSE", "META": "NASDAQ", "JPM": "NYSE"}

    user = db.scalar(select(User).where(User.email == "mkt@test.com"))
    rows = db.scalars(select(SavedStock).where(SavedStock.user_id == user.user_id)).all()
    assert {row.ticker: row.market for row in rows} == {"TCS": "NSE", "RELIANCE": "BSE", "META": "NASDAQ", "JPM": "NYSE"}

