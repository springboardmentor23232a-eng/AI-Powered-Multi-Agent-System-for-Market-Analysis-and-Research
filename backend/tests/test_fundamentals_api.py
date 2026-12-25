"""API tests for Module 3 (no network: Yahoo access is replaced with a stub)."""
import os
import tempfile

os.environ["DATABASE_URL"] = f"sqlite:///{tempfile.mkdtemp()}/test_fund.db"

from fastapi.testclient import TestClient  # noqa: E402
from app.main import app  # noqa: E402
from app import fundamental_data as fd  # noqa: E402
from tests.test_fundamental_analysis import sample  # noqa: E402


def signup(c, email):
    r = c.post("/api/auth/register", json={"full_name": "Test User", "email": email, "password": "password123"})
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_requires_login_stores_snapshot_and_keeps_history_private(monkeypatch):
    monkeypatch.setattr(fd, "fetch_tables", lambda s: (sample(), {"longName": "Test Co"}, None))
    with TestClient(app) as c:
        assert c.get("/api/fundamentals/TCS?market=NSE").status_code == 401
        a, b = signup(c, "fa@x.com"), signup(c, "fb@x.com")
        r = c.get("/api/fundamentals/TCS?market=NSE", headers=a)
        assert r.status_code == 200
        body = r.json()
        assert body["symbol"] == "TCS.NS" and body["snapshot_id"] and body["from_cache"] is False
        assert body["annual"][-1]["revenue_growth"] == 25.0
        assert [x["symbol"] for x in c.get("/api/fundamentals/recent", headers=a).json()] == ["TCS.NS"]
        assert c.get("/api/fundamentals/recent", headers=b).json() == []
        # Yahoo now returns nothing -> falls back to the stored snapshot, clearly labelled
        monkeypatch.setattr(fd, "fetch_tables", lambda s: ({k: {} for k in sample()}, {}, None))
        r2 = c.get("/api/fundamentals/TCS?market=NSE", headers=b).json()
        assert r2["from_cache"] is True and r2["issues"][0]["area"] == "Freshness"
        # unknown company with no stored data -> 404, nothing invented
        assert c.get("/api/fundamentals/NOPE?market=NSE", headers=a).status_code == 404
        assert c.get("/api/fundamentals/TCS?market=XYZ", headers=a).status_code == 422
