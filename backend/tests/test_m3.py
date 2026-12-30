from app.agents import supervisor
from app.agents.schemas import Request
from app.services import llm


def test_end_to_end(client, auth):
    r = client.post("/api/research", json={"ticker": "DEMO", "peers": ["PEER"]}, headers=auth)
    assert r.status_code == 202
    d = client.get(f"/api/research/{r.json()['task_id']}", headers=auth).json()
    assert d["status"] == "completed"
    assert set(d["agents"]) == {"fundamental", "technical", "news", "risk"}
    text = d["report"]["content"]
    for part in ("SYNTHETIC", "Company overview", "Conflicting findings", "Data limitations", "## Sources"):
        assert part in text
    ids = {s["id"] for a in d["agents"].values() for s in a["sources"]}
    cited = {i for a in d["agents"].values() for f in a["findings"] for i in f["source_ids"]}
    assert cited <= ids  # no citation points at a missing source
    assert client.get("/api/research", headers=auth).json()[0]["ticker"] == "DEMO"


def test_other_user_cannot_read(client, auth):
    tid = client.get("/api/research", headers=auth).json()[0]["task_id"]
    t = client.post("/api/auth/register", json={"email": "b@example.com", "password": "password123"}).json()["access_token"]
    assert client.get(f"/api/research/{tid}", headers={"Authorization": f"Bearer {t}"}).status_code == 404


def test_retry_then_unavailable(monkeypatch):
    calls = []

    def boom(req):
        calls.append(1)
        raise ConnectionError("feed down")

    monkeypatch.setitem(supervisor.WORKERS, "news", boom)
    out = supervisor.graph.invoke({"request": Request(ticker="DEMO")})
    assert len(calls) == 3  # first try + 2 retries
    assert out["results"]["news"].status == "failed" and out["results"]["news"].findings == []
    assert "Unavailable" in out["report"]["markdown"]


def test_recovers_after_one_failure(monkeypatch):
    original, calls = supervisor.WORKERS["technical"], []

    def flaky(req):
        calls.append(1)
        if len(calls) == 1:
            raise TimeoutError
        return original(req)

    monkeypatch.setitem(supervisor.WORKERS, "technical", flaky)
    out = supervisor.graph.invoke({"request": Request(ticker="DEMO")})
    assert out["results"]["technical"].status == "completed" and len(calls) == 2


def test_supervisor_routes_by_plan(monkeypatch):
    monkeypatch.setattr(llm, "call_tool", lambda s, u, name, p: ({"agents": ["technical"]} if name == "plan_research" else None, 5))
    out = supervisor.graph.invoke({"request": Request(ticker="DEMO", query="only charts")})
    assert set(out["results"]) == {"technical", "risk"}


def test_invented_numbers_rejected(monkeypatch):
    assert llm.grounded("ROE was 20.0%", "ROE 20.0%")
    assert not llm.grounded("Target price 999", "ROE 20.0%")
    monkeypatch.setattr(llm, "call_tool", lambda *a: ({"summary": "Target price is 999."}, 5))
    out = supervisor.graph.invoke({"request": Request(ticker="DEMO")})
    assert "999" not in out["report"]["summary"]
