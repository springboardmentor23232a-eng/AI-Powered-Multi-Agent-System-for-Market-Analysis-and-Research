"""Regression tests for the news-quality and risk-scenario quality fixes.

Covers:
- Company-name propagation from supervisor quote into news bundle
- Relevance filtering for "A vs B" comparison articles
- SEC filing category and investor explanation accuracy
- Sentiment deduplication (same title never counted twice)
- Volatility tolerance in risk scenario validator (15 pp, not 10 pp)
- Risk agent REAL_LLM path preserved when scenarios are valid
"""
from __future__ import annotations

import pytest

from app.agents import news_agent, risk_agent
from app.agents.llm_client import LLMInvocationResult
from app.agents.news_agent import (
    _article_references_company,
    _classify_article_deterministic,
    _company_reference_tokens,
    run_news_analysis,
)
from app.agents.risk_agent import (
    _RiskLLMOutput,
    _validate_risk_llm_output,
)
from app.schemas.agent import AlternativeScenario
from app.services.news_service import _sec_form_metadata


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _fallback() -> LLMInvocationResult:
    return LLMInvocationResult(
        data=None,
        mode="DETERMINISTIC_FALLBACK",
        model_name="offline",
        duration_ms=1.0,
        retries_used=0,
        validation_status="NOT_RUN",
        error_category="offline_test",
        error_detail="offline",
    )


def _scenario(label: str, trigger: str, impl: str, caveat: str = "Past metrics are backward-looking.") -> AlternativeScenario:
    return AlternativeScenario(
        scenario=label,
        trigger_conditions=trigger,
        risk_implication=impl,
        caveat=caveat,
    )


def _valid_trio(vol: float = 25.52, mdd: float = 19.2) -> list[AlternativeScenario]:
    return [
        _scenario(
            "Bull Case",
            "Sustained execution and supportive news flow.",
            f"Volatility (currently {vol:.1f}%) stays contained and leverage manageable.",
        ),
        _scenario(
            "Base Case",
            "Range-bound trend with mixed catalysts.",
            f"Periodic pullbacks near historical volatility of {vol:.1f}% remain normal.",
        ),
        _scenario(
            "Bear Case",
            "Profitability compression or regulatory setbacks.",
            f"Downside swings could match the observed max drawdown of {mdd:.1f}%.",
        ),
    ]


# ---------------------------------------------------------------------------
# 1. Company-name bundle propagation
# ---------------------------------------------------------------------------

class TestCompanyNamePropagation:
    """The supervisor injects company_name from quote_data into the news bundle
    so the relevance gate has company-name tokens even when the news-service
    bundle was collected without an explicit company_name key."""

    def _bundle_no_company_name(self, ticker: str = "AAPL") -> dict:
        return {
            "ticker": ticker,
            # No 'company_name' key — simulates the pre-fix bundle shape
            "articles": [
                {
                    "title": "Apple beats quarterly expectations",
                    "source": "Reuters",
                    "published_at": "2026-12-25T12:00:00+00:00",
                    "url": "https://example.com/aapl",
                    "summary": "Apple earnings beat.",
                    "is_official_announcement": False,
                }
            ],
            "announcements": [],
            "retrieved_at": "2026-12-26T10:00:00+00:00",
            "limitations": [],
        }

    def test_apple_title_passes_when_company_name_in_bundle(self, monkeypatch):
        """With company_name='Apple Inc.' in the bundle the article is relevant."""
        monkeypatch.setattr(news_agent, "invoke_structured_llm", lambda *a, **k: _fallback())
        bundle = self._bundle_no_company_name()
        bundle["company_name"] = "Apple Inc."
        out = run_news_analysis("AAPL", bundle)
        all_items = out.positive_news + out.negative_news + out.neutral_news
        assert any("Apple" in item.title for item in all_items), (
            "Apple article should survive relevance filter when company_name is set"
        )

    def test_article_filtered_without_company_name_and_ticker_mismatch(self, monkeypatch):
        """Without company_name and when the ticker root ('AAPL') does not appear in
        the title, the article is treated as unrelated to this ticker and excluded."""
        monkeypatch.setattr(news_agent, "invoke_structured_llm", lambda *a, **k: _fallback())
        bundle = self._bundle_no_company_name()
        # Title has 'Apple' but not 'AAPL'; without company_name the token set is {'aapl'}
        # which doesn't match the title.
        out = run_news_analysis("AAPL", bundle)
        all_items = out.positive_news + out.negative_news + out.neutral_news
        # This is the expected behaviour when company_name is absent: the item is filtered
        # and surfaced in uncertain_information as an excluded headline.
        assert len(all_items) == 0 or any(
            "excluded" in note.lower() for note in out.uncertain_information
        ), "Missing company_name causes the article to be excluded; note must appear in uncertain_information"


