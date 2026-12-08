from datetime import datetime, timedelta, timezone

from app.models import AgentResult, Claim, ClaimType, Contradiction, ResearchTask, SourceDocument, TaskStatus, User
from app.schemas.agents import AgentStatus
from app.services.research_diff import (
    STATUS_IMPROVING,
    STATUS_INCOMPARABLE,
    STATUS_NEW,
    STATUS_PERSISTENT,
    STATUS_RESOLVED,
    STATUS_WORSENING,
    compare_research_runs,
)

NOW = datetime(2026, 11, 2, 12, tzinfo=timezone.utc)


def _seed_task(db, user, ticker="TCS", market="NSE", period="2y", offset_days=0,
               fund_status=AgentStatus.success, tech_status=AgentStatus.success, news_status=AgentStatus.success,
               risk_status=AgentStatus.success, fund_signal="neutral", tech_signal="bullish", news_signal="neutral",
               health_signals=None, vol_regime="normal", hidden_risks=None, events=None, currency="INR",
               contradictions=None):
    t = ResearchTask(
        user_id=user.user_id,
        ticker=ticker,
        market=market,
        requested_period=period,
        status=TaskStatus.completed,
        created_at=NOW + timedelta(days=offset_days),
        completed_at=NOW + timedelta(days=offset_days, minutes=1),
    )
    db.add(t)
    db.flush()

    db.add(AgentResult(
        task_id=t.task_id,
        agent_name="fundamental",
        status=fund_status,
        output_json={
            "signal": fund_signal,
            "fiscal_year": 2025,
            "health_signals": health_signals or [],
        } if fund_status == AgentStatus.success else None,
    ))
    db.add(AgentResult(
        task_id=t.task_id,
        agent_name="technical",
        status=tech_status,
        output_json={
            "signal": tech_signal,
            "market_behaviour": {"volatility_regime": {"regime": vol_regime}},
        } if tech_status == AgentStatus.success else None,
    ))
    db.add(AgentResult(
        task_id=t.task_id,
        agent_name="news",
        status=news_status,
        output_json={
            "signal": news_signal,
            "corporate_events": events or [],
        } if news_status == AgentStatus.success else None,
    ))
    db.add(AgentResult(
        task_id=t.task_id,
        agent_name="risk",
        status=risk_status,
        output_json={
            "hidden_risks": hidden_risks or [],
        } if risk_status == AgentStatus.success else None,
    ))
    db.add(Claim(
        task_id=t.task_id,
        ref="fundamental-1",
        agent_name="fundamental",
        claim_type=ClaimType.fact,
        text=f"Currency: {currency}",
        evidence={"kind": "source", "content_hash": "h", "quote": currency},
        verified=True,
    ))
    db.add(SourceDocument(
        task_id=t.task_id,
        source_type="financials",
        title=f"{ticker} statements",
        content_hash="h",
        retrieved_at=NOW + timedelta(days=offset_days),
    ))
    for con in (contradictions or []):
        db.add(Contradiction(task_id=t.task_id, **con))
    db.commit()
    return t


