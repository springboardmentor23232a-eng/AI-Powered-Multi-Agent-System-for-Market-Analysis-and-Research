from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
import pandas as pd
import pytest

from app.routers.research import compute_overall_research_status, execute_single_agent
from app.services.fundamental_analysis import FundamentalAnalysisAgent
from app.services.news_sentiment import NewsSentimentService, news_sentiment_service
from app.services.technical_analysis import TechnicalAnalysisService
from tests.test_module5_multi_agent_research import (
    _fake_fundamental_report,
    _fake_technical_report,
    db_session,
    isolated_users,
    make_client,
)


def _fake_news_report(ticker: str = "AAPL", days_back: int = 30) -> dict:
    return {
        "meta": {"ticker": ticker, "company_name": f"{ticker} Corp", "market": "NASDAQ", "lookback_days": days_back},
        "sentiment_overview": {
            "overall_sentiment": "Positive",
            "net_sentiment_score": 0.5,
            "total_items_analyzed": 2,
            "news_count": 1,
            "official_announcement_count": 1,
            "counts": {"positive": 1, "negative": 0, "neutral": 1},
            "percentages": {"positive": 50.0, "negative": 0.0, "neutral": 50.0},
            "executive_summary": f"Analyzed 2 items for {ticker} ({days_back}d). Overall sentiment is Positive.",
        },
        "event_breakdown": {
            "counts": {
                "Earnings Announcements": 1,
                "Acquisitions and Mergers": 0,
                "Regulatory Developments": 0,
                "General Corporate News": 1,
            },
            "earnings_count": 1,
            "mergers_acquisitions_count": 0,
            "regulatory_count": 0,
            "general_news_count": 1,
        },
        "official_announcements": [],
        "news_articles": [],
        "event_summaries": [],
        "conflicts_and_uncertainties": {
            "conflicts": [],
            "uncertainties": [],
            "conflict_count": 0,
            "uncertainty_count": 0,
            "has_conflicts": False,
        },
    }


# ---------------------------------------------------------------------------
# Phase 10.E: News & Sentiment Agent Tests (Relevance, Dates, Events, Conflicts, Sentiment)
# ---------------------------------------------------------------------------
def test_pretrained_sgd_sentiment_model_loads_and_predicts():
    assert news_sentiment_service.model_loaded is True
    assert news_sentiment_service.model is not None

    pos = news_sentiment_service.predict_sentiment("Company reported record quarterly earnings and strong operating profit growth.")
    neg = news_sentiment_service.predict_sentiment("Operating profit decreased by 25% due to higher operating costs and weaker demand.")
    neu = news_sentiment_service.predict_sentiment("The board scheduled its annual shareholder meeting for next month.")

    assert pos["sentiment"] == "positive"
    assert neg["sentiment"] == "negative"
    assert neu["sentiment"] in {"neutral", "positive", "negative"}
    assert set(pos["probabilities"].keys()) == {"positive", "negative", "neutral"}


def test_empty_input_handled_safely_without_crashing():
    res = news_sentiment_service.predict_sentiment("   ")
    assert res["sentiment"] == "neutral"
    assert res["is_empty_input"] is True


def test_company_relevance_filters_unrelated_and_peer_news():
    svc = news_sentiment_service
    identity = {
        "ticker": "INFY",
        "provider_symbol": "INFY.NS",
        "company_name": "Infosys Limited",
        "market": "NSE",
        "is_indian": True,
    }
    aliases = svc._build_company_aliases(identity)

    amdocs_rel = svc.classify_company_relevance(
        {
            "headline": "Amdocs (DOX) Up 1.3% Since Last Earnings Report: Can It Continue?",
            "description": "Amdocs reported quarterly earnings with software growth compared to IT peers.",
            "item_type": "news",
        },
        identity,
        aliases,
    )
    servicenow_rel = svc.classify_company_relevance(
        {
            "headline": "ServiceNow (NOW) Acquires Workflow Automation Startup for $1B",
            "description": "Enterprise software news covering cloud demand.",
            "item_type": "news",
        },
        identity,
        aliases,
    )
    nifty_rel = svc.classify_company_relevance(
        {
            "headline": "Nifty IT index crashes 2.5% amid recovery in global AI shares; TCS, Infosys lead losses",
            "description": "Broader Indian IT index weakness across major software exporters.",
            "item_type": "news",
        },
        identity,
        aliases,
    )
    infy_rel = svc.classify_company_relevance(
        {
            "headline": "Infosys reports strong Q4 financial results with 8% revenue growth",
            "description": "Infosys declared annual dividend alongside audited financial results.",
            "item_type": "news",
        },
        identity,
        aliases,
    )

    assert amdocs_rel["relevance"] in {"irrelevant", "peer_competitor"}
    assert servicenow_rel["relevance"] == "irrelevant"
    assert nifty_rel["relevance"] == "industry_market"
    assert infy_rel["relevance"] == "company_specific"


def test_event_categorization_handles_esop_awards_partnerships_outlook():
    svc = news_sentiment_service

    e_earn = svc.classify_corporate_event("Infosys reports Q3 financial results and quarterly profit growth", "Net profit rose 10%")
    e_ma = svc.classify_corporate_event("Infosys agrees to acquire European engineering firm for $120M", "Cash buyout closes Q2")
    e_reg = svc.classify_corporate_event("SEBI imposes compliance penalty in disclosure settlement", "Regulatory order")
    e_esop = svc.classify_corporate_event("Allotment of equity shares under ESOP / ESOS 2015 Stock Ownership Plan", "Routine share allotment")
    e_award = svc.classify_corporate_event("Infosys recognized as a Leader in Gartner Magic Quadrant Award", "Annual industry recognition")
    e_part = svc.classify_corporate_event("Zaggle Prepaid partners with Infosys on 5-year platform deployment", "Commercial collaboration")
    e_outlook = svc.classify_corporate_event("Infosys stock outlook: Can it continue rising? Analyst price target", "Wall Street commentary")

    assert e_earn["event_category"] == "Earnings Announcements"
    assert e_ma["event_category"] == "Acquisitions and Mergers"
    assert e_reg["event_category"] == "Regulatory Developments"
    assert e_esop["event_category"] == "General Corporate News"
    assert e_award["event_category"] == "General Corporate News"
    assert e_part["event_category"] == "Product and Business Developments"
    assert e_outlook["event_category"] in {
        "Analyst Opinions and Price Targets",
        "Stock-Price Movement and Market Commentary",
    }


def test_publication_date_window_filtering_excludes_stale_undated_and_future():
    svc = news_sentiment_service
    ref_now = datetime(2026, 12, 3, 18, 0, tzinfo=timezone.utc)
    recent_dt = ref_now - timedelta(days=5)
    old_dt = ref_now - timedelta(days=45)
    future_dt = ref_now + timedelta(days=5)

    raw = [
        {
            "headline": "Valid recent company update within 30-day lookback window",
            "description": "Recent update.",
            "source_name": "Source A",
            "source_url": "https://example.com/1",
            "published_dt": recent_dt,
            "item_type": "news",
        },
        {
            "headline": "Valid duplicate url update from another publisher",
            "description": "Much longer description with detailed financial metrics $50M.",
            "source_name": "Source B",
            "source_url": "https://example.com/1?utm_source=rss",
            "published_dt": recent_dt,
            "item_type": "news",
        },
        {
            "headline": "Old stale article outside 30-day window from 45 days ago",
            "description": "Should be excluded for 30d window.",
            "source_name": "Source C",
            "source_url": "https://example.com/old",
            "published_dt": old_dt,
            "item_type": "news",
        },
        {
            "headline": "Undated article with missing timestamp should not default to today",
            "description": "No pubDate.",
            "source_name": "Source D",
            "source_url": "https://example.com/nodate",
            "published_dt": None,
            "item_type": "news",
        },
        {
            "headline": "Erroneous future dated article from next week",
            "description": "Future record.",
            "source_name": "Source E",
            "source_url": "https://example.com/future",
            "published_dt": future_dt,
            "item_type": "news",
        },
    ]

    aliases = svc._build_company_aliases({
        "ticker": "TCS",
        "provider_symbol": "TCS.NS",
        "company_name": "Tata Consultancy Services Limited",
        "market": "NSE",
    })
    deduped, stats = svc.deduplicate_items(raw, max_age_days=30, reference_now=ref_now, aliases=aliases)
    assert len(deduped) == 1
    assert stats["duplicates_removed"] == 1
    assert stats["excluded_outside_window"] == 1
    assert stats["excluded_undated"] == 1
    assert stats["excluded_future_dated"] == 1
    assert "Source B" in deduped[0]["corroborating_sources"]


