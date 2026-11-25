from datetime import datetime, timezone

import numpy as np
import pandas as pd
import pytest
from sqlalchemy import select

from app.agents.base import AgentContext
from app.agents.contradictions import detect_contradictions
from app.agents.fundamental import FundamentalAgent, evaluate_fundamental_criteria, score_fundamentals
from app.agents.news import NewsAgent, event_type, is_non_article_page
from app.agents.risk import RiskAgent
from app.agents.technical import TechnicalAgent
from app.models import ResearchTask, SourceDocument, User
from app.schemas.agents import AgentResult, AgentStatus
from app.schemas.claims import ClaimType
from app.services.llm import TemplateLLM, numbers_grounded
from app.services.market_data import ProviderError
from app.services.verifier import verify_claims
from app.tools import run_tool
from tests.fakes import FIN, FakeNews, FakeProvider, article, make_ohlcv

NOW = datetime(2026, 11, 2, 12, tzinfo=timezone.utc)

AUDITED_NEWS_TITLES = (
    "SBI Q2 Results: Core income grows nearly 15%, asset quality stable; Stock cools from highs - CNBC TV18 - LinkedIn",
    "ITC stock falls over 4%, among top Nifty losers as Rs 9,437-crore block deal follows GQG stake sale - Moneycontrol.com",
    "Stocks in news: ITC, Marico, SBI, Yatra Online, NSE, Container Corp and Sun Pharma - The Economic Times",
    "Titan Company (TITAN) Share Price Today (NSE), Market News - TechGraph",
    "Kotak Mahindra Bank Limited (KOTAKBANK.NS) stock price, news, quote and history - Yahoo Finance UK",
    "Kotak Mahindra Bank Share Price: Price Action Near High - Univest",
    "Nestlé India (NESTLEIND) Share Price Today (NSE), Market News - TechGraph",
    "Samvat 2083: L&T, Maruti Suzuki And 8 Other Stocks Among HDFC Securities Picks For Muhurat Trading - Outlook Money",
    "Stocks in news: NSE, BSE, SBI, Happiest Minds, MCX, IEX and Minda Corp - The Economic Times",
    "Analysts Have Made A Financial Statement On Tata Consultancy Services Limited's (NSE:TCS) Second-Quarter Report - Simply Wall St",
    "CCI clears Kotak Bank's acquisition of Deutsche Bank India retail business - Business Standard",
    "Samvat 2083: L&T, Maruti Suzuki And 8 Other Stocks Among HDFC Securities Picks For Muhurat Trading - Outlook Money",
    "Reliance Industries shares jump nearly 12% after record Q2 results; top Nifty gainer, biggest index... - Moneycontrol.com",
    "Sun Pharmaceutical Industries Limited (NSE:SUNPHARMA) Second-Quarter Results Just Came Out: Here's What Analysts Are Forecasting For This Year - Simply Wall St",
    "Maruti Suzuki Share Price - Upstox",
    "AXISBANK Share Price Today - Axis Bank on NSE/BSE - scanx.trade",
    "Stocks to watch, Nov 3: Lupin, ITC, Marico, NBCC, SBI, NSE, VMS TMT, Samvardhana Motherson, PTC India - Upstox",
    "Kotak Mahindra Bank Limited Share Price and Technical Levels - Kalkine India",
    "Reliance Industries m-cap tops Rs 17.5 lakh crore, shares surge nearly 12% after Q2 results; biggest gain... - Moneycontrol.com",
    "Infosys Share Price - Live NSE: INFY Stock Price & Chart - Upstox",
    "Q2 results, Nov 3: SBI, NSE, Bajaj Finserv, Solar Industries, Lupin, MCX, Graphite India, Gujarat Fluorochemicals, GSK, others to post earnings - Upstox",
    "India stocks higher at close of trade; Nifty 50 up 0.63% - Investing.com",
    "One Day Left Until Asian Paints Limited (NSE:ASIANPAINT) Trades Ex-Dividend - Simply Wall St",
    "Reliance Industries shares: Another record! RIL biggest on MTF book with 60% jump; dethrones HDFC Bank | Buy or sell? - Livemint",
    "Hindustan Unilever Share Price Falls 2.65%: Price Action - Univest",
    "Titan Share Price Today: Stock Falls 4% Despite 25% Q2 Revenue Growth; Nomura Retains Buy - India Infoline",
    "Top stocks to watch today: SBI, NSE, ITC, Sun Pharma, IDBI Bank shares in focus on Tuesday, 3 Nov | Full list - Livemint",
    "Asian Paints (NSEI:ASIANPAINT) Stock Forecast & Analyst Predictions - Simply Wall St",
    "Stocks in news: ITC, Marico, SBI, Yatra Online, NSE, Container Corp and Sun Pharma - The Economic Times",
    "HDFC Bank Stock Price and Chart — NSE:HDFCBANK - TradingView",
)


def ctx_for(db, market=None, news=None, **kw):
    return AgentContext(db=db, market=market or FakeProvider(financials=FIN), news=news or FakeNews(),
                        llm=TemplateLLM(), ticker="TCS", now=NOW, **kw)


def assert_reproducible(result: AgentResult):
    """Every CALCULATED claim must re-run through the tool registry to the same value."""
    n = 0
    for c in result.claims:
        if c.type == ClaimType.CALCULATED:
            again = run_tool(c.evidence.function, c.evidence.inputs)
            assert again == pytest.approx(c.evidence.result, abs=1e-9) if not isinstance(again, dict) else \
                all(again[k] == pytest.approx(c.evidence.result[k], abs=1e-9) for k in again)
            n += 1
    assert n > 0


def test_fundamental_values_and_claims(db):
    r = FundamentalAgent().run(ctx_for(db))
    assert r.status == AgentStatus.success
    m = r.data["metrics"]
    assert m["revenue_growth"] == pytest.approx(100 / 90 - 1)
    assert m["net_margin"] == pytest.approx(0.15) and m["debt_to_equity"] == pytest.approx(0.375)
    assert m["roe"] == pytest.approx(15 / 75)
    assert m["pe"] == pytest.approx(159.5 / 3.0) and m["pb"] == pytest.approx(159.5 / 16.0)
    assert_reproducible(r)
    types = {c.type for c in r.claims}
    assert types == {ClaimType.FACT, ClaimType.CALCULATED, ClaimType.INTERPRETATION}
    assert r.data["signal"] == "bullish"
    # Fix #3: FACT claims have canonical Yahoo source URLs
    rev_fact = next(c for c in r.claims if c.type == ClaimType.FACT and "revenue" in c.text.lower())
    assert rev_fact.evidence.source_url == "https://finance.yahoo.com/quote/TCS.NS/financials/"
    price_fact = next(c for c in r.claims if c.type == ClaimType.FACT and "close" in c.text.lower())
    assert price_fact.evidence.source_url == "https://finance.yahoo.com/quote/TCS.NS/history/"


def test_fundamental_unavailable_without_statements(db):
    r = FundamentalAgent().run(ctx_for(db, market=FakeProvider(financials={"profile": {"longName": "x"}, "annual": []})))
    assert r.status == AgentStatus.unavailable
    assert [c.text for c in r.claims] == ["Company name: x"]
    assert "No annual financial statements available" in r.limitations


def test_fundamental_reports_missing_data_instead_of_inventing(db):
    fin = {"profile": {}, "annual": [{"year": 2025, "revenue": 100.0, "net_income": -5.0}]}
    r = FundamentalAgent().run(ctx_for(db, market=FakeProvider(financials=fin)))
    assert r.data["metrics"]["debt_to_equity"] is None and r.data["metrics"]["pe"] is None
    assert any("P/E" in l for l in r.limitations)


