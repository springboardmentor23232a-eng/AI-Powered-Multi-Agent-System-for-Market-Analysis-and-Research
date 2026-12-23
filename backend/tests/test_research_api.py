"""Research tasks through the API: running, saving, ownership and failure handling."""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import func, select

from app.models import AgentResult, ResearchTask, SourceDocument, User
from tests.conftest import API, auth_headers_for

URL = f"{API}/research"


def start(client, headers, **body):
    return client.post(URL, headers=headers, json=body or {"ticker": "INFY", "market": "NSE"})


def test_login_is_required(client):
    assert start(client, {}).status_code == 401
    assert client.get(f"{URL}/1").status_code == 401


def test_full_run_is_saved(client, auth_headers, db_session):
    response = start(client, auth_headers)
    assert response.status_code == 202
    assert response.json()["status"] == "pending"
    assert response.json()["pending_agents"] == ["fundamental", "technical", "news", "risk"]
    task_id = response.json()["task_id"]

    body = client.get(f"{URL}/{task_id}", headers=auth_headers).json()  # the background job has run by now
    assert body["status"] == "completed"
    for moment in (body["created_at"], body["completed_at"]):  # with a time zone on every database
        assert abs(datetime.now(UTC) - datetime.fromisoformat(moment)) < timedelta(minutes=1)
    assert {a["agent"] for a in body["agents"]} == {"fundamental", "technical", "news", "risk"}
    assert body["pending_agents"] == []
    assert [step["agent"] for step in body["trace"]["plan"]] == ["fundamental", "technical", "news", "risk"]
    assert body["trace"]["events"][-1]["message"] == "4 of 4 analyses are available."

    names = set(db_session.scalars(select(AgentResult.agent_name).where(AgentResult.task_id == task_id)))
    assert names >= {"fundamental", "technical", "news", "risk", "supervisor"}
    types = set(db_session.scalars(select(SourceDocument.source_type).where(SourceDocument.task_id == task_id)))
    assert types == {"market_data", "news"}
    assert all(db_session.scalars(select(SourceDocument.content_hash).where(SourceDocument.task_id == task_id)))


def test_saved_agent_output_can_be_read(client, auth_headers):
    task_id = start(client, auth_headers).json()["task_id"]
    output = client.get(f"{URL}/{task_id}/agents/technical", headers=auth_headers).json()
    assert output["agent"] == "technical_analysis" and output["ticker"] == "INFY"
    assert client.get(f"{URL}/{task_id}/agents/unknown", headers=auth_headers).status_code == 422


def test_sentence_request_and_history(client, auth_headers):
    body = start(client, auth_headers, query="Analyse Apple over 6 months").json()
    assert (body["ticker"], body["market"], body["requested_period"]) == ("AAPL", "NASDAQ", "6M")
    history = client.get(f"{URL}/history", headers=auth_headers).json()
    assert history["total"] == 1 and history["items"][0]["status"] == "completed"


def test_preferences_are_the_defaults(client, auth_headers):
    client.put(f"{API}/users/me/preferences", headers=auth_headers, json={"default_market": "BSE", "analysis_period": "3M"})
    body = start(client, auth_headers, query="Reliance").json()
    assert (body["market"], body["requested_period"]) == ("BSE", "3M")


@pytest.mark.parametrize("body", [{"query": "please analyse the stock"}, {"ticker": "INFY"}, {"query": "x"},
                                  {"ticker": "<b>", "market": "NSE"}, {"ticker": "INFY", "market": "NSE", "agents": []}])
def test_bad_requests(client, auth_headers, body):
    assert client.post(URL, headers=auth_headers, json=body).status_code == 422


def test_unknown_stock_creates_no_task(client, auth_headers, db_session):
    assert start(client, auth_headers, ticker="NOSUCHCO", market="NSE").status_code == 404
    assert db_session.scalar(select(func.count()).select_from(ResearchTask)) == 0


def test_one_failed_source_gives_a_partial_result(client, auth_headers, fake_market, monkeypatch):
    from app.services.market_data import ProviderUnavailableError

    def down(symbol):
        raise ProviderUnavailableError("statements down")

    monkeypatch.setattr(fake_market, "statements", down)
    task_id = start(client, auth_headers).json()["task_id"]
    body = client.get(f"{URL}/{task_id}", headers=auth_headers).json()
    assert body["status"] == "partial"
    fundamental = next(a for a in body["agents"] if a["agent"] == "fundamental")
    assert fundamental["status"] == "failed" and fundamental["attempts"] == 3
    assert "Data source unavailable" in fundamental["error"]
    assert client.get(f"{URL}/{task_id}/agents/fundamental", headers=auth_headers).status_code == 404


def test_total_outage_ends_as_failed(client, auth_headers, fake_market):
    fake_market.unavailable = True
    task_id = start(client, auth_headers).json()["task_id"]
    assert client.get(f"{URL}/{task_id}", headers=auth_headers).json()["status"] == "failed"


def test_crash_in_the_workflow_marks_the_task_failed(client, auth_headers, monkeypatch):
    from app.agents.supervisor import Supervisor

    def broken(self, request):
        raise RuntimeError("bug")
        yield

    monkeypatch.setattr(Supervisor, "stream", broken)
    task_id = start(client, auth_headers).json()["task_id"]
    assert client.get(f"{URL}/{task_id}", headers=auth_headers).json()["status"] == "failed"


def add_task(db_session, minutes_ago, status="running"):
    user_id = db_session.scalar(select(User.user_id))
    db_session.add(ResearchTask(user_id=user_id, ticker="TCS", market="NSE", requested_period="1Y", status=status,
                                created_at=datetime.now(UTC) - timedelta(minutes=minutes_ago)))
    db_session.commit()


def test_too_many_running_tasks(client, auth_headers, db_session):
    for _ in range(3):
        add_task(db_session, minutes_ago=1)
    response = start(client, auth_headers)
    assert response.status_code == 429 and "3 research tasks running" in response.json()["detail"]


def test_interrupted_tasks_are_closed(client, auth_headers, db_session):
    for _ in range(3):
        add_task(db_session, minutes_ago=60)  # left over from before a server restart
    assert start(client, auth_headers).status_code == 202
    statuses = [t["status"] for t in client.get(f"{URL}/history", headers=auth_headers).json()["items"]]
    assert sorted(statuses) == ["completed", "failed", "failed", "failed"]


def test_tasks_are_private_and_can_be_deleted(client, auth_headers, db_session):
    task_id = start(client, auth_headers).json()["task_id"]
    bob = auth_headers_for(client, "bob@example.com")
    for call in (client.get(f"{URL}/{task_id}", headers=bob), client.delete(f"{URL}/{task_id}", headers=bob),
                 client.get(f"{URL}/{task_id}/agents/risk", headers=bob)):
        assert call.status_code == 404
    assert client.delete(f"{URL}/{task_id}", headers=auth_headers).status_code == 204
    assert client.get(f"{URL}/{task_id}", headers=auth_headers).status_code == 404
    assert db_session.scalar(select(func.count()).select_from(AgentResult)) == 0
    assert db_session.scalar(select(func.count()).select_from(SourceDocument)) == 0
