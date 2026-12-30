"""Tests for specialized agents, output validation, and LangGraph supervisor workflow."""

from app.agents import supervisor
from app.agents.fundamental_agent import run_fundamental_analysis
from app.agents.news_agent import run_news_analysis
from app.agents.risk_agent import run_risk_analysis
from app.agents.technical_agent import run_technical_analysis
from app.schemas.stock import (
    FinancialPeriodRecord,
    StockFinancialsResponse,
    StockHistoryResponse,
    StockQuoteResponse,
)
from app.tests.conftest import make_synthetic_ohlcv_df
from app.utils.indicators import compute_technical_indicators


def _synthetic_quote(ticker: str = "AAPL") -> StockQuoteResponse:
    return StockQuoteResponse(
        ticker=ticker,
        company_name="Apple Inc.",
        exchange="NASDAQ",
        market="NASDAQ",
        currency="USD",
        sector="Technology",
        industry="Consumer Electronics",
        current_price=195.0,
        previous_close=192.0,
        price_change=3.0,
        price_change_percent=1.5625,
        day_high=196.0,
        day_low=191.5,
        volume=45_000_000,
        market_cap=3_000_000_000_000.0,
        market_data_timestamp="2026-12-01T21:00:00+00:00",
        is_delayed_or_historical=True,
        data_freshness_note="Delayed/EOD synthetic fixture.",
        provider="yfinance",
        retrieved_at="2026-12-02T10:00:00+00:00",
        source_url=f"https://finance.yahoo.com/quote/{ticker}",
        missing_fields=[],
    )


def _synthetic_financials(ticker: str = "AAPL") -> StockFinancialsResponse:
    return StockFinancialsResponse(
        ticker=ticker,
        company_name="Apple Inc.",
        currency="USD",
        market_cap=3_000_000_000_000.0,
        pe_ratio=28.5,
        pb_ratio=42.0,
        roe=1.25,
        profit_margin=0.25,
        debt_to_equity=1.1,
        revenue=390_000_000_000.0,
        net_income=97_500_000_000.0,
        total_debt=100_000_000_000.0,
        total_assets=350_000_000_000.0,
        total_equity=90_000_000_000.0,
        revenue_growth_yoy=0.11,
        net_income_growth_yoy=0.14,
        earnings_per_share=6.84,
        historical_periods=[
            FinancialPeriodRecord(period_end="2025-09-30", revenue=390e9, net_income=97.5e9),
            FinancialPeriodRecord(period_end="2024-09-30", revenue=351e9, net_income=85.5e9),
        ],
        peer_comparison=[],
        missing_data=[],
        provider="yfinance",
        retrieved_at="2026-12-02T10:00:00+00:00",
        source_url=f"https://finance.yahoo.com/quote/{ticker}",
    )


def test_individual_agents_produce_validated_schemas():
    quote = _synthetic_quote().model_dump()
    fin = _synthetic_financials().model_dump()
    df = make_synthetic_ohlcv_df(days=220)
    tech_summary = compute_technical_indicators(df)
    hist_meta = {
        "provider": "yfinance",
        "retrieved_at": "2026-12-02T10:00:00+00:00",
        "market_data_timestamp": "2026-12-01T21:00:00+00:00",
        "source_url": "https://finance.yahoo.com/quote/AAPL",
    }
    news_bundle = {
        "ticker": "AAPL",
        "company_name": "Apple Inc.",
        "articles": [
            {
                "title": "Apple (AAPL) beats quarterly earnings expectations on strong iPhone growth",
                "source": "Reuters",
                "published_at": "2026-12-01T15:00:00+00:00",
                "url": "https://example.com/news/1",
                "summary": "Apple strong earnings beat driven by iPhone and services.",
            },
            {
                "title": "Apple faces regulatory investigation into App Store fees",
                "source": "Bloomberg",
                "published_at": "2026-12-01T16:00:00+00:00",
                "url": "https://example.com/news/2",
                "summary": "Antitrust probe into Apple App Store antitrust practices.",
            },
        ],
        "retrieved_at": "2026-12-02T10:00:00+00:00",
        "limitations": [],
    }

    fund_out = run_fundamental_analysis("AAPL", quote, fin)
    assert fund_out.status == "completed"
    assert fund_out.financial_metrics["pe_ratio"] == 28.5

    tech_out = run_technical_analysis("AAPL", hist_meta, tech_summary)
    assert tech_out.status == "completed"
    assert tech_out.indicator_values["sma_200"] is not None

    news_out = run_news_analysis("AAPL", news_bundle)
    assert news_out.status == "completed"
    assert len(news_out.positive_news) == 1
    assert len(news_out.negative_news) == 1
    assert news_out.contradictory_news

    risk_out = run_risk_analysis(
        "AAPL",
        quote,
        fund_out.model_dump(),
        tech_out.model_dump(),
        news_out.model_dump(),
    )
    assert risk_out.status == "completed"
    assert 0 <= risk_out.risk_score <= 100
    assert risk_out.overall_risk in {"low", "medium", "high"}