def test_fundamental_uses_latest_year_with_revenue_and_net_income(db):
    fin = {
        "profile": {"longName": "Nestle Fixture", "sector": "Consumer Defensive"},
        "annual": [
            {"year": 2026, "operating_income": 46_601_500_000.0},
            {"year": 2025, "revenue": 200_775_000_000.0, "net_income": 32_075_900_000.0,
             "operating_income": 42_677_600_000.0, "total_debt": 11_668_500_000.0,
             "total_equity": 40_102_100_000.0},
            {"year": 2022, "revenue": 167_895_300_000.0, "net_income": 23_905_200_000.0,
             "operating_income": 33_453_400_000.0, "total_debt": 2_705_200_000.0,
             "total_equity": 24_591_700_000.0},
            {"year": 2021, "revenue": 146_649_000_000.0, "net_income": 21_184_100_000.0,
             "operating_income": 31_728_300_000.0, "total_debt": 2_664_600_000.0,
             "total_equity": 19_463_800_000.0},
        ],
    }

    result = FundamentalAgent().run(ctx_for(db, market=FakeProvider(financials=fin)))

    assert result.status == AgentStatus.success
    assert result.data["fiscal_year"] == 2025
    assert result.data["metrics"]["net_margin"] == pytest.approx(32_075_900_000 / 200_775_000_000)
    assert result.data["metrics"]["revenue_growth"] is None
    assert result.data["multi_year_cagr"]["revenue"]["start_year"] == 2021
    assert result.data["multi_year_cagr"]["revenue"]["end_year"] == 2025
    assert any("Skipped incomplete FY2026 statement (missing revenue, net income); using FY2025" in limitation
               for limitation in result.limitations)
    claims_by_id = {claim.claim_id: claim for claim in result.claims}
    assert claims_by_id[result.data["claim_ids"]["revenue_fact"]].text.startswith("FY2025")
    assert claims_by_id[result.data["claim_ids"]["net_income_fact"]].text.startswith("FY2025")
    assert all("FY2025" in claim.text for claim in result.claims
               if claim.type == ClaimType.CALCULATED and claim.evidence.function != "peer_median")


def test_fundamental_cagr_claims_match_independent_reference(db):
    from app.evaluation.reference import reference_value

    fin = {
        "profile": {"longName": "CAGR Fixture"},
        "annual": [
            {"year": 2025, "revenue": 121.0, "net_income": 24.2},
            {"year": 2024, "revenue": 110.0, "net_income": 22.0},
            {"year": 2023, "revenue": 100.0, "net_income": 20.0},
        ],
    }

    result = FundamentalAgent().run(ctx_for(db, market=FakeProvider(financials=fin)))

    claims = [claim for claim in result.claims
              if claim.evidence.kind == "calculation" and claim.evidence.function == "cagr"]
    assert len(claims) == 2
    assert {claim.evidence.inputs["years"] for claim in claims} == {2}
    assert all("FY2023 to FY2025" in claim.text for claim in claims)
    assert all(claim.evidence.result == pytest.approx(0.1) for claim in claims)
    assert all(run_tool("cagr", claim.evidence.inputs) == pytest.approx(reference_value(
        "cagr", claim.evidence.inputs)) for claim in claims)
    assert result.data["multi_year_cagr"] == {
        "revenue": {"value": pytest.approx(0.1), "start_year": 2023, "end_year": 2025},
        "net_income": {"value": pytest.approx(0.1), "start_year": 2023, "end_year": 2025},
    }


def test_fundamental_cagr_requires_three_years_per_metric(db):
    result = FundamentalAgent().run(ctx_for(db))

    assert result.data["multi_year_cagr"]["revenue"]["value"] is None
    assert result.data["multi_year_cagr"]["net_income"]["value"] is None
    assert not any(claim.evidence.kind == "calculation" and claim.evidence.function == "cagr"
                   for claim in result.claims)
    assert "Revenue CAGR unavailable: fewer than 3 fiscal years with data" in result.limitations
    assert "Net income CAGR unavailable: fewer than 3 fiscal years with data" in result.limitations


def test_fundamental_unavailable_when_no_year_has_both_revenue_and_net_income(db):
    fin = {"profile": {}, "annual": [{"year": 2026, "revenue": 10.0, "operating_income": 2.0}]}

    result = FundamentalAgent().run(ctx_for(db, market=FakeProvider(financials=fin)))

    assert result.status == AgentStatus.unavailable
    assert result.data["fiscal_year"] is None
    assert "No annual financial statement with both revenue and net income available" in result.limitations


def test_financial_services_excludes_leverage_and_margin_from_signal_and_risk(db):
    profile = {"longName": "Example Bank", "sector": " Financial Services "}
    financials = {
        "profile": profile,
        "annual": [
            {"year": 2025, "revenue": 110.0, "operating_income": -5.0, "net_income": 11.0,
             "total_debt": 300.0, "total_equity": 80.0},
            {"year": 2024, "revenue": 100.0, "operating_income": 8.0, "net_income": 8.0,
             "total_debt": 20.0, "total_equity": 80.0},
        ],
    }
    provider = FakeProvider(df=make_ohlcv(300), financials=financials)
    ctx = ctx_for(db, market=provider)

    fundamental = FundamentalAgent().run(ctx)
    risk = RiskAgent().run(ctx, {"fundamental": fundamental})

    assert fundamental.data["sector"] == " Financial Services "
    assert fundamental.data["metrics"]["debt_to_equity"] == pytest.approx(3.75)
    assert fundamental.data["metrics"]["operating_margin"] == pytest.approx(-5 / 110)
    assert fundamental.data["signal"] == "bullish"
    assert fundamental.data["signal"] == score_fundamentals(
        {**fundamental.data["metrics"], "debt_to_equity": None, "operating_margin": None},
        "Financial Services",
    )
    assert "leverage and operating margin are not comparable for banks and NBFCs" in fundamental.limitations
    assert not any("Leverage is high" in item for item in risk.data["risks"])
    nonfinancial_fundamental = AgentResult(
        agent="fundamental", status=AgentStatus.success,
        data={**fundamental.data, "sector": "Technology"}, claims=fundamental.claims,
    )
    assert any("Leverage is high" in item for item in RiskAgent().run(
        ctx, {"fundamental": nonfinancial_fundamental}
    ).data["risks"])


def test_fundamental_company_overview_claims_are_exact_and_verified(db):
    profile = {
        "longName": "Fixture Company Ltd",
        "sector": "Fixture Sector",
        "industry": "Fixture Industry",
        "marketCap": 1234567890123,
        "currency": "INR",
    }
    fin = {"profile": profile, "annual": FIN["annual"]}
    user = User(email="profile@x.com", password_hash="x")
    db.add(user); db.commit()
    task = ResearchTask(user_id=user.user_id, ticker="TCS")
    db.add(task); db.commit()

    class CompanyOnlyProvider(FakeProvider):
        def get_financials(self, symbol):
            if symbol != "TCS.NS":
                raise ProviderError(f"No fixture for {symbol}")
            return fin

    r = FundamentalAgent().run(ctx_for(db, market=CompanyOnlyProvider(df=make_ohlcv(300)),
                                       task_id=task.task_id))

    assert r.status == AgentStatus.success
    expected = {
        "Company name": "Fixture Company Ltd",
        "Sector": "Fixture Sector",
        "Industry": "Fixture Industry",
        "Market capitalisation": "1234567890123",
        "Currency": "INR",
    }
    overview = [c for c in r.claims if c.claim_id in r.data["company_overview_claim_ids"].values()]
    assert {c.text.split(":", 1)[0]: c.text.split(":", 1)[1].strip() for c in overview} == expected
    assert all(c.type == ClaimType.FACT for c in overview)
    financials_doc = db.scalar(select(SourceDocument).where(
        SourceDocument.task_id == task.task_id, SourceDocument.source_type == "financials"))
    assert financials_doc is not None
    assert all(c.evidence.source_document_id == financials_doc.source_id for c in overview)
    assert all(c.evidence.content_hash == financials_doc.content_hash for c in overview)
    assert all(c.evidence.quote in financials_doc.content_excerpt for c in overview)
    verified = verify_claims(db, task.task_id, r.claims)
    assert all(c.verified for c in verified if c.claim_id in r.data["company_overview_claim_ids"].values())
    summary_claim = next(c for c in r.claims if c.type == ClaimType.INTERPRETATION)
    assert not (set(summary_claim.evidence.supports) & set(r.data["company_overview_claim_ids"].values()))
    assert "profile.marketCap=1234567890123" in financials_doc.content_excerpt
    assert "profile.currency=\"INR\"" in financials_doc.content_excerpt


def test_fundamental_company_overview_missing_profile_fields_are_unavailable(db):
    from app.services.report import build_report

    fin = {"profile": {"longName": "Fixture Company Ltd", "marketCap": 5000000},
           "annual": FIN["annual"]}
    user = User(email="partial-profile@x.com", password_hash="x")
    db.add(user); db.commit()
    task = ResearchTask(user_id=user.user_id, ticker="TCS")
    db.add(task); db.commit()
    r = FundamentalAgent().run(ctx_for(db, market=FakeProvider(financials=fin), task_id=task.task_id))

    assert "company_name" in r.data["company_overview_claim_ids"]
    assert "market_cap" in r.data["company_overview_claim_ids"]
    assert not {"sector", "industry", "currency"} & r.data["company_overview_claim_ids"].keys()
    for label in ("Sector", "Industry", "Currency"):
        assert any(f"{label} unavailable" in limitation for limitation in r.limitations)
    assert not any("unavailable" in c.text.lower() for c in r.claims)
    verified = verify_claims(db, task.task_id, r.claims)
    assert all(c.verified for c in verified if c.type == ClaimType.FACT)
    report = build_report(
        ticker="TCS", market="NSE", period="2y", as_of=None, generated_at=NOW,
        results={"fundamental": r}, claims=verified, contradictions=[], sources=[],
    )["content"]
    overview = report.split("## Company Overview", 1)[1].split("## Fundamental Analysis", 1)[0]
    assert "## Company Overview" in report
    assert "Company name: Fixture Company Ltd" in overview
    assert "Market capitalisation: 50,00,000" in overview
    assert "Sector: unavailable" in overview
    assert "Industry: unavailable" in overview
    assert "Currency: unavailable" in overview


