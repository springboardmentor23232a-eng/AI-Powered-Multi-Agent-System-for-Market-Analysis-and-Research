import pytest

from app.api.research import get_llm, get_news_provider
from app.api.stocks import get_provider
from app.main import app
from app.services.llm import TemplateLLM
from tests.fakes import FIN, FakeNews, FakeProvider, article, make_ohlcv


@pytest.fixture()
def api(file_client):
    app.dependency_overrides[get_provider] = lambda: FakeProvider(df=make_ohlcv(400), financials=FIN)
    app.dependency_overrides[get_news_provider] = lambda: FakeNews([article("TCS wins large deal", 1)])
    app.dependency_overrides[get_llm] = lambda: TemplateLLM()
    yield file_client


def login(c, email="a@b.com"):
    t = c.post("/auth/register", json={"email": email, "password": "password123"}).json()["access_token"]
    return {"Authorization": f"Bearer {t}"}


def test_full_research_flow(api):
    h = login(api)
    r = api.post("/research", json={"ticker": "tcs"}, headers=h)
    assert r.status_code == 202
    tid = r.json()["task_id"]

    d = api.get(f"/research/{tid}", headers=h).json()           # background task has finished
    assert d["status"] == "completed" and d["ticker"] == "TCS" and d["period"] == "2y"
    assert {a["agent"] for a in d["agents"]} == {"fundamental", "technical", "news", "risk"}
    assert d["evidence"]["percent"] == 100.0 and d["latency_ms"] is not None
    assert "progress" in d and len(d["progress"]) == 7
    assert d["progress_percent"] == 100.0
    assert [s["step"] for s in d["progress"]] == ["plan", "fundamental", "technical", "news", "risk", "verify", "report"]
    assert all(s["status"] in ("completed", "success") for s in d["progress"])

    rep = api.get(f"/research/{tid}/report", headers=h).json()
    assert "Evidence score" in rep["content"] and rep["summary"]
    md = api.get(f"/research/{tid}/report?format=md", headers=h)
    assert md.headers["content-type"].startswith("text/markdown") and "attachment" in md.headers["content-disposition"]

    claims = api.get(f"/research/{tid}/claims", headers=h).json()
    assert {c["type"] for c in claims} == {"FACT", "CALCULATED", "INTERPRETATION"} and all(c["verified"] for c in claims)
    assert api.get(f"/research/{tid}/contradictions", headers=h).status_code == 200
    tech = api.get(f"/research/{tid}/agents/technical", headers=h).json()
    assert tech["status"] == "success" and "chart" in tech["data"]

    hist = api.get("/research", headers=h).json()
    assert [t["task_id"] for t in hist] == [tid]


def test_validation_and_isolation(api):
    h1, h2 = login(api, "a@b.com"), login(api, "c@d.com")
    assert api.post("/research", json={"ticker": "NOPE"}, headers=h1).status_code == 404
    assert api.post("/research", json={"ticker": "TCS", "market": "LSE"}, headers=h1).status_code == 422
    assert api.post("/research", json={"ticker": "TCS", "market": "NYSE"}, headers=h1).status_code == 404
    assert api.post("/research", json={"ticker": "TCS", "period": "forever"}, headers=h1).status_code == 422
    assert api.post("/research", json={"ticker": "TCS", "as_of": "2999-01-01"}, headers=h1).status_code == 422
    assert api.post("/research", json={"ticker": "TCS"}).status_code == 401
    tid = api.post("/research", json={"ticker": "TCS"}, headers=h1).json()["task_id"]
    assert api.get(f"/research/{tid}", headers=h2).status_code == 404
    assert api.get(f"/research/{tid}/report", headers=h2).status_code == 404
    assert api.get("/research", headers=h2).json() == []


def test_replay_request(api):
    h = login(api)
    tid = api.post("/research", json={"ticker": "TCS", "as_of": "2026-07-01"}, headers=h).json()["task_id"]
    d = api.get(f"/research/{tid}", headers=h).json()
    assert d["as_of"] == "2026-07-01" and d["status"] == "partial"      # news skipped in replay
    assert "Replay as of 2026-07-01" in api.get(f"/research/{tid}/report", headers=h).json()["content"]


def test_watchlist_and_preferences(api):
    h = login(api)
    assert api.get("/watchlist", headers=h).json() == []
    assert api.post("/watchlist", json={"ticker": "infy"}, headers=h).status_code == 201
    assert api.post("/watchlist", json={"ticker": "INFY"}, headers=h).status_code == 409
    assert api.post("/watchlist", json={"ticker": "ZZZ"}, headers=h).status_code == 404
    assert api.get("/watchlist", headers=h).json()[0]["name"] == "Infosys"
    assert api.delete("/watchlist/INFY", headers=h).status_code == 204
    assert api.delete("/watchlist/INFY", headers=h).status_code == 404

    assert api.get("/preferences", headers=h).json()["analysis_period"] == "2y"
    assert api.put("/preferences", json={"market": "NSE", "analysis_period": "1y"}, headers=h).status_code == 200
    bse_res = api.put("/preferences", json={"market": "BSE", "analysis_period": "6mo"}, headers=h)
    assert bse_res.status_code == 200
    assert bse_res.json()["market"] == "BSE"
    assert api.put("/preferences", json={"market": "LSE", "analysis_period": "1y"}, headers=h).status_code == 422
    assert api.put("/preferences", json={"market": "NYSE", "analysis_period": "1y"}, headers=h).status_code == 200
    assert api.put("/preferences", json={"market": "BSE", "analysis_period": "6mo"}, headers=h).status_code == 200
    tid = api.post("/research", json={"ticker": "TCS"}, headers=h).json()["task_id"]
    t_info = api.get(f"/research/{tid}", headers=h).json()
    assert t_info["period"] == "6mo"      # preference applied
    assert t_info["market"] == "BSE"      # preference applied
    hist = api.get("/research", headers=h).json()
    assert len(hist) > 0 and hist[0]["company_name"] == "Tata Consultancy Services Limited"
    assert hist[0]["requested_period"] == "6mo"
    assert api.put("/preferences", json={"market": "LSE"}, headers=h).status_code == 422


