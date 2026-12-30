"""Unit tests for the evaluation_service compute_evaluation_metrics function.

Covers:
- Correct calculation_accuracy_pct from synthetic agent outputs
- Citation coverage and correctness scoring
- Agent completion rate (all complete, partial, none complete)
- Error recovery classification
- Report completeness across required sections
- Edge cases: empty inputs, zero agents, mismatched data
"""

import math
import pytest

from app.services.evaluation_service import compute_evaluation_metrics


# ---------------------------------------------------------------------------
# Shared fixtures / helpers
# ---------------------------------------------------------------------------

def _make_fund_output(status: str = "completed", margin: float = 0.25) -> dict:
    """Minimal fundamental agent output with valid profit-margin cross-check."""
    revenue = 1_000_000.0
    net_income = round(revenue * margin, 2)
    return {
        "agent_name": "Fundamental Analysis",
        "status": status,
        "execution_mode": "REAL_LLM",
        "generation_mode": "llm",
        "llm_model": "meta-llama/llama-4-scout-17b-16e-instruct",
        "financial_metrics": {
            "revenue": revenue,
            "net_income": net_income,
            "profit_margin": margin,
            "pe_ratio": 20.0,
            "pb_ratio": 4.0,
            "roe": 0.20,
        },
        "missing_data": [],
    }


def _make_tech_output(
    status: str = "completed",
    macd: float = 1.5,
    macd_sig: float = 1.2,
    macd_hist: float = 0.3,
    vol_pct: float = 22.0,
    mdd_pct: float = 12.0,
) -> dict:
    return {
        "agent_name": "Technical Analysis",
        "status": status,
        "execution_mode": "REAL_LLM",
        "generation_mode": "llm",
        "llm_model": "meta-llama/llama-4-scout-17b-16e-instruct",
        "indicator_values": {
            "macd": macd,
            "macd_signal": macd_sig,
            "macd_histogram": macd_hist,
            "historical_volatility_pct": vol_pct,
            "max_drawdown_pct": mdd_pct,
        },
    }


def _make_news_output(
    status: str = "completed",
    pos: int = 2,
    neg: int = 1,
    neu: int = 1,
    sent_score: float = 25.0,
) -> dict:
    return {
        "agent_name": "News Analysis",
        "status": status,
        "execution_mode": "REAL_LLM",
        "generation_mode": "llm",
        "llm_model": "meta-llama/llama-4-scout-17b-16e-instruct",
        "positive_news": [{"title": f"pos_{i}"} for i in range(pos)],
        "negative_news": [{"title": f"neg_{i}"} for i in range(neg)],
        "neutral_news": [{"title": f"neu_{i}"} for i in range(neu)],
        "sentiment_score": sent_score,
    }


def _make_risk_output(
    status: str = "completed",
    risk_score: float = 42.0,
    factors: list[dict] | None = None,
) -> dict:
    if factors is None:
        # Contributions that sum to 42 (bounded the same)
        factors = [
            {"category": "Historical Volatility", "severity": "medium", "score_contribution": 15.0},
            {"category": "Drawdown Risk", "severity": "medium", "score_contribution": 12.0},
            {"category": "Financial Leverage", "severity": "low", "score_contribution": 3.0},
            {"category": "Profitability", "severity": "low", "score_contribution": 3.0},
            {"category": "Liquidity", "severity": "low", "score_contribution": 2.0},
            {"category": "News Sentiment", "severity": "low", "score_contribution": 2.0},
            {"category": "Data Reliability", "severity": "medium", "score_contribution": 2.5},
            {"category": "Sector Exposure", "severity": "medium", "score_contribution": 2.5},
        ]
    return {
        "agent_name": "Risk Analysis",
        "status": status,
        "execution_mode": "REAL_LLM",
        "generation_mode": "llm",
        "llm_model": "meta-llama/llama-4-scout-17b-16e-instruct",
        "risk_score": risk_score,
        "risk_factors": factors,
    }


def _make_all_sources(news_count: int = 4) -> list[dict]:
    sources = [
        {
            "source_type": "financials",
            "title": "AAPL Financial Statements",
            "source_url": "https://finance.yahoo.com/quote/AAPL/financials",
            "retrieved_at": "2026-12-10T10:00:00+00:00",
            "content_hash": "abc123",
        },
        {
            "source_type": "market_data",
            "title": "AAPL Quote & Profile",
            "source_url": "https://finance.yahoo.com/quote/AAPL",
            "retrieved_at": "2026-12-10T10:00:00+00:00",
            "content_hash": "def456",
        },
    ]
    for i in range(news_count):
        sources.append(
            {
                "source_type": "news",
                "title": f"News Article {i}",
                "source_url": f"https://news.example.com/article-{i}",
                "retrieved_at": "2026-12-10T10:00:00+00:00",
                "content_hash": f"hash{i}",
            }
        )
    return sources


