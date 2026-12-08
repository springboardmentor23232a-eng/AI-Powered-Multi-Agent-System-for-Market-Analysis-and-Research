"""Comprehensive M4 Technical Analysis Agent acceptance & edge-case tests."""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

import pandas as pd
import pytest

from app.agents.base import AgentContext
from app.agents.technical import TechnicalAgent
from app.models import ResearchTask, User
from app.schemas.agents import AgentStatus, Signal
from app.services.llm import TemplateLLM
from app.tools.indicators import rsi
from tests.fakes import FakeNews, FakeProvider


def _make_rows(closes: list[float], start: date = date(2025, 1, 1)) -> list[dict]:
    rows = []
    cur = start
    for c in closes:
        while cur.weekday() >= 5:
            cur += timedelta(days=1)
        rows.append({
            "date": cur.isoformat(),
            "open": c,
            "high": c * 1.01,
            "low": c * 0.99,
            "close": c,
            "volume": 100_000,
        })
        cur += timedelta(days=1)
    return rows


def _make_ctx(db, rows: list[dict], as_of: date | None = None) -> AgentContext:
    user = User(email="m4@example.com", password_hash="x", full_name="M4 Tester")
    db.add(user)
    db.flush()
    task = ResearchTask(user_id=user.user_id, ticker="INFY", market="NSE", status="running")
    db.add(task)
    db.flush()
    return AgentContext(
        db=db,
        market=FakeProvider(df=pd.DataFrame(rows)),
        news=FakeNews(),
        llm=TemplateLLM(),
        ticker="INFY",
        market_code="NSE",
        period="1y",
        as_of=as_of,
        task_id=task.task_id,
        now=datetime(2026, 11, 2, 12, tzinfo=timezone.utc),
    )


def test_flat_prices_rsi_neutral_macd_flat_and_mixed_trend(db):
    closes = [100.0] * 60
    res = TechnicalAgent().run(_make_ctx(db, _make_rows(closes)))
    assert res.status == AgentStatus.success
    d = res.data
    assert d["indicators"]["rsi14"] == pytest.approx(50.0)
    assert d["indicators"]["macd_histogram"] == pytest.approx(0.0)
    assert d["indicators"]["volatility"] == pytest.approx(0.0)
    assert d["signal"] == Signal.neutral.value
    assert d["trend_label"] == "Mixed"
    assert "MACD histogram is flat" in d["conditions"]
    assert d["disclaimer"] == "Technical indicators describe historical market conditions and are not predictions."


def test_disagreeing_indicators_yield_mixed_signal(db):
    # Long downtrend (100 -> 60) followed by sharp 25-bar rebound (60 -> 85):
    # close > sma50 (+1), sma50 < sma200 (-1), macd_histogram > 0 (+1) -> score = +1 -> Mixed/neutral
    down = [100.0 - 0.2 * i for i in range(210)]
    rebound = [down[-1] + 1.1 * (i + 1) for i in range(25)]
    res = TechnicalAgent().run(_make_ctx(db, _make_rows(down + rebound)))
    assert res.status == AgentStatus.success
    d = res.data
    assert d["signal"] == Signal.neutral.value
    assert d["trend_label"] == "Mixed"
    assert any("Close is above the 50-day SMA" in c for c in d["conditions"])
    assert any("50-day SMA is below the 200-day SMA" in c for c in d["conditions"])


def test_chart_series_equal_lengths_warmup_nones_and_as_of_cutoff(db):
    closes = [100.0 + 0.25 * i for i in range(260)]
    rows = _make_rows(closes, start=date(2025, 1, 1))
    cutoff = date.fromisoformat(rows[120]["date"])
    res = TechnicalAgent().run(_make_ctx(db, rows, as_of=cutoff))
    assert res.status == AgentStatus.success
    chart = res.data["chart"]

    # No look-ahead beyond as_of
    assert chart["dates"][-1] <= cutoff.isoformat()
    assert chart["dates"] == sorted(chart["dates"])

    n = len(chart["dates"])
    for key in ("open", "high", "low", "close", "volume", "sma20", "ema20", "sma50", "ema50", "sma200", "rsi14", "macd", "macd_signal", "macd_histogram", "rolling_vol20"):
        assert len(chart[key]) == n, f"Chart key {key} length mismatch"

    # Warm-up periods must remain None, never coerced to 0.0
    assert all(v is None for v in chart["sma20"][:19])
    assert chart["sma20"][19] is not None
    assert all(v is None for v in chart["sma200"])  # < 200 sessions before cutoff
    assert res.data["indicators"]["sma200"] is None
    assert any("200-day SMA not computed" in lim for lim in res.limitations)


def test_rsi_zero_gain_returns_zero():
    falling = [100.0 - i for i in range(20)]
    s = rsi(falling, 14).dropna()
    assert float(s.iloc[-1]) == pytest.approx(0.0)