# ---------------------------------------------------------------------------
# 2. "A vs B" comparison articles must not count as Apple news
# ---------------------------------------------------------------------------

class TestComparisonArticleFiltering:
    TOKENS = _company_reference_tokens("AAPL", "Apple Inc.")

    def test_vs_comparison_headline_is_not_apple_specific(self):
        """'Alphabet vs. Apple: ...' is an Alphabet article mentioning Apple, not an AAPL-specific event."""
        result = _article_references_company(
            title="Alphabet vs. Apple: Which AI Stock Is the Better Buy for 2027?",
            summary="Analysis comparing Alphabet and Apple growth prospects.",
            tokens=self.TOKENS,
            is_official=False,
            ticker="AAPL",
        )
        assert not result, (
            "'Alphabet vs. Apple' is a cross-company comparison and must not be "
            "classified as an Apple-specific news item."
        )

    def test_direct_apple_headline_is_accepted(self):
        result = _article_references_company(
            title="Apple (AAPL) Reports Record Revenue in Q3",
            summary="Apple quarterly results exceeded analyst expectations.",
            tokens=self.TOKENS,
            is_official=False,
            ticker="AAPL",
        )
        assert result, "Direct AAPL headline must pass the relevance filter."

    def test_comparison_article_absent_from_sentiment_counts(self, monkeypatch):
        monkeypatch.setattr(news_agent, "invoke_structured_llm", lambda *a, **k: _fallback())
        bundle = {
            "ticker": "AAPL",
            "company_name": "Apple Inc.",
            "articles": [
                {
                    "title": "Alphabet vs. Apple: Which AI Stock Is the Better Buy for 2027?",
                    "source": "Motley Fool",
                    "published_at": "2026-12-29T17:50:00+00:00",
                    "url": "https://example.com/alph-vs-aapl",
                    "summary": "GOOGL and AAPL compared.",
                    "is_official_announcement": False,
                },
                {
                    "title": "Apple (AAPL) Record Revenue in June Quarter",
                    "source": "Reuters",
                    "published_at": "2026-12-29T16:00:00+00:00",
                    "url": "https://example.com/aapl-record",
                    "summary": "Apple record quarter.",
                    "is_official_announcement": False,
                },
            ],
            "announcements": [],
            "retrieved_at": "2026-12-29T21:00:00+00:00",
            "limitations": [],
        }
        out = run_news_analysis("AAPL", bundle)
        all_items = out.positive_news + out.negative_news + out.neutral_news
        titles = {item.title for item in all_items}
        assert "Apple (AAPL) Record Revenue in June Quarter" in titles
        assert "Alphabet vs. Apple: Which AI Stock Is the Better Buy for 2027?" not in titles


# ---------------------------------------------------------------------------
# 3. SEC filing category and explanation accuracy
# ---------------------------------------------------------------------------

