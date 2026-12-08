from datetime import datetime, timezone

import numpy as np
import pytest

from app.agents.base import AgentContext
from app.agents.fundamental import FundamentalAgent
from app.agents.technical import TechnicalAgent
from app.evaluation.reference import reference_value
from app.graph.workflow import Deps
from app.models import Claim, ResearchTask, TaskStatus, User
from app.schemas.agents import AgentStatus
from app.schemas.claims import CalcEvidence, ClaimDraft, ClaimType, FactEvidence
from app.services.llm import TemplateLLM
from app.services.research import execute_task
from app.services.verifier import verify_claims
from app.tools import run_tool
from app.tools.indicators import support_resistance_levels, volatility_regime, volume_price_divergence
from tests.fakes import FIN, FakeNews, FakeProvider, article, make_ohlcv

NOW = datetime(2026, 11, 2, 12, tzinfo=timezone.utc)


def test_claim_schema_v2_provenance_and_verifier(db):
    draft = ClaimDraft(
        claim_id="test-1",
        agent="fundamental",
        type=ClaimType.CALCULATED,
        text="Trailing 90d support and resistance",
        evidence=CalcEvidence(
            function="support_resistance_levels",
            inputs={"values": [100.0, 110.0, 95.0, 105.0], "lookback": 90},
            result={"support": 95.0, "resistance": 110.0, "position_in_range": (105.0 - 95.0) / 15.0},
            methodology="trailing min/max close",
            reporting_period="4d",
            unit="INR",
        ),
        limitations=["Short sample"],
    )
    assert draft.schema_version == "2.0"
    assert draft.evidence.methodology == "trailing min/max close"
    fact_ev = FactEvidence(content_hash="abc", quote="q", reporting_period="FY2025", retrieved_at="2026-11-02T12:00:00Z")
    assert fact_ev.reporting_period == "FY2025"

    verified = verify_claims(db, None, [draft])
    assert len(verified) == 1 and verified[0].verified is True


def test_market_behaviour_tools_and_reference_parity():
    closes = [100.0 + i * 0.6 + (2.0 if i % 5 == 0 else -0.5) for i in range(60)]
    volumes = [1_000_000.0] * 55 + [600_000.0] * 5  # contracting volume on rising price -> bearish_volume_divergence

    for fn, inputs in [
        ("volatility_regime", {"values": closes, "window": 20}),
        ("volume_price_divergence", {"closes": closes, "volumes": volumes, "lookback": 20}),
        ("support_resistance_levels", {"values": closes, "lookback": 90}),
    ]:
        got = run_tool(fn, inputs)
        ref = reference_value(fn, inputs)
        assert got is not None
        assert got["regime" if fn == "volatility_regime" else "status" if fn == "volume_price_divergence" else "support"] == ref[
            "regime" if fn == "volatility_regime" else "status" if fn == "volume_price_divergence" else "support"
        ]
        for k in got:
            if isinstance(got[k], float):
                assert got[k] == pytest.approx(ref[k], rel=1e-9, abs=1e-12)

    assert run_tool("volume_price_divergence", {"closes": closes, "volumes": volumes, "lookback": 20})["status"] == "bearish_volume_divergence"

    # Insufficient data returns None explicitly
    assert volatility_regime([100.0, 101.0]) is None
    assert volume_price_divergence([100.0] * 5, [1000.0] * 5) is None
    assert support_resistance_levels([100.0]) is None


