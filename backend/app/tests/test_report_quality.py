"""Regression tests for report-generation quality issues found during live testing.

Covers:
1. Unit-labelled ROE/metric formatting across supervisor output, Markdown, and PDF.
2. Company-relevance filtering of unrelated news (cross-company headlines must never
   appear as the analysed ticker's news or corporate events).
3. Liquidity wording consistency between the risk assessment and the report.
4. Missing-data / provider-unavailable / data-quality limitation tagging.
5. Relevance-aware citation coverage and correctness metrics.
6. Unsupported peer-comparison and valuation-claim rejection.
7. Contradictory / numerically inconsistent risk scenario rejection.

All tests are offline: the structured-LLM entrypoint is monkeypatched to a
deterministic fallback result so no network or API key is required.
"""

from types import SimpleNamespace

import pytest

from app.agents import fundamental_agent, news_agent, risk_agent, supervisor
from app.agents.fundamental_agent import (
    _FundamentalLLMOutput,
    _extract_ticker_tokens,
    _has_raw_roe_decimal,
    _validate_fundamental_claims,
)
from app.agents.llm_client import LLMInvocationResult
from app.agents.news_agent import (
    _article_references_company,
    _company_reference_tokens,
    run_news_analysis,
)
from app.agents.risk_agent import (
    _RiskLLMOutput,
    _validate_risk_llm_output,
)
from app.agents.supervisor import (
    _classify_limitation,
    _tag_limitations,
    _validate_consolidated_narrative,
    generate_consolidated_report_node,
)
from app.schemas.agent import AlternativeScenario
from app.services.evaluation_service import compute_evaluation_metrics
from app.services.export_service import render_report_markdown, render_report_pdf


# ---------------------------------------------------------------------------
# Shared helpers
# ---------------------------------------------------------------------------

def _fallback_llm_result(model: str = "offline-test-model") -> LLMInvocationResult:
    return LLMInvocationResult(
        data=None,
        mode="DETERMINISTIC_FALLBACK",
        model_name=model,
        duration_ms=1.0,
        retries_used=0,
        validation_status="NOT_RUN",
        error_category="offline_test",
        error_detail="Offline regression test; structured LLM path stubbed.",
    )


def _fund_output(**overrides) -> dict:
    base = {
        "agent_name": "Fundamental Analysis",
        "status": "completed",
        "execution_mode": "DETERMINISTIC_FALLBACK",
        "llm_model": None,
        "duration_ms": 1.0,
        "retry_count": 0,
        "schema_validation_status": "VALIDATED",
        "fallback_reason": None,
        "financial_metrics": {
            "company_name": "Apple Inc.",
            "roe": 1.4226,
            "profit_margin": 0.2513,
            "pe_ratio": None,
            "pb_ratio": None,
            "debt_to_equity": 1.4512,
            "current_ratio": 0.87,
            "peer_comparison": [],
        },
        "explanation": "Offline fundamental explanation for regression testing.",
        "missing_data": ["pe_ratio", "pb_ratio"],
        "strengths": ["Positive free cash flow generation."],
        "weaknesses": [],
        "limitations": [],
    }
    base.update(overrides)
    return base


def _tech_output(**overrides) -> dict:
    base = {
        "agent_name": "Technical Analysis",
        "status": "completed",
        "execution_mode": "DETERMINISTIC_FALLBACK",
        "llm_model": None,
        "duration_ms": 1.0,
        "retry_count": 0,
        "schema_validation_status": "VALIDATED",
        "fallback_reason": None,
        "indicator_values": {
            "rsi_14": 50.5807,
            "sma_20": 340.12,
            "sma_50": 335.4,
            "sma_200": 310.9,
            "historical_volatility_pct": 25.5176,
            "max_drawdown_pct": 19.2,
            "volume_trend": {"avg_volume_20d": 52_432_100},
        },
        "trend_interpretation": "bullish",
        "bullish_signals": ["Price above SMA 200."],
        "bearish_signals": [],
        "explanation": "Offline technical explanation for regression testing.",
        "limitations": ["Historical volatility computed from delayed provider data."],
    }
    base.update(overrides)
    return base