def test_conflict_detection_requires_factual_contradiction_not_just_opinion():
    svc = news_sentiment_service
    aliases = svc._build_company_aliases({"ticker": "ACME", "company_name": "Acme Corp"})
    dt = datetime.now(timezone.utc) - timedelta(days=1)

    # Opinion / framing difference without incompatible factual outcome verbs -> NOT a factual conflict
    opinion_items = [
        {
            "headline": "Acme quarterly results reflect strong cloud revenue momentum",
            "description": "Analysts praised the margin outlook.",
            "source_name": "Reuters",
            "source_url": "https://example.com/r1",
            "published_dt": dt,
            "published_display": "Yesterday",
            "item_type": "news",
            "event_category": "General Corporate News",
            "sentiment": "positive",
            "headline_only": False,
            "url_missing": False,
        },
        {
            "headline": "Acme shares cautious after analyst valuation warning",
            "description": "Commentators questioned valuation multiple.",
            "source_name": "Bloomberg",
            "source_url": "https://example.com/b1",
            "published_dt": dt,
            "published_display": "Yesterday",
            "item_type": "news",
            "event_category": "General Corporate News",
            "sentiment": "negative",
            "headline_only": False,
            "url_missing": False,
        },
    ]
    res_opinion = svc.detect_conflicts_and_uncertainties(opinion_items, [], aliases)
    assert res_opinion["conflict_count"] == 0

    # Genuine same-event factual contradiction ("approved" / "beat" vs "rejected" / "missed")
    factual_items = [
        {
            "headline": "Acme merger acquisition deal formally approved by European regulator",
            "description": "Acquisition transaction approved without conditions.",
            "source_name": "Reuters",
            "source_url": "https://example.com/f1",
            "published_dt": dt,
            "published_display": "Yesterday",
            "item_type": "news",
            "event_category": "Acquisitions and Mergers",
            "sentiment": "positive",
            "headline_only": False,
            "url_missing": False,
        },
        {
            "headline": "Acme merger acquisition deal blocked and rejected by European regulator",
            "description": "Antitrust authority rejected the proposed merger.",
            "source_name": "WSJ",
            "source_url": "https://example.com/f2",
            "published_dt": dt,
            "published_display": "Yesterday",
            "item_type": "news",
            "event_category": "Acquisitions and Mergers",
            "sentiment": "negative",
            "headline_only": False,
            "url_missing": False,
        },
    ]
    res_fact = svc.detect_conflicts_and_uncertainties(factual_items, [], aliases)
    assert res_fact["conflict_count"] == 1
    assert len(res_fact["conflicts"][0]["sources"]) == 2


def test_analyze_stock_separates_peer_articles_and_handles_empty_news():
    svc = NewsSentimentService()
    dt = datetime.now(timezone.utc) - timedelta(days=2)

    with (
        patch.object(
            svc,
            "resolve_company_identity",
            return_value={
                "ticker": "INFY",
                "provider_symbol": "INFY.NS",
                "company_name": "Infosys Limited",
                "market": "NSE",
                "exchange": "NSI",
                "sector": "Technology",
                "is_indian": True,
            },
        ),
        patch.object(
            svc,
            "fetch_company_news_and_announcements",
            return_value={
                "retrieved_at": datetime.now(timezone.utc).isoformat(),
                "raw_items": [
                    {
                        "headline": "Infosys quarterly financial results beat expectations as revenue grew 8%",
                        "description": "Net profit increased $200 million on cloud deal ramp-ups.",
                        "source_name": "Economic Times",
                        "source_url": "https://economictimes.indiatimes.com/infy-q4",
                        "published_dt": dt,
                        "item_type": "news",
                        "origin_feed": "Google News RSS",
                    },
                    {
                        "headline": "Amdocs (DOX) Up 2% After Strong Quarterly Earnings",
                        "description": "Competitor Amdocs beats EPS estimates.",
                        "source_name": "Zacks",
                        "source_url": "https://example.com/dox",
                        "published_dt": dt,
                        "item_type": "news",
                        "origin_feed": "Google News RSS",
                    },
                    {
                        "headline": "Outcome of Board Meeting: Audited Financial Results",
                        "description": "Infosys submitted audited financial results for the fiscal year.",
                        "source_name": "BSE India Official",
                        "source_url": "https://www.bseindia.com/xml-data/corpfiling/AttachLive/infy.pdf",
                        "published_dt": dt,
                        "item_type": "official_announcement",
                        "filing_type": "Result",
                        "origin_feed": "BSE Corporate Announcements",
                    },
                ],
                "source_diagnostics": [
                    {"source": "Google News RSS", "category": "news", "status": "success_with_results", "raw_retrieved_count": 2, "retained_count": 0, "message": "Retrieved 2 items"},
                    {"source": "BSE/NSE Exchange Filings", "category": "official_announcement", "status": "success_with_results", "raw_retrieved_count": 1, "retained_count": 0, "message": "Retrieved 1 official filings"},
                ],
            },
        ),
    ):
        report = svc.analyze_stock(ticker="INFY", market="NSE", days_back=30, use_cache=False)

    # Amdocs must NOT be included in Infosys company-specific counts or summaries!
    assert report["sentiment_overview"]["total_items_analyzed"] == 2
    assert report["event_breakdown"]["earnings_count"] == 2
    assert all("Amdocs" not in x["headline"] for x in report["news_articles"])
    assert "SGDClassifier" not in str(report["meta"]["analysis_methodology"])

    # Empty news handling
    with (
        patch.object(svc, "resolve_company_identity", return_value={"ticker": "EMPTYCO", "provider_symbol": "EMPTYCO", "company_name": "Empty Co", "market": "NASDAQ", "exchange": "NMS", "sector": None, "is_indian": False}),
        patch.object(svc, "fetch_company_news_and_announcements", return_value={"retrieved_at": datetime.now(timezone.utc).isoformat(), "raw_items": [], "source_diagnostics": []}),
    ):
        empty_rep = svc.analyze_stock(ticker="EMPTYCO", market="NASDAQ", days_back=7, use_cache=False)
    assert empty_rep["sentiment_overview"]["total_items_analyzed"] == 0
    assert empty_rep["sentiment_overview"]["overall_sentiment"] == "No Recent Company-Specific Coverage"