def test_langgraph_supervisor_handles_partial_agent_failure(monkeypatch):
    df = make_synthetic_ohlcv_df(days=220)
    tech_summary = compute_technical_indicators(df)
    hist_resp = StockHistoryResponse(
        ticker="AAPL",
        period="1y",
        interval="1d",
        currency="USD",
        record_count=len(df),
        ohlcv=[],
        indicators=[],
        provider="yfinance",
        retrieved_at="2026-12-02T10:00:00+00:00",
        market_data_timestamp="2026-12-01T21:00:00+00:00",
        source_url="https://finance.yahoo.com/quote/AAPL",
        limitations=[],
    )

    monkeypatch.setattr(supervisor, "get_stock_quote", lambda s, m=None: _synthetic_quote(s))
    monkeypatch.setattr(supervisor, "get_stock_history", lambda s, period="1y", market=None: (hist_resp, tech_summary))
    monkeypatch.setattr(supervisor, "get_stock_financials", lambda s, market=None, include_peers=True: _synthetic_financials(s))

    def _failing_news(*_args, **_kwargs):
        raise RuntimeError("Simulated news provider outage")

    monkeypatch.setattr(supervisor, "fetch_company_news", _failing_news)

    final_state = supervisor.execute_research_workflow("AAPL", "NASDAQ", "1y")
    assert final_state["data_valid"] is True
    assert final_state["agent_outputs"]["fundamental"]["status"] == "completed"
    assert final_state["agent_outputs"]["technical"]["status"] == "completed"
    assert final_state["agent_outputs"]["risk"]["status"] == "completed"
    assert final_state["report"] is not None
    assert "not financial advice" in final_state["report"]["disclaimer"].lower()


def test_news_service_uses_yahoo_rss_fallback(monkeypatch):
    from app.services import news_service

    class _DummyTicker:
        news = []

    class _DummyResponse:
        text = """<?xml version="1.0" encoding="UTF-8"?>
        <rss version="2.0">
          <channel>
            <item>
              <title>Apple expands services ecosystem with strong growth</title>
              <link>https://finance.yahoo.com/news/apple-services</link>
              <pubDate>Tue, 01 Dec 2026 15:00:00 +0000</pubDate>
              <description>&lt;p&gt;Services revenue growth remains strong.&lt;/p&gt;</description>
            </item>
          </channel>
        </rss>"""

        def raise_for_status(self):
            return None

    class _DummyClient:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def get(self, *args, **kwargs):
            return _DummyResponse()

    monkeypatch.setattr(news_service.yf, "Ticker", lambda _s: _DummyTicker())
    monkeypatch.setattr(news_service.httpx, "Client", _DummyClient)

    bundle = news_service.fetch_company_news("AAPL", company_name="Apple Inc.", market="NASDAQ")
    assert len(bundle["articles"]) == 1
    assert bundle["articles"][0]["source"] == "Yahoo Finance RSS"
    assert bundle["articles"][0]["url"] == "https://finance.yahoo.com/news/apple-services"
    assert "2026-12-01T15:00:00" in bundle["articles"][0]["published_at"]


def test_news_agent_events_announcements_and_uncertain_detection():
    news_bundle = {
        "articles": [
            {
                "title": "Acme Corp announces acquisition of CloudAI for $2.1B growth expansion",
                "source": "PR Newswire",
                "published_at": "2026-12-05T14:00:00+00:00",
                "url": "https://example.com/pr/acme-acquisition",
                "summary": "Acme Corp entered a definitive agreement to acquire CloudAI.",
                "is_official_announcement": True,
            },
            {
                "title": "Acme Corp reportedly faces antitrust probe over deal",
                "source": "MarketWire",
                "published_at": None,
                "url": "https://example.com/news/probe",
                "summary": "Regulators may review the transaction.",
                "is_official_announcement": False,
            },
            {
                "title": "Acme beats Q4 earnings expectations",
                "source": "Reuters",
                "published_at": "2026-12-04T20:00:00+00:00",
                "url": "https://example.com/news/q4",
                "summary": "Quarterly profit rose 18%.",
                "is_official_announcement": False,
            },
        ],
        "announcements": [
            {
                "title": "[8-K] Current report filing for CloudAI acquisition",
                "source": "SEC EDGAR (via yfinance)",
                "published_at": "2026-12-05T14:30:00+00:00",
                "url": "https://www.sec.gov/Archives/edgar/data/example-8k",
                "summary": "Official SEC Form 8-K filing for ACME.",
                "is_official_announcement": True,
            }
        ],
        "retrieved_at": "2026-12-08T10:00:00+00:00",
        "limitations": [],
    }

    out = run_news_analysis("ACME", news_bundle)
    assert out.status == "completed"
    assert out.event_breakdown["acquisition_merger"] >= 1
    assert out.event_breakdown["regulatory"] >= 1
    assert out.event_breakdown["earnings"] >= 1
    assert len(out.company_announcements) >= 2
    assert any(evt.event_type == "acquisition_merger" and evt.investor_relevance for evt in out.corporate_events)
    assert out.contradictory_news
    assert any("lacked an explicit publication timestamp" in item for item in out.uncertain_information)
    assert any("Speculative or conditional language" in item for item in out.uncertain_information)


