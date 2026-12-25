"""API tests for auth + privacy. Run: pytest (uses a temporary SQLite DB, no network)."""
import os
import tempfile

os.environ["DATABASE_URL"] = f"sqlite:///{tempfile.mkdtemp()}/test.db"

from fastapi.testclient import TestClient  # noqa: E402
from app.main import app  # noqa: E402


def signup(c, email):
    r = c.post("/api/auth/register", json={"full_name": "Test User", "email": email, "password": "password123"})
    assert r.status_code == 201
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_auth_and_privacy():
    with TestClient(app) as c:
        assert c.get("/api/watchlist").status_code == 401
        a, b = signup(c, "a@x.com"), signup(c, "b@x.com")
        assert c.get("/api/auth/me", headers=a).json()["email"] == "a@x.com"
        r = c.post("/api/watchlist", json={"symbol": "TCS", "market": "NSE", "name": "TCS"}, headers=a)
        assert r.status_code == 201
        sid = r.json()["stock_id"]
        assert r.json()["latest_price"] is None  # nothing fabricated
        assert c.get("/api/watchlist", headers=b).json() == []
        assert c.delete(f"/api/watchlist/{sid}", headers=b).status_code == 404
        assert c.delete(f"/api/watchlist/{sid}", headers=a).status_code == 200
        assert c.put("/api/preferences", json={"preferred_market": "NYSE", "analysis_period": "3mo"}, headers=a).status_code == 200
        assert c.get("/api/preferences", headers=b).json()["preferred_market"] == "NSE"
        login = c.post("/api/auth/login", data={"username": "a@x.com", "password": "password123"})
        assert login.status_code == 200
        assert c.post("/api/auth/login", data={"username": "a@x.com", "password": "wrong"}).status_code == 401
