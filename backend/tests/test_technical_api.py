"""API tests for Module 4 (no network: price retrieval is replaced with a stub returning synthetic test prices)."""
import os
import tempfile

import numpy as np

os.environ["DATABASE_URL"] = f"sqlite:///{tempfile.mkdtemp()}/test_tech.db"

from fastapi.testclient import TestClient  # noqa: E402
from app.main import app  # noqa: E402
from app.routers import technical  # noqa: E402


def fake_history(db, ticker, market, period, user_id=None):
    n = 1300
    c = 100 * np.exp(np.cumsum(np.random.default_rng(9).normal(0.0003, 0.011, n)))
    import pandas as pd
    dates = pd.bdate_range("2021-01-01", periods=n).strftime("%Y-%m-%d")
    data = [{"date": d, "open": v, "high": v * 1.01, "low": v * 0.99, "close": v, "volume": 500000} for d, v in zip(dates, c)]
    return {"symbol": f"{ticker}.NS", "market": market, "period": period, "source": "Yahoo Finance (yfinance)",
            "source_url": "https://finance.yahoo.com/quote/X", "retrieved_at": "2026-12-03T10:00:00Z", "from_cache": False,
            "content_hash": "abc", "data": data,
            "validation": {"rows_received": n, "missing_values_dropped": 0, "duplicate_dates_dropped": 0,
                           "inconsistent_rows_dropped": 0, "zero_volume_days": 0, "rows_returned": n, "warnings": []}}


def signup(c, email):
    r = c.post("/api/auth/register", json={"full_name": "Test User", "email": email, "password": "password123"})
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_technical_endpoints_require_login_and_keep_history_private(monkeypatch):
    monkeypatch.setattr(technical, "fetch_history", fake_history)
    with TestClient(app) as c:
        assert c.get("/api/technical/TCS?market=NSE").status_code == 401
        a, b = signup(c, "ta@x.com"), signup(c, "tb@x.com")
        r = c.get("/api/technical/TCS?market=NSE&period=6mo", headers=a)
        assert r.status_code == 200
        body = r.json()
        assert body["verdict"]["label"] in ("Upward trend", "Downward trend", "Mixed signals")
        assert len(body["series"]) < 200 and body["snapshot_id"] and "not guaranteed" in body["disclaimer"]
        ml = c.get("/api/technical/TCS/ml?market=NSE", headers=a).json()
        assert ml["status"] == "ok" and len(ml["models"]) == 2 and ml["horizon_days"] == 5
        assert [x["symbol"] for x in c.get("/api/technical/recent", headers=a).json()] == ["TCS.NS"]
        assert c.get("/api/technical/recent", headers=b).json() == []
        assert c.get("/api/technical/TCS?market=XYZ", headers=a).status_code == 422
        assert c.get("/api/technical/TCS?period=2y", headers=a).status_code == 422