def test_fundamental_profile_survives_missing_annual_statements(db):
    fin = {"profile": {"longName": "Fixture Company Ltd", "currency": "INR"}, "annual": []}
    r = FundamentalAgent().run(ctx_for(db, market=FakeProvider(financials=fin)))

    assert r.status == AgentStatus.unavailable
    assert r.data["company_overview_claim_ids"].keys() == {"company_name", "currency"}
    assert {c.text for c in r.claims} == {
        "Company name: Fixture Company Ltd",
        "Currency: INR",
    }
    assert "No annual financial statements available" in r.limitations


def test_fundamental_peer_comparisons_are_verified_and_peer_sources_are_logged(db):
    profile = {"longName": "Target Co", "sector": "Technology"}
    same_financials = {
        "profile": profile,
        "annual": [
            {"year": 2025, "revenue": 200.0, "net_income": 40.0,
             "total_debt": 20.0, "total_equity": 100.0},
            {"year": 2024, "total_equity": 80.0},
        ],
    }
    peer_financials = {
        "TCS.NS": same_financials,
        "INFY.NS": same_financials,
        "WIPRO.NS": {
            "profile": {"longName": "Wipro", "sector": "Technology"},
            "annual": [
                {"year": 2025, "revenue": 50.0, "net_income": 5.0,
                 "total_debt": 15.0, "total_equity": 60.0},
                {"year": 2024, "total_equity": 50.0},
            ],
        },
        "HINDUNILVR.NS": {
            "profile": {"longName": "HUL", "sector": "Consumer Defensive"},
            "annual": [{"year": 2025, "revenue": 100.0, "net_income": 10.0,
                        "total_debt": 5.0, "total_equity": 100.0}],
        },
    }

    class SectorProvider(FakeProvider):
        def get_financials(self, symbol):
            self.calls += 1
            if symbol not in peer_financials:
                raise ProviderError(f"No fixture for {symbol}")
            return peer_financials[symbol]

    user = User(email="peers@x.com", password_hash="x")
    db.add(user); db.commit()
    task = ResearchTask(user_id=user.user_id, ticker="TCS")
    db.add(task); db.commit()
    result = FundamentalAgent().run(ctx_for(db, market=SectorProvider(), task_id=task.task_id))

    comparisons = result.data["peer_comparisons"]
    assert comparisons["net_margin"] == pytest.approx(0.15)
    assert comparisons["roe"] == pytest.approx((40 / 90 + 5 / 55) / 2)
    assert comparisons["debt_to_equity"] == pytest.approx((0.2 + 0.25) / 2)
    peer_claims = [c for c in result.claims if c.claim_id in result.data["peer_claim_ids"].values()]
    assert {c.evidence.function for c in peer_claims} == {"peer_median"}
    assert all("vs peer median" in c.text.lower() for c in peer_claims)
    assert_reproducible(result)
    verified = verify_claims(db, task.task_id, result.claims)
    peer_claim_ids = {c.claim_id for c in peer_claims}
    assert all(c.verified for c in verified if c.type == ClaimType.FACT or c.claim_id in peer_claim_ids)
    from app.services.report import build_report
    all_verified = verify_claims(db, task.task_id, result.claims)
    report = build_report(
        ticker="TCS", market="NSE", period="2y", as_of=None, generated_at=NOW,
        results={"fundamental": result}, claims=all_verified, contradictions=[], sources=[],
    )["content"]
    assert "net margin FY2025 vs peer median FY2025: **15.00%**" in report
    assert "ROE FY2025 vs peer median FY2025: **26.77%**" in report
    assert "debt to equity FY2025 vs peer median FY2025: **0.23**" in report
    docs = list(db.scalars(select(SourceDocument).where(
        SourceDocument.task_id == task.task_id)))
    assert {d.title.split()[0] for d in docs} >= {"INFY.NS", "WIPRO.NS"}
    assert not any(d.title.startswith("HINDUNILVR.NS") for d in docs)
    assert {d.source_type for d in docs if d.title.startswith(("INFY.NS", "WIPRO.NS"))} == {
        "peer_financials:INFY", "peer_financials:WIPRO"}
    target_doc = next(d for d in docs if d.source_type == "financials")
    assert target_doc.source_url == "https://finance.yahoo.com/quote/TCS.NS/financials/"


def test_peer_comparison_aligns_fiscal_year_and_uses_matching_preceding_equity(db):
    profile = {"longName": "Target Co", "sector": " Technology "}
    peer_financials = {
        "TCS.NS": {
            "profile": profile,
            "annual": [
                {"year": 2025, "revenue": 100.0, "net_income": 20.0,
                 "total_debt": 10.0, "total_equity": 60.0},
                {"year": 2024, "total_equity": 50.0},
            ],
        },
        "INFY.NS": {
            "profile": {"longName": "Infosys", "sector": "technology"},
            "annual": [
                {"year": 2026, "revenue": 1000.0, "net_income": 500.0,
                 "total_debt": 500.0, "total_equity": 100.0},
                {"year": 2025, "revenue": 200.0, "net_income": 40.0,
                 "total_debt": 20.0, "total_equity": 100.0},
                {"year": 2024, "total_equity": 80.0},
            ],
        },
        "WIPRO.NS": {
            "profile": {"longName": "Wipro", "sector": " TECHNOLOGY "},
            "annual": [
                {"year": 2025, "revenue": 50.0, "net_income": 10.0,
                 "total_debt": 5.0, "total_equity": 50.0},
            ],
        },
    }

    class SectorProvider(FakeProvider):
        def get_financials(self, symbol):
            self.calls += 1
            if symbol not in peer_financials:
                raise ProviderError(f"No fixture for {symbol}")
            return peer_financials[symbol]

    result = FundamentalAgent().run(ctx_for(db, market=SectorProvider()))
    comparisons = result.data["peer_comparisons"]

    assert comparisons["net_margin"] == pytest.approx(0.2)
    assert comparisons["roe"] == pytest.approx((40 / 90 + 10 / 50) / 2)
    assert comparisons["debt_to_equity"] == pytest.approx((0.2 + 0.1) / 2)
    claims = {c.evidence.inputs["metric"]: c for c in result.claims
              if c.evidence.kind == "calculation" and c.evidence.function == "peer_median"}
    assert set(claims) == {"net_margin", "roe", "debt_to_equity"}
    assert all(c.text.endswith("FY2025 vs peer median FY2025") for c in claims.values())
    roe_peers = claims["roe"].evidence.inputs["peers"]
    assert [(p["fiscal_year"], p["equity_begin"], p["equity_begin_fiscal_year"])
            for p in roe_peers] == [(2025, 80.0, 2024), (2025, None, None)]
    assert [p["roe_basis"] for p in roe_peers] == ["average_equity", "closing_equity_fallback"]
    fallback_limit = "FY2025 ROE peer median uses closing-equity fallback for 1 peer(s) without unambiguous preceding-year equity"
    assert fallback_limit in result.limitations
    from app.services.report import build_report
    report = build_report(
        ticker="TCS", market="NSE", period="2y", as_of=None, generated_at=NOW,
        results={"fundamental": result}, claims=[], contradictions=[], sources=[],
    )["content"]
    assert fallback_limit in report