def test_risk_agent_detects_bullish_tech_vs_declining_profitability_and_scenarios():
    quote = _synthetic_quote("TEST").model_dump()
    quote["market_data_timestamp"] = "2024-01-01T00:00:00+00:00"  # outdated
    fund_out = {
        "status": "completed",
        "financial_metrics": {
            "profit_margin": 0.04,
            "net_income_growth_yoy": -0.18,
            "revenue_growth_yoy": -0.05,
            "debt_to_equity": 1.4,
            "historical_periods": [],
        },
        "strengths": [],
        "weaknesses": ["Net income declined by -18.00% YoY.", "Thin profit margin (4.00%)."],
        "missing_data": ["roe"],
    }
    tech_out = {
        "status": "completed",
        "trend_interpretation": "bullish",
        "indicator_values": {
            "historical_volatility_pct": 28.5,
            "max_drawdown_pct": 19.2,
            "volume_trend": {"avg_volume_20d": 1_500_000},
        },
    }
    news_out = {
        "status": "completed",
        "overall_sentiment": "neutral",
        "sentiment_score": 0.0,
        "negative_news": [],
        "contradictory_news": [],
    }

    risk = run_risk_analysis("TEST", quote, fund_out, tech_out, news_out)
    assert risk.historical_volatility_pct == 28.5
    assert risk.max_drawdown_pct == 19.2
    assert risk.sector_risks
    assert any("declining or compressed profitability" in c.lower() for c in risk.conflicting_evidence)
    assert any("outdated" in m.lower() or "missing" in m.lower() for m in risk.missing_or_outdated_data)
    assert len(risk.alternative_scenarios) == 3
    assert {s.scenario for s in risk.alternative_scenarios} == {"Bull Case", "Base Case", "Bear Case"}
    assert risk.uncertainty_explanation


def test_supervisor_retries_news_and_marks_unavailable_without_fabricating(monkeypatch):
    df = make_synthetic_ohlcv_df(days=220)
    tech_summary = compute_technical_indicators(df)
    hist_resp = StockHistoryResponse(
        ticker="AAPL",
        period="1y",
        interval="1d",
        currency="USD",
        record_count=len(df),
        ohlcv=[],
        indicators=[],
        provider="yfinance",
        retrieved_at="2026-12-15T10:00:00+00:00",
        market_data_timestamp="2026-12-14T21:00:00+00:00",
        source_url="https://finance.yahoo.com/quote/AAPL",
        limitations=[],
    )

    monkeypatch.setattr(supervisor, "get_stock_quote", lambda s, m=None: _synthetic_quote(s))
    monkeypatch.setattr(
        supervisor,
        "get_stock_history",
        lambda s, period="1y", market=None: (hist_resp, tech_summary),
    )
    monkeypatch.setattr(
        supervisor,
        "get_stock_financials",
        lambda s, market=None, include_peers=True: _synthetic_financials(s),
    )

    call_count = {"n": 0}

    def _always_failing_news(*_args, **_kwargs):
        call_count["n"] += 1
        raise RuntimeError("News feed timeout")

    monkeypatch.setattr(supervisor, "fetch_company_news", _always_failing_news)

    final_state = supervisor.execute_research_workflow("AAPL", "NASDAQ", "1y")
    assert call_count["n"] >= 2  # Retried within configured limits
    assert final_state["workflow_status"] == "completed_with_warnings"
    assert final_state["agent_outputs"]["news"]["status"] == "unavailable"
    assert final_state["agent_outputs"]["news"]["positive_news"] == []
    assert final_state["agent_outputs"]["news"]["negative_news"] == []
    assert final_state["execution_plan"]
    assert final_state["report"] is not None
    assert final_state["report"]["supervisor_summary"]["agent_statuses"]["news"] == "unavailable"
    eval_m = final_state["report"]["evaluation_metrics"]
    assert eval_m["agent_completion_rate_pct"] == 75.0
    assert "recovered_gracefully" in eval_m["error_recovery"]
    assert eval_m["operational_cost_usd"] == 0.0
    assert eval_m["response_time_seconds"] >= 0.0


def test_supervisor_routes_early_to_failure_on_invalid_ticker(monkeypatch):
    from app.services.stock_service import TickerNotFoundError

    def _missing_quote(*_args, **_kwargs):
        raise TickerNotFoundError("Ticker 'NONEXISTENT' not found.")

    monkeypatch.setattr(supervisor, "get_stock_quote", _missing_quote)
    final_state = supervisor.execute_research_workflow("NONEXISTENT", "US", "1y")
    assert final_state["data_valid"] is False
    assert final_state["workflow_status"] == "failed"
    assert final_state["report"] is None
    assert "NONEXISTENT" in (final_state["fatal_error"] or "")




