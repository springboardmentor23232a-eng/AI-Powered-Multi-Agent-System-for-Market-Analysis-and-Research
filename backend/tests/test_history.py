"""Viewed-stock and comparison history."""

from tests.conftest import csrf, login, register


def test_search_history_upserts_and_orders(auth_client):
    h = csrf(auth_client)
    auth_client.post("/api/history/searches", json={"ticker": "infy", "market": "NSE", "company_name": "Infosys"}, headers=h)
    auth_client.post("/api/history/searches", json={"ticker": "TCS", "market": "NSE"}, headers=h)
    r = auth_client.post("/api/history/searches", json={"ticker": "INFY.NS", "market": "NSE"}, headers=h)
    assert r.status_code == 200 and r.json()["view_count"] == 2 and r.json()["company_name"] == "Infosys"

    items = auth_client.get("/api/history/searches").json()
    assert [i["ticker"] for i in items] == ["INFY", "TCS"]  # most recent first, one row per stock
    assert auth_client.post("/api/history/searches", json={"ticker": "bad ticker", "market": "NSE"}, headers=h).status_code == 422

    assert auth_client.delete("/api/history/searches", headers=h).status_code == 204
    assert auth_client.get("/api/history/searches").json() == []


def test_comparison_history_upserts_same_set(auth_client):
    h = csrf(auth_client)
    body = {"tickers": ["INFY", "TCS", "WIPRO"], "market": "NSE", "period": "6M",
            "results": [{"ticker": "INFY", "label": "dropping", "period_return": 0.26},
                        {"ticker": "WIPRO", "label": "rising", "period_return": 0.47}]}
    first = auth_client.post("/api/history/comparisons", json=body, headers=h).json()
    # Same stocks in a different order -> same saved comparison, order updated
    body2 = {**body, "tickers": ["wipro", "infy", "tcs"]}
    again = auth_client.post("/api/history/comparisons", json=body2, headers=h).json()
    assert again["comparison_id"] == first["comparison_id"] and again["view_count"] == 2
    assert again["tickers"] == ["WIPRO", "INFY", "TCS"]
    # Different period -> a new entry, listed first
    other = auth_client.post("/api/history/comparisons", json={**body, "period": "1Y"}, headers=h).json()
    items = auth_client.get("/api/history/comparisons").json()
    assert [i["comparison_id"] for i in items] == [other["comparison_id"], first["comparison_id"]]
    assert items[1]["results"][1]["label"] == "rising"

    bad = {**body, "results": [{"ticker": "INFY", "label": "skyrocketing"}]}
    assert auth_client.post("/api/history/comparisons", json=bad, headers=h).status_code == 422
    assert auth_client.post("/api/history/comparisons", json={**body, "tickers": []}, headers=h).status_code == 422

    assert auth_client.delete(f"/api/history/comparisons/{other['comparison_id']}", headers=h).status_code == 204
    assert len(auth_client.get("/api/history/comparisons").json()) == 1


def test_history_is_private_and_needs_csrf(client):
    register(client, email="a@example.com")
    login(client, email="a@example.com")
    assert client.post("/api/history/searches", json={"ticker": "INFY", "market": "NSE"}).status_code == 403  # no CSRF
    cmp = client.post("/api/history/comparisons", json={"tickers": ["INFY", "TCS"], "market": "NSE", "period": "1Y"},
                      headers=csrf(client)).json()
    client.post("/api/history/searches", json={"ticker": "INFY", "market": "NSE"}, headers=csrf(client))

    client.post("/api/auth/logout")
    register(client, email="b@example.com")
    login(client, email="b@example.com")
    assert client.get("/api/history/searches").json() == []
    assert client.get("/api/history/comparisons").json() == []
    assert client.delete(f"/api/history/comparisons/{cmp['comparison_id']}", headers=csrf(client)).status_code == 404


def test_timestamps_are_returned_in_utc(auth_client):
    h = csrf(auth_client)
    row = auth_client.post("/api/history/searches", json={"ticker": "INFY", "market": "NSE"}, headers=h).json()
    listed = auth_client.get("/api/history/searches").json()[0]
    me = auth_client.get("/api/auth/me").json()
    for ts in (row["last_viewed_at"], listed["last_viewed_at"], me["created_at"]):
        assert ts.endswith("Z") or ts.endswith("+00:00"), ts  # browsers then convert to local time correctly


# ------------------------------------------------------------------ Module 9: previous research reports
def _research(client, text):
    r = client.post("/api/research", json={"request_text": text}, headers=csrf(client))
    assert r.status_code == 202, r.text
    return r.json()["task_id"]


