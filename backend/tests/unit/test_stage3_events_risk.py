from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from sqlalchemy import select

from app.agents.base import AgentContext
from app.agents.contradictions import detect_contradictions
from app.agents.news import NewsAgent, event_type
from app.agents.risk import RiskAgent
from app.models import ResearchTask, SourceDocument, User
from app.schemas.agents import AgentResult, AgentStatus, Signal
from app.services.llm import TemplateLLM
from app.services.market_data import ProviderError
from app.services.news import Article
from app.services.sec_edgar import SecEdgarProvider
from tests.fakes import FIN, FakeNews, FakeProvider, article, make_ohlcv

NOW = datetime(2026, 11, 2, 12, tzinfo=timezone.utc)


class _FakeFilings:
    def __init__(self, articles=None, fail=False):
        self.articles = articles or []
        self.fail = fail

    def fetch_filings(self, ticker: str, limit: int = 5):
        if self.fail:
            raise ProviderError("SEC EDGAR rate limited")
        return self.articles[:limit]


def test_sec_edgar_provider_normalization_and_error(monkeypatch):
    import app.services.sec_edgar as se

    se._TICKER_MAP_CACHE = None

    def fake_get(url, headers=None, timeout=15.0):
        if "company_tickers.json" in url:
            return SimpleNamespace(
                raise_for_status=lambda: None,
                json=lambda: {"0": {"ticker": "AAPL", "cik_str": 320193}},
            )
        return SimpleNamespace(
            raise_for_status=lambda: None,
            json=lambda: {
                "filings": {
                    "recent": {
                        "form": ["10-K", "4", "8-K"],
                        "filingDate": ["2026-10-25", "2026-10-24", "2026-10-20"],
                        "accessionNumber": ["0000320193-26-000010", "0000320193-26-000009", "0000320193-26-000008"],
                        "primaryDocument": ["aapl-2026.htm", "doc4.xml", "aapl-8k.htm"],
                        "primaryDocDescription": ["Annual Report", "Form 4", "Current Report"],
                    }
                }
            },
        )

    monkeypatch.setattr("app.services.sec_edgar.httpx.get", fake_get)
    provider = SecEdgarProvider()
    filings = provider.fetch_filings("AAPL", limit=5)
    assert len(filings) == 2  # Form 4 filtered out; 10-K and 8-K kept
    assert filings[0].publisher == "SEC EDGAR"
    assert "10-K" in filings[0].title
    assert "sec.gov/Archives/edgar/data/320193/" in filings[0].url

    # Error path raises ProviderError cleanly
    def fail_get(*args, **kwargs):
        import httpx
        raise httpx.ConnectError("network down")

    monkeypatch.setattr("app.services.sec_edgar.httpx.get", fail_get)
    with pytest.raises(ProviderError):
        provider.fetch_filings("AAPL")