def test_stale_task_recovery(file_session_factory):
    from datetime import datetime, timedelta, timezone
    from app.models import ResearchTask, TaskStatus, User
    from app.services.research import initial_progress, recover_stale_tasks

    with file_session_factory() as db:
        u = User(email="stale@example.com", password_hash="hash")
        db.add(u)
        db.commit()
        stale_time = datetime.now(timezone.utc) - timedelta(minutes=20)
        t = ResearchTask(
            user_id=u.user_id,
            ticker="TCS",
            status=TaskStatus.running,
            progress=initial_progress(),
            created_at=stale_time,
        )
        db.add(t)
        db.commit()
        tid = t.task_id

        # Recover tasks older than 10 mins (600s)
        recovered = recover_stale_tasks(db, max_age_seconds=600)
        assert recovered == 1

        updated = db.get(ResearchTask, tid)
        assert updated.status == TaskStatus.failed
        assert "stale task recovery" in (updated.error_message or "")
        assert all(s["status"] == "failed" for s in updated.progress)


def test_preferences_preserve_watchlists_and_unrelated_keys(api, file_session_factory):
    from sqlalchemy import select
    from app.models import User

    h = login(api, email="prefs@example.com")

    # Create custom watchlist sheet, activate it, and add tickers
    assert api.post("/watchlist/sheets", json={"name": "Tech Picks"}, headers=h).status_code == 201
    assert api.put("/watchlist/sheets/active", json={"name": "Tech Picks"}, headers=h).status_code == 200
    assert api.post("/watchlist", json={"ticker": "TCS", "sheet": "Tech Picks", "market": "NSE"}, headers=h).status_code == 201

    # Seed an unrelated preference key directly on User
    with file_session_factory() as db:
        u = db.scalar(select(User).where(User.email == "prefs@example.com"))
        prefs = dict(u.preferences or {})
        prefs["custom_theme_note"] = "keep-me"
        u.preferences = prefs
        db.commit()

    # 1. Updating market preserves watchlists and active_watchlist
    r1 = api.put("/preferences", json={"market": "NASDAQ", "analysis_period": "2y"}, headers=h)
    assert r1.status_code == 200
    assert r1.json() == {"market": "NASDAQ", "analysis_period": "2y"}

    # 2. Updating analysis_period preserves active_watchlist & unrelated keys
    r2 = api.put("/preferences", json={"market": "NASDAQ", "analysis_period": "5y"}, headers=h)
    assert r2.status_code == 200

    # 3. Validation remains intact
    assert api.put("/preferences", json={"market": "LSE", "analysis_period": "5y"}, headers=h).status_code == 422
    assert api.put("/preferences", json={"market": "NASDAQ", "analysis_period": "99y"}, headers=h).status_code == 422

    # 4. Subsequent GET returns preserved and updated values
    got = api.get("/preferences", headers=h).json()
    assert got["market"] == "NASDAQ"
    assert got["analysis_period"] == "5y"
    assert got["active_watchlist"] == "Tech Picks"
    assert got["custom_theme_note"] == "keep-me"
    assert "TCS" in got["watchlists"]["Tech Picks"]

    # 5. Watchlist operations continue working after preference updates
    sheets = api.get("/watchlist/sheets", headers=h).json()
    assert sheets["active"] == "Tech Picks"
    assert "Tech Picks" in sheets["sheets"]
    assert api.post("/watchlist", json={"ticker": "INFY", "sheet": "Tech Picks", "market": "NSE"}, headers=h).status_code == 201
    assert api.delete("/watchlist/TCS?sheet=Tech%20Picks", headers=h).status_code == 204


def test_preferences_when_null_or_empty(api, file_session_factory):
    from sqlalchemy import select
    from app.models import User

    h = login(api, email="nullprefs@example.com")
    with file_session_factory() as db:
        u = db.scalar(select(User).where(User.email == "nullprefs@example.com"))
        u.preferences = None
        db.commit()

    res = api.put("/preferences", json={"market": "NYSE", "analysis_period": "1y"}, headers=h)
    assert res.status_code == 200
    assert res.json() == {"market": "NYSE", "analysis_period": "1y"}
    got = api.get("/preferences", headers=h).json()
    assert got["market"] == "NYSE"
    assert got["analysis_period"] == "1y"