# ---------------------------------------------------------------------------
# Phase 10.B: Fundamental Analysis Mismatched Statement Dates Fallback Test
# ---------------------------------------------------------------------------
def test_fundamental_fallback_handles_mismatched_statement_years_cleanly():
    agent = FundamentalAnalysisAgent()
    c2026 = pd.Timestamp("2026-03-31")
    c2025 = pd.Timestamp("2025-03-31")
    c2024 = pd.Timestamp("2024-03-31")
    c2022 = pd.Timestamp("2022-03-31")

    # Simulate RELIANCE.NS style mismatch: Income Statement has 2022..2026, Balance Sheet only has 2024..2026!
    inc_df = pd.DataFrame(
        {c2026: [900e6, 70e6], c2025: [850e6, 65e6], c2022: [700e6, 55e6]},
        index=["Total Revenue", "Net Income"],
    )
    bs_df = pd.DataFrame(
        {c2026: [800e6, 1500e6, 200e6, 300e6, 200e6], c2025: [750e6, 1400e6, 190e6, 280e6, 190e6]},
        index=["Stockholders Equity", "Total Assets", "Total Debt", "Current Assets", "Current Liabilities"],
    )
    cf_df = pd.DataFrame(
        {c2026: [110e6], c2025: [95e6], c2022: [80e6]},
        index=["Operating Cash Flow"],
    )
    fake_tk = SimpleNamespace(
        financials=inc_df,
        balance_sheet=bs_df,
        cashflow=cf_df,
        info={"sector": "Energy", "longName": "Reliance Mock"},
        fast_info=SimpleNamespace(last_price=1350.0, currency="INR", market_cap=1e12),
    )

    with patch("yfinance.Ticker", return_value=fake_tk):
        df_out = agent._retrieve_live_financial_records("RELIANCE", "NSE")

    assert len(df_out) == 3
    row_2022 = df_out[df_out["Year"] == 2022].iloc[0]
    assert row_2022["Revenue"] == pytest.approx(700.0)
    assert pd.isna(row_2022["Share Holder Equity"])


# ---------------------------------------------------------------------------
# Phase 10.C: Technical Horizons (7, 30, 90 trading days) & Graph Explanations
# ---------------------------------------------------------------------------
def test_technical_horizons_and_graph_explanations():
    svc = TechnicalAnalysisService()
    prices = np.linspace(150.0, 210.0, 240)
    for h in (7, 30, 90):
        fc = svc.generate_recursive_forecast(
            prices=prices,
            latest_trading_date="2026-12-01",
            horizon=h,
            vol_info={"classification": "Relatively Stable", "reason": "test"},
            market="NASDAQ",
            horizon_mode="custom",
        )
        assert fc["status"] == "ready"
        assert fc["horizon"] == h
        assert len(fc["points"]) == h
        # Dates must never land on weekends
        for pt in fc["points"]:
            assert pd.Timestamp(pt["date"]).weekday() < 5

    bullish_row = pd.Series({
        "price": 210.0, "sma_20": 205.0, "sma_50": 195.0, "sma_200": 180.0,
        "ema_12": 208.0, "ema_26": 200.0, "rsi_14": 62.5,
        "macd_line": 2.4, "macd_signal": 1.6, "macd_histogram": 0.8,
    })
    vol_info = {"latest_annualized_volatility": 22.0, "classification": "Relatively Stable", "is_stable": True}
    sig = TechnicalAnalysisService.identify_technical_signals(bullish_row, vol_info, {})
    assert sig["trend_direction"] == "Upward trend"
    assert len(sig["supporting_indicators"]) >= 1
    assert "not a guarantee" in sig["trend_explanation"].lower()


# ---------------------------------------------------------------------------
# Phase 10.A, D, F: Research History State Machine, 3-Agent Combinations, Watchlist Details
# ---------------------------------------------------------------------------
@patch("app.routers.research.news_sentiment_service")
@patch("app.routers.research.get_technical_service")
@patch("app.routers.research.get_fundamental_agent")
def test_three_agent_matrix_not_started_in_progress_partial_completed_failed(
    mock_fund_cls, mock_tech_cls, mock_news_svc, isolated_users, make_client, db_session
):
    user_a, user_b = isolated_users
    mock_fund_cls.return_value.run_analysis.return_value = _fake_fundamental_report("AAPL")
    mock_tech_cls.return_value.analyze_stock.return_value = _fake_technical_report("AAPL")
    mock_news_svc.analyze_stock.return_value = _fake_news_report("AAPL", days_back=7)

    client = make_client(user_a)

    # 1. Empty agent selection rejected cleanly
    bad_res = client.post("/api/research/start", json={"company_name": "Apple", "ticker": "AAPL", "market": "NASDAQ", "agents": []})
    assert bad_res.status_code == 422

    # 2. Deferred task -> Not Started!
    ns_res = client.post("/api/research/start", json={
        "company_name": "Apple Inc.",
        "ticker": "AAPL",
        "market": "NASDAQ",
        "analysis_period": "6 Months",
        "forecast_horizon": 30,
        "news_lookback_days": 7,
        "agents": ["fundamental", "news"],
        "defer_execution": True,
    })
    assert ns_res.status_code == 201
    tid = ns_res.json()["id"]
    assert ns_res.json()["status"] == "not_started"
    assert ns_res.json()["technical_status"] == "not_requested"
    assert ns_res.json()["forecast_horizon"] == 30
    assert ns_res.json()["news_lookback_days"] == 7

    # 3. Execute ONLY fundamental while news still pending (nothing running) -> Partially Completed!
    execute_single_agent(db_session, tid, "fundamental")
    mid = client.get(f"/api/research/{tid}").json()
    assert mid["fundamental_status"] == "completed"
    assert mid["news_status"] == "pending"
    assert mid["status"] == "partially_completed"

    # 4. Run remaining pending news agent -> Completed!
    run_res = client.post(f"/api/research/{tid}/run")
    assert run_res.status_code == 200
    assert run_res.json()["status"] == "completed"
    assert run_res.json()["news_status"] == "completed"
    mock_news_svc.analyze_stock.assert_called_with(ticker="AAPL", market="NASDAQ", days_back=7)

    # 5. Add previously unrequested technical agent -> Completed across all 3!
    add_res = client.post(f"/api/research/{tid}/agents/technical")
    assert add_res.status_code == 200
    assert add_res.json()["status"] == "completed"
    assert add_res.json()["technical_status"] == "completed"
    assert add_res.json()["technical_report_available"] is True

    # 6. User isolation check
    client_b = make_client(user_b)
    assert client_b.get(f"/api/research/{tid}/report/news").status_code == 404
    assert client_b.post(f"/api/research/{tid}/agents/news").status_code == 404


def test_watchlist_selected_company_details_endpoint(isolated_users, make_client):
    user_a, _ = isolated_users
    client = make_client(user_a)

    with (
        patch("app.routers.watchlist.get_stock_quote") as mock_q,
        patch("app.routers.watchlist.get_stock_profile") as mock_p,
        patch("app.routers.watchlist.get_technical_service") as mock_t,
    ):
        mock_q.return_value = SimpleNamespace(
            price=225.5, previous_close=220.0, change_percent=2.5, currency="USD", as_of="2026-12-03"
        )
        mock_p.return_value = SimpleNamespace(
            company_name="Apple Inc.", exchange="NMS", currency="USD", sector="Technology",
            industry="Consumer Electronics", description="Designs hardware and services.",
            market_cap=3.4e12, pe_ratio=32.1, pb_ratio=45.0, dividend_yield=0.45, eps=6.5,
        )
        mock_t.return_value.analyze_stock.return_value = {
            "meta": {"latest_trading_date_formatted": "03 Dec 2026"},
            "technical_signals": {"trend_direction": "Upward trend"},
            "latest_indicators": {"rsi_14": 61.2, "rsi_condition": "Neutral", "sma_20": 220.1, "sma_50": 215.3, "macd_line": 1.2, "macd_signal": 0.9},
        }
        res = client.post("/api/watchlists/company-details", json={
            "companies": [{"ticker": "AAPL", "market": "NASDAQ", "company_name": "Apple Inc."}],
            "period": "6 Months",
        })
    assert res.status_code == 200
    body = res.json()["companies"]
    assert len(body) == 1
    assert body[0]["ticker"] == "AAPL"
    assert body[0]["price_change"] == pytest.approx(5.5)
    assert body[0]["technical_indicators"]["trend_direction"] == "Upward trend"