def test_duplicate_peer_fiscal_year_records_are_excluded_deterministically(db):
    peer_financials = {
        "TCS.NS": {
            "profile": {"longName": "Target Co", "sector": "Technology"},
            "annual": [{"year": 2025, "revenue": 100.0, "net_income": 20.0,
                        "total_debt": 10.0, "total_equity": 50.0}],
        },
        "INFY.NS": {
            "profile": {"longName": "Duplicate peer", "sector": "Technology"},
            "annual": [
                {"year": 2025, "revenue": 100.0, "net_income": 90.0,
                 "total_debt": 90.0, "total_equity": 10.0},
                {"year": "unknown", "revenue": 100.0, "net_income": 50.0,
                 "total_debt": 50.0, "total_equity": 50.0},
                {"year": 2025, "revenue": 100.0, "net_income": 10.0,
                 "total_debt": 10.0, "total_equity": 90.0},
            ],
        },
        "WIPRO.NS": {
            "profile": {"longName": "Wipro", "sector": "Technology"},
            "annual": [{"year": 2025, "revenue": 100.0, "net_income": 30.0,
                        "total_debt": 20.0, "total_equity": 100.0}],
        },
        "HINDUNILVR.NS": {
            "profile": {"longName": "HUL", "sector": "Technology"},
            "annual": [{"year": 2025, "revenue": 100.0, "net_income": 40.0,
                        "total_debt": 30.0, "total_equity": 100.0}],
        },
    }

    class SectorProvider(FakeProvider):
        def __init__(self):
            super().__init__()
            self.financial_calls = []

        def get_financials(self, symbol):
            self.financial_calls.append(symbol)
            if symbol not in peer_financials:
                raise ProviderError(f"No fixture for {symbol}")
            return peer_financials[symbol]

    provider = SectorProvider()
    result = FundamentalAgent().run(ctx_for(db, market=provider))
    claims = {c.evidence.inputs["metric"]: c for c in result.claims
              if c.evidence.kind == "calculation" and c.evidence.function == "peer_median"}

    assert "net_margin" not in result.data["peer_comparisons"]
    assert all("INFY" not in repr(c.evidence.inputs["peers"]) for c in claims.values())
    assert not claims
    assert "HINDUNILVR.NS" not in provider.financial_calls
    assert any("excluded 1 same-sector peer(s) with duplicate FY2025 records" in limitation
               for limitation in result.limitations)
    assert any("ignored 1 malformed annual record(s)" in limitation for limitation in result.limitations)


def test_peers_without_target_fiscal_year_are_excluded_and_limited(db):
    peer_financials = {
        "TCS.NS": {
            **FIN, "profile": {"longName": "Target Co", "sector": "Technology"},
            "annual": [{"year": 2025, "revenue": 100.0, "net_income": 20.0,
                        "total_debt": 10.0, "total_equity": 50.0}],
        },
        "INFY.NS": {
            "profile": {"longName": "Old peer", "sector": "Technology"},
            "annual": [{"year": 2024, "revenue": 100.0, "net_income": 30.0,
                        "total_debt": 10.0, "total_equity": 50.0}],
        },
        "WIPRO.NS": {
            "profile": {"longName": "Future peer", "sector": "Technology"},
            "annual": [{"year": 2026, "revenue": 100.0, "net_income": 50.0,
                        "total_debt": 10.0, "total_equity": 50.0}],
        },
    }

    class SectorProvider(FakeProvider):
        def get_financials(self, symbol):
            self.calls += 1
            if symbol not in peer_financials:
                raise ProviderError(f"No fixture for {symbol}")
            return peer_financials[symbol]

    result = FundamentalAgent().run(ctx_for(db, market=SectorProvider()))

    assert result.data["peer_comparisons"] == {}
    assert any("2 same-sector peer(s) lack FY2025 financial data" in limitation
               for limitation in result.limitations)
    assert all("Fewer than 2 comparable peers with valid FY2025" in limitation
               for limitation in result.limitations if "Fewer than 2 comparable peers" in limitation)
    peer_claims = [c for c in result.claims
                   if c.evidence.kind == "calculation" and c.evidence.function == "peer_median"]
    assert not peer_claims


def test_malformed_peer_failure_is_logged_and_does_not_fail_fundamental_agent(db):
    peer_financials = {
        "TCS.NS": {
            **FIN, "profile": {"longName": "Target Co", "sector": "Technology"},
        },
        "WIPRO.NS": {
            "profile": {"longName": "Wipro", "sector": "Technology"},
            "annual": [{"year": 2025, "revenue": 100.0, "net_income": 20.0,
                        "total_debt": 10.0, "total_equity": 50.0}],
        },
    }

    class PeerFailureProvider(FakeProvider):
        def __init__(self):
            super().__init__()
            self.financial_calls = []

        def get_financials(self, symbol):
            self.financial_calls.append(symbol)
            if symbol == "INFY.NS":
                raise ValueError("malformed provider response")
            if symbol not in peer_financials:
                raise AssertionError(f"unexpected financial fetch: {symbol}")
            return peer_financials[symbol]

    provider = PeerFailureProvider()
    result = FundamentalAgent().run(ctx_for(db, market=provider))

    assert result.status == AgentStatus.success
    assert "TCS.NS" in provider.financial_calls and "WIPRO.NS" in provider.financial_calls
    assert "HDFCBANK.NS" not in provider.financial_calls
    assert any("skipped 1 peer(s) with malformed financial data" in item for item in result.limitations)
    assert result.data["peer_comparisons"] == {}


def test_peer_comparison_requires_two_same_sector_peers(db):
    peer_financials = {
        "TCS.NS": {
            **FIN, "profile": {"longName": "Target Co", "sector": "Technology"},
        },
        "INFY.NS": {
            "profile": {"longName": "One peer", "sector": "Technology"},
            "annual": [{"year": 2025, "revenue": 100.0, "net_income": 10.0,
                        "total_debt": 5.0, "total_equity": 50.0}],
        },
    }

    class SectorProvider(FakeProvider):
        def get_financials(self, symbol):
            self.calls += 1
            if symbol not in peer_financials:
                raise ProviderError(f"No fixture for {symbol}")
            return peer_financials[symbol]

    result = FundamentalAgent().run(ctx_for(db, market=SectorProvider()))
    assert result.data["peer_comparisons"] == {}
    peer_claim_text = [c.text.lower() for c in result.claims if c.evidence.kind == "calculation"
                       and c.evidence.function == "peer_median"]
    assert not peer_claim_text
    assert any("fewer than 2 comparable peers" in limitation.lower() and "net margin" in limitation.lower()
               for limitation in result.limitations)
    assert not any("debt_to_equity" in key for key in result.data["peer_claim_ids"])


def test_financial_sector_peer_comparison_omits_debt_to_equity(db):
    peer_financials = {
        "TCS.NS": {**FIN, "profile": {"longName": "Target Co", "sector": "Financial Services"}},
        "HDFCBANK.NS": {
            "profile": {"longName": "HDFC Bank", "sector": "Financial Services"},
            "annual": [{"year": 2025, "revenue": 100.0, "net_income": 10.0,
                        "total_debt": 500.0, "total_equity": 50.0}],
        },
        "ICICIBANK.NS": {
            "profile": {"longName": "ICICI Bank", "sector": "Financial Services"},
            "annual": [{"year": 2025, "revenue": 200.0, "net_income": 30.0,
                        "total_debt": 600.0, "total_equity": 100.0}],
        },
    }

    class SectorProvider(FakeProvider):
        def get_financials(self, symbol):
            self.calls += 1
            if symbol not in peer_financials:
                raise ProviderError(f"No fixture for {symbol}")
            return peer_financials[symbol]

    result = FundamentalAgent().run(ctx_for(db, market=SectorProvider()))
    assert set(result.data["peer_comparisons"]) == {"net_margin", "roe"}
    assert set(result.data["peer_claim_ids"]) == {"net_margin", "roe"}
    assert not any(c.evidence.function == "peer_median" and
                   c.evidence.inputs["metric"] == "debt_to_equity" for c in result.claims
                   if c.evidence.kind == "calculation")


def test_technical_bullish_trend(db):
    r = TechnicalAgent().run(ctx_for(db, market=FakeProvider(df=make_ohlcv(300))))
    assert r.status == AgentStatus.success and r.data["signal"] == "bullish"
    assert r.data["indicators"]["rsi14"] > 70 and "RSI above 70 (overbought)" in r.data["conditions"]
    assert_reproducible(r)
    chart = r.data["chart"]
    assert len(chart["dates"]) == len(chart["close"]) == len(chart["sma50"]) and chart["sma50"][0] is None
    # Fix #3: FACT claim has canonical Yahoo source URL
    fact = next(c for c in r.claims if c.type == ClaimType.FACT)
    assert fact.evidence.source_url == "https://finance.yahoo.com/quote/TCS.NS/history/"