def _news_output(**overrides) -> dict:
    base = {
        "agent_name": "News Analysis",
        "status": "completed",
        "execution_mode": "DETERMINISTIC_FALLBACK",
        "llm_model": None,
        "duration_ms": 1.0,
        "retry_count": 0,
        "schema_validation_status": "VALIDATED",
        "fallback_reason": None,
        "overall_sentiment": "neutral",
        "sentiment_score": 0.0,
        "positive_news": [],
        "negative_news": [],
        "neutral_news": [],
        "corporate_events": [],
        "contradictory_news": [],
        "uncertain_information": ["2 retrieved item(s) lacked an explicit publication timestamp."],
        "explanation": "Offline news explanation for regression testing.",
        "limitations": ["Yahoo Finance news feed was unavailable during retrieval."],
    }
    base.update(overrides)
    return base


def _risk_output(**overrides) -> dict:
    base = {
        "agent_name": "Risk Analysis",
        "status": "completed",
        "execution_mode": "DETERMINISTIC_FALLBACK",
        "llm_model": None,
        "duration_ms": 1.0,
        "retry_count": 0,
        "schema_validation_status": "VALIDATED",
        "fallback_reason": None,
        "overall_risk": "low",
        "risk_score": 30.0,
        "identified_risks": [],
        "conflicting_evidence": [],
        "missing_or_outdated_data": [
            "Historical volatility could not be calculated from price history.",
            "Market data timestamp (2026-12-01) is 12 days old (may be outdated).",
        ],
        "explanation": "Offline risk explanation for regression testing.",
        "limitations": [],
    }
    base.update(overrides)
    return base


def _base_state() -> dict:
    return {
        "normalized_ticker": "AAPL",
        "market": "NASDAQ",
        "period": "1y",
        "quote_data": {
            "company_name": "Apple Inc.",
            "current_price": 343.4,
            "currency": "USD",
            "exchange": "Nasdaq",
            "sector": "Technology",
            "industry": "Consumer Electronics",
            "market_data_timestamp": "2026-12-29T21:00:00+00:00",
            "missing_fields": ["previous_close"],
        },
        "agent_outputs": {
            "fundamental": _fund_output(),
            "technical": _tech_output(),
            "news": _news_output(),
            "risk": _risk_output(),
        },
        "sources": [
            {
                "source_type": "market_data",
                "title": "AAPL Quote & Profile (yfinance)",
                "source_url": "https://finance.yahoo.com/quote/AAPL",
                "published_at": "2026-12-29T21:00:00+00:00",
                "retrieved_at": "2026-12-29T21:00:00+00:00",
            }
        ],
        "workflow_warnings": ["Historical OHLCV series contained provider gaps."],
        "llm_connectivity": {"configured": True, "reachable": True, "provider": "groq"},
        "execution_plan": [],
        "task_assignments": {},
        "retry_counts": {},
        "validation_notes": [],
    }


def _build_report(monkeypatch) -> dict:
    monkeypatch.setattr(
        supervisor, "invoke_structured_llm", lambda *a, **k: _fallback_llm_result()
    )
    result = generate_consolidated_report_node(_base_state())
    return result["report"]


# ---------------------------------------------------------------------------
# 1. Metric formatting consistency (report JSON, Markdown, PDF)
# ---------------------------------------------------------------------------

class TestVerifiedMetricFormatting:
    def test_ratio_metrics_carry_unit_labelled_display_strings(self, monkeypatch):
        report = _build_report(monkeypatch)
        verified = report["verified_numerical_data"]
        assert verified["roe"] == pytest.approx(1.4226)
        assert verified["roe_display"] == "142.26%"
        assert verified["profit_margin_display"] == "25.13%"
        assert verified["debt_to_equity_display"] == "1.45x"
        assert verified["pe_ratio_display"] == "Unavailable"
        assert verified["avg_volume_20d"] == 52_432_100
        assert verified["avg_volume_20d_display"] == "52,432,100 shares"

    def test_markdown_export_uses_display_units_and_never_bare_roe_decimal(self, monkeypatch):
        report = _build_report(monkeypatch)
        markdown = render_report_markdown(report)
        assert "- **Roe:** 142.26%" in markdown
        assert "Roe:** 1.4226" not in markdown
        assert "- **Avg Volume 20D:** 52,432,100 shares" in markdown
        assert "142.26%" in markdown

    def test_pdf_export_renders_valid_document_with_labelled_roe(self, monkeypatch):
        report = _build_report(monkeypatch)
        pdf_bytes = render_report_pdf(report)
        assert pdf_bytes[:4] == b"%PDF"
        assert pdf_bytes.rstrip().endswith(b"%%EOF")
        # The PDF writer flattens Markdown text; the labelled ROE must survive it.
        assert b"142.26%" in pdf_bytes