@pytest.mark.parametrize(
    "agents",
    [
        ["fundamental"],
        ["technical"],
        ["news"],
        ["fundamental", "technical"],
        ["fundamental", "news"],
        ["technical", "news"],
        ["fundamental", "technical", "news"],
    ],
)
@patch("app.routers.research.news_sentiment_service")
@patch("app.routers.research.get_technical_service")
@patch("app.routers.research.get_fundamental_agent")
def test_all_multi_agent_combinations_and_reopening(
    mock_fund_cls, mock_tech_cls, mock_news_svc, agents, isolated_users, make_client
):
    user_a, _ = isolated_users
    mock_fund_cls.return_value.run_analysis.return_value = _fake_fundamental_report("MSFT")
    mock_tech_cls.return_value.analyze_stock.return_value = _fake_technical_report("MSFT")
    mock_news_svc.analyze_stock.return_value = _fake_news_report("MSFT")

    client = make_client(user_a)
    res = client.post("/api/research/start", json={
        "company_name": "Microsoft Corp",
        "ticker": "MSFT",
        "market": "NASDAQ",
        "analysis_period": "1 Year",
        "agents": agents,
    })
    assert res.status_code == 201
    created = res.json()
    tid = created["id"]
    assert created["status"] == "completed"

    for ag in ("fundamental", "technical", "news"):
        expected_status = "completed" if ag in agents else "not_requested"
        assert created[f"{ag}_status"] == expected_status
        rep_res = client.get(f"/api/research/{tid}/report/{ag}")
        assert rep_res.status_code == (200 if ag in agents else 404)

    hist = client.get("/api/research/history").json()
    assert any(r["id"] == tid and r["status"] == "completed" for r in hist)


def test_news_tcs_acronym_collision_parent_group_and_market_reports():
    svc = news_sentiment_service
    identity = {
        "ticker": "TCS",
        "provider_symbol": "TCS.NS",
        "company_name": "Tata Consultancy Services Limited",
        "market": "NSE",
        "is_indian": True,
    }
    aliases = svc._build_company_aliases(identity)

    transconnect = svc.classify_company_relevance(
        {
            "headline": "TransConnect Services (TCS) Appoints New EVP of Logistics Operations",
            "description": "TransConnect Services (TCS) announced a leadership hire in freight.",
            "item_type": "news",
        },
        identity,
        aliases,
    )
    parent_tata = svc.classify_company_relevance(
        {
            "headline": "Tata group shares decline ahead of Tata Sons board review",
            "description": "Tata Motors and Tata Steel led group declines while Tata Trusts reviewed succession.",
            "item_type": "news",
        },
        identity,
        aliases,
    )
    market_report = svc.classify_company_relevance(
        {
            "headline": "Financial Process Management Market 2026 Industry Forecast to 2030 Featuring TCS and Infosys",
            "description": "Research report profiles global FPM market vendors including Accenture, TCS, Cognizant.",
            "item_type": "news",
        },
        identity,
        aliases,
    )
    actual_tcs = svc.classify_company_relevance(
        {
            "headline": "TCS held preliminary buyout talks with Bosch on European unit: Report",
            "description": "Tata Consultancy Services discussed potential unit acquisition involving ~400 employees.",
            "item_type": "news",
        },
        identity,
        aliases,
    )

    assert transconnect["relevance"] == "irrelevant"
    assert parent_tata["relevance"] == "parent_group"
    assert market_report["relevance"] == "industry_market"
    assert actual_tcs["relevance"] == "company_specific"


def test_news_same_event_different_headlines_dedup_and_ma_stage():
    svc = news_sentiment_service
    ref_now = datetime(2026, 12, 3, 18, 0, tzinfo=timezone.utc)
    dt_a = ref_now - timedelta(days=2)
    dt_b = ref_now - timedelta(days=1)

    raw = [
        {
            "headline": "TCS in talks to buy Bosch European engineering unit involving 400 workers",
            "description": "Preliminary discussions remain ongoing with no binding agreement signed.",
            "source_name": "People Matters",
            "source_url": "https://www.peoplematters.in/news/tcs-bosch-talks",
            "published_dt": dt_a,
            "item_type": "news",
        },
        {
            "headline": "Tata Consultancy Services eyes acquisition of Bosch division; talks early stage",
            "description": "Sources say preliminary talks cover Bosch unit staff (~400 employees); no formal announcement.",
            "source_name": "Deccan Chronicle",
            "source_url": "https://www.deccanchronicle.com/business/tcs-bosch-unit",
            "published_dt": dt_b,
            "item_type": "news",
        },
        {
            "headline": "TCS announces Q3 financial results and interim dividend",
            "description": "Revenue rose 6% year over year.",
            "source_name": "https://www.manifest-media.in/news-feed",
            "source_url": "https://www.manifest-media.in/tcs-q3",
            "published_dt": dt_b,
            "item_type": "news",
        },
    ]

    aliases = svc._build_company_aliases({
        "ticker": "TCS",
        "provider_symbol": "TCS.NS",
        "company_name": "Tata Consultancy Services Limited",
        "market": "NSE",
    })
    deduped, stats = svc.deduplicate_items(raw, max_age_days=30, reference_now=ref_now, aliases=aliases)
    assert len(deduped) == 2
    assert stats["duplicates_removed"] == 1

    bosch_item = next(it for it in deduped if "bosch" in it["headline"].lower())
    assert len(bosch_item["corroborating_sources"]) >= 1
    assert len(bosch_item["corroborating_articles"]) == 1

    cleaned_pub = next(it for it in deduped if "manifest" in (it.get("source_url") or ""))
    assert not cleaned_pub["source_name"].startswith("http")

    ev = svc.classify_corporate_event(bosch_item["headline"], bosch_item["description"])
    assert ev["event_category"] == "Acquisitions and Mergers"
    assert ev["event_stage"] == "Preliminary discussions"


def test_news_sentiment_reconciliation_and_summary_alignment():
    svc = NewsSentimentService()
    dt = datetime.now(timezone.utc) - timedelta(days=1)

    with (
        patch.object(
            svc,
            "resolve_company_identity",
            return_value={
                "ticker": "TCS",
                "provider_symbol": "TCS.NS",
                "company_name": "Tata Consultancy Services Limited",
                "market": "NSE",
                "exchange": "NSI",
                "sector": "Information Technology",
                "is_indian": True,
            },
        ),
        patch.object(
            svc,
            "fetch_company_news_and_announcements",
            return_value={
                "retrieved_at": datetime.now(timezone.utc).isoformat(),
                "raw_items": [
                    {
                        "headline": "Tata Consultancy Services posts record Q4 profit and margin expansion",
                        "description": "Strong operating margin growth across BFSI vertical.",
                        "source_name": "Economic Times",
                        "source_url": "https://et.example.com/tcs-q4",
                        "published_dt": dt,
                        "item_type": "news",
                    },
                    {
                        "headline": "Tata Consultancy Services in preliminary talks to acquire Bosch division",
                        "description": "Early-stage non-binding discussions involving 400 employees.",
                        "source_name": "People Matters",
                        "source_url": "https://pm.example.com/tcs-bosch",
                        "published_dt": dt,
                        "item_type": "news",
                    },
                    {
                        "headline": "Tata Consultancy Services eyes buyout of Bosch unit in early discussions",
                        "description": "Preliminary discussions reported by Deccan Chronicle; deal unconfirmed.",
                        "source_name": "Deccan Chronicle",
                        "source_url": "https://dc.example.com/tcs-bosch-2",
                        "published_dt": dt,
                        "item_type": "news",
                    },
                    {
                        "headline": "TransConnect Services (TCS) hires regional director",
                        "description": "US freight logistics hire.",
                        "source_name": "FreightWire",
                        "source_url": "https://fw.example.com/tcs",
                        "published_dt": dt,
                        "item_type": "news",
                    },
                    {
                        "headline": "Tata group shares edge lower on Tata Sons governance update",
                        "description": "Broader conglomerate story.",
                        "source_name": "Mint",
                        "source_url": "https://mint.example.com/tata-group",
                        "published_dt": dt,
                        "item_type": "news",
                    },
                ],
                "source_diagnostics": [
                    {"source": "Yahoo Finance RSS", "category": "financial_news", "status": "success_with_results", "raw_retrieved_count": 5, "retained_count": 0, "message": "Fetched"},
                ],
            },
        ),
    ):
        report = svc.analyze_stock("TCS", market="NSE", days_back=30, use_cache=False)

    ov = report["sentiment_overview"]
    retained_items = report["official_announcements"] + report["news_articles"]
    assert ov["total_items_analyzed"] == len(retained_items) == 2
    assert sum(ov["counts"].values()) == ov["total_items_analyzed"]
    assert f"based on {ov['total_items_analyzed']} verified company-specific" in ov["executive_summary"]
    assert sum(report["event_breakdown"]["counts"].values()) == len(retained_items)
    # TransConnect excluded completely; Tata group separated into peer_and_industry_news
    assert all("TransConnect" not in a["headline"] for a in retained_items + report["peer_and_industry_news"])
    assert any("Tata group" in a["headline"] for a in report["peer_and_industry_news"])