def test_technical_ema20_and_historical_returns(db):
    from app.evaluation.reference import ref_ema, ref_total_return

    r = TechnicalAgent().run(ctx_for(db, market=FakeProvider(df=make_ohlcv(300))))
    assert r.status == AgentStatus.success
    ind = r.data["indicators"]
    assert ind["ema20"] is not None
    assert ind["return_1m"] is not None
    assert ind["return_3m"] is not None
    assert ind["return_6m"] is not None
    assert ind["return_1y"] is not None
    # Verify condition
    assert any("20-day EMA" in c for c in r.data["conditions"])
    # Verify chart series
    chart = r.data["chart"]
    assert "ema20" in chart
    assert len(chart["ema20"]) == len(chart["close"])
    assert chart["ema20"][0] is None  # warmup period is None
    assert chart["ema20"][-1] is not None
    # Verify calculated claims exist and are reproducible
    claim_ids = r.data["claim_ids"]
    assert "ema20" in claim_ids
    assert "return_1m" in claim_ids
    assert "return_3m" in claim_ids
    assert "return_6m" in claim_ids
    assert "return_1y" in claim_ids
    calculated = {c.claim_id: c for c in r.claims if c.type == ClaimType.CALCULATED}
    ema_claim = calculated[claim_ids["ema20"]]
    ema_values = ema_claim.evidence.inputs["values"]
    assert ind["ema20"] == pytest.approx(ref_ema(ema_values, 20))
    for sessions, key in ((21, "return_1m"), (63, "return_3m"), (126, "return_6m"), (252, "return_1y")):
        claim = calculated[claim_ids[key]]
        values = claim.evidence.inputs["values"]
        assert len(values) == sessions + 1
        assert claim.evidence.result == pytest.approx(ref_total_return(values))
    one_month_values = calculated[claim_ids["return_1m"]].evidence.inputs["values"]
    assert one_month_values[0] == pytest.approx(239.0)
    assert one_month_values[-1] == pytest.approx(249.5)
    assert ind["return_1m"] == pytest.approx(249.5 / 239.0 - 1)
    verified = verify_claims(db, None, r.claims)
    assert all(c.verified for c in verified if c.type == ClaimType.CALCULATED)
    assert_reproducible(r)


def test_technical_returns_missing_on_insufficient_history(db):
    # 120 sessions cover 21/63-session returns, but not the 126/252-session windows.
    r = TechnicalAgent().run(ctx_for(db, market=FakeProvider(df=make_ohlcv(120))))
    assert r.status == AgentStatus.success
    ind = r.data["indicators"]
    assert ind["return_1m"] is not None
    assert ind["return_3m"] is not None
    assert ind["return_6m"] is None
    assert ind["return_1y"] is None
    assert any("6-month total return not computed" in l for l in r.limitations)
    assert any("1-year total return not computed" in l for l in r.limitations)


def test_technical_bearish_trend(db):
    df = make_ohlcv(300)
    df[["open", "high", "low", "close"]] = df[["open", "high", "low", "close"]].iloc[::-1].to_numpy()
    r = TechnicalAgent().run(ctx_for(db, market=FakeProvider(df=df)))
    assert r.data["signal"] == "bearish"


def test_technical_short_history_is_neutral_and_flags_missing_sma200(db):
    r = TechnicalAgent().run(ctx_for(db))   # 120 sessions: no 200-day SMA possible
    assert r.data["signal"] == "neutral" and r.data["indicators"]["sma200"] is None
    assert any("200-day SMA not computed" in l for l in r.limitations)


def test_technical_unavailable_on_short_history(db):
    r = TechnicalAgent().run(ctx_for(db, market=FakeProvider(df=make_ohlcv(10))))
    assert r.status == AgentStatus.unavailable and not r.claims


def test_news_claims_sources_and_sentiment(db):
    user = User(email="u@x.com", password_hash="x"); db.add(user); db.commit()
    task = ResearchTask(user_id=user.user_id, ticker="TCS"); db.add(task); db.commit()
    arts = [article("TCS profit rises as quarter results beat estimates", 1),
            article("TCS shares fall after SEBI probe announced", 2),
            article("TCS profit rises as quarter results beat estimates", 3, url="https://news.test/dup"),
            article("Old story about TCS", 90)]
    arts.append(arts[0])  # exact duplicate (same url)
    r = NewsAgent().run(ctx_for(db, news=FakeNews(arts), task_id=task.task_id))
    assert r.status == AgentStatus.success
    items = r.data["items"]
    assert len(items) == 3                                   # old + exact duplicate dropped
    assert {i["sentiment"] for i in items} == {"positive", "negative"}
    # every FACT quote is literally present in its logged source document
    docs = {d.content_hash: d for d in db.scalars(select(SourceDocument).where(SourceDocument.source_type == "news"))}
    facts = [c for c in r.claims if c.type == ClaimType.FACT]
    assert len(facts) == 3 and all(f.evidence.quote in docs[f.evidence.content_hash].content_excerpt for f in facts)


def test_news_filters_non_article_pages(db):
    user = User(email="u2@x.com", password_hash="x"); db.add(user); db.commit()
    task = ResearchTask(user_id=user.user_id, ticker="TCS"); db.add(task); db.commit()
    
    non_articles = [
        article("Titan Company (TITAN) Share Price Today (NSE), Market News - TechGraph", 1),
        article("Nestlé India (NESTLEIND) Share Price Today (NSE), Market News - TechGraph", 1),
        article("Maruti Suzuki Share Price - Upstox", 1),
        article("AXISBANK Share Price Today - Axis Bank on NSE/BSE - scanx.trade", 1),
        article("Infosys Share Price - Live NSE: INFY Stock Price & Chart - Upstox", 1),
        article("HDFC Bank Stock Price and Chart — NSE:HDFCBANK - TradingView", 1),
        article("Kotak Mahindra Bank Limited (KOTAKBANK.NS) stock price, news, quote and history - Yahoo Finance UK", 1),
    ]
    price_commentary = article("Kotak Mahindra Bank Share Price: Price Action Near High - Univest", 1)
    real_article = article("TCS Q2 Results: Net profit rises 5% to Rs 11,909 crore - Economic Times", 1)
    
    # When mix of real articles and non-articles are fetched:
    r = NewsAgent().run(ctx_for(db, news=FakeNews(non_articles + [price_commentary, real_article]),
                                task_id=task.task_id))
    assert r.status == AgentStatus.success
    titles = [item["title"] for item in r.data["items"]]
    assert titles == [price_commentary.title, real_article.title]
    assert "7 items excluded as non-article pages" in r.limitations
    assert any("1 price-commentary item(s) listed but excluded from sentiment scoring" in lim for lim in r.limitations)
    commentary = next(item for item in r.data["items"] if item["title"] == price_commentary.title)
    assert commentary["event_type"] == "price_commentary"
    assert commentary["sentiment"] == "neutral"
    
    # Kept price commentary remains a cited item alongside the news article.
    fact_texts = [c.text for c in r.claims if c.type == ClaimType.FACT]
    assert len(fact_texts) == 2
    assert all(any(title in fact for fact in fact_texts)
               for title in (price_commentary.title, real_article.title))
    
    # When ONLY non-articles are returned, agent reports unavailable
    r_empty = NewsAgent().run(ctx_for(db, news=FakeNews(non_articles)))
    assert r_empty.status == AgentStatus.unavailable
    assert "7 items excluded as non-article pages" in r_empty.limitations


def test_audited_news_title_forms_are_covered():
    excluded = {
        AUDITED_NEWS_TITLES[index]
        for index in (3, 4, 6, 14, 15, 19, 29)
    }
    roundups = {
        AUDITED_NEWS_TITLES[index]
        for index in (2, 7, 8, 11, 16, 20, 26, 28)
    }
    commentary = {
        AUDITED_NEWS_TITLES[index]
        for index in (5, 24)
    }

    assert len(AUDITED_NEWS_TITLES) == 30
    assert all(is_non_article_page(title) == (title in excluded) for title in AUDITED_NEWS_TITLES)
    assert all(event_type(title) == "roundup" for title in roundups)
    assert all(event_type(title) == "price_commentary" for title in commentary)
    assert not is_non_article_page(AUDITED_NEWS_TITLES[25])


def test_price_news_article_forms_are_kept():
    titles = (
        "Titan Share Price Today: Company announces quarterly results",
        "Titan Share Price Today: Stock Falls 4% Despite 25% Q2 Revenue Growth; "
        "Nomura Retains Buy - India Infoline",
        "Willow Tech Share Price - Surges 6% after earnings forecast is raised",
    )

    assert all(not is_non_article_page(title) for title in titles)
    assert event_type(titles[0]) == "earnings"