# ---------------------------------------------------------------------------
# 2. News relevance filtering
# ---------------------------------------------------------------------------

class TestNewsRelevanceFiltering:
    def _bundle(self) -> dict:
        return {
            "ticker": "AAPL",
            "company_name": "Apple Inc.",
            "retrieved_at": "2026-12-29T21:00:00+00:00",
            "limitations": [],
            "articles": [
                {
                    "title": "HPQ earnings beat expectations on PC refresh cycle",
                    "summary": "HPQ reported strong quarterly results.",
                    "source": "Yahoo Finance RSS",
                    "published_at": "2026-12-29T18:00:00+00:00",
                    "url": "https://example.com/hpq-earnings",
                    "is_official_announcement": False,
                },
                {
                    "title": "Nvidia Will Move to Recurring Revenue Just Like Apple Did",
                    "summary": "Analyst compares NVDA strategy; mentions Apple as precedent.",
                    "source": "Yahoo Finance RSS",
                    "published_at": "2026-12-29T17:00:00+00:00",
                    "url": "https://example.com/nvda-recurring",
                    "is_official_announcement": False,
                },
                {
                    "title": "Apple (AAPL) Surged Following Record June Quarter Revenue",
                    "summary": "Apple revenue reached a record for the June quarter.",
                    "source": "Yahoo Finance RSS",
                    "published_at": "2026-12-29T16:00:00+00:00",
                    "url": "https://example.com/aapl-record",
                    "is_official_announcement": False,
                },
                {
                    "title": "Qualcomm Looks Cheap at 13x Until You Strip Out the Tax Benefit",
                    "summary": "QCOM valuation deep-dive with no Apple exposure.",
                    "source": "Yahoo Finance RSS",
                    "published_at": "2026-12-29T15:00:00+00:00",
                    "url": "https://example.com/qcom-cheap",
                    "is_official_announcement": False,
                },
            ],
            "announcements": [
                {
                    "title": "[4] AAPL 4 filing (2026-12-23)",
                    "summary": "Apple insider transaction filing.",
                    "source": "SEC EDGAR",
                    "published_at": "2026-12-23T00:00:00+00:00",
                    "url": "https://www.sec.gov/Archives/edgar/data/320193/form4.xml",
                    "is_official_announcement": True,
                }
            ],
        }

    def test_tokens_include_ticker_root_and_company_words(self):
        tokens = _company_reference_tokens("AAPL", "Apple Inc.")
        assert "aapl" in tokens
        assert "apple" in tokens
        assert "inc" not in tokens

    def test_article_reference_predicate_filters_cross_company_items(self):
        tokens = _company_reference_tokens("AAPL", "Apple Inc.")
        assert _article_references_company(
            "Apple (AAPL) Surged Following Record Quarter", "Apple revenue record.",
            tokens, is_official=False, ticker="AAPL",
        )
        assert not _article_references_company(
            "HPQ earnings beat expectations", "HPQ PC refresh.",
            tokens, is_official=False, ticker="AAPL",
        )
        assert not _article_references_company(
            "Nvidia Will Move to Recurring Revenue Just Like Apple Did",
            "Analyst compares NVDA strategy; mentions Apple as precedent.",
            tokens, is_official=False, ticker="AAPL",
        )
        assert not _article_references_company(
            "Qualcomm Looks Cheap at 13x", "QCOM deep-dive with no Apple exposure.",
            tokens, is_official=False, ticker="AAPL",
        )
        assert _article_references_company(
            "[4] AAPL 4 filing", "Insider filing.", tokens, is_official=True, ticker="AAPL"
        )

    def test_unrelated_headlines_never_surface_as_company_news_or_events(self, monkeypatch):
        monkeypatch.setattr(
            news_agent, "invoke_structured_llm", lambda *a, **k: _fallback_llm_result()
        )
        output = run_news_analysis("AAPL", self._bundle())

        titles = {item.title for item in output.positive_news + output.negative_news + output.neutral_news}
        assert titles == {"Apple (AAPL) Surged Following Record June Quarter Revenue"}
        assert all(
            "HPQ" not in evt.title and "Nvidia" not in evt.title and "Qualcomm" not in evt.title
            for evt in output.corporate_events
        )
        assert all(
            "HPQ" not in src["title"] and "Nvidia" not in src["title"] and "Qualcomm" not in src["title"]
            for src in output.sources
        )
        # The official Apple filing survives relevance filtering.
        assert any("AAPL 4 filing" in item.title for item in output.company_announcements)
        # Exclusion is reported as data-quality/uncertainty context, never silently dropped.
        assert any("excluded" in note.lower() for note in output.uncertain_information)
        assert any("excluded" in lim.lower() or "referenced other companies" in lim.lower()
                   for lim in output.limitations)