@patch("app.routers.research.news_sentiment_service")
@patch("app.routers.research.get_technical_service")
@patch("app.routers.research.get_fundamental_agent")
def test_agent_config_rerun_endpoint_updates_only_target_agent(
    mock_fund_cls, mock_tech_cls, mock_news_svc, isolated_users, make_client
):
    user_a, user_b = isolated_users
    mock_fund_cls.return_value.run_analysis.return_value = _fake_fundamental_report("AAPL")
    mock_tech_cls.return_value.analyze_stock.return_value = _fake_technical_report("AAPL")
    mock_news_svc.analyze_stock.return_value = _fake_news_report("AAPL")

    client = make_client(user_a)
    start_res = client.post(
        "/api/research/start",
        json={
            "company_name": "Apple Inc",
            "ticker": "AAPL",
            "market": "NASDAQ",
            "analysis_period": "1 Year",
            "reporting_basis": "annual",
            "agents": ["fundamental", "technical"],
        },
    )
    assert start_res.status_code == 201
    tid = start_res.json()["id"]
    assert start_res.json()["reporting_basis"] == "annual"

    mock_tech_cls.return_value.analyze_stock.reset_mock()
    mock_fund_cls.return_value.run_analysis.reset_mock()

    cfg_res = client.patch(
        f"/api/research/{tid}/config/fundamental",
        json={"reporting_basis": "quarterly"},
    )
    assert cfg_res.status_code == 200
    assert cfg_res.json()["reporting_basis"] == "quarterly"
    mock_fund_cls.return_value.run_analysis.assert_called_once_with(
        company_name="Apple Inc",
        ticker="AAPL",
        market="NASDAQ",
        analysis_period="1 Year",
        reporting_basis="quarterly",
    )
    mock_tech_cls.return_value.analyze_stock.assert_not_called()

    # Cross-user isolation check
    client_b = make_client(user_b)
    assert client_b.patch(f"/api/research/{tid}/config/fundamental", json={"reporting_basis": "annual"}).status_code == 404


def test_news_ko_hyphenated_brand_listicles_dedup_and_source_reconciliation():
    svc = NewsSentimentService()
    dt = datetime.now(timezone.utc) - timedelta(days=1)

    with (
        patch.object(
            svc,
            "resolve_company_identity",
            return_value={
                "ticker": "KO",
                "provider_symbol": "KO",
                "company_name": "The Coca-Cola Company",
                "market": "NYSE",
                "exchange": "NYQ",
                "sector": "Consumer Defensive",
                "is_indian": False,
            },
        ),
        patch.object(
            svc,
            "fetch_company_news_and_announcements",
            return_value={
                "retrieved_at": datetime.now(timezone.utc).isoformat(),
                "raw_items": [
                    {
                        "headline": "Coca-Cola replaces Pepsi as beverage provider for movie theater chain Regal",
                        "description": "Multi-year partnership with Regal theaters across the US.",
                        "source_name": "WLBT",
                        "source_url": "https://wlbt.example.com/ko-regal",
                        "published_dt": dt,
                        "item_type": "news",
                        "origin_feed": "Google News RSS",
                    },
                    {
                        "headline": "Coca-Cola takes over from PepsiCo as Regal cinema drinks supplier",
                        "description": "Coca-Cola becomes Regal cinema beverage supplier starting 2027.",
                        "source_name": "Just Drinks",
                        "source_url": "https://justdrinks.example.com/ko-regal",
                        "published_dt": dt,
                        "item_type": "news",
                        "origin_feed": "Yahoo Finance Search",
                    },
                    {
                        "headline": "Coca-Cola appoints Bristol Myers executive as finance chief",
                        "description": "David Elkins named incoming CFO of The Coca-Cola Company.",
                        "source_name": "Reuters",
                        "source_url": "https://reuters.example.com/ko-cfo",
                        "published_dt": dt,
                        "item_type": "news",
                        "origin_feed": "Google News RSS",
                    },
                    {
                        "headline": "The Coca-Cola Company Names David Elkins as Incoming Chief Financial Officer",
                        "description": "Official succession announcement.",
                        "source_name": "Coca-Cola IR",
                        "source_url": "https://coca-cola.example.com/ir-cfo",
                        "published_dt": dt,
                        "item_type": "news",
                        "origin_feed": "Yahoo Finance RSS",
                    },
                    {
                        "headline": "Jim Cramer Just Weighed In on Warren Buffett's 5 Biggest Stock Bets",
                        "description": "Apple, Coca-Cola, and Alphabet all sit in Buffett's portfolio.",
                        "source_name": "Motley Fool",
                        "source_url": "https://fool.example.com/buffett-bets",
                        "published_dt": dt,
                        "item_type": "news",
                        "origin_feed": "Yahoo Finance Search",
                    },
                    {
                        "headline": "Michael Burry Is Shorting Costco on Valuation Concerns",
                        "description": "Retailer Costco valuation breakdown.",
                        "source_name": "Barron's",
                        "source_url": "https://barrons.example.com/costco",
                        "published_dt": dt,
                        "item_type": "news",
                        "origin_feed": "Yahoo Finance Search",
                    },
                ],
                "source_diagnostics": [
                    {"source": "Yahoo Finance Search", "category": "news", "status": "success_with_results", "raw_retrieved_count": 3, "retained_count": 0, "message": "Retrieved 3"},
                    {"source": "Yahoo Finance RSS", "category": "news", "status": "success_with_results", "raw_retrieved_count": 1, "retained_count": 0, "message": "Retrieved 1"},
                    {"source": "Google News RSS", "category": "news", "status": "success_with_results", "raw_retrieved_count": 2, "retained_count": 0, "message": "Retrieved 2"},
                ],
            },
        ),
    ):
        report = svc.analyze_stock("KO", market="NYSE", days_back=30, use_cache=False)

    # 2 unique events retained (Regal supplier + CFO appointment), 2 duplicates merged, 1 multi-stock separated, 1 irrelevant excluded
    fs = report["meta"]["filtering_summary"]
    assert fs["raw_retrieved"] == 6
    assert fs["duplicates_removed"] == 2
    assert fs["peer_or_industry_separated"] == 1
    assert fs["irrelevant_excluded"] == 1
    assert fs["retained_company_specific"] == 2
    for d in report["meta"]["source_diagnostics"]:
        total_out = (
            d["retained_count"]
            + d["peer_or_industry_count"]
            + d["irrelevant_count"]
            + d["duplicates_removed_count"]
            + d["excluded_outside_window_count"]
            + d["excluded_undated_count"]
            + d["excluded_future_dated_count"]
        )
        assert d["raw_retrieved_count"] == total_out


