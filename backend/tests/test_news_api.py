"""API tests for Module 5 (no network: the news sources and the profile lookup are replaced with stubs that return
made-up test items). They check login, privacy, the response shape, the stored fallback and input validation."""
import os
import tempfile
from datetime import datetime, timedelta, timezone

os.environ["DATABASE_URL"] = f"sqlite:///{tempfile.mkdtemp()}/test_news.db"

from fastapi.testclient import TestClient  # noqa: E402
from app.main import app  # noqa: E402
from app.routers import news  # noqa: E402


def _it(title, hours, origin="yahoo_finance", source="Reuters", stype="media", form=None, codes=None):
    return {"title": title, "summary": "", "url": f"https://example.com/{abs(hash(title))}",
            "published_at": datetime.now(timezone.utc) - timedelta(hours=hours), "source_name": source, "source_type": stype,
            "origin": origin, "origin_label": origin, "form": form, "item_codes": codes or [], "direct": True}


ITEMS = [_it("Acme profit surges on record revenue", 3), _it("Acme shares plunge after fraud probe", 20, source="AP"),
         _it("Form 8-K: Results of Operations and Financial Condition", 40, "sec_edgar", "SEC EDGAR", "official", "8-K", ["2.02"])]
OK = [{"id": "sec", "name": "SEC EDGAR", "status": "ok", "count": 1, "error": None, "url": None, "note": None},
      {"id": "yahoo", "name": "Yahoo Finance news", "status": "ok", "count": 2, "error": None, "url": None, "note": None}]
DOWN = [{"id": "yahoo", "name": "Yahoo Finance news", "status": "failed", "count": 0, "error": "ConnectError: offline", "url": None, "note": None}]
state = {"down": False}


def fake_collect(symbol, market, company, days, **kw):
    return ([], DOWN) if state["down"] else ([dict(i) for i in ITEMS], OK)


def signup(c, email):
    r = c.post("/api/auth/register", json={"full_name": "Test User", "email": email, "password": "password123"})
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_news_requires_login_is_private_and_falls_back_to_stored(monkeypatch):
    monkeypatch.setattr(news, "collect", fake_collect)
    monkeypatch.setattr(news, "fetch_profile", lambda db, s, u=None: {"profile": {"longName": "Acme Corporation"}})
    monkeypatch.delenv("SENTIMENT_ENGINE", raising=False)
    with TestClient(app) as c:
        assert c.get("/api/news/ACME?market=NASDAQ").status_code == 401
        a, b = signup(c, "na@x.com"), signup(c, "nb@x.com")
        r = c.get("/api/news/ACME?market=NASDAQ&days=30", headers=a)
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["company"] == "Acme Corporation" and body["stats"]["official"] == 1 and body["stats"]["total"] == 3
        assert body["engine"]["name"] == "lexicon" and body["snapshot_id"] and "not a prediction" in body["disclaimer"]
        assert all(i["url"] and i["published_at_iso"] for i in body["items"])
        assert body["overall"]["total"] == 3 and body["conflicts"]["level"] in ("Low", "Medium", "High")
        assert [x["symbol"] for x in c.get("/api/news/recent", headers=a).json()] == ["ACME"]
        assert c.get("/api/news/recent", headers=b).json() == []                      # another user sees nothing
        state["down"] = True                                                           # all sources unreachable
        fb = c.get("/api/news/ACME?market=NASDAQ", headers=a).json()
        assert fb["from_cache"] is True and "stored on" in fb["warnings"][0]
        assert c.get("/api/news/ACME?market=NASDAQ", headers=b).status_code == 502    # b has no stored result: honest error
        state["down"] = False
        assert c.get("/api/news/ACME?market=XYZ", headers=a).status_code == 422
        assert c.get("/api/news/ACME?market=NASDAQ&days=999", headers=a).status_code == 422
        assert c.get("/api/news/AC%20ME!?market=NASDAQ", headers=a).status_code == 400