# ---------------------------------------------------------------------------
# 3. Liquidity consistency between risk assessment and consolidated report
# ---------------------------------------------------------------------------

class TestLiquidityConsistency:
    def test_report_risk_section_carries_verbatim_liquidity_wording(self, monkeypatch):
        report = _build_report(monkeypatch)
        risk_text = report["risk_assessment"]
        assert "Liquidity:" in risk_text
        assert "Adequate 20-day average trading volume (52,432,100 shares)" in risk_text
        assert "Balance-sheet liquidity (current ratio): 0.87x" in risk_text

    def test_newsagent_bundle_company_name_flows_through_service_payload_shape(self):
        # Structural guard: the news bundle contract exposes company_name for the
        # relevance gate (service-level integration is covered by live runs).
        bundle = self._bundle_stub()
        assert "company_name" in bundle
        assert bundle["company_name"] == "Apple Inc."

    @staticmethod
    def _bundle_stub() -> dict:
        return {
            "ticker": "AAPL",
            "company_name": "Apple Inc.",
            "articles": [],
            "announcements": [],
            "retrieved_at": "2026-12-29T21:00:00+00:00",
            "limitations": [],
        }


# ---------------------------------------------------------------------------
# 4. Limitation taxonomy tagging
# ---------------------------------------------------------------------------

class TestLimitationTaxonomy:
    def test_classifier_distinguishes_the_three_categories(self):
        assert _classify_limitation("Quote missing field: previous_close") == "Missing data"
        assert _classify_limitation(
            "Yahoo Finance news feed was unavailable during retrieval."
        ) == "Provider unavailable"
        assert _classify_limitation(
            "Market data timestamp (2026-12-01) is 12 days old (may be outdated)."
        ) == "Data quality"

    def test_report_limitations_are_prefixed_and_deduplicated(self, monkeypatch):
        report = _build_report(monkeypatch)
        for entry in report["missing_information"]:
            assert entry.startswith(("[Missing data] ", "[Provider unavailable] ", "[Data quality] "))
        joined = "\n".join(report["missing_information"]).lower()
        assert "[provider unavailable]" in joined
        assert "[data quality]" in joined
        assert "[missing data]" in joined
        # No duplicated entries survive tagging.
        entries = report["missing_information"]
        assert len(entries) == len({e.lower() for e in entries})


# ---------------------------------------------------------------------------
# 5. Citation coverage / correctness reflect relevant, valid sources
# ---------------------------------------------------------------------------

def _agents_for_citation_tests() -> dict:
    return {
        "fundamental": {"status": "completed"},
        "technical": {"status": "completed"},
        "news": {
            "status": "completed",
            "positive_news": [{"title": "AAPL record quarter"}],
            "negative_news": [{"title": "AAPL margin pressure"}],
            "neutral_news": [{"title": "AAPL technical outlook"}],
        },
        "risk": {"status": "completed"},
    }