def test_overall_research_status_state_machine_and_persistence(isolated_users, make_client, db_session):
    from app.models import ResearchAgentExecution
    user_a, _ = isolated_users
    client = make_client(user_a)

    with (
        patch("app.routers.research.get_fundamental_agent") as mf,
        patch("app.routers.research.get_technical_service") as mt,
        patch("app.routers.research.news_sentiment_service") as mn,
    ):
        mf.return_value.run_analysis.return_value = _fake_fundamental_report("INFY")
        mt.return_value.analyze_stock.side_effect = ValueError("Temporary feed failure")
        mn.analyze_stock.return_value = _fake_news_report("INFY")

        # Create deferred 3-agent task -> not_started
        res = client.post("/api/research/start", json={
            "company_name": "Infosys Limited",
            "ticker": "INFY",
            "market": "NSE",
            "agents": ["fundamental", "technical", "news"],
            "defer_execution": True,
        })
        tid = res.json()["id"]
        assert res.json()["status"] == "not_started"

        # Mark fundamental running -> in_progress (even when queried fresh)
        ex_f = db_session.query(ResearchAgentExecution).filter_by(task_id=tid, agent_type="fundamental").first()
        ex_f.status = "running"
        db_session.commit()
        assert client.get(f"/api/research/{tid}").json()["status"] == "in_progress"
        assert any(r["id"] == tid and r["status"] == "in_progress" for r in client.get("/api/research/history").json())

        # Execute fundamental (succeeds) & leave others pending -> partially_completed
        execute_single_agent(db_session, tid, "fundamental")
        assert client.get(f"/api/research/{tid}").json()["status"] == "partially_completed"

        # Execute technical (fails) -> still partially_completed
        execute_single_agent(db_session, tid, "technical")
        assert client.get(f"/api/research/{tid}").json()["status"] == "partially_completed"

        # Retry technical after fixing mock, leaving news pending -> still partially_completed
        mt.return_value.analyze_stock.side_effect = None
        mt.return_value.analyze_stock.return_value = _fake_technical_report("INFY")
        assert client.post(f"/api/research/{tid}/retry/technical").json()["status"] == "partially_completed"

        # Complete final pending news agent -> completed!
        assert client.post(f"/api/research/{tid}/run").json()["status"] == "completed"
        assert any(r["id"] == tid and r["status"] == "completed" for r in client.get("/api/research/history").json())


def test_news_conflict_detection_claims_links_resolution_and_non_conflicts():
    svc = news_sentiment_service
    aliases = svc._build_company_aliases({"ticker": "MSFT", "company_name": "Microsoft Corporation"})
    dt_same = datetime(2026, 12, 2, 10, 0, tzinfo=timezone.utc)
    dt_later = dt_same + timedelta(days=2)

    # 1. Conflicting deal value on same day + intra-event employee conflict in corroborating_articles -> 2 conflicts!
    items_conflict = [
        {
            "headline": "Microsoft agrees to acquire CloudData platform",
            "description": "Official release states the acquisition deal value is $1.2 billion and completed closing.",
            "source_name": "Reuters",
            "source_url": "https://reuters.example.com/msft-deal",
            "published_dt": dt_same,
            "published_display": "2026-12-02 10:00 UTC",
            "item_type": "news",
            "event_category": "Acquisitions and Mergers",
            "sentiment": "neutral",
            "headline_only": False,
            "url_missing": False,
            "corroborating_articles": [
                {
                    "headline": "Microsoft buyout of CloudData division awaits regulatory approval",
                    "description": "Report states CloudData acquisition is valued at $1.8 billion and pending approval.",
                    "source_name": "Bloomberg",
                    "source_url": "https://bloomberg.example.com/msft-deal",
                    "published_at": dt_same.isoformat(),
                    "published_display": "2026-12-02 10:00 UTC",
                    "sentiment": "neutral",
                    "item_type": "news",
                }
            ],
        },
        {
            "headline": "Microsoft expands Dublin AI engineering hub",
            "description": "Company confirmed hiring 400 employees for the Dublin campus.",
            "source_name": "Irish Times",
            "source_url": "https://irishtimes.example.com/msft-dublin",
            "published_dt": dt_same,
            "published_display": "2026-12-02 10:00 UTC",
            "item_type": "news",
            "event_category": "General Corporate News",
            "sentiment": "positive",
            "headline_only": False,
            "url_missing": False,
            "corroborating_articles": [],
        },
        {
            "headline": "Microsoft expands Dublin AI engineering hub workforce",
            "description": "Separate wire confirmed hiring 2,500 employees at the Dublin AI hub.",
            "source_name": "CNBC",
            "source_url": "https://cnbc.example.com/msft-dublin",
            "published_dt": dt_same,
            "published_display": "2026-12-02 10:00 UTC",
            "item_type": "news",
            "event_category": "General Corporate News",
            "sentiment": "neutral",
            "headline_only": False,
            "url_missing": False,
            "corroborating_articles": [],
        },
    ]

    res = svc.detect_conflicts_and_uncertainties(items_conflict, [], aliases)
    assert res["conflict_count"] >= 2
    deal_c = next(c for c in res["conflicts"] if "value" in (c.get("factual_subject") or "").lower())
    assert deal_c["resolution_status"] == "Confirmed contradiction"
    assert len(deal_c["sources"]) == 2
    assert all(s.get("claim") and s.get("source_url") and s.get("published_at") for s in deal_c["sources"])
    assert any("employee" in (c.get("factual_subject") or "").lower() for c in res["conflicts"])

    # 2. Chronological date progression (day 0 pending approval -> day 2 completed) & estimate-vs-confirmed must NOT trigger conflict
    non_conflicts = [
        {
            "headline": "Microsoft CloudData acquisition awaiting regulatory approval",
            "description": "Transaction estimated around $1.2 billion pending EU approval.",
            "source_name": "Source A",
            "source_url": "https://a.example.com/1",
            "published_dt": dt_same,
            "published_display": "2026-12-02",
            "item_type": "news",
            "event_category": "Acquisitions and Mergers",
            "sentiment": "neutral",
            "headline_only": False,
            "url_missing": False,
            "corroborating_articles": [],
        },
        {
            "headline": "Microsoft CloudData acquisition formally completed closing",
            "description": "Confirmed acquisition closed at $1.25 billion.",
            "source_name": "Source B",
            "source_url": "https://b.example.com/2",
            "published_dt": dt_later,
            "published_display": "2026-12-04",
            "item_type": "news",
            "event_category": "Acquisitions and Mergers",
            "sentiment": "positive",
            "headline_only": False,
            "url_missing": False,
            "corroborating_articles": [],
        },
    ]
    res_nc = svc.detect_conflicts_and_uncertainties(non_conflicts, [], aliases)
    assert res_nc["conflict_count"] == 0


def test_news_generalized_body_only_and_sister_subsidiary_exclusion():
    svc = news_sentiment_service
    rel_ident = {
        "ticker": "RELIANCE",
        "provider_symbol": "RELIANCE.NS",
        "company_name": "Reliance Industries Limited",
        "market": "NSE",
        "exchange": "NSI",
        "sector": "Energy",
        "is_indian": True,
    }
    rel_aliases = svc._build_company_aliases(rel_ident)

    sister = svc.classify_company_relevance(
        {
            "headline": "Reliance Power shares jump 5% on debt settlement update",
            "description": "Reliance Power settled lender dues cleanly.",
            "item_type": "news",
        },
        rel_ident,
        rel_aliases,
    )
    incidental_body = svc.classify_company_relevance(
        {
            "headline": "Global cloud infrastructure budgets set to expand in 2027",
            "description": "Enterprise buyers including Microsoft and Oracle face higher GPU pricing in Q2.",
            "item_type": "news",
        },
        {"ticker": "MSFT", "provider_symbol": "MSFT", "company_name": "Microsoft Corporation", "market": "NASDAQ", "is_indian": False},
    )
    direct_body = svc.classify_company_relevance(
        {
            "headline": "Landmark AI Infrastructure Agreement Announced",
            "description": "Microsoft signed a 10-year nuclear power purchase agreement to supply Azure data centers.",
            "item_type": "news",
        },
        {"ticker": "MSFT", "provider_symbol": "MSFT", "company_name": "Microsoft Corporation", "market": "NASDAQ", "is_indian": False},
    )
    vs_opinion = svc.classify_company_relevance(
        {
            "headline": "Microsoft vs. Oracle: Which Cloud Stock Looks Stronger in 2027?",
            "description": "Valuation multiples and analyst upside opinions compared.",
            "item_type": "news",
        },
        {"ticker": "MSFT", "provider_symbol": "MSFT", "company_name": "Microsoft Corporation", "market": "NASDAQ", "is_indian": False},
    )

    assert sister["relevance"] == "parent_group"
    assert incidental_body["relevance"] in {"industry_market", "irrelevant"}
    assert direct_body["relevance"] == "company_specific"
    assert vs_opinion["relevance"] == "industry_market"