def _make_complete_report_content() -> dict:
    """Return a report_content dict that satisfies all 14 required section checks."""
    return {
        "executive_summary": "Strong fundamentals with moderate technical momentum.",
        "company_overview": "Apple Inc. is a multinational technology company.",
        "fundamental_analysis": {"outlook": "constructive"},
        "technical_analysis": {"trend": "bullish"},
        "news_and_sentiment_analysis": {"sentiment": "positive"},
        "risk_assessment": {"overall_risk": "medium"},
        "conflicting_evidence": [],
        "bullish_factors": ["Strong revenue growth"],
        "bearish_factors": ["High valuation"],
        "missing_information": [],
        "data_source_references": [{"title": "yfinance"}],
        "research_timestamp": "2026-12-10T10:00:00+00:00",
        "overall_research_conclusion": "BUY with moderate risk",
        "disclaimer": "This is not financial advice.",
        "generation_mode": "llm",
    }


# ---------------------------------------------------------------------------
# Test: calculation accuracy
# ---------------------------------------------------------------------------

class TestCalculationAccuracy:
    """Verify cross-check logic for profit margin, MACD histogram, and risk score sum."""

    def test_all_checks_pass_gives_100_pct(self):
        agents = {
            "fundamental": _make_fund_output(margin=0.25),
            "technical": _make_tech_output(macd=1.5, macd_sig=1.2, macd_hist=0.3),
            "news": _make_news_output(),
            "risk": _make_risk_output(risk_score=42.0),
        }
        # Risk factors sum to 42.0 exactly (see _make_risk_output)
        metrics = compute_evaluation_metrics(
            agent_outputs=agents,
            report_content=_make_complete_report_content(),
            sources=_make_all_sources(),
        )
        assert metrics["calculation_accuracy_pct"] == 100.0
        assert "3/3" in metrics["calculation_checks"]

    def test_mismatched_profit_margin_reduces_accuracy(self):
        """Force a profit margin inconsistency and confirm accuracy drops below 100."""
        fund = _make_fund_output(margin=0.25)
        # Inject a deliberately wrong stored margin value
        fund["financial_metrics"]["profit_margin"] = 0.99
        agents = {
            "fundamental": fund,
            "technical": _make_tech_output(),
            "news": _make_news_output(),
            "risk": _make_risk_output(),
        }
        metrics = compute_evaluation_metrics(
            agent_outputs=agents,
            report_content=_make_complete_report_content(),
            sources=_make_all_sources(),
        )
        # Only the profit-margin check fails; the other two pass → 2/3 ≈ 66.67%
        assert metrics["calculation_accuracy_pct"] < 100.0
        assert "2/3" in metrics["calculation_checks"]

    def test_missing_financial_data_still_runs_other_checks(self):
        """When fundamental metrics are absent, only tech/risk checks are attempted."""
        agents = {
            "fundamental": {"status": "failed", "financial_metrics": {}},
            "technical": _make_tech_output(macd=1.5, macd_sig=1.2, macd_hist=0.3),
            "news": _make_news_output(),
            "risk": _make_risk_output(risk_score=42.0),
        }
        metrics = compute_evaluation_metrics(
            agent_outputs=agents,
            report_content={},
            sources=[],
        )
        # 2 checks attempted (tech MACD + risk score sum), both should pass
        assert metrics["calculation_accuracy_pct"] == 100.0
        assert "2/2" in metrics["calculation_checks"]

    def test_no_checkable_data_returns_100_pct_default(self):
        """With no cross-checkable data at all, accuracy defaults to 100% (no failed checks)."""
        metrics = compute_evaluation_metrics(
            agent_outputs={},
            report_content={},
            sources=[],
        )
        assert metrics["calculation_accuracy_pct"] == 100.0
        assert metrics["calculation_checks"] == "N/A"


# ---------------------------------------------------------------------------
# Test: citation coverage & correctness
# ---------------------------------------------------------------------------