def test_research_history_search_filter_sort_and_pages(auth_client):
    full = _research(auth_client, "Full analysis of ACME")
    news = _research(auth_client, "ACME news")
    comp = _research(auth_client, "ACME vs PEER1")
    page = auth_client.get("/api/research/history").json()
    assert page["total"] == 3 and page["all_total"] == 3 and not page["has_more"]
    assert [r["task_id"] for r in page["items"]] == [comp, news, full]  # newest first
    row = {r["task_id"]: r for r in page["items"]}
    assert row[full]["scope"] == "Full analysis" and row[full]["mode"] == "full" and row[full]["request_text"] == "Full analysis of ACME"
    assert row[full]["risk_level"] in ("Low", "Moderate", "Elevated", "High") and row[full]["has_report"]
    assert row[news]["scope"] == "Focus: news" and row[news]["risk_level"] is None
    assert row[comp]["mode"] == "comparison" and row[comp]["companies"] == ["ACME", "PEER1"]
    assert {r["status"] for r in page["items"]} <= {"Completed", "Partial"}

    assert [r["task_id"] for r in auth_client.get("/api/research/history", params={"sort": "oldest"}).json()["items"]] == [full, news, comp]
    assert [r["task_id"] for r in auth_client.get("/api/research/history", params={"route": "focus"}).json()["items"]] == [news]
    assert [r["task_id"] for r in auth_client.get("/api/research/history", params={"route": "comparison"}).json()["items"]] == [comp]
    assert [r["task_id"] for r in auth_client.get("/api/research/history", params={"q": "peer1"}).json()["items"]] == [comp]
    assert auth_client.get("/api/research/history", params={"q": "acme corp"}).json()["total"] == 3  # company name
    assert auth_client.get("/api/research/history", params={"q": "zzz"}).json()["items"] == []
    done = auth_client.get("/api/research/history", params={"status": "Completed"}).json()
    assert done["total"] == done["status_counts"]["Completed"] and auth_client.get("/api/research/history", params={"status": "Failed"}).json()["total"] == 0
    p1 = auth_client.get("/api/research/history", params={"limit": 2}).json()
    p2 = auth_client.get("/api/research/history", params={"limit": 2, "offset": 2}).json()
    assert p1["has_more"] and not p2["has_more"] and [r["task_id"] for r in p1["items"] + p2["items"]] == [comp, news, full]
    assert auth_client.get("/api/research/history", params={"status": "Done"}).status_code == 422
    assert auth_client.get("/api/research/history", params={"route": "x"}).status_code == 422
    assert auth_client.get("/api/research/history", params={"limit": 101}).status_code == 422


def test_research_history_default_page_is_twenty(auth_client):
    for _ in range(21):
        _research(auth_client, "ACME technical")
    first = auth_client.get("/api/research/history").json()
    assert len(first["items"]) == 20 and first["has_more"] and first["total"] == 21
    assert len(auth_client.get("/api/research/history", params={"offset": 20}).json()["items"]) == 1


def test_rerun_creates_a_new_task_with_the_same_request(auth_client):
    old = _research(auth_client, "ACME news over 6 months")
    r = auth_client.post(f"/api/research/{old}/rerun", headers=csrf(auth_client))
    assert r.status_code == 202, r.text
    new = r.json()["task_id"]
    assert new != old
    a = auth_client.get(f"/api/research/{old}/steps").json()
    b = auth_client.get(f"/api/research/{new}/steps").json()
    assert b["request"]["text"] == a["request"]["text"] == "ACME news over 6 months"
    assert b["scope"] == a["scope"] == "Focus: news" and [s["step"] for s in b["steps"]] == [s["step"] for s in a["steps"]]
    detail = auth_client.get(f"/api/research/{new}").json()
    assert detail["requested_period"] == "6M" and detail["status"] == "Completed" and detail["report"]
    assert auth_client.get(f"/api/research/{old}").status_code == 200  # the old task is kept
    assert auth_client.post(f"/api/research/{old}/rerun").status_code == 403  # CSRF
    assert auth_client.post("/api/research/9999/rerun", headers=csrf(auth_client)).status_code == 404


def test_delete_removes_the_task_and_everything_under_it(auth_client):
    from sqlalchemy import func, select

    from app import database
    from app.models import AgentResult, ResearchReport, ResearchRequest, SourceDocument, TaskStep

    tid = _research(auth_client, "Full analysis of ACME")
    keep = _research(auth_client, "ACME technical")

    def count(model):
        with database.SessionLocal() as db:
            return {t: db.scalar(select(func.count()).select_from(model).where(model.task_id == t)) for t in (tid, keep)}

    for model in (AgentResult, ResearchReport, ResearchRequest, SourceDocument, TaskStep):
        assert count(model)[tid] > 0, model
    assert auth_client.delete(f"/api/research/{tid}").status_code == 403  # CSRF
    assert auth_client.delete(f"/api/research/{tid}", headers=csrf(auth_client)).status_code == 204
    for model in (AgentResult, ResearchReport, ResearchRequest, SourceDocument, TaskStep):
        c = count(model)
        assert c[tid] == 0 and c[keep] > 0, model
    assert auth_client.get(f"/api/research/{tid}").status_code == 404
    assert auth_client.get(f"/api/research/{tid}/report.pdf").status_code == 404
    assert [r["task_id"] for r in auth_client.get("/api/research/history").json()["items"]] == [keep]


def test_other_users_research_is_never_visible(client):
    register(client, email="a@example.com")
    login(client, email="a@example.com")
    tid = _research(client, "ACME technical")
    client.post("/api/auth/logout")
    register(client, email="b@example.com")
    login(client, email="b@example.com")
    h = csrf(client)
    assert client.get("/api/research/history").json()["items"] == []
    assert client.get("/api/research").json() == []
    assert client.get(f"/api/research/{tid}").status_code == 404
    assert client.get(f"/api/research/{tid}/steps").status_code == 404
    for ext in ("md", "pdf", "xlsx"):
        assert client.get(f"/api/research/{tid}/report.{ext}").status_code == 404
    assert client.post(f"/api/research/{tid}/rerun", headers=h).status_code == 404
    assert client.delete(f"/api/research/{tid}", headers=h).status_code == 404
    client.post("/api/auth/logout")
    login(client, email="a@example.com")
    assert client.get(f"/api/research/{tid}").status_code == 200  # still there for its owner