def test_research_completed_requires_report_available_and_ignores_stale_db_status(isolated_users, make_client, db_session):
    from app.models import ResearchAgentExecution, ResearchTask
    user_a, _ = isolated_users
    client = make_client(user_a)

    res = client.post("/api/research/start", json={
        "company_name": "Reliance Industries",
        "ticker": "RELIANCE",
        "market": "NSE",
        "agents": ["fundamental", "technical"],
        "defer_execution": True,
    })
    tid = res.json()["id"]

    # Simulate stale task.status='completed' in DB AND fundamental marked completed WITHOUT report_content
    task = db_session.query(ResearchTask).filter_by(id=tid).first()
    ex_f = db_session.query(ResearchAgentExecution).filter_by(task_id=tid, agent_type="fundamental").first()
    ex_t = db_session.query(ResearchAgentExecution).filter_by(task_id=tid, agent_type="technical").first()
    task.status = "completed"
    ex_f.status = "completed"
    ex_f.report_content = None
    db_session.commit()

    # Must NEVER show 'completed' when report is missing or sibling is pending!
    fetched = client.get(f"/api/research/{tid}").json()
    assert fetched["status"] != "completed"
    assert fetched["fundamental_report_available"] is False

    # All selected failed -> 'failed'
    ex_f.status = "failed"
    ex_t.status = "failed"
    db_session.commit()
    assert client.get(f"/api/research/{tid}").json()["status"] == "failed"


def test_infy_excludes_servicenow_and_tcs_unrelated_hits():
    svc = NewsSentimentService()
    infy_ident = {
        "ticker": "INFY",
        "provider_symbol": "INFY.NS",
        "company_name": "Infosys Limited",
        "market": "NSE",
        "exchange": "NSI",
        "sector": "Information Technology",
        "is_indian": True,
    }
    aliases = svc._build_company_aliases(infy_ident)

    snow_hit = svc.classify_company_relevance(
        {
            "headline": "Why ServiceNow (NOW) Stock Is Trading Higher Today After AI Workflow Upgrade",
            "description": "ServiceNow Inc. shares advanced following investor day commentary.",
            "item_type": "news",
        },
        infy_ident,
        aliases,
    )
    tcs_hit = svc.classify_company_relevance(
        {
            "headline": "Tata Consultancy Services (TCS) wins $500M European banking transformation mandate",
            "description": "Infosys and Wipro also bid for earlier phases, analysts noted.",
            "item_type": "news",
        },
        infy_ident,
        aliases,
    )
    infy_own = svc.classify_company_relevance(
        {
            "headline": "Infosys launches Topaz generative AI suite for European insurers",
            "description": "Infosys Limited announced new enterprise capabilities across Europe.",
            "item_type": "news",
        },
        infy_ident,
        aliases,
    )

    assert snow_hit["relevance"] in {"irrelevant", "peer_competitor", "industry_market"}
    assert snow_hit["relevance"] != "company_specific"
    assert tcs_hit["relevance"] in {"peer_competitor", "irrelevant", "industry_market"}
    assert tcs_hit["relevance"] != "company_specific"
    assert infy_own["relevance"] == "company_specific"


def test_sec_8k_html_parser_extracts_debt_financing_details_without_hallucinating():
    svc = NewsSentimentService()
    html = """
    <html><body>
      <p>UNITED STATES SECURITIES AND EXCHANGE COMMISSION</p>
      <p>Form 8-K</p>
      <p>Date of Report (Date of earliest event reported): November 5, 2026</p>
      <p>Item 8.01. Other Events.</p>
      <p>On November 9, 2026, Apple Inc. completed the issuance of
      $500,000,000 aggregate principal amount of Floating Rate Notes due 2028,
      $750,000,000 aggregate principal amount of 4.350% Notes due 2029,
      $1,000,000,000 aggregate principal amount of 4.500% Notes due 2030,
      $1,000,000,000 aggregate principal amount of 4.700% Notes due 2031,
      $1,000,000,000 aggregate principal amount of 4.900% Notes due 2033,
      $1,250,000,000 aggregate principal amount of 5.100% Notes due 2035, and
      $2,000,000,000 aggregate principal amount of 5.250% Notes due 2036.</p>
    </body></html>
    """
    details = svc._parse_sec_filing_details(html, "8-K", "Form 8-K", "Apple Inc.")
    terms = details["extracted_terms"]
    assert terms["disclosure_type"] == "Debt Financing / Securities Issuance"
    assert terms["series_count"] == 7
    assert terms["total_principal"] == "US$7.5 billion"
    assert terms["maturities"] == "2028–2036"
    assert details["event_report_date"] == "2026-11-05"
    assert terms["use_of_proceeds_disclosed"] is False
    assert "not specified" in details["description"].lower()


def test_nse_updates_announcements_preserve_distinct_subject_filings():
    svc = NewsSentimentService()
    dt1 = datetime(2026, 11, 20, 10, 0, tzinfo=timezone.utc)
    dt2 = datetime(2026, 11, 18, 9, 30, tzinfo=timezone.utc)
    items = [
        {
            "headline": "Updates: Press Release - Infosys Extends Strategic Cloud Collaboration",
            "description": "NSE official filing",
            "source_name": "NSE Exchange Filing",
            "source_url": "https://nsearchives.nseindia.com/corporate/INFY_cloud_1.pdf",
            "published_dt": dt1,
            "item_type": "official_announcement",
        },
        {
            "headline": "Updates: Allotment of Equity Shares under ESOP 2015",
            "description": "NSE official filing",
            "source_name": "NSE Exchange Filing",
            "source_url": "https://nsearchives.nseindia.com/corporate/INFY_esop_2.pdf",
            "published_dt": dt2,
            "item_type": "official_announcement",
        },
    ]
    deduped, dedup_stats = svc.deduplicate_items(items)
    assert len(deduped) == 2
    assert dedup_stats["duplicates_removed"] == 0


def test_event_classification_and_sentiment_calibration_edge_cases():
    svc = news_sentiment_service

    price_comm = svc.classify_corporate_event(
        "Why Is Apple (AAPL) Up 5.8% Since Last Earnings Report?",
        "Shares climbed over the last month on market momentum.",
    )
    countersuit = svc.classify_corporate_event(
        "Apple Faces Antitrust Countersuit Over App Store Licensing Terms",
        "Court filing challenges commercial distribution clauses.",
    )
    cfo_change = svc.classify_corporate_event(
        "Apple Appoints New Chief Financial Officer Effective January 1",
        "Executive transition announced in SEC filing.",
    )

    assert price_comm["event_category"] == "Stock-Price Movement and Market Commentary"
    assert countersuit["event_category"] == "Regulatory Developments"
    assert cfo_change["event_category"] == "Management and Leadership Changes"

    q_dollar = svc.predict_sentiment(
        "Does a Strong Dollar Hurt Apple Stock?",
        evidence_level="headline_only",
        headline="Does a Strong Dollar Hurt Apple Stock?",
    )
    q_profits = svc.predict_sentiment(
        "Time to Take Profits on Apple Stock?",
        evidence_level="headline_only",
        headline="Time to Take Profits on Apple Stock?",
    )
    s_suit = svc.predict_sentiment(
        "Apple Faces Antitrust Countersuit Over Licensing Terms",
        evidence_level="headline_only",
        headline="Apple Faces Antitrust Countersuit Over Licensing Terms",
    )
    s_outage = svc.predict_sentiment(
        "Apple Confirms Widespread Cloud Service Outage Across US",
        evidence_level="headline_only",
        headline="Apple Confirms Widespread Cloud Service Outage Across US",
    )
    s_mixed = svc.predict_sentiment(
        "Apple Beats Q4 Revenue Estimates But Rising Memory Costs Threaten Margins",
        evidence_level="snippet",
        headline="Apple Beats Q4 Revenue Estimates But Rising Memory Costs Threaten Margins",
    )
    s_overvalued = svc.predict_sentiment(
        "Why Analysts Warn Apple Stock Looks Overvalued at 35x Earnings",
        evidence_level="headline_only",
        headline="Why Analysts Warn Apple Stock Looks Overvalued at 35x Earnings",
    )

    assert q_dollar["sentiment"] == "neutral"
    assert q_profits["sentiment"] == "neutral"
    assert q_dollar["confidence"] <= 0.72
    assert s_suit["sentiment"] == "negative"
    assert s_outage["sentiment"] == "negative"
    assert s_mixed["sentiment"] == "mixed"
    assert s_overvalued["sentiment"] in {"negative", "mixed"}