class TestCitationMetrics:
    def test_full_coverage_when_all_sources_present(self):
        agents = {
            "fundamental": _make_fund_output(),
            "technical": _make_tech_output(),
            "news": _make_news_output(pos=2, neg=1, neu=1),
            "risk": _make_risk_output(),
        }
        # 4 news items + 1 financials + 1 market_data source
        sources = _make_all_sources(news_count=4)
        metrics = compute_evaluation_metrics(
            agent_outputs=agents,
            report_content=_make_complete_report_content(),
            sources=sources,
        )
        assert metrics["citation_coverage_pct"] == 100.0

    def test_zero_sources_gives_zero_correctness(self):
        metrics = compute_evaluation_metrics(
            agent_outputs={
                "fundamental": _make_fund_output(),
                "technical": _make_tech_output(),
                "news": _make_news_output(),
                "risk": _make_risk_output(),
            },
            report_content=_make_complete_report_content(),
            sources=[],
        )
        assert metrics["citation_correctness_pct"] == 0.0

    def test_citation_correctness_requires_url_title_ts_hash(self):
        """Sources missing required fields (url, title, timestamp, hash) score 0 correctness."""
        bad_sources = [
            {"source_type": "financials", "title": "X", "source_url": None, "retrieved_at": "ts", "content_hash": "h"},
            {"source_type": "market_data", "title": "", "source_url": "https://ok.com", "retrieved_at": "ts", "content_hash": "h"},
        ]
        metrics = compute_evaluation_metrics(
            agent_outputs={},
            report_content={},
            sources=bad_sources,
        )
        assert metrics["citation_correctness_pct"] == 0.0

    def test_citation_correctness_full_valid_sources(self):
        good_sources = _make_all_sources(news_count=2)
        metrics = compute_evaluation_metrics(
            agent_outputs={},
            report_content={},
            sources=good_sources,
        )
        assert metrics["citation_correctness_pct"] == 100.0


# ---------------------------------------------------------------------------
# Test: agent completion rate
# ---------------------------------------------------------------------------

class TestAgentCompletionRate:
    def test_all_four_agents_completed(self):
        agents = {
            "fundamental": _make_fund_output("completed"),
            "technical": _make_tech_output("completed"),
            "news": _make_news_output("completed"),
            "risk": _make_risk_output("completed"),
        }
        metrics = compute_evaluation_metrics(
            agent_outputs=agents,
            report_content={},
            sources=[],
        )
        assert metrics["agent_completion_rate_pct"] == 100.0

    def test_zero_agents_completed(self):
        agents = {
            "fundamental": {"status": "failed"},
            "technical": {"status": "failed"},
            "news": {"status": "unavailable"},
            "risk": {"status": "failed"},
        }
        metrics = compute_evaluation_metrics(
            agent_outputs=agents,
            report_content={},
            sources=[],
        )
        assert metrics["agent_completion_rate_pct"] == 0.0

    def test_partial_completion_gives_fractional_rate(self):
        """2 of 4 agents complete → 50%."""
        agents = {
            "fundamental": _make_fund_output("completed"),
            "technical": {"status": "failed"},
            "news": _make_news_output("completed"),
            "risk": {"status": "failed"},
        }
        metrics = compute_evaluation_metrics(
            agent_outputs=agents,
            report_content={},
            sources=[],
        )
        assert math.isclose(metrics["agent_completion_rate_pct"], 50.0)

    def test_three_of_four_agents_completed(self):
        agents = {
            "fundamental": _make_fund_output("completed"),
            "technical": _make_tech_output("completed"),
            "news": {"status": "unavailable"},
            "risk": _make_risk_output("completed"),
        }
        metrics = compute_evaluation_metrics(
            agent_outputs=agents,
            report_content={},
            sources=[],
        )
        assert math.isclose(metrics["agent_completion_rate_pct"], 75.0)

    def test_empty_agent_outputs_gives_zero(self):
        metrics = compute_evaluation_metrics(
            agent_outputs={},
            report_content={},
            sources=[],
        )
        assert metrics["agent_completion_rate_pct"] == 0.0


# ---------------------------------------------------------------------------
# Test: error recovery classification
# ---------------------------------------------------------------------------

