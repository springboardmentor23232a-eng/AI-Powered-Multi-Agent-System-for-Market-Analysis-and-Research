"""Preferences, watchlist, research history and access control."""

from tests.conftest import csrf, login, register


def test_preferences_defaults_and_update(auth_client):
    r = auth_client.get("/api/preferences")
    assert r.status_code == 200
    assert r.json()["market"] == "NASDAQ" and r.json()["analysis_period"] == "1Y"

    r = auth_client.put("/api/preferences", json={"market": "NSE", "analysis_period": "6M"}, headers=csrf(auth_client))
    assert r.json()["market"] == "NSE"
    assert auth_client.get("/api/preferences").json()["analysis_period"] == "6M"

    bad = auth_client.put("/api/preferences", json={"market": "LSE", "analysis_period": "6M"}, headers=csrf(auth_client))
    assert bad.status_code == 422


def test_preference_options(client):
    opts = client.get("/api/preferences/options").json()
    assert {o["value"] for o in opts["markets"]} == {"NSE", "BSE", "NASDAQ", "NYSE"}
    assert [o["value"] for o in opts["periods"]] == ["1M", "3M", "6M", "1Y", "5Y"]


def test_watchlist_add_list_duplicate_remove(auth_client):
    h = csrf(auth_client)
    r = auth_client.post("/api/watchlist", json={"ticker": "acme", "market": "NASDAQ"}, headers=h)
    assert r.status_code == 201
    assert r.json()["ticker"] == "ACME" and r.json()["company_name"] == "Acme Corp"

    assert auth_client.post("/api/watchlist", json={"ticker": "ACME", "market": "NASDAQ"}, headers=h).status_code == 409
    assert auth_client.post("/api/watchlist", json={"ticker": "NOPE", "market": "NASDAQ"}, headers=h).status_code == 404
    assert auth_client.post("/api/watchlist", json={"ticker": "bad ticker!", "market": "NASDAQ"}, headers=h).status_code == 422
    # NSE suffix accepted and stripped
    r2 = auth_client.post("/api/watchlist", json={"ticker": "RELIANCE.NS", "market": "NSE"}, headers=h)
    assert r2.status_code == 201 and r2.json()["ticker"] == "RELIANCE"

    items = auth_client.get("/api/watchlist").json()
    assert {i["ticker"] for i in items} == {"ACME", "RELIANCE"}

    sid = r.json()["saved_stock_id"]
    assert auth_client.delete(f"/api/watchlist/{sid}", headers=h).status_code == 204
    assert {i["ticker"] for i in auth_client.get("/api/watchlist").json()} == {"RELIANCE"}


def test_users_cannot_see_or_delete_each_others_data(client):
    register(client, email="a@example.com")
    login(client, email="a@example.com")
    saved = client.post("/api/watchlist", json={"ticker": "ACME", "market": "NASDAQ"}, headers=csrf(client)).json()
    task = client.post("/api/research", json={"ticker": "ACME", "market": "NASDAQ"}, headers=csrf(client)).json()

    client.post("/api/auth/logout")
    register(client, email="b@example.com")
    login(client, email="b@example.com")
    assert client.get("/api/watchlist").json() == []
    assert client.get("/api/research").json() == []
    assert client.get(f"/api/research/{task['task_id']}").status_code == 404
    assert client.delete(f"/api/watchlist/{saved['saved_stock_id']}", headers=csrf(client)).status_code == 404