def test_corroboration_requires_valid_url_and_no_false_positive_conflicts():
    svc = NewsSentimentService()
    dt1 = datetime(2026, 11, 20, 10, 0, tzinfo=timezone.utc)
    dt2 = datetime(2026, 11, 17, 10, 0, tzinfo=timezone.utc)

    # Corroborating duplicate WITHOUT a valid URL must NOT show as verified corroboration
    items_for_dedup = [
        {
            "headline": "Apple Unveils New M5 MacBook Pro Lineup Worldwide",
            "description": "Apple announced M5 MacBook Pro models starting this week.",
            "source_name": "Reuters",
            "source_url": "https://www.reuters.com/tech/apple-m5-macbook",
            "published_dt": dt1,
            "item_type": "news",
        },
        {
            "headline": "Apple Unveils New M5 MacBook Pro Lineup Worldwide",
            "description": "Apple announced M5 MacBook Pro models starting this week.",
            "source_name": "Unverified Wire",
            "source_url": "",
            "published_dt": dt1,
            "item_type": "news",
        },
        {
            "headline": "Apple Unveils New M5 MacBook Pro Lineup",
            "description": "Apple launched new M5 MacBook Pro models.",
            "source_name": "Bloomberg",
            "source_url": "https://www.bloomberg.com/news/apple-m5-macbook",
            "published_dt": dt1,
            "item_type": "news",
        },
    ]
    deduped, _ = svc.deduplicate_items(items_for_dedup)
    assert len(deduped) == 1
    corr_urls = [c["source_url"] for c in deduped[0].get("corroborating_articles", [])]
    assert "https://www.bloomberg.com/news/apple-m5-macbook" in corr_urls
    assert all(u.startswith("http") for u in corr_urls)
    assert "Unverified Wire" not in deduped[0].get("corroborating_sources", [])

    # Neutral vs Neutral + Stock commentary + different dates must NOT emit false-positive conflicts
    conflict_candidates = [
        {
            "headline": "Why Nifty IT Stocks Like Infosys Moved Lower on Tuesday",
            "description": "Broad IT index session move.",
            "source_name": "Mint",
            "source_url": "https://mint.example.com/1",
            "published_date": "2026-11-20",
            "published_dt": dt1,
            "event_category": "Stock-Price Movement and Market Commentary",
            "sentiment": "neutral",
            "item_type": "news",
            "evidence_level": "snippet",
        },
        {
            "headline": "Why Infosys Shares Rebounded in Wednesday Session",
            "description": "Sector rotation lifted IT stocks.",
            "source_name": "ET",
            "source_url": "https://et.example.com/2",
            "published_date": "2026-11-17",
            "published_dt": dt2,
            "event_category": "Stock-Price Movement and Market Commentary",
            "sentiment": "positive",
            "item_type": "news",
            "evidence_level": "snippet",
        },
        {
            "headline": "Infosys Hosts Annual Analyst Briefing in Bengaluru",
            "description": "Management reiterated strategic focus.",
            "source_name": "Business Standard",
            "source_url": "https://bs.example.com/3",
            "published_date": "2026-11-20",
            "published_dt": dt1,
            "event_category": "General Corporate News",
            "sentiment": "neutral",
            "item_type": "news",
            "evidence_level": "snippet",
        },
        {
            "headline": "Infosys Concludes Bengaluru Analyst Briefing",
            "description": "Executives outlined cloud pipeline metrics.",
            "source_name": "Financial Express",
            "source_url": "https://fe.example.com/4",
            "published_date": "2026-11-20",
            "published_dt": dt1,
            "event_category": "General Corporate News",
            "sentiment": "neutral",
            "item_type": "news",
            "evidence_level": "snippet",
        },
    ]
    infy_aliases = svc._build_company_aliases({
        "ticker": "INFY",
        "provider_symbol": "INFY.NS",
        "company_name": "Infosys Limited",
        "market": "NSE",
        "is_indian": True,
    })
    conflict_report = svc.detect_conflicts_and_uncertainties(conflict_candidates, [], infy_aliases)
    assert conflict_report["conflict_count"] == 0


def test_feed_availability_distinguishes_zero_results_vs_failed_and_dual_sentiment():
    svc = NewsSentimentService()
    dt = datetime.now(timezone.utc) - timedelta(days=1)

    with (
        patch.object(
            svc,
            "resolve_company_identity",
            return_value={
                "ticker": "AAPL",
                "provider_symbol": "AAPL",
                "company_name": "Apple Inc.",
                "market": "NASDAQ",
                "exchange": "NMS",
                "sector": "Technology",
                "is_indian": False,
            },
        ),
        patch.object(
            svc,
            "fetch_company_news_and_announcements",
            return_value={
                "retrieved_at": datetime.now(timezone.utc).isoformat(),
                "raw_items": [
                    {
                        "headline": "Apple reports record Q4 services revenue and margin expansion",
                        "description": "Services revenue climbed 14% year over year.",
                        "source_name": "SEC EDGAR / 8-K",
                        "source_url": "https://cdn.yahoofinance.com/prod/sec-filings/0000320193/ex99.htm",
                        "published_dt": dt,
                        "item_type": "official_announcement",
                        "event_category_override": "Official Disclosures",
                        "evidence_level": "official_filing",
                    },
                    {
                        "headline": "Does a Strong Dollar Hurt Apple Stock?",
                        "description": "",
                        "source_name": "Motley Fool",
                        "source_url": "https://fool.example.com/aapl-dollar",
                        "published_dt": dt,
                        "item_type": "news",
                    },
                ],
                "source_diagnostics": [
                    {"source": "Yahoo Finance RSS", "category": "financial_news", "status": "success_with_results", "raw_retrieved_count": 1, "retained_count": 0, "message": "Fetched"},
                    {"source": "SEC Filings (yfinance)", "category": "official_announcement", "status": "success_with_results", "raw_retrieved_count": 1, "retained_count": 0, "message": "Fetched"},
                    {"source": "Google News RSS", "category": "financial_news", "status": "success_zero_results", "raw_retrieved_count": 0, "retained_count": 0, "message": "No articles"},
                    {"source": "MarketWatch RSS", "category": "financial_news", "status": "failed", "raw_retrieved_count": 0, "retained_count": 0, "message": "HTTP 503"},
                ],
            },
        ),
    ):
        report = svc.analyze_stock("AAPL", market="NASDAQ", days_back=30, use_cache=False)

    feed_sum = report["meta"]["feed_availability_summary"]
    assert feed_sum["is_partial_coverage"] is True
    assert "MarketWatch RSS" in feed_sum["failed_or_unavailable_sources"]
    assert "Google News RSS" in feed_sum["zero_result_sources"]
    assert "corporate_business_sentiment" in report["sentiment_overview"]
    assert "market_investor_sentiment" in report["sentiment_overview"]