class TestErrorRecovery:
    def test_clean_execution_when_all_complete_no_retries_no_warnings(self):
        agents = {k: {"status": "completed", "generation_mode": "llm"} for k in
                  ["fundamental", "technical", "news", "risk"]}
        metrics = compute_evaluation_metrics(
            agent_outputs=agents,
            report_content={},
            sources=[],
            retry_counts={},
            workflow_warnings=[],
        )
        assert metrics["error_recovery"] == "clean_execution"

    def test_recovered_gracefully_when_retries_occurred(self):
        agents = {
            "fundamental": _make_fund_output("completed"),
            "technical": _make_tech_output("completed"),
            "news": _make_news_output("completed"),
            "risk": _make_risk_output("completed"),
        }
        metrics = compute_evaluation_metrics(
            agent_outputs=agents,
            report_content={},
            sources=[],
            retry_counts={"fundamental_agent": 1, "news_retrieval": 2},
            workflow_warnings=[],
        )
        assert "recovered_gracefully" in metrics["error_recovery"]
        assert "retries=3" in metrics["error_recovery"]

    def test_failed_when_no_agents_completed(self):
        agents = {k: {"status": "failed"} for k in ["fundamental", "technical", "news", "risk"]}
        metrics = compute_evaluation_metrics(
            agent_outputs=agents,
            report_content={},
            sources=[],
            retry_counts={},
            workflow_warnings=[],
        )
        assert metrics["error_recovery"] == "failed"


# ---------------------------------------------------------------------------
# Test: report completeness
# ---------------------------------------------------------------------------

class TestReportCompleteness:
    def test_all_sections_present_gives_100_pct(self):
        metrics = compute_evaluation_metrics(
            agent_outputs={},
            report_content=_make_complete_report_content(),
            sources=[],
        )
        assert metrics["report_completeness_pct"] == 100.0

    def test_empty_report_gives_zero_pct(self):
        metrics = compute_evaluation_metrics(
            agent_outputs={},
            report_content={},
            sources=[],
        )
        assert metrics["report_completeness_pct"] == 0.0

    def test_partial_report_gives_proportional_pct(self):
        """7 of 14 required sections present → 50%."""
        partial = {
            "executive_summary": "Brief summary",
            "company_overview": "Company overview text",
            "fundamental_analysis": {"data": True},
            "technical_analysis": {"data": True},
            "news_and_sentiment_analysis": {"data": True},
            "risk_assessment": {"data": True},
            "conflicting_evidence": ["item"],
        }
        metrics = compute_evaluation_metrics(
            agent_outputs={},
            report_content=partial,
            sources=[],
        )
        assert math.isclose(metrics["report_completeness_pct"], 50.0)


# ---------------------------------------------------------------------------
# Test: response time and cost passthrough
# ---------------------------------------------------------------------------

class TestPassthroughMetrics:
    def test_response_time_is_preserved(self):
        metrics = compute_evaluation_metrics(
            agent_outputs={},
            report_content={},
            sources=[],
            response_time_seconds=12.345,
        )
        assert math.isclose(metrics["response_time_seconds"], 12.345, rel_tol=1e-4)

    def test_non_finite_response_time_becomes_zero(self):
        metrics = compute_evaluation_metrics(
            agent_outputs={},
            report_content={},
            sources=[],
            response_time_seconds=float("inf"),
        )
        assert metrics["response_time_seconds"] == 0.0

    def test_local_llm_model_names_give_zero_cost(self):
        """llama / ollama / qwen / mistral model names should produce $0 cost estimate."""
        agents = {
            "fundamental": {**_make_fund_output("completed"), "llm_model": "llama3.1:70b", "generation_mode": "llm"},
            "technical": {**_make_tech_output("completed"), "llm_model": "qwen2.5:72b", "generation_mode": "llm"},
            "news": {**_make_news_output("completed"), "llm_model": "mistral:7b", "generation_mode": "llm"},
            "risk": {**_make_risk_output("completed"), "llm_model": "deepseek-r1:14b", "generation_mode": "llm"},
        }
        metrics = compute_evaluation_metrics(
            agent_outputs=agents,
            report_content={"generation_mode": "llm"},
            sources=[],
        )
        assert metrics["operational_cost_usd"] == 0.0

    def test_non_local_model_names_give_nonzero_cost_per_agent(self):
        """Non-local model names (e.g., gpt-4o) should produce a positive cost estimate."""
        agents = {
            k: {
                **_make_fund_output("completed"),
                "llm_model": "gpt-4o",
                "generation_mode": "llm",
            }
            for k in ["fundamental", "technical", "news", "risk"]
        }
        metrics = compute_evaluation_metrics(
            agent_outputs=agents,
            report_content={"generation_mode": "llm"},
            sources=[],
        )
        assert metrics["operational_cost_usd"] > 0.0