def test_news_title_rules_generalize_to_held_out_forms():
    invented_titles = {
        "price_page": "Northstar Widgets Share Price — live NSE quote, chart and history",
        "price_commentary": "Cedar Energy Share Price Rises 3.2%: Price Action Near a 52-Week High",
        "price_news_article": "Bluewater Bank Share Price Today: Shares gain after quarterly earnings beat estimates",
        "price_news_dash_article": "Willow Tech Share Price - Surges 6% after earnings forecast is raised",
        "roundup": "Morning market watch: 5 companies to watch before the opening bell",
    }

    assert is_non_article_page(invented_titles["price_page"])
    assert event_type(invented_titles["price_commentary"]) == "price_commentary"
    assert not is_non_article_page(invented_titles["price_commentary"])
    assert not is_non_article_page(invented_titles["price_news_article"])
    assert event_type(invented_titles["price_news_article"]) == "earnings"
    assert not is_non_article_page(invented_titles["price_news_dash_article"])
    assert event_type(invented_titles["price_news_dash_article"]) == "earnings"
    assert event_type(invented_titles["roundup"]) == "roundup"


def test_roundup_remains_listed_but_does_not_affect_sentiment(db):
    roundup = article("Stocks in news: ITC, Marico, SBI, Yatra Online and Sun Pharma", 1)
    commentary = article("Hindustan Unilever Share Price Falls 2.65%: Price Action - Univest", 1)
    news_article = article("TCS Q2 profit rises as results beat estimates", 1)

    class SentimentSpy(TemplateLLM):
        classified_titles = None
        summary_facts = None

        def classify_sentiment(self, titles):
            self.classified_titles = titles
            return ["negative"] * len(titles)

        def summarize(self, agent, facts):
            self.summary_facts = facts
            return super().summarize(agent, facts)

    ctx = ctx_for(db, news=FakeNews([roundup, commentary, news_article]))
    spy = SentimentSpy()
    ctx.llm = spy
    result = NewsAgent().run(ctx)

    items = {item["title"]: item for item in result.data["items"]}
    assert items[roundup.title]["event_type"] == "roundup"
    assert items[roundup.title]["sentiment"] == "neutral"
    assert items[commentary.title]["event_type"] == "price_commentary"
    assert items[commentary.title]["sentiment"] == "neutral"
    assert items[news_article.title]["sentiment"] == "negative"
    assert spy.classified_titles == [news_article.title]
    assert spy.summary_facts["neutral"] == "0"
    assert result.data["signal"] == "bearish"


def test_news_conflicting_reports_flagged(db):
    arts = [article("TCS profit rises, results beat estimates"), article("TCS quarterly results disappoint, profit falls")]
    r = NewsAgent().run(ctx_for(db, news=FakeNews(arts)))
    assert any("Conflicting reports on earnings" in l for l in r.limitations)


def test_news_failure_and_empty_and_replay(db):
    with pytest.raises(ProviderError):
        NewsAgent().run(ctx_for(db, news=FakeNews(fail=True)))
    assert NewsAgent().run(ctx_for(db, news=FakeNews([]))).status == AgentStatus.unavailable
    replay = NewsAgent().run(ctx_for(db, news=FakeNews([article("x")]), as_of=NOW.date()))
    assert replay.status == AgentStatus.unavailable


def test_event_types():
    assert event_type("Infosys to acquire firm") == "acquisition"
    assert event_type("SEBI penalty on bank") == "regulatory"
    assert event_type("Stocks in news: ITC, Marico, SBI") == "roundup"
    assert event_type("Samvat picks: Maruti and 8 Other Stocks") == "roundup"
    assert event_type("Acme Share Price: Price Action Near High") == "price_commentary"
    assert event_type("Random headline") == "other"


def test_news_price_move_blurb_tagged_price_commentary():
    """Price-move vendor blurbs must be tagged price_commentary, while earnings-driven moves keep earnings tag."""
    pure_blurbs = [
        "HDFC Bank shares surges 2.86% — TradingView",
        "HDFC Bank shares surges 2.86%",
        "ICICI Bank stock drifts 1.15% to ₹1381.0: MACD Signal Stocks",
        "Reliance Industries shares falls 1.4% at open",
        "Titan Company shares gains 2.1%",
        "HDFC Bank shares slips 0.9% intraday",
        "Wipro stock drops 2.33%",
        "Maruti Suzuki shares rises 1.5% on positive volume",
    ]
    for title in pure_blurbs:
        assert event_type(title) == "price_commentary", f"Expected price_commentary for: {title!r}"

    # Corporate event keywords override price movement:
    assert event_type("Infosys shares climbs 3.10% after Q2 results") == "earnings"
    assert event_type("TCS stock eases 0.75% ahead of earnings") == "earnings"


def test_news_market_wide_excluded_from_sentiment(db):
    """Market-wide wrap headlines that do not name the company are tagged market_wide and excluded from sentiment."""
    # Using default ticker "TCS" / company "TCS" — the market-wide headline does not mention TCS
    market_wide = article("India stocks higher at close of trade; Nifty 50 up 0.63%", 1)
    company_specific = article("TCS Q2 profit rises 18% on strong loan growth", 1)

    class SentimentSpy(TemplateLLM):
        classified_titles = None

        def classify_sentiment(self, titles):
            self.classified_titles = titles
            return ["positive"] * len(titles)

        def summarize(self, agent, facts):
            return super().summarize(agent, facts)

    ctx = ctx_for(db, news=FakeNews([market_wide, company_specific]))
    spy = SentimentSpy()
    ctx.llm = spy
    result = NewsAgent().run(ctx)

    items = {item["title"]: item for item in result.data["items"]}
    # Market-wide headline: classified as market_wide, NOT sent for sentiment scoring
    assert items[market_wide.title]["event_type"] == "market_wide"
    assert items[market_wide.title]["sentiment"] == "neutral"  # excluded → default neutral
    # Company-specific headline: scored normally
    assert items[company_specific.title]["sentiment"] == "positive"
    # Spy should only have seen the company-specific title
    assert spy.classified_titles == [company_specific.title]
    # Limitation note about market-wide exclusion should appear
    assert any("market-wide" in lim.lower() or "market_wide" in lim.lower() for lim in result.limitations)


def test_news_company_relevance_limitation():
    """event_type correctly detects market_wide only when company name is absent."""
    market_wrap = "India stocks higher at close of trade; Nifty 50 up 0.63%"
    lt_fund = "EAAA India draws HDFC MF, Carnelian Asset, and L&T Alternative Asset"

    # Pure market-wide wrap: no company name or ticker → market_wide
    assert event_type(market_wrap, company="HDFC Bank", ticker="HDFCBANK") == "market_wide"
    # Headline contains "L&T" fragment, but it's about a fund; heuristic will match because
    # 'L&T' appears in company "Larsen and Toubro" — this tests the documented limitation.
    # We don't assert a specific label; we just assert the function doesn't crash.
    result = event_type(lt_fund, company="Larsen and Toubro", ticker="LT")
    assert result in {"other", "market_wide", "acquisition"}, f"Unexpected: {result!r}"

    # Invented price-move blurb: should always be price_commentary regardless of company
    blurb = "Cedar Energy shares surges 4.2%"
    assert event_type(blurb, company="Cedar Energy", ticker="CEDAR") == "price_commentary"