def test_research_diff_classifications_and_immutability(db):
    user = User(email="diff@test.com", password_hash="x")
    db.add(user)
    db.commit()

    t1 = _seed_task(
        db, user, offset_days=0,
        fund_signal="neutral", tech_signal="bullish", news_signal="neutral",
        health_signals=[{"category": "margin_deterioration", "severity": "warning", "description": "margin fell"}],
        vol_regime="normal",
        hidden_risks=[{"category": "old_risk", "severity": "medium", "description": "old risk"}],
        events=[{"event_type": "earnings", "title": "Q1 results", "event_date": "2026-10-15"}],
        contradictions=[{"agent_a": "fundamental", "agent_b": "technical", "severity": "medium", "description": "old conflict"}],
    )
    t2 = _seed_task(
        db, user, offset_days=5,
        fund_signal="bullish", tech_signal="bullish", news_signal="bearish",
        health_signals=[{"category": "cash_flow_divergence", "severity": "warning", "description": "cf weak"}],
        vol_regime="high",
        hidden_risks=[{"category": "new_risk", "severity": "high", "description": "new risk"}],
        events=[{"event_type": "leadership", "title": "CFO appointed", "event_date": "2026-11-05"}],
        contradictions=[{"agent_a": "news", "agent_b": "fundamental", "severity": "high", "description": "new conflict"}],
    )

    diff = compare_research_runs(db, t1, t2)
    by_name = {(f["dimension"], f["name"]): f["status"] for f in diff["findings"]}

    assert by_name[("signal", "fundamental_signal")] == STATUS_IMPROVING
    assert by_name[("signal", "technical_signal")] == STATUS_PERSISTENT
    assert by_name[("signal", "news_signal")] == STATUS_WORSENING
    assert by_name[("financial_health", "margin_deterioration")] == STATUS_RESOLVED
    assert by_name[("financial_health", "cash_flow_divergence")] == STATUS_NEW
    assert by_name[("market_behaviour", "volatility_regime")] == STATUS_WORSENING
    assert by_name[("hidden_risks", "old_risk")] == STATUS_RESOLVED
    assert by_name[("hidden_risks", "new_risk")] == STATUS_NEW
    assert by_name[("disagreements", "fundamental vs technical")] == STATUS_RESOLVED
    assert by_name[("disagreements", "news vs fundamental")] == STATUS_NEW

    # Baseline snapshot remains immutable
    assert db.get(ResearchTask, t1.task_id).created_at == NOW


def test_missing_data_is_incomparable_never_resolved(db):
    user = User(email="inc@test.com", password_hash="x")
    db.add(user)
    db.commit()

    t1 = _seed_task(
        db, user, offset_days=0,
        health_signals=[{"category": "margin_deterioration", "severity": "warning", "description": "margin fell"}],
    )
    t2 = _seed_task(
        db, user, offset_days=2,
        fund_status=AgentStatus.unavailable,
        news_status=AgentStatus.unavailable,
    )
    diff = compare_research_runs(db, t1, t2)
    statuses = {(f["dimension"], f["name"]): f["status"] for f in diff["findings"]}
    assert statuses[("financial_health", "health_signals")] == STATUS_INCOMPARABLE
    assert statuses[("corporate_events", "events")] == STATUS_INCOMPARABLE
    assert diff["counts"][STATUS_RESOLVED] == 0


def test_period_and_currency_mismatches_flagged_incomparable(db):
    user = User(email="mm@test.com", password_hash="x")
    db.add(user)
    db.commit()

    t1 = _seed_task(db, user, offset_days=0, period="1y", currency="INR")
    t2 = _seed_task(db, user, offset_days=1, period="2y", currency="USD")
    diff = compare_research_runs(db, t1, t2)
    assert len(diff["incomparability_notes"]) == 2
    by_name = {(f["dimension"], f["name"]): f["status"] for f in diff["findings"]}
    assert by_name[("signal", "fundamental_signal")] == STATUS_INCOMPARABLE
    assert by_name[("signal", "technical_signal")] == STATUS_INCOMPARABLE
    assert by_name[("market_behaviour", "volatility_regime")] == STATUS_INCOMPARABLE


def test_compare_and_versions_api_ownership(client, db):
    client.post("/auth/register", json={"email": "owner@test.com", "password": "Password123!"})
    client.post("/auth/login", json={"email": "owner@test.com", "password": "Password123!"})
    from sqlalchemy import select
    owner = db.scalar(select(User).where(User.email == "owner@test.com"))

    t1 = _seed_task(db, owner, offset_days=0)
    t2 = _seed_task(db, owner, offset_days=3)

    vers = client.get(f"/research/{t2.task_id}/versions")
    assert vers.status_code == 200
    assert len(vers.json()) == 2

    comp = client.get(f"/research/{t2.task_id}/compare")
    assert comp.status_code == 200
    assert comp.json()["has_prior"] is True
    assert comp.json()["baseline_task"]["task_id"] == str(t1.task_id)

    # Single-run case returns has_prior=False cleanly
    single = client.get(f"/research/{t1.task_id}/compare")
    assert single.status_code == 200
    assert single.json()["has_prior"] is False

    # Other user cannot access owner's comparison
    client.post("/auth/register", json={"email": "other@test.com", "password": "Password123!"})
    client.post("/auth/login", json={"email": "other@test.com", "password": "Password123!"})
    denied = client.get(f"/research/{t2.task_id}/compare")
    assert denied.status_code == 404