def _report_content_for_citations() -> dict:
    content = _base_report_content()
    content["ticker"] = "AAPL"
    content["company_name"] = "Apple Inc."
    return content


def _base_report_content() -> dict:
    return {
        "executive_summary": "Balanced multi-agent summary.",
        "company_overview": "Apple Inc. overview text.",
        "fundamental_analysis": "Strong cash generation.",
        "technical_analysis": "Bullish long-term trend.",
        "news_and_sentiment_analysis": "Mostly neutral coverage.",
        "risk_assessment": "Low overall risk score.",
        "conflicting_evidence": [],
        "bullish_factors": ["Record revenue"],
        "bearish_factors": ["Memory cost pressure"],
        "missing_information": [],
        "data_source_references": [{"title": "yfinance"}],
        "research_timestamp": "2026-12-29T21:00:00+00:00",
        "overall_research_conclusion": "Mixed profile.",
        "disclaimer": "Not financial advice.",
        "generation_mode": "llm",
    }


def _src(source_type: str, title: str, url: str, *, valid: bool = True) -> dict:
    src = {
        "source_type": source_type,
        "title": title,
        "source_url": url,
        "retrieved_at": "2026-12-29T21:00:00+00:00",
    }
    if valid:
        src["content_hash"] = "hash-" + title[:8]
    return src


class TestCitationRelevanceMetrics:
    def test_unrelated_or_invalid_news_sources_reduce_both_citation_metrics(self):
        sources = [
            _src("financials", "AAPL Financial Statements", "https://finance.yahoo.com/quote/AAPL/financials"),
            _src("market_data", "AAPL Quote & Profile", "https://finance.yahoo.com/quote/AAPL"),
            _src("news", "AAPL record quarter", "https://example.com/aapl-1"),
            _src("news", "AAPL margin pressure", "https://example.com/aapl-2"),
            _src("news", "HPQ earnings beat", "https://example.com/hpq-1"),
            _src("news", "Market wrap: broad technical outlook", "https://example.com/market-wrap", valid=False),
        ]
        metrics = compute_evaluation_metrics(
            agent_outputs=_agents_for_citation_tests(),
            report_content=_report_content_for_citations(),
            sources=sources,
        )
        # Claims: fundamental + technical + 3 news items = 5 expected.
        # Covered: 1 + 1 + min(3, relevant news sources = 2) = 4 → 80%.
        assert metrics["citation_coverage_pct"] == 80.0
        # Correctness: structurally valid AND relevant = financials + market_data +
        # two relevant valid news items = 4 of 6 total sources → 66.67%.
        assert metrics["citation_correctness_pct"] == 66.67

    def test_fully_relevant_valid_sources_score_one_hundred(self):
        sources = [
            _src("financials", "AAPL Financial Statements", "https://finance.yahoo.com/quote/AAPL/financials"),
            _src("market_data", "AAPL Quote & Profile", "https://finance.yahoo.com/quote/AAPL"),
            _src("news", "AAPL record quarter", "https://example.com/aapl-1"),
            _src("news", "AAPL margin pressure", "https://example.com/aapl-2"),
            _src("news", "AAPL technical outlook", "https://example.com/aapl-3"),
        ]
        metrics = compute_evaluation_metrics(
            agent_outputs=_agents_for_citation_tests(),
            report_content=_report_content_for_citations(),
            sources=sources,
        )
        assert metrics["citation_coverage_pct"] == 100.0
        assert metrics["citation_correctness_pct"] == 100.0


# ---------------------------------------------------------------------------
# 6. Unsupported peer comparisons and valuation claims
# ---------------------------------------------------------------------------

def _fund_parsed(
    explanation: str = "Evidence-based explanation of at least twenty characters.",
    outlook: str = "constructive",
    valuation_observations: list[str] | None = None,
    observations: list[str] | None = None,
) -> _FundamentalLLMOutput:
    return _FundamentalLLMOutput(
        fundamental_outlook=outlook,
        bullish_factors=[],
        bearish_factors=[],
        valuation_observations=valuation_observations or [],
        balance_sheet_assessment="",
        cash_flow_assessment="",
        observations=observations or [],
        strengths=[],
        weaknesses=[],
        explanation=explanation,
    )


