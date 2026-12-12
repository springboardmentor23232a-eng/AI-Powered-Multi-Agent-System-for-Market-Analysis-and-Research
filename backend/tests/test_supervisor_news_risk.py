import numpy as np
import pandas as pd
import pytest

from app.models.research_task import ResearchTask
from app.services.agents.news_agent import NewsSentimentAgent
from app.services.agents.risk_agent import RiskAnalysisAgent
from app.services.research_engine import DefaultResearchEngine


def _make_ohlcv_df(days: int = 90, trend: float = 0.25) -> pd.DataFrame:
    dates = pd.date_range("2025-01-01", periods=days, freq="B", tz="UTC")
    rng = np.random.default_rng(42)
    closes = 100.0 + np.arange(days) * trend + rng.normal(0, 1.2, size=days)
    closes = np.maximum(closes, 10.0)
    return pd.DataFrame(
        {
            "Open": closes - 0.5,
            "High": closes + 1.0,
            "Low": closes - 1.0,
            "Close": closes,
            "Volume": np.full(days, 1_500_000, dtype=float),
        },
        index=dates,
    )


def _make_market_data(raw_news=None) -> dict:
    df = _make_ohlcv_df()
    return {
        "ticker": "TEST",
        "yf_symbol": "TEST",
        "market": "NASDAQ",
        "period": "1 Year",
        "ohlcv_df_period": df,
        "ohlcv_df_full": df,
        "profile": {
            "company_name": "Test Corp",
            "sector": "Technology",
            "industry": "Software",
            "current_price": float(df["Close"].iloc[-1]),
            "currency": "USD",
            "market_cap": 50_000_000_000,
            "fifty_two_week_high": float(df["High"].max()),
            "fifty_two_week_low": float(df["Low"].min()),
            "beta": 1.15,
            "description": "Test enterprise software company.",
        },
        "period_performance": {"change_percent": 18.4, "start_price": 100.0, "end_price": 118.4},
        "data_quality": {"valid_rows": len(df), "quality_status": "GOOD", "notes": []},
        "financial_statements": {
            "income_statement": {
                "periods": ["2025-12-31", "2024-12-31"],
                "rows": {
                    "Total Revenue": [10_000_000_000, 8_500_000_000],
                    "Gross Profit": [6_000_000_000, 5_000_000_000],
                    "Operating Income": [2_200_000_000, 1_800_000_000],
                    "Net Income": [1_800_000_000, 1_400_000_000],
                },
            },
            "balance_sheet": {
                "periods": ["2025-12-31"],
                "rows": {
                    "Total Debt": [2_000_000_000],
                    "Stockholders Equity": [8_000_000_000],
                    "Current Assets": [4_000_000_000],
                    "Current Liabilities": [2_000_000_000],
                },
            },
            "cash_flow": {
                "periods": ["2025-12-31"],
                "rows": {
                    "Operating Cash Flow": [1_900_000_000],
                    "Capital Expenditure": [-400_000_000],
                },
            },
        },
        "sources": [],
        "news_items": raw_news if raw_news is not None else [],
    }


@pytest.mark.asyncio
async def test_news_agent_classifies_events_and_conflicts():
    raw_news = [
        {
            "title": "Test Corp beats Q4 earnings expectations and raises guidance",
            "publisher": "PR Newswire",
            "link": "https://example.com/news/1",
            "published_at": "2026-02-01T12:00:00Z",
            "summary": "Strong revenue growth and margin expansion.",
        },
        {
            "title": "Test Corp announces acquisition of CloudAI for $500M",
            "publisher": "Reuters",
            "link": "https://example.com/news/2",
            "published_at": "2026-02-02T15:00:00Z",
            "summary": "Strategic M&A expands enterprise AI footprint.",
        },
        {
            "title": "Regulator launches antitrust probe over Test Corp lawsuit",
            "publisher": "Bloomberg",
            "link": "https://example.com/news/3",
            "published_at": "2026-02-03T09:00:00Z",
            "summary": "Company faces regulatory scrutiny and potential fine.",
        },
    ]
    agent = NewsSentimentAgent()
    res = await agent.analyze("TEST", "NASDAQ", "1 Year", _make_market_data(raw_news))

    assert res["status"] == "COMPLETED"
    assert res["sentiment_breakdown"]["total_articles"] == 3
    assert res["sentiment_breakdown"]["positive"] >= 1
    assert res["sentiment_breakdown"]["negative"] >= 1
    assert res["sentiment_breakdown"]["conflicting_signals"] is True
    assert res["sentiment_breakdown"]["official_announcements"] >= 1
    assert len(res["corporate_events"]) >= 2
    assert len(res["sources"]) == 3
    assert all(s.get("content_hash") for s in res["sources"])