def test_research_uses_preferences_and_completes(auth_client, provider):
    h = csrf(auth_client)
    auth_client.put("/api/preferences", json={"market": "NASDAQ", "analysis_period": "3M"}, headers=h)
    r = auth_client.post("/api/research", json={"ticker": "ACME"}, headers=h)
    assert r.status_code == 202
    task = r.json()
    assert task["requested_period"] == "3M" and task["market"] == "NASDAQ" and task["status"] == "Pending"

    # TestClient runs background tasks before returning, so the task is finished here
    detail = auth_client.get(f"/api/research/{task['task_id']}").json()
    assert detail["status"] == "Completed", detail["error_message"]
    assert detail["company_name"] == "Acme Corp"
    agents = {a["agent_name"]: a for a in detail["agent_results"]}
    assert agents["market_data"]["status"] == "completed"
    assert agents["fundamental_analysis"]["status"] == "completed"
    assert agents["technical_analysis"]["status"] == "completed"
    assert agents["technical_analysis"]["output_json"]["analysis"]["period"] == "3M"
    assert agents["market_data"]["output_json"]["period"] == "3M"
    assert detail["report"]["report_content"].startswith("# Acme Corp (ACME)")
    assert len(detail["source_documents"]) >= 3
    assert all(len(s["content_hash"]) == 64 for s in detail["source_documents"])
    assert ("history", "ACME", provider.calls[0][2], provider.calls[0][3]) == provider.calls[0]

    history = auth_client.get("/api/research").json()
    assert history[0]["task_id"] == task["task_id"] and history[0]["has_report"] is True

    md = auth_client.get(f"/api/research/{task['task_id']}/report.md")
    assert md.status_code == 200 and "attachment" in md.headers["content-disposition"]

    pdf = auth_client.get(f"/api/research/{task['task_id']}/report.pdf")
    assert pdf.status_code == 200 and pdf.headers["content-type"] == "application/pdf"
    assert pdf.content.startswith(b"%PDF") and ".pdf" in pdf.headers["content-disposition"]


def test_report_pdf_access_rules(client):
    register(client, email="a@example.com")
    login(client, email="a@example.com")
    h = csrf(client)
    done = client.post("/api/research", json={"ticker": "ACME", "market": "NASDAQ"}, headers=h).json()
    # An unknown ticker fails, so that task never gets a report
    failed = client.post("/api/research", json={"ticker": "ZZZZ", "market": "NYSE"}, headers=h).json()
    assert client.get(f"/api/research/{failed['task_id']}").json()["status"] == "Failed"

    # Owner: a real PDF
    owner = client.get(f"/api/research/{done['task_id']}/report.pdf")
    assert owner.status_code == 200
    assert owner.headers["content-type"] == "application/pdf"
    assert owner.content.startswith(b"%PDF")
    assert ".pdf" in owner.headers["content-disposition"]

    # Owner, but the task has no report
    assert client.get(f"/api/research/{failed['task_id']}/report.pdf").status_code == 404

    # Another user cannot see it, and learns nothing about whether it exists
    client.post("/api/auth/logout")
    register(client, email="b@example.com")
    login(client, email="b@example.com")
    assert client.get(f"/api/research/{done['task_id']}/report.pdf").status_code == 404

    # Signed out: no access at all
    client.post("/api/auth/logout")
    assert client.get(f"/api/research/{done['task_id']}/report.pdf").status_code == 401


def test_research_unknown_ticker_fails_cleanly(auth_client):
    task = auth_client.post("/api/research", json={"ticker": "ZZZZ", "market": "NYSE"}, headers=csrf(auth_client)).json()
    detail = auth_client.get(f"/api/research/{task['task_id']}").json()
    assert detail["status"] == "Failed"
    assert "ZZZZ" in detail["error_message"]
    assert detail["agent_results"][0]["status"] == "failed"
    assert detail["report"] is None


def test_research_rejects_bad_ticker(auth_client):
    r = auth_client.post("/api/research", json={"ticker": "RELIANCE.NS", "market": "NASDAQ"}, headers=csrf(auth_client))
    assert r.status_code == 422


def test_delete_research(auth_client):
    h = csrf(auth_client)
    task = auth_client.post("/api/research", json={"ticker": "ACME", "market": "NASDAQ"}, headers=h).json()
    assert auth_client.delete(f"/api/research/{task['task_id']}", headers=h).status_code == 204
    assert auth_client.get("/api/research").json() == []