def test_news_25_kept_titles_classification():
    """Run the 25 verbatim kept titles from the baseline audit and review through the updated classifier.

    Tests:
    1. Real vendor price-blurbs (TradingView, Univest, MACD Signal Stocks, Kalkine) tagged as price_commentary.
    2. Corporate earnings/acquisition events keep their substantive classification even with movement verbs.
    3. Market-wide wraps without company mention tagged as market_wide.
    4. Multi-stock roundups tagged as roundup.
    """
    fixtures = [
        ("HDFC Bank drifts lower as week ends - TradingView", "HDFC Bank", "HDFCBANK", "price_commentary"),
        ("HDFC Bank climbs for third straight session, up 12% from last week’s Low - TradingView", "HDFC Bank", "HDFCBANK", "price_commentary"),
        ("ICICI Bank (ICICIBANK.NS) Eases 1.15% to ₹1381.0 as Range Boundaries Hold - MACD Signal Stocks - https://www.siam.in/", "ICICI Bank", "ICICIBANK", "price_commentary"),
        ("HDFC Bank shares surges 2.86%, lead Nifty 50 gainers - TradingView", "HDFC Bank", "HDFCBANK", "price_commentary"),
        ("India stocks higher at close of trade; Nifty 50 up 0.63% - Investing.com", "TCS", "TCS", "market_wide"),
        ("Indian Stock Market Update: NSE, SBI and Key Players in Focus - India News Network", "State Bank of India", "SBIN", "roundup"),
        ("EAAA India draws HDFC MF, Carnelian Asset, and L&T in Rs 316 crore listing-day bulk deals - The Economic Times", "Larsen & Toubro", "LT", "ownership_change"),
        ("Hindustan Unilever Share Price Falls 2.65%: Price Action - Univest", "Hindustan Unilever", "HINDUNILVR", "price_commentary"),
        ("Kotak Mahindra Bank Share Price: Price Action Near High - Univest", "Kotak Mahindra Bank", "KOTAKBANK", "price_commentary"),
        ("Kotak Mahindra Bank Limited Share Price and Technical Levels - Kalkine India", "Kotak Mahindra Bank", "KOTAKBANK", "price_commentary"),
        ("Nestle India Share Price Falls 2.37% on Valuation Check - Univest", "Nestle India", "NESTLEIND", "price_commentary"),
        ("Nestle India Shares Slip 1.2% as FMCG Index Rises - Kalkine India", "Nestle India", "NESTLEIND", "price_commentary"),
        ("Sun Pharma slides nearly 2% as Ilumya concerns weigh on analyst estimates - TradingView", "Sun Pharma", "SUNPHARMA", "price_commentary"),
        ("Reliance stock jumps past key resistance level, analysts see 33% upside - Moneycontrol.com", "Reliance Industries", "RELIANCE", "price_commentary"),
        ("4 reasons why Reliance Industries shares can rally after Monday magic sparked historic 12% surge - The Economic Times", "Reliance Industries", "RELIANCE", "price_commentary"),
        ("Reliance Industries Shares Jump Over 6% After O2C Drives Strong Q2 Results - NDTV Profit", "Reliance Industries", "RELIANCE", "earnings"),
        ("Reliance Industries shares jump nearly 12% after record Q2 results; top Nifty gainer, biggest index... - Moneycontrol.com", "Reliance Industries", "RELIANCE", "earnings"),
        ("Reliance Industries m-cap tops Rs 17.5 lakh crore, shares surge nearly 12% after Q2 results; biggest gain... - Moneycontrol.com", "Reliance Industries", "RELIANCE", "earnings"),
        ("Sun Pharma Q2 results: Net profit falls 36% to Rs 1,989 cr on one-time hit, revenue up 12%; stock jumps - Moneycontrol.com", "Sun Pharma", "SUNPHARMA", "earnings"),
        ("Sun Pharma shares fall 3% after Q2 profit plunges 36%; brokerages bullish but slash target prices - Moneycontrol.com", "Sun Pharma", "SUNPHARMA", "earnings"),
        ("ITC stock falls over 4%, among top Nifty losers as Rs 9,437-crore block deal follows GQG stake sale - Moneycontrol.com", "ITC", "ITC", "ownership_change"),
        ("ITC shares slide 4% to near 52-week low after ₹9,437-crore block deal - BusinessLine", "ITC", "ITC", "ownership_change"),
        ("Titan Share Price Today: Stock Falls 4% Despite 25% Q2 Revenue Growth; Nomura Retains Buy - India Infoline", "Titan", "TITAN", "earnings"),
        ("Titan stock crashes over 4% as Q2 jewellery growth misses some estimates; brokerages retain bullish calls - Moneycontrol.com", "Titan", "TITAN", "earnings"),
        ("SBI Q2 Results: Core income grows nearly 15%, asset quality stable; Stock cools from highs - CNBC TV18 - LinkedIn", "State Bank of India", "SBIN", "earnings"),
    ]
    for title, company, ticker, expected in fixtures:
        result = event_type(title, company=company, ticker=ticker)
        assert result == expected, f"Title: {title!r}\n  expected={expected!r}, got={result!r}"


def test_risk_flags_and_contradictions(db):
    rng = np.random.default_rng(1)
    c = 100 * np.exp(np.cumsum(rng.normal(-0.002, 0.04, 400)))
    df = make_ohlcv(400)
    df["close"] = c; df["open"] = c; df["high"] = c * 1.01; df["low"] = c * 0.99
    c1 = ctx_for(db, market=FakeProvider(df=df, financials={**FIN, "annual": [
        {"year": 2025, "revenue": 90.0, "operating_income": 5.0, "net_income": -3.0, "total_debt": 200.0, "total_equity": 80.0},
        {"year": 2024, "revenue": 100.0, "operating_income": 18.0, "net_income": 13.0, "total_debt": 25.0, "total_equity": 70.0}]}))
    fund, tech = FundamentalAgent().run(c1), TechnicalAgent().run(c1)
    r = RiskAgent().run(c1, {"fundamental": fund, "technical": tech})
    assert r.status == AgentStatus.success
    assert_reproducible(r)
    assert any("Volatility" in x for x in r.data["risks"])
    assert any("net loss" in x for x in r.data["risks"]) and any("Leverage" in x for x in r.data["risks"])
    assert "News analysis unavailable" in r.data["stale_or_missing"]
    # every interpretation claim points at existing claim ids
    ids = {x.claim_id for x in r.claims} | {x.claim_id for x in fund.claims}
    for cl in r.claims:
        if cl.type == ClaimType.INTERPRETATION:
            assert set(cl.evidence.supports) <= ids


def test_contradiction_rules():
    def res(agent, signal, **data):
        return AgentResult(agent=agent, status=AgentStatus.success, data={"signal": signal, **data})
    up = {"fundamental": res("fundamental", "bearish", metrics={"net_margin": 0.05, "net_margin_prev": 0.10}),
          "technical": res("technical", "bullish"), "news": res("news", "neutral")}
    found = detect_contradictions(up)
    assert {(c.agent_a, c.agent_b, c.severity) for c in found} == {
        ("fundamental", "technical", "high"), ("technical", "fundamental", "medium")}
    assert detect_contradictions({"technical": res("technical", "bullish")}) == []


def test_numbers_grounding_guard():
    facts = {"ROE": "18.8%", "P/E": "53.17"}
    assert numbers_grounded("ROE is 18.8% and P/E is 53.17.", facts)
    assert not numbers_grounded("ROE is 18.8% and growth will reach 25%.", facts)


def test_evaluate_fundamental_criteria():
    m = {
        "revenue_growth": 0.08,
        "net_margin": 0.15,
        "net_margin_prev": 0.12,
        "debt_to_equity": 0.25,
        "roe": 0.22,
    }
    # Non-financial company
    crit = evaluate_fundamental_criteria(m, sector="Technology")
    assert len(crit) == 5
    by_key = {c["key"]: c for c in crit}
    assert by_key["revenue_growth"]["status"] == "met"
    assert by_key["net_margin_improved"]["status"] == "met"
    assert by_key["net_margin_positive"]["status"] == "met"
    assert by_key["debt_to_equity"]["status"] == "met"
    assert by_key["roe"]["status"] == "met"
    assert "operating_margin" not in by_key

    # Financial services company (banks/NBFCs)
    bank_crit = evaluate_fundamental_criteria(m, sector="Financial Services")
    assert len(bank_crit) == 5
    bank_by_key = {c["key"]: c for c in bank_crit}
    assert bank_by_key["debt_to_equity"]["status"] == "n/a"
    assert bank_by_key["debt_to_equity"]["value"] is None
    assert "N/A" in bank_by_key["debt_to_equity"]["label"]
    assert bank_by_key["revenue_growth"]["status"] == "met"
    assert bank_by_key["roe"]["status"] == "met"
    assert "operating_margin" not in bank_by_key