def test_news_agent_official_vs_secondary_leadership_and_failure_tolerance(db):
    user = User(email="s3@test.com", password_hash="x")
    db.add(user)
    db.commit()
    task = ResearchTask(user_id=user.user_id, ticker="AAPL", market="NASDAQ")
    db.add(task)
    db.commit()

    official = Article(
        title="SEC 8-K Filing: CFO Appointment (AAPL)",
        url="https://www.sec.gov/Archives/edgar/data/320193/8k.htm",
        published_at=NOW - timedelta(days=2),
        snippet="Official SEC 8-K filing",
        publisher="SEC EDGAR",
    )
    sec_news = [
        article("AAPL quarterly revenue beats estimates", 1, url="https://news.test/1", now=NOW),
        article("AAPL quarterly revenue beats estimates!", 1, url="https://news.test/2", now=NOW),
    ]
    res = NewsAgent().run(
        AgentContext(
            db=db,
            market=FakeProvider(),
            news=FakeNews(sec_news),
            llm=TemplateLLM(),
            ticker="AAPL",
            market_code="NASDAQ",
            task_id=task.task_id,
            now=NOW,
            filings=_FakeFilings([official]),
        )
    )
    assert res.status == AgentStatus.success
    assert res.data["items"][0]["source_tier"] == "official"
    assert res.data["items"][0]["confidence"] == 0.95
    assert event_type(official.title, "Apple Inc.", "AAPL") == "leadership"
    assert len(res.data["event_timeline"]) >= 2
    assert len(res.data["narrative_clusters"]) == 1

    docs = list(db.scalars(select(SourceDocument).where(SourceDocument.task_id == task.task_id)))
    assert any(d.source_type == "announcement" for d in docs)

    # SEC EDGAR failure must not fail secondary news
    res_degraded = NewsAgent().run(
        AgentContext(
            db=db,
            market=FakeProvider(),
            news=FakeNews([article("AAPL launches new product", 1, now=NOW)]),
            llm=TemplateLLM(),
            ticker="AAPL",
            market_code="NASDAQ",
            now=NOW,
            filings=_FakeFilings(fail=True),
        )
    )
    assert res_degraded.status == AgentStatus.success
    assert any("SEC EDGAR" in l for l in res_degraded.limitations)

    # Non-US market discloses unsupported official announcement feed
    res_nse = NewsAgent().run(
        AgentContext(
            db=db,
            market=FakeProvider(),
            news=FakeNews([article("TCS reports steady quarter", 1, now=NOW)]),
            llm=TemplateLLM(),
            ticker="TCS",
            market_code="NSE",
            now=NOW,
        )
    )
    assert any("Official exchange announcement feed is not integrated for NSE" in l for l in res_nse.limitations)


def test_hidden_risk_intelligence_and_disagreement_analysis(db):
    fund_bad = AgentResult(
        agent="fundamental",
        status=AgentStatus.success,
        data={
            "signal": "bearish",
            "sector": "Technology",
            "fiscal_year": 2025,
            "metrics": {"net_margin": 0.05, "net_margin_prev": 0.12, "revenue_growth": -0.04, "debt_to_equity": 1.8},
            "health_signals": [
                {
                    "category": "cash_flow_divergence",
                    "description": "FY2025 cash conversion is 0.33x",
                    "reporting_period": "FY2025",
                    "supporting_claim_ids": ["fundamental-5"],
                },
                {
                    "category": "margin_deterioration",
                    "description": "Net margin fell 7pp",
                    "reporting_period": "FY2024-FY2025",
                    "supporting_claim_ids": ["fundamental-6"],
                },
                {
                    "category": "debt_liquidity_warning",
                    "description": "Debt rose while coverage < 3.0x",
                    "reporting_period": "FY2025",
                    "supporting_claim_ids": ["fundamental-7", "fundamental-8"],
                },
            ],
            "claim_ids": {"summary": "fundamental-1", "net_margin": "fundamental-6", "debt_to_equity": "fundamental-7", "revenue_growth": "fundamental-2"},
        },
    )
    tech_bull = AgentResult(
        agent="technical",
        status=AgentStatus.success,
        data={
            "signal": "bullish",
            "market_behaviour": {"volatility_regime": {"regime": "high"}},
            "claim_ids": {"summary": "technical-1", "sma50": "technical-4", "rsi14": "technical-7"},
        },
    )
    news_bear = AgentResult(
        agent="news",
        status=AgentStatus.success,
        data={"signal": "bearish", "claim_ids": {"summary": "news-1"}},
    )
    upstream = {"fundamental": fund_bad, "technical": tech_bull, "news": news_bear}
    contradictions = detect_contradictions(upstream)
    assert len(contradictions) >= 2
    assert all(c.resolution_needed for c in contradictions)
    assert any(c.disagreement_type == "temporal" for c in contradictions)

    risk_res = RiskAgent().run(
        AgentContext(db=db, market=FakeProvider(df=make_ohlcv(120), financials=FIN), news=FakeNews(), llm=TemplateLLM(), ticker="TCS", now=NOW),
        upstream,
    )
    assert risk_res.status == AgentStatus.success
    assert risk_res.data["drawdown_detail"] is not None
    hr_cats = {h["category"] for h in risk_res.data["hidden_risks"]}
    assert {"cash_flow_margin_deterioration", "leverage_coverage_stress", "momentum_vs_fundamental_health"} <= hr_cats