def test_financial_health_intelligence_detects_deterioration_and_cf_divergence(db):
    deteriorating_fin = {
        "profile": {"longName": "Weak Co", "sector": "Technology", "sharesOutstanding": 10.0},
        "annual": [
            {
                "year": 2025, "revenue": 120.0, "gross_profit": 40.0, "ebit": 8.0, "operating_income": 8.0, "net_income": 6.0,
                "total_assets": 200.0, "total_liabilities": 140.0, "total_debt": 90.0, "total_equity": 60.0,
                "cash": 5.0, "interest_expense": 5.0, "current_assets": 30.0, "current_liabilities": 40.0,
                "operating_cash_flow": 2.0, "capital_expenditure": 3.0, "free_cash_flow": -1.0,
            },
            {
                "year": 2024, "revenue": 100.0, "gross_profit": 40.0, "ebit": 15.0, "operating_income": 15.0, "net_income": 10.0,
                "total_assets": 180.0, "total_liabilities": 110.0, "total_debt": 60.0, "total_equity": 70.0,
                "cash": 10.0, "interest_expense": 3.0, "current_assets": 45.0, "current_liabilities": 35.0,
                "operating_cash_flow": 12.0, "capital_expenditure": 3.0, "free_cash_flow": 9.0,
            },
        ],
    }
    ctx = AgentContext(
        db=db,
        market=FakeProvider(df=make_ohlcv(260), financials=deteriorating_fin),
        news=FakeNews(),
        llm=TemplateLLM(),
        ticker="TCS",
        now=NOW,
    )
    res = FundamentalAgent().run(ctx)
    assert res.status == AgentStatus.success
    cats = {s["category"] for s in res.data["health_signals"]}
    assert {"cash_flow_divergence", "margin_deterioration", "liquidity_pressure", "debt_liquidity_warning", "earnings_quality_divergence"} <= cats
    for sig in res.data["health_signals"]:
        assert sig["supporting_claim_ids"]
        assert sig["reporting_period"]


def test_financial_health_clean_company_has_no_warnings(db):
    clean_res = FundamentalAgent().run(
        AgentContext(db=db, market=FakeProvider(df=make_ohlcv(260), financials=FIN), news=FakeNews(), llm=TemplateLLM(), ticker="TCS", now=NOW)
    )
    assert clean_res.data["health_signals"] == []


def test_technical_agent_market_behaviour_and_unusual_moves(db):
    df = make_ohlcv(120)
    spike = float(df.loc[df.index[-2], "close"]) * 1.35  # +35% spike -> >3 sigma unusual move
    df.loc[df.index[-1], "close"] = spike
    df.loc[df.index[-1], "high"] = spike + 1.0
    ctx = AgentContext(
        db=db,
        market=FakeProvider(df=df, financials=FIN),
        news=FakeNews(),
        llm=TemplateLLM(),
        ticker="TCS",
        now=NOW,
    )
    res = TechnicalAgent().run(ctx)
    assert res.status == AgentStatus.success
    mb = res.data["market_behaviour"]
    assert mb["volatility_regime"]["regime"] in {"low", "normal", "elevated", "high"}
    assert mb["volume_price_divergence"]["status"] in {"aligned", "bearish_volume_divergence", "bullish_accumulation", "distribution"}
    assert mb["support_resistance"]["resistance"] >= mb["support_resistance"]["support"]
    assert len(mb["unusual_moves"]) >= 1


def test_stage2_full_workflow_verifies_all_claims(file_session_factory):
    with file_session_factory() as db:
        user = User(email="s2@test.com", password_hash="x")
        db.add(user)
        db.commit()
        task = ResearchTask(user_id=user.user_id, ticker="TCS", market="NSE", requested_period="2y")
        db.add(task)
        db.commit()
        tid = task.task_id

    from sqlalchemy import select

    deps = Deps(
        session_factory=file_session_factory,
        market=FakeProvider(df=make_ohlcv(260), financials=FIN),
        news=FakeNews([article("TCS reports steady quarterly revenue")]),
        llm=TemplateLLM(),
        backoff_seconds=0,
        now=NOW,
    )
    execute_task(tid, deps)
    with file_session_factory() as db:
        refreshed = db.get(ResearchTask, tid)
        assert refreshed.status == TaskStatus.completed
        claims = list(db.scalars(select(Claim).where(Claim.task_id == tid)))
        assert claims and all(c.verified for c in claims)


def test_stage2_workflow_returns_partial_when_news_unavailable(file_session_factory):
    with file_session_factory() as db:
        user = User(email="s2p@test.com", password_hash="x")
        db.add(user)
        db.commit()
        task = ResearchTask(user_id=user.user_id, ticker="TCS", market="NSE", requested_period="2y")
        db.add(task)
        db.commit()
        tid = task.task_id

    deps = Deps(
        session_factory=file_session_factory,
        market=FakeProvider(df=make_ohlcv(260), financials=FIN),
        news=FakeNews(fail=True),
        llm=TemplateLLM(),
        max_retries=0,
        backoff_seconds=0,
        now=NOW,
    )
    execute_task(tid, deps)
    with file_session_factory() as db:
        refreshed = db.get(ResearchTask, tid)
        assert refreshed.status == TaskStatus.partial