def test_fundamental_criteria_and_score_consistency():
    from app.agents.fundamental import FUNDAMENTAL_RULES, Signal

    test_cases = [
        # All strong
        ({
            "revenue_growth": 0.10,
            "net_margin": 0.18,
            "net_margin_prev": 0.12,
            "debt_to_equity": 0.20,
            "roe": 0.25,
        }, "Technology", Signal.bullish),
        # Moderate growth (between 0% and 5% -> not_met, score 0)
        ({
            "revenue_growth": 0.03,
            "net_margin": 0.18,
            "net_margin_prev": 0.12,
            "debt_to_equity": 0.20,
            "roe": 0.25,
        }, "Technology", Signal.bullish),
        # Ambiguous boundary: debt_to_equity exactly 0.5 -> not_met (requires < 0.5), score delta 0
        ({
            "revenue_growth": 0.06,
            "net_margin": 0.15,
            "net_margin_prev": 0.10,
            "debt_to_equity": 0.50,
            "roe": 0.16,
        }, "Technology", Signal.bullish),
        # Severe underperformance
        ({
            "revenue_growth": -0.05,
            "net_margin": -0.04,
            "net_margin_prev": 0.02,
            "debt_to_equity": 2.10,
            "roe": 0.04,
        }, "Technology", Signal.bearish),
        # Financial services with high debt (ignored)
        ({
            "revenue_growth": 0.08,
            "net_margin": 0.12,
            "net_margin_prev": 0.10,
            "debt_to_equity": 8.5,
            "roe": 0.18,
        }, "Financial Services", Signal.bullish),
        # Missing values (n/a)
        ({
            "revenue_growth": None,
            "net_margin": None,
            "net_margin_prev": None,
            "debt_to_equity": None,
            "roe": None,
        }, "Technology", Signal.neutral),
    ]

    for metrics, sector, expected_signal in test_cases:
        criteria = evaluate_fundamental_criteria(metrics, sector)
        signal = score_fundamentals(metrics, sector)
        assert signal == expected_signal

        # Verify criterion is 'met' iff its rule contributes exactly +1
        crit_map = {c["key"]: c for c in criteria}
        total_score = 0
        for key, eval_fn in FUNDAMENTAL_RULES:
            delta, status, value, label = eval_fn(metrics, sector)
            total_score += delta
            c = crit_map[key]
            assert c["status"] == status
            assert c["label"] == label
            assert c["value"] == value

            if key == "net_margin_positive":
                # Net margin non-negative never adds a point (+0), but is met if nm >= 0
                if delta == 0:
                    assert c["status"] == ("met" if value is not None else "n/a")
                elif delta == -1:
                    assert c["status"] == "not_met"
            else:
                if delta == 1:
                    assert c["status"] == "met", f"{key} contributed +1 but status was {c['status']}"
                elif delta == 0:
                    assert c["status"] in ("not_met", "n/a"), f"{key} contributed 0 but status was {c['status']}"
                elif delta == -1:
                    assert c["status"] == "not_met", f"{key} contributed -1 but status was {c['status']}"

        # Expected signal calculation from total score
        expected_from_score = Signal.bullish if total_score >= 2 else Signal.bearish if total_score <= -2 else Signal.neutral
        assert signal == expected_from_score


def test_fundamental_score_exact_baseline_parity():
    """Verify that score_fundamentals reproduces the original baseline calculation with zero drift."""
    from app.agents.fundamental import score_fundamentals, Signal

    def original_baseline(m: dict, sector: str | None = None) -> Signal:
        score = 0
        g, nm, nmp, de, roe = (m.get(k) for k in ("revenue_growth", "net_margin", "net_margin_prev", "debt_to_equity", "roe"))
        if g is not None:
            score += 1 if g > 0.05 else -1 if g < 0 else 0
        if nm is not None and nmp is not None:
            score += 1 if nm > nmp else -1 if nm < nmp else 0
        if nm is not None and nm < 0:
            score -= 1
        financial_services = isinstance(sector, str) and sector.strip().casefold() == "financial services"
        if de is not None and not financial_services:
            score += 1 if de < 0.5 else -1 if de > 1.5 else 0
        if roe is not None:
            score += 1 if roe > 0.15 else -1 if roe < 0.08 else 0
        return Signal.bullish if score >= 2 else Signal.bearish if score <= -2 else Signal.neutral

    test_dicts = [
        {"revenue_growth": 0.10, "net_margin": 0.15, "net_margin_prev": 0.12, "debt_to_equity": 0.3, "roe": 0.18},
        {"revenue_growth": 0.02, "net_margin": 0.15, "net_margin_prev": 0.12, "debt_to_equity": 0.3, "roe": 0.18},
        {"revenue_growth": -0.05, "net_margin": -0.02, "net_margin_prev": 0.05, "debt_to_equity": 2.0, "roe": 0.05},
        {"revenue_growth": 0.08, "net_margin": -0.01, "net_margin_prev": -0.05, "debt_to_equity": 0.4, "roe": 0.16},
        {"revenue_growth": 0.08, "net_margin": 0.05, "net_margin_prev": 0.08, "debt_to_equity": 0.4, "roe": 0.16},
        {"revenue_growth": None, "net_margin": 0.05, "net_margin_prev": None, "debt_to_equity": None, "roe": None},
        {"revenue_growth": 0.05, "net_margin": 0.0, "net_margin_prev": 0.0, "debt_to_equity": 0.5, "roe": 0.15},
    ]

    for d in test_dicts:
        for s in ("Technology", "Financial Services", None):
            assert score_fundamentals(d, s) == original_baseline(d, s)


def test_m3_stage3_extended_metrics_history_consistency_and_four_part_summary(db):
    from datetime import date
    from app.agents.fundamental import _check_fundamental_consistency

    fin = {
        "profile": {"longName": "Tech Corp", "sector": "Technology", "sharesOutstanding": 10.0},
        "annual": [
            {"year": 2025, "revenue": 200.0, "gross_profit": 100.0, "ebit": 50.0, "operating_income": 50.0,
             "interest_expense": -5.0, "net_income": 40.0, "total_assets": 400.0, "total_liabilities": 200.0,
             "current_assets": 150.0, "current_liabilities": 75.0, "total_debt": 80.0, "total_equity": 200.0,
             "cash": 30.0, "operating_cash_flow": 60.0, "capital_expenditure": -10.0, "free_cash_flow": 50.0},
            {"year": 2024, "revenue": 150.0, "gross_profit": 70.0, "ebit": 35.0, "operating_income": 35.0,
             "interest_expense": -5.0, "net_income": 21.0, "total_assets": 360.0, "total_liabilities": 180.0,
             "current_assets": 120.0, "current_liabilities": 60.0, "total_debt": 70.0, "total_equity": 180.0,
             "cash": 20.0, "operating_cash_flow": 30.0, "capital_expenditure": -8.0, "free_cash_flow": 22.0},
            {"year": 2023, "revenue": 120.0, "gross_profit": 55.0, "ebit": 25.0, "operating_income": 25.0,
             "interest_expense": -4.0, "net_income": 12.0, "total_assets": 320.0, "total_liabilities": 160.0,
             "current_assets": 100.0, "current_liabilities": 50.0, "total_debt": 60.0, "total_equity": 160.0,
             "cash": 15.0, "operating_cash_flow": 18.0, "capital_expenditure": -6.0, "free_cash_flow": 12.0},
        ],
    }
    res = FundamentalAgent().run(ctx_for(db, market=FakeProvider(df=make_ohlcv(120), financials=fin)))
    assert res.status == AgentStatus.success
    d = res.data
    assert set(d["sections_summary"]) == {"Growth", "Profitability", "Leverage and stability", "Valuation"}
    assert "not TTM" in d["valuation_basis"]
    assert d["best_net_margin_year"] == 2025
    assert d["worst_net_margin_year"] == 2023
    assert len(d["historical_rows"]) == 3
    assert d["metrics"]["roa"] is not None and d["metrics"]["ps"] is not None

    bad_annual = [
        {"year": 2022, "revenue": -10.0, "net_income": 5.0, "total_assets": 100.0,
         "total_liabilities": 40.0, "total_equity": 40.0, "total_debt": 120.0},
        {"year": 2022, "revenue": 100.0, "net_income": 150.0, "total_assets": 100.0,
         "total_liabilities": 50.0, "total_equity": 50.0, "total_debt": 10.0},
    ]
    issues = _check_fundamental_consistency(bad_annual, date(2026, 11, 25))
    assert any("Duplicate fiscal year" in i for i in issues)
    assert any("negative revenue" in i for i in issues)
    assert any("exceeds +/-100%" in i for i in issues)
    assert any("balance sheet identity" in i for i in issues)
    assert any("total debt exceeds total assets" in i for i in issues)
    assert any("more than 18 months old" in i for i in issues)


def test_m4_technical_conditions_four_part_summary_and_replay_parity(db):
    from datetime import date
    from app.agents.technical import TechnicalAgent

    df = make_ohlcv(260, end="2026-10-30")
    as_of = date(2026, 9, 15)
    replay_res = TechnicalAgent().run(ctx_for(db, market=FakeProvider(df=df), as_of=as_of))
    assert replay_res.status == AgentStatus.success
    d = replay_res.data
    assert d["trend_label"] in ("Upward", "Mixed", "Downward")
    assert set(d["sections_summary"]) == {"Trend", "Momentum", "Volatility", "Conditions"}
    assert len(d["condition_results"]) == 12
    assert d["disclaimer"] == "Technical indicators describe historical market conditions and are not predictions."
    assert len(d["chart"]["rolling_vol20"]) == len(d["chart"]["close"])

    # Replay parity: indicators computed with as_of equal indicators computed on truncated df
    truncated = df[df["date"] <= pd.Timestamp(as_of)].copy()
    direct_res = TechnicalAgent().run(ctx_for(db, market=FakeProvider(df=truncated)))
    for k in ("sma20", "ema20", "sma50", "ema50", "rsi14", "macd", "volatility"):
        if direct_res.data["indicators"][k] is None:
            assert d["indicators"][k] is None
        else:
            assert d["indicators"][k] == pytest.approx(direct_res.data["indicators"][k])

