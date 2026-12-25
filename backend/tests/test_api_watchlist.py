import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.main import app
from app.database import Base, get_db


@pytest.fixture()
def env():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False},
                           poolclass=StaticPool)
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine, autoflush=False)

    def override():
        db = Session()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override
    yield
    app.dependency_overrides.clear()


def _client():
    return TestClient(app, base_url="https://testserver")


def _login(c, email):
    body = {"full_name": "Test User", "email": email,
            "password": "Passw0rdTest", "confirm_password": "Passw0rdTest"}
    assert c.post("/auth/register", json=body).status_code == 201
    assert c.post("/auth/login", json={"email": email, "password": "Passw0rdTest"}).status_code == 200


def test_watchlist_requires_login(env):
    c = _client()
    assert c.get("/watchlist").status_code in (401, 403)
    assert c.post("/watchlist", json={"ticker": "TCS.NS"}).status_code in (401, 403)
    assert c.get("/preferences").status_code in (401, 403)


def test_watchlist_add_list_delete(env):
    c = _client()
    _login(c, "w1@example.com")
    r = c.post("/watchlist", json={"ticker": "tcs.ns", "market": "NSE", "company_name": "TCS"})
    assert r.status_code == 201
    item = r.json()
    assert item["ticker"] == "TCS.NS"
    assert [x["ticker"] for x in c.get("/watchlist").json()] == ["TCS.NS"]
    assert c.delete(f"/watchlist/{item['saved_stock_id']}").status_code == 204
    assert c.get("/watchlist").json() == []


def test_watchlist_duplicate_is_not_stored_twice(env):
    c = _client()
    _login(c, "w2@example.com")
    c.post("/watchlist", json={"ticker": "AAPL", "market": "NASDAQ"})
    r = c.post("/watchlist", json={"ticker": "AAPL", "market": "NASDAQ"})
    assert r.status_code in (200, 201, 409)
    assert len(c.get("/watchlist").json()) == 1


def test_watchlist_rejects_bad_ticker(env):
    c = _client()
    _login(c, "w3@example.com")
    assert c.post("/watchlist", json={"ticker": "bad ticker!"}).status_code == 422


def test_other_user_cannot_delete_item(env):
    owner, other = _client(), _client()
    _login(owner, "w4@example.com")
    _login(other, "w5@example.com")
    item = owner.post("/watchlist", json={"ticker": "MSFT", "market": "NASDAQ"}).json()
    assert other.delete(f"/watchlist/{item['saved_stock_id']}").status_code in (403, 404)
    assert len(owner.get("/watchlist").json()) == 1


def test_preferences_save_and_get(env):
    c = _client()
    _login(c, "p1@example.com")
    r = c.put("/preferences", json={"market": "NASDAQ", "analysis_period": "1y"})
    assert r.status_code == 200
    got = c.get("/preferences").json()
    assert got["market"] == "NASDAQ" and got["analysis_period"] == "1y"


def test_preferences_reject_invalid_values(env):
    c = _client()
    _login(c, "p2@example.com")
    assert c.put("/preferences", json={"market": "LSE", "analysis_period": "1y"}).status_code == 422
    assert c.put("/preferences", json={"market": "NSE", "analysis_period": "2y"}).status_code == 422