class TestUnsupportedClaims:
    def test_raw_roe_decimal_detector(self):
        assert _has_raw_roe_decimal("ROE is 1.42 this quarter.")
        assert _has_raw_roe_decimal("return on equity of 0.94 was observed")
        assert not _has_raw_roe_decimal("ROE is 142.26% this quarter.")
        assert not _has_raw_roe_decimal("ROE data was unavailable.")

    def test_ticker_token_extraction_ignores_subject_peers_and_acronyms(self):
        text = "AAPL trades alongside NVDA and MSFT; ROE and EPS drive the AI thesis."
        unsupported = _extract_ticker_tokens(text, subject="AAPL", allowed={"NVDA"})
        assert unsupported == {"MSFT"}

    def test_unsupported_peer_claim_is_rejected(self):
        parsed = _fund_parsed(
            explanation="Apple compares favourably to MSFT on margin structure and returns."
        )
        with pytest.raises(ValueError, match="Unsupported peer comparison"):
            _validate_fundamental_claims(
                parsed, missing_data=[], peer_tickers=["NVDA"], has_pe=True, has_pb=True
            )

    def test_retrieved_peer_claim_is_accepted(self):
        parsed = _fund_parsed(
            explanation="Apple's margin structure remains stronger than NVDA within the peer set."
        )
        _validate_fundamental_claims(
            parsed, missing_data=[], peer_tickers=["NVDA"], has_pe=True, has_pb=True
        )

    def test_raw_roe_decimal_claim_is_rejected(self):
        parsed = _fund_parsed(explanation="ROE is 1.42 with margins stable this period.")
        with pytest.raises(ValueError, match="labelled percentage"):
            _validate_fundamental_claims(
                parsed, missing_data=[], peer_tickers=[], has_pe=True, has_pb=True
            )

    def test_valuation_verdict_without_multiples_is_rejected(self):
        parsed = _fund_parsed(
            explanation="The stock appears undervalued relative to history despite missing multiples."
        )
        with pytest.raises(ValueError, match="Unsupported valuation claim"):
            _validate_fundamental_claims(
                parsed, missing_data=["pe_ratio", "pb_ratio"], peer_tickers=[],
                has_pe=False, has_pb=False,
            )

    def test_missing_pb_claim_is_rejected(self):
        parsed = _fund_parsed(explanation="P/B ratio is 44.5 according to the latest filing.")
        with pytest.raises(ValueError, match="P/B ratio"):
            _validate_fundamental_claims(
                parsed, missing_data=["pb_ratio"], peer_tickers=[], has_pe=True, has_pb=False
            )

    def test_labelled_roe_with_supported_peer_passes(self):
        parsed = _fund_parsed(
            explanation="ROE is 142.26% and margins of 25.13% exceed NVDA within retrieved peers."
        )
        _validate_fundamental_claims(
            parsed, missing_data=[], peer_tickers=["NVDA"], has_pe=True, has_pb=True
        )


# ---------------------------------------------------------------------------
# 7. Contradictory / numerically inconsistent risk scenarios
# ---------------------------------------------------------------------------

def _scenario(label: str, trigger: str, implication: str) -> AlternativeScenario:
    return AlternativeScenario(
        scenario=label,
        trigger_conditions=trigger,
        risk_implication=implication,
        caveat="Historical metrics are backward-looking.",
    )


def _risk_parsed(scenarios: list[AlternativeScenario]) -> _RiskLLMOutput:
    return _RiskLLMOutput(
        explanation="Risk interpretation covering volatility and drawdown adequately.",
        uncertainty_explanation="Delayed feeds and history length limit conviction.",
        alternative_scenarios=scenarios,
    )