class TestSecFilingMetadata:
    def test_form4_is_official_filing_not_regulatory(self):
        meta = _sec_form_metadata("4")
        assert meta["category"] == "official_filing"
        assert "enforcement" in meta["investor_explanation"].lower() or \
               "enforcement action" in meta["investor_explanation"].lower() or \
               "not" in meta["investor_explanation"].lower(), \
            "Form 4 explanation must state it is NOT a regulatory enforcement action"

    def test_form144_is_official_filing_not_regulatory(self):
        meta = _sec_form_metadata("144")
        assert meta["category"] == "official_filing"
        assert "enforcement" not in meta["investor_explanation"].lower() or \
               "not" in meta["investor_explanation"].lower()

    def test_form10k_maps_to_earnings(self):
        assert _sec_form_metadata("10-K")["category"] == "earnings"

    def test_form10q_maps_to_earnings(self):
        assert _sec_form_metadata("10-Q")["category"] == "earnings"

    def test_form8k_maps_to_official_filing(self):
        assert _sec_form_metadata("8-K")["category"] == "official_filing"

    def test_unknown_form_gets_default_category(self):
        meta = _sec_form_metadata("UNKNOWN-FORM-999")
        assert meta["category"] == "official_filing"

    def test_deterministic_classifier_gives_neutral_sentiment_for_form4(self):
        article = {
            "title": "[4] AAPL 4 filing (2026-12-23)",
            "source": "SEC EDGAR",
            "published_at": "2026-12-23T00:00:00+00:00",
            "url": "https://www.sec.gov/Archives/edgar/data/320193/form4.xml",
            "summary": "Official SEC Form 4 filing. Form 4 reports changes in beneficial ownership.",
            "is_official_announcement": True,
            "filing_type": "4",
            "news_category": "official_filing",
            "investor_explanation": "Form 4 — insider transaction filing; not an enforcement action.",
        }
        item = _classify_article_deterministic(article)
        assert item.sentiment == "neutral", (
            "Form 4 insider transaction must receive neutral sentiment, not positive or negative."
        )
        assert item.category == "official_filing"
        assert "enforcement action" not in item.explanation.lower() or \
               "not" in item.explanation.lower(), \
            "Explanation must clarify that Form 4 is not a regulatory enforcement action."


# ---------------------------------------------------------------------------
# 4. Sentiment deduplication
# ---------------------------------------------------------------------------

class TestSentimentDeduplication:
    def test_duplicate_titles_counted_once(self, monkeypatch):
        monkeypatch.setattr(news_agent, "invoke_structured_llm", lambda *a, **k: _fallback())
        bundle = {
            "ticker": "AAPL",
            "company_name": "Apple Inc.",
            "articles": [
                {
                    "title": "Apple reports record June quarter",
                    "source": "Reuters",
                    "published_at": "2026-12-29T16:00:00+00:00",
                    "url": "https://example.com/aapl-record-1",
                    "summary": "Apple record quarter.",
                    "is_official_announcement": False,
                },
                {
                    "title": "Apple reports record June quarter",  # exact duplicate
                    "source": "Bloomberg",
                    "published_at": "2026-12-29T16:05:00+00:00",
                    "url": "https://example.com/aapl-record-2",
                    "summary": "Same story, different source.",
                    "is_official_announcement": False,
                },
            ],
            "announcements": [],
            "retrieved_at": "2026-12-29T21:00:00+00:00",
            "limitations": [],
        }
        out = run_news_analysis("AAPL", bundle)
        all_items = out.positive_news + out.negative_news + out.neutral_news
        titles = [item.title for item in all_items]
        # Title must appear at most once despite two articles with the same title
        assert titles.count("Apple reports record June quarter") == 1, (
            "Duplicate article titles must be deduplicated in the sentiment counts."
        )


# ---------------------------------------------------------------------------
# 5. Volatility tolerance in risk scenario validator
# ---------------------------------------------------------------------------