def test_labelled_contradiction_precision_and_recall():
    """Evaluate contradiction detector precision/recall on n=8 labelled scenarios (4 positive, 4 clean)."""
    labelled_cases = [
        # 4 positive conflict cases
        (
            {
                "fundamental": AgentResult(agent="fundamental", status=AgentStatus.success, data={"signal": "bearish", "metrics": {}}),
                "technical": AgentResult(agent="technical", status=AgentStatus.success, data={"signal": "bullish"}),
            },
            True,
        ),
        (
            {
                "fundamental": AgentResult(agent="fundamental", status=AgentStatus.success, data={"signal": "neutral", "metrics": {"net_margin": 0.08, "net_margin_prev": 0.14}}),
                "technical": AgentResult(agent="technical", status=AgentStatus.success, data={"signal": "bullish"}),
            },
            True,
        ),
        (
            {
                "fundamental": AgentResult(agent="fundamental", status=AgentStatus.success, data={"signal": "neutral", "metrics": {"revenue_growth": -0.05}}),
                "news": AgentResult(agent="news", status=AgentStatus.success, data={"signal": "bullish"}),
            },
            True,
        ),
        (
            {
                "fundamental": AgentResult(agent="fundamental", status=AgentStatus.success, data={"signal": "neutral", "metrics": {}, "health_signals": [{"category": "cash_flow_divergence", "supporting_claim_ids": ["f-1"]}]}),
                "technical": AgentResult(agent="technical", status=AgentStatus.success, data={"signal": "bullish"}),
            },
            True,
        ),
        # 4 clean non-conflict cases
        (
            {
                "fundamental": AgentResult(agent="fundamental", status=AgentStatus.success, data={"signal": "bullish", "metrics": {"net_margin": 0.15, "net_margin_prev": 0.12, "revenue_growth": 0.10}}),
                "technical": AgentResult(agent="technical", status=AgentStatus.success, data={"signal": "bullish"}),
                "news": AgentResult(agent="news", status=AgentStatus.success, data={"signal": "bullish"}),
            },
            False,
        ),
        (
            {
                "fundamental": AgentResult(agent="fundamental", status=AgentStatus.success, data={"signal": "neutral", "metrics": {}}),
                "technical": AgentResult(agent="technical", status=AgentStatus.success, data={"signal": "neutral"}),
            },
            False,
        ),
        (
            {
                "fundamental": AgentResult(agent="fundamental", status=AgentStatus.unavailable),
                "technical": AgentResult(agent="technical", status=AgentStatus.success, data={"signal": "bullish"}),
            },
            False,
        ),
        (
            {
                "fundamental": AgentResult(agent="fundamental", status=AgentStatus.success, data={"signal": "bearish", "metrics": {"revenue_growth": -0.10}}),
                "technical": AgentResult(agent="technical", status=AgentStatus.success, data={"signal": "bearish"}),
                "news": AgentResult(agent="news", status=AgentStatus.unavailable),
            },
            False,
        ),
    ]
    tp = fp = fn = 0
    for up, expected_conflict in labelled_cases:
        predicted = len(detect_contradictions(up)) > 0
        if predicted and expected_conflict:
            tp += 1
        elif predicted and not expected_conflict:
            fp += 1
        elif not predicted and expected_conflict:
            fn += 1
    precision = tp / (tp + fp) if (tp + fp) else 0.0
    recall = tp / (tp + fn) if (tp + fn) else 0.0
    assert precision == 1.0
    assert recall == 1.0