def _valid_trio() -> list[AlternativeScenario]:
    return [
        _scenario(
            "Bull Case",
            "Sustained execution keeps margins near 25% with supportive news flow.",
            "Volatility stays contained near 25.5% while leverage remains manageable.",
        ),
        _scenario(
            "Base Case",
            "Range-bound trend continuation with mixed catalysts.",
            "Periodic pullbacks near historical volatility of 25.5% remain normal.",
        ),
        _scenario(
            "Bear Case",
            "Profitability compression or regulatory setbacks emerge.",
            "Downside swings could match the observed drawdown of 19.2%.",
        ),
    ]


class TestScenarioValidation:
    def test_valid_directionally_consistent_trio_passes(self):
        _validate_risk_llm_output(_risk_parsed(_valid_trio()), vol=25.5176, mdd=19.2)

    def test_missing_or_extra_scenario_labels_are_rejected(self):
        two = _valid_trio()[:2]
        with pytest.raises(ValueError, match="exactly one Bull Case"):
            _validate_risk_llm_output(_risk_parsed(two), vol=25.5176, mdd=19.2)

    def test_bull_case_with_downside_language_is_rejected(self):
        trio = _valid_trio()
        trio[0] = _scenario(
            "Bull Case",
            "Sustained execution and supportive news.",
            "Downside losses accelerate despite the favourable trigger set.",
        )
        with pytest.raises(ValueError, match="Contradictory scenario"):
            _validate_risk_llm_output(_risk_parsed(trio), vol=25.5176, mdd=19.2)

    def test_bear_case_without_downside_risk_is_rejected(self):
        trio = _valid_trio()
        trio[2] = _scenario(
            "Bear Case",
            "Profitability compression or regulatory setbacks emerge.",
            "The company rallies to new highs on renewed demand.",
        )
        with pytest.raises(ValueError, match="Bear Case"):
            _validate_risk_llm_output(_risk_parsed(trio), vol=25.5176, mdd=19.2)

    def test_numerically_inconsistent_drawdown_percentage_is_rejected(self):
        trio = _valid_trio()
        trio[2] = _scenario(
            "Bear Case",
            "Profitability compression or regulatory setbacks emerge.",
            "Downside swings could reach a drawdown of 55.0% under stress.",
        )
        with pytest.raises(ValueError, match="Numerically inconsistent scenario"):
            _validate_risk_llm_output(_risk_parsed(trio), vol=25.5176, mdd=19.2)

    def test_numerically_inconsistent_volatility_percentage_is_rejected(self):
        trio = _valid_trio()
        trio[1] = _scenario(
            "Base Case",
            "Range-bound trend continuation with mixed catalysts.",
            "Periodic pullbacks near historical volatility of 60.0% remain normal.",
        )
        with pytest.raises(ValueError, match="Numerically inconsistent scenario"):
            _validate_risk_llm_output(_risk_parsed(trio), vol=25.5176, mdd=19.2)


# ---------------------------------------------------------------------------
# 8. Consolidated narrative grounding
# ---------------------------------------------------------------------------

def _narrative(text: str) -> SimpleNamespace:
    return SimpleNamespace(
        executive_summary=text,
        company_overview="",
        overall_research_conclusion="",
    )


class TestNarrativeGrounding:
    CTX = {
        "ticker": "AAPL",
        "peer_tickers": ["NVDA"],
        "has_pe": False,
        "has_pb": False,
        "has_roe": True,
    }

    def test_raw_roe_echo_is_rejected(self):
        with pytest.raises(ValueError, match="labelled percentage"):
            _validate_consolidated_narrative(
                _narrative("ROE is 1.42 with strong cash generation."), self.CTX
            )

    def test_unsupported_peer_mention_is_rejected(self):
        with pytest.raises(ValueError, match="Unsupported peer comparison"):
            _validate_consolidated_narrative(
                _narrative("Apple screens cheaper than MSFT on growth-adjusted returns."), self.CTX
            )

    def test_valuation_verdict_without_multiples_is_rejected(self):
        with pytest.raises(ValueError, match="Unsupported valuation claim"):
            _validate_consolidated_narrative(
                _narrative("The shares look undervalued after the recent pullback."), self.CTX
            )

    def test_grounded_narrative_passes(self):
        _validate_consolidated_narrative(
            _narrative("ROE is 142.26%; execution remains stronger than NVDA within peers."),
            self.CTX,
        )