class TestRiskVolatilityTolerance:
    def test_exact_match_passes(self):
        trio = _valid_trio(vol=25.52, mdd=19.2)
        _validate_risk_llm_output(
            _RiskLLMOutput(
                explanation="Adequate risk explanation.",
                uncertainty_explanation="Residual uncertainty from delayed feeds.",
                alternative_scenarios=trio,
            ),
            vol=25.52,
            mdd=19.2,
        )

    def test_slight_rounding_within_tolerance_passes(self):
        """LLMs frequently round e.g. 25.52% → 25% or 26% — must pass within 15 pp."""
        trio = [
            _scenario("Bull Case", "Sustained execution.", "Volatility stays near 26% — contained."),
            _scenario("Base Case", "Range-bound trend.", "Pullbacks near 25% remain normal."),
            _scenario("Bear Case", "Profitability compression.", "Drawdown could match 20%."),
        ]
        _validate_risk_llm_output(
            _RiskLLMOutput(
                explanation="Adequate explanation.",
                uncertainty_explanation="Adequate uncertainty.",
                alternative_scenarios=trio,
            ),
            vol=25.52,
            mdd=19.2,
        )

    def test_large_deviation_beyond_tolerance_is_rejected(self):
        """Quoting 12.71% when verified volatility is 25.52% (gap = 12.81 pp > 10 pp) must be rejected."""
        trio = [
            _scenario("Bull Case", "Sustained execution.", "Volatility (currently 12.71%) stays contained."),
            _scenario("Base Case", "Range-bound trend.", "Pullbacks near 12.71% remain normal."),
            _scenario("Bear Case", "Profitability compression.", "Drawdown of 19.2% possible."),
        ]
        with pytest.raises(ValueError, match="Numerically inconsistent scenario"):
            _validate_risk_llm_output(
                _RiskLLMOutput(
                    explanation="Adequate explanation.",
                    uncertainty_explanation="Adequate uncertainty.",
                    alternative_scenarios=trio,
                ),
                vol=25.52,
                mdd=19.2,
            )

    def test_no_numbers_quoted_always_passes(self):
        """Scenarios that do not quote specific percentages pass unconditionally."""
        trio = [
            _scenario("Bull Case", "Sustained execution and supportive news.", "Leverage stays manageable."),
            _scenario("Base Case", "Range-bound trend.", "Periodic pullbacks remain normal."),
            _scenario("Bear Case", "Profitability compression.", "Downside swings could deepen."),
        ]
        _validate_risk_llm_output(
            _RiskLLMOutput(
                explanation="Adequate explanation.",
                uncertainty_explanation="Adequate uncertainty.",
                alternative_scenarios=trio,
            ),
            vol=25.52,
            mdd=19.2,
        )


# ---------------------------------------------------------------------------
# 6. Risk agent REAL_LLM preserved for valid scenarios
# ---------------------------------------------------------------------------

class TestRiskAgentRealLlmPreserved:
    """The risk agent must use REAL_LLM when the LLM returns valid scenarios
    and fall back only when genuine validation failures exhaust retries."""

    def _make_valid_llm_output(self) -> _RiskLLMOutput:
        return _RiskLLMOutput(
            explanation="AAPL exhibits low overall risk (score 30/100).",
            uncertainty_explanation="Delayed feeds and history length limit conviction.",
            alternative_scenarios=_valid_trio(vol=25.52, mdd=19.2),
        )

    def test_valid_llm_output_produces_real_llm_mode(self, monkeypatch):
        from app.agents.llm_client import LLMInvocationResult

        valid_output = self._make_valid_llm_output()

        def _fake_invoke(*args, **kwargs):
            return LLMInvocationResult(
                data=valid_output,
                mode="REAL_LLM",
                model_name="openai/gpt-oss-120b",
                duration_ms=1500.0,
                retries_used=0,
                validation_status="VALIDATED",
            )

        monkeypatch.setattr(risk_agent, "invoke_structured_llm", _fake_invoke)

        result = risk_agent.run_risk_analysis(
            ticker="AAPL",
            quote_data={"sector": "Technology", "industry": "Consumer Electronics",
                        "current_price": 343.4, "market_data_timestamp": "2026-12-29T21:00:00+00:00"},
            fundamental_output={
                "financial_metrics": {"profit_margin": 0.2513, "debt_to_equity": 1.45,
                                      "pe_ratio": 38.24, "current_ratio": 0.87,
                                      "historical_periods": [], "peer_comparison": []},
                "strengths": ["Strong free cash flow."],
                "weaknesses": [],
                "missing_data": [],
            },
            technical_output={
                "status": "completed",
                "indicator_values": {
                    "historical_volatility_pct": 25.52,
                    "max_drawdown_pct": 19.2,
                    "volume_trend": {"avg_volume_20d": 52_432_100},
                },
                "trend_interpretation": "bullish",
                "bullish_signals": ["Price above SMA 200."],
                "bearish_signals": [],
            },
            news_output={
                "status": "completed",
                "overall_sentiment": "neutral",
                "sentiment_score": 0.0,
                "positive_news": [],
                "negative_news": [],
                "neutral_news": [],
                "contradictory_news": [],
            },
        )

        assert result.execution_mode == "REAL_LLM", (
            f"Expected REAL_LLM but got {result.execution_mode} "
            f"(fallback_reason={result.fallback_reason!r})"
        )
        assert result.schema_validation_status == "VALIDATED"
        assert result.fallback_reason is None
