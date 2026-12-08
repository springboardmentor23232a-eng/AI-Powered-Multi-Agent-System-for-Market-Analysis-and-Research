"""Comprehensive M6 Risk Analysis Agent acceptance & contradiction benchmark tests."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import numpy as np
import pandas as pd
import pytest

from app.agents.base import AgentContext
from app.agents.contradictions import detect_contradictions
from app.agents.risk import RiskAgent
from app.algorithms.common.evaluation import classification_metrics
from app.models import ResearchTask, User
from app.schemas.agents import AgentResult, AgentStatus
from app.services.llm import TemplateLLM
from app.tools.risk import historical_volatility, max_drawdown_detail
from tests.fakes import FakeNews, FakeProvider, make_ohlcv

NOW = datetime(2026, 11, 2, 12, tzinfo=timezone.utc)


def _ctx(db, df=None, ticker="INFY", market_code="NSE"):
    import uuid

    user = User(email=f"m6-{uuid.uuid4().hex[:8]}@example.com", password_hash="x", full_name="M6 Tester")
    db.add(user)
    db.flush()
    task = ResearchTask(user_id=user.user_id, ticker=ticker, market=market_code, status="running")
    db.add(task)
    db.flush()
    return AgentContext(
        db=db,
        market=FakeProvider(df=df if df is not None else make_ohlcv()),
        news=FakeNews(),
        llm=TemplateLLM(),
        ticker=ticker,
        market_code=market_code,
        period="1y",
        task_id=task.task_id,
        now=NOW,
    )


def _res(agent: str, signal: str | None = "neutral", status: AgentStatus = AgentStatus.success, **data) -> AgentResult:
    return AgentResult(agent=agent, status=status, data={"signal": signal, "claim_ids": {"summary": f"{agent}_sum", **data.pop("claim_ids", {})}, **data})


def test_volatility_and_max_drawdown_peak_trough_and_recovery():
    # Known drawdown: 100 -> 120 (peak) -> 84 (trough, -30%) -> 125 (recovered)
    prices = [100.0, 120.0, 96.0, 84.0, 105.0, 125.0]
    dates = ["2026-01-01", "2026-01-02", "2026-01-03", "2026-01-04", "2026-01-05", "2026-01-06"]
    dd = max_drawdown_detail(prices, dates)
    assert dd["max_drawdown"] == pytest.approx(-0.30)
    assert dd["peak_date"] == "2026-01-02"
    assert dd["trough_date"] == "2026-01-04"
    assert dd["recovery_status"] == "recovered"
    assert dd["recovery_date"] == "2026-01-06"

    # Unrecovered drawdown
    unrec = max_drawdown_detail([100.0, 120.0, 90.0, 95.0], dates[:4])
    assert unrec["recovery_status"] == "not_recovered"
    assert unrec["recovery_date"] is None

    # Insufficient history for volatility
    assert historical_volatility([100.0, 101.0]) is None


def test_risk_agent_sector_regulatory_freshness_and_scenarios(db):
    df = make_ohlcv(n=40)  # < 60 sessions -> short lookback limitation
    fund = _res(
        "fundamental",
        signal="bearish",
        sector="Financial Services",
        metrics={"net_margin": 0.12, "net_margin_prev": 0.16, "debt_to_equity": None, "revenue_growth": -0.05},
        claim_ids={"overview_sector": "f_sec", "net_margin": "f_nm", "revenue_growth": "f_rg"},
        health_signals=[{"category": "margin_deterioration", "description": "Net margin contracted", "supporting_claim_ids": ["f_nm"], "reporting_period": "FY25"}],
    )
    tech = _res("technical", signal="bullish", claim_ids={"sma50": "t_sma50", "rsi14": "t_rsi"})
    news = _res(
        "news",
        signal="neutral",
        items=[{"title": "RBI notice", "published_at": None}],
        corporate_events=[{"event_type": "regulatory", "is_speculative": True, "claim_id": "n_reg"}],
    )
    res = RiskAgent().run(_ctx(db, df=df), {"fundamental": fund, "technical": tech, "news": news})
    assert res.status == AgentStatus.success
    d = res.data

    assert any("Financial Services exposure" in r for r in d["risks"])
    assert any("Regulatory developments" in r for r in d["risks"])
    assert any("Some news articles lack publication dates" in s for s in d["stale_or_missing"])
    assert any("Short lookback window" in lim for lim in res.limitations)
    assert any("speculative corporate-event reports remain unconfirmed" in s for s in d["scenarios"])
    assert any("margin contraction persists" in s for s in d["scenarios"])
    assert len(d["contradictions"]) >= 2


def test_missing_sector_and_unavailable_upstream_not_treated_as_contradiction(db):
    fund = _res("fundamental", signal="bullish", sector=None, metrics={})
    res = RiskAgent().run(_ctx(db), {"fundamental": fund})
    assert res.status == AgentStatus.success
    assert any("Company sector unavailable" in s for s in res.data["stale_or_missing"])
    assert any("Technical analysis unavailable" in s for s in res.data["stale_or_missing"])
    assert any("News analysis unavailable" in s for s in res.data["stale_or_missing"])
    assert res.data["contradictions"] == []


def test_labelled_contradiction_detection_benchmark():
    # 12 deterministic agreement/disagreement cases (6 true disagreements, 6 agreements/unavailable)
    cases = [
        # Positives (expected contradiction = 1)
        ({"fundamental": _res("fundamental", "bullish"), "technical": _res("technical", "bearish")}, 1),
        ({"fundamental": _res("fundamental", "bearish"), "news": _res("news", "bullish")}, 1),
        ({"technical": _res("technical", "bullish"), "news": _res("news", "bearish")}, 1),
        ({"technical": _res("technical", "bullish"), "fundamental": _res("fundamental", "neutral", metrics={"net_margin": 0.08, "net_margin_prev": 0.12})}, 1),
        ({"news": _res("news", "bullish"), "fundamental": _res("fundamental", "neutral", metrics={"revenue_growth": -0.04})}, 1),
        ({"technical": _res("technical", "bullish"), "fundamental": _res("fundamental", "neutral", health_signals=[{"category": "cash_flow_divergence", "description": "OCF < NI", "supporting_claim_ids": ["c1"]}])}, 1),
        # Negatives (expected contradiction = 0)
        ({"fundamental": _res("fundamental", "bullish"), "technical": _res("technical", "bullish"), "news": _res("news", "bullish")}, 0),
        ({"fundamental": _res("fundamental", "neutral"), "technical": _res("technical", "neutral"), "news": _res("news", "neutral")}, 0),
        ({"fundamental": _res("fundamental", "bullish"), "technical": _res("technical", "neutral")}, 0),
        ({"fundamental": _res("fundamental", "bullish"), "technical": _res("technical", None, status=AgentStatus.unavailable)}, 0),
        ({"technical": _res("technical", "bearish"), "fundamental": _res("fundamental", "bearish", metrics={"net_margin": 0.08, "net_margin_prev": 0.12})}, 0),
        ({}, 0),
    ]
    y_true = np.array([lbl for _, lbl in cases], dtype=int)
    y_pred = np.array([1 if len(detect_contradictions(up)) > 0 else 0 for up, _ in cases], dtype=int)
    m = classification_metrics(y_true, y_pred)
    assert m["precision"] == 1.0
    assert m["recall"] == 1.0
    assert m["macro_f1"] == 1.0
    assert m["confusion_matrix"] == [[6, 0], [0, 6]]


def test_risk_agent_handles_none_nested_fields(db):
    from datetime import date
    from app.agents.base import AgentContext
    from app.agents.risk import RiskAgent
    from app.services.llm import TemplateLLM
    from tests.fakes import FakeProvider

    upstream = {
        "fundamental": AgentResult(
            agent="fundamental",
            status=AgentStatus.success,
            data={"signal": "neutral", "metrics": None, "health_signals": None, "claim_ids": None, "sector": None},
        ),
        "technical": AgentResult(
            agent="technical",
            status=AgentStatus.success,
            data={"signal": "neutral", "market_behaviour": {"volatility_regime": None}, "claim_ids": None},
        ),
        "news": AgentResult(
            agent="news",
            status=AgentStatus.success,
            data={"signal": "bearish", "corporate_events": None, "items": None, "claim_ids": None},
        ),
    }
    ctx = AgentContext(
        db=db, market=FakeProvider(), news=None, llm=TemplateLLM(),
        ticker="TCS", market_code="NSE", period="1y", as_of=date(2026, 10, 30),
    )
    res = RiskAgent().run(ctx, upstream)
    assert res.status == AgentStatus.success
    assert res.data["volatility_annualized"] is not None