@pytest.mark.asyncio
async def test_news_agent_unavailable_does_not_fabricate():
    agent = NewsSentimentAgent()
    res = await agent.analyze("TEST", "NASDAQ", "1 Year", _make_market_data([]))

    assert res["status"] == "UNAVAILABLE"
    assert res["articles"] == []
    assert res["sources"] == []
    assert res["overall_sentiment"] == "Unavailable"
    assert len(res["conflicting_reports"]) >= 1


@pytest.mark.asyncio
async def test_risk_agent_detects_cross_agent_conflicts_and_scenarios():
    agent = RiskAnalysisAgent()
    market_data = _make_market_data()
    fundamental = {
        "revenue_and_earnings": {"revenue_yoy_growth_pct": -8.5},
        "profitability": {"net_margin_pct": -3.2},
        "debt_and_stability": {"debt_to_equity": 1.8, "current_ratio": 0.85, "free_cash_flow": -100},
        "financial_ratios": {"pe_ratio": {"value": 52.0}},
        "data_gaps": ["Missing quarterly segment breakdown."],
    }
    technical = {
        "trend_summary": {"overall_signal": "Upward Trend"},
        "latest_indicators": {"rsi_14": 74.2},
        "volatility": {"annualized_volatility_pct": 38.5, "max_drawdown_pct": -24.1},
        "data_limitations": [],
    }
    news = {"status": "UNAVAILABLE", "overall_sentiment": "Positive"}

    res = await agent.analyze(
        ticker="TEST",
        market="NASDAQ",
        period="1 Year",
        market_data=market_data,
        fundamental=fundamental,
        technical=technical,
        news=news,
    )

    assert res["overall_risk_level"] == "High"
    assert res["overall_risk_rating"] == "High"
    assert res["risk_metrics"]["daily_var_95_pct"] is not None
    assert len(res["alternative_scenarios"]) == 3
    titles = [c["title"] for c in res["conflicting_findings"]]
    assert "Bullish Technicals vs. Weakening Fundamentals" in titles
    assert "Overbought Momentum vs. Positive News Sentiment" in titles
    assert any("unavailable" in item.lower() for item in res["missing_or_outdated_info"])


@pytest.mark.asyncio
async def test_langgraph_supervisor_retries_transient_news_failure():
    engine = DefaultResearchEngine(max_retries=1)
    call_count = {"n": 0}

    class FlakyNewsAgent(NewsSentimentAgent):
        async def analyze(self, ticker, market, period, market_data):
            call_count["n"] += 1
            if call_count["n"] == 1:
                raise RuntimeError("Transient timeout")
            return await super().analyze(ticker, market, period, market_data)

    engine.register_agent(FlakyNewsAgent())
    task = ResearchTask(
        task_id=999,
        user_id=1,
        company_name="Test Corp",
        ticker="TEST",
        market="NASDAQ",
        analysis_period="1 Year",
        status="Processing",
    )

    payload = await engine.run_pipeline(task, include_peers=False, market_data_override=_make_market_data([
        {
            "title": "Test Corp reports record quarterly profit",
            "publisher": "Reuters",
            "link": "https://example.com/1",
            "published_at": "2026-02-01T10:00:00Z",
        }
    ]))

    assert call_count["n"] == 2
    assert payload["meta"]["pipeline_version"] == "LangGraph-Supervisor-Full-Suite"
    assert "LangGraph" in payload["multi_agent_pipeline"]["coordinator"]
    statuses = [t["status"] for t in payload["multi_agent_pipeline"]["routing_trace"]]
    assert "RETRYING" in statuses
    assert payload["news_sentiment"]["status"] == "COMPLETED"


@pytest.mark.asyncio
async def test_langgraph_supervisor_marks_unavailable_after_exhausted_retries():
    engine = DefaultResearchEngine(max_retries=1)

    class DeadNewsAgent(NewsSentimentAgent):
        async def analyze(self, ticker, market, period, market_data):
            raise RuntimeError("Upstream feed offline")

    engine.register_agent(DeadNewsAgent())
    task = ResearchTask(
        task_id=1000,
        user_id=1,
        company_name="Test Corp",
        ticker="TEST",
        market="NASDAQ",
        analysis_period="1 Year",
        status="Processing",
    )

    payload = await engine.run_pipeline(
        task,
        include_peers=False,
        market_data_override=_make_market_data([]),
        selected_agents=["fundamental", "technical", "news", "risk"],
    )

    assert payload["news_sentiment"]["status"] == "UNAVAILABLE"
    assert payload["news_sentiment"]["articles"] == []
    assert any(
        "unavailable" in lim.lower()
        for lim in payload["risk_assessment"]["missing_or_outdated_info"]
    )

