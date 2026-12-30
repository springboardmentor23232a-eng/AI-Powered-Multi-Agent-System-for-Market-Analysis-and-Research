"""Tests for genuine LLM integration, connectivity checks, validation retries, and deterministic fallback."""

import pytest
from pydantic import ValidationError
from app.agents import llm_client, supervisor
from app.agents.fundamental_agent import _FundamentalLLMOutput, run_fundamental_analysis
from app.agents.news_agent import _LLMNewsClassification, run_news_analysis
from app.agents.risk_agent import _RiskLLMOutput, run_risk_analysis
from app.agents.technical_agent import _TechnicalLLMOutput, run_technical_analysis
from app.config import Settings, get_settings
from app.schemas.agent import AlternativeScenario, NewsItem
from app.schemas.stock import StockHistoryResponse
from app.tests.conftest import make_synthetic_ohlcv_df
from app.tests.test_agents_and_langgraph import _synthetic_financials, _synthetic_quote
from app.utils.indicators import compute_technical_indicators


@pytest.fixture(autouse=True)
def _reset_ollama_gate_between_tests():
    llm_client.reset_local_ollama_gate()
    yield
    llm_client.reset_local_ollama_gate()


def test_openai_api_key_priority_and_missing_key_preflight(monkeypatch):
    monkeypatch.delenv("LLM_PROVIDER", raising=False)
    monkeypatch.delenv("LLM_BASE_URL", raising=False)
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test-openai-priority")
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    cfg = Settings(_env_file=None)
    assert cfg.effective_llm_api_key == "sk-test-openai-priority"
    assert cfg.has_llm_key is True

    # Missing key -> preflight reports missing_api_key cleanly (never falls through to live Ollama)
    get_settings.cache_clear()
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    monkeypatch.setattr(
        llm_client,
        "get_settings",
        lambda: Settings(_env_file=None, llm_provider="openai", llm_base_url="", openai_api_key="", llm_api_key=""),
    )
    status = llm_client.check_llm_connectivity()
    assert status["configured"] is False
    assert status["reachable"] is False
    assert status["error_category"] == "missing_api_key"
    get_settings.cache_clear()


def test_invalid_api_key_authentication_error_triggers_clean_fallback(monkeypatch):
    class AuthenticationError(Exception):
        pass

    class _BadAuthLLM:
        def invoke(self, _messages):
            raise AuthenticationError("Error code: 401 - Incorrect API key provided")

    monkeypatch.setattr(
        llm_client,
        "get_settings",
        lambda: Settings(
            _env_file=None,
            llm_provider="openai",
            llm_base_url="",
            openai_api_key="sk-invalid-key",
            llm_model="gpt-4o-mini",
            llm_verify_connectivity=True,
        ),
    )
    monkeypatch.setattr(llm_client, "get_chat_llm", lambda **_kwargs: _BadAuthLLM())

    preflight = llm_client.check_llm_connectivity()
    assert preflight["configured"] is True
    assert preflight["reachable"] is False
    assert preflight["error_category"] == "authentication_error"

    out = run_fundamental_analysis(
        "AAPL",
        _synthetic_quote("AAPL").model_dump(),
        _synthetic_financials("AAPL").model_dump(),
        preflight_status=preflight,
    )
    assert out.status == "completed"
    assert out.execution_mode == "DETERMINISTIC_FALLBACK"
    assert "401" in (out.fallback_reason or "") or "Invalid API key" in (out.fallback_reason or "")


def test_timeout_and_rate_limit_retry_then_fallback(monkeypatch):
    class RateLimitError(Exception):
        pass

    calls = {"n": 0}

    class _RateLimitedStructured:
        def invoke(self, _messages):
            calls["n"] += 1
            if calls["n"] == 1:
                raise RateLimitError("429 rate limit exceeded")
            raise TimeoutError("Request timed out after 45s")

    class _FakeLLM:
        def with_structured_output(self, _schema):
            return _RateLimitedStructured()

    monkeypatch.setattr(
        llm_client,
        "get_settings",
        lambda: Settings(
            _env_file=None,
            llm_provider="openai",
            llm_base_url="",
            openai_api_key="sk-valid-shape",
            llm_model="gpt-4o-mini",
            llm_max_retries=1,
            llm_verify_connectivity=False,
        ),
    )
    monkeypatch.setattr(llm_client, "get_chat_llm", lambda **_kwargs: _FakeLLM())

    res = llm_client.invoke_structured_llm(
        _TechnicalLLMOutput,
        "System prompt",
        {"ticker": "AAPL"},
    )
    assert calls["n"] == 2
    assert res.mode == "DETERMINISTIC_FALLBACK"
    assert res.retries_used == 1
    assert res.error_category == "timeout_error"
    assert "timed out" in (res.error_detail or "").lower()


def test_validation_error_feedback_retry_recovers_llm_powered(monkeypatch):
    attempts = {"n": 0}
    seen_prompts: list[str] = []

    class _RecoveringStructured:
        def invoke(self, messages):
            attempts["n"] += 1
            seen_prompts.append(messages[-1].content)
            if attempts["n"] == 1:
                # Trigger unsupported claim validation failure on first attempt
                return _TechnicalLLMOutput(
                    momentum_analysis="RSI and MACD show neutral momentum across recent bars.",
                    potential_scenarios=["Hold range", "Breakout above resistance"],
                    explanation="Guaranteed to rise based on SMA 200 is 150.00.",
                )
            return _TechnicalLLMOutput(
                momentum_analysis="RSI(14) near 52 and MACD near signal indicate balanced momentum.",
                potential_scenarios=["Upside continuation above 20-day resistance", "Pullback toward 20-day support"],
                bullish_signals=["Price above SMA 20"],
                bearish_signals=["MACD slightly below signal"],
                historical_observations=["Bollinger Bands and support/resistance derived from 220 bars."],
                explanation="Technical indicators reflect balanced historical momentum without predictive guarantees.",
            )

    class _FakeLLM:
        def with_structured_output(self, _schema):
            return _RecoveringStructured()

    monkeypatch.setattr(
        llm_client,
        "get_settings",
        lambda: Settings(
            _env_file=None,
            llm_provider="openai",
            llm_base_url="",
            openai_api_key="sk-valid-shape",
            llm_model="gpt-4o-mini",
            llm_max_retries=2,
            llm_verify_connectivity=False,
        ),
    )
    monkeypatch.setattr(llm_client, "get_chat_llm", lambda **_kwargs: _FakeLLM())

    df = make_synthetic_ohlcv_df(days=220)
    tech_summary = compute_technical_indicators(df)
    assert tech_summary["latest"]["bb_upper"] is not None
    assert tech_summary["latest"]["support_20d"] is not None

    out = run_technical_analysis(
        "AAPL",
        {"provider": "yfinance", "retrieved_at": "2026-12-26T10:00:00+00:00"},
        tech_summary,
    )
    assert attempts["n"] == 2
    assert "VALIDATION FEEDBACK" in seen_prompts[1]
    assert out.execution_mode == "REAL_LLM"
    assert out.llm_model == "gpt-4o-mini"
    assert out.retry_count == 1
    assert out.schema_validation_status == "VALIDATED"
    assert out.fallback_reason is None


def test_full_langgraph_supervisor_llm_powered_all_four_agents(monkeypatch):
    class _ProbeLLM:
        def invoke(self, _messages):
            class _Msg:
                content = "OK"
            return _Msg()

        def with_structured_output(self, schema_cls):
            class _Runner:
                def invoke(self, _messages):
                    name = schema_cls.__name__
                    if name == "_FundamentalLLMOutput":
                        return _FundamentalLLMOutput(
                            fundamental_outlook="constructive",
                            bullish_factors=["Strong 25% net profit margin and 11% revenue growth"],
                            bearish_factors=["Elevated P/E multiple"],
                            valuation_observations=["Trailing P/E is 28.5x"],
                            balance_sheet_assessment="Manageable 1.1x D/E leverage",
                            cash_flow_assessment="Positive earnings conversion",
                            observations=["Multi-period revenue expanded YoY"],
                            strengths=["High ROE"],
                            weaknesses=["Rich valuation"],
                            explanation="Apple demonstrates strong margins and ROE with moderate leverage.",
                        )
                    if name == "_TechnicalLLMOutput":
                        return _TechnicalLLMOutput(
                            momentum_analysis="RSI and MACD reflect constructive medium-term momentum.",
                            potential_scenarios=["Breakout above 20-day resistance", "Consolidation near SMA 20"],
                            bullish_signals=["Price above SMA 20 and SMA 50"],
                            bearish_signals=["Watch resistance zone"],
                            historical_observations=["Bollinger Bands show normal dispersion"],
                            explanation="Technical structure remains constructive without predictive guarantees.",
                        )
                    if name == "_LLMNewsClassification":
                        return _LLMNewsClassification(
                            items=[
                                NewsItem(
                                    title="Apple beats quarterly expectations",
                                    source="Reuters",
                                    published_at="2026-12-25T12:00:00+00:00",
                                    url="https://example.com/aapl",
                                    sentiment="positive",
                                    category="earnings",
                                    explanation="Strong quarterly results.",
                                )
                            ],
                            positive_catalysts=["Earnings beat"],
                            negative_catalysts=[],
                            market_implications="Supportive post-earnings sentiment.",
                            explanation="Retrieved Reuters coverage reflects positive earnings sentiment.",
                        )
                    if name == "_RiskLLMOutput":
                        return _RiskLLMOutput(
                            explanation="Overall risk remains low-to-moderate given contained volatility and strong margins.",
                            uncertainty_explanation="Historical volatility and market lags introduce residual uncertainty.",
                            alternative_scenarios=[
                                AlternativeScenario(
                                    scenario="Bull Case",
                                    trigger_conditions="Continued services growth",
                                    risk_implication="Controlled drawdown",
                                    caveat="Multiple sensitivity",
                                ),
                                AlternativeScenario(
                                    scenario="Base Case",
                                    trigger_conditions="Steady hardware cycle",
                                    risk_implication="Normal volatility",
                                    caveat="Macro shifts",
                                ),
                                AlternativeScenario(
                                    scenario="Bear Case",
                                    trigger_conditions="Margin compression",
                                    risk_implication="Deeper drawdown",
                                    caveat="Not a worst-case floor",
                                ),
                            ],
                        )
                    # _ConsolidatedNarrative
                    return schema_cls(
                        executive_summary="LLM-synthesized executive summary for Apple Inc. (AAPL).",
                        company_overview="Apple Inc. operates consumer hardware and services ecosystems.",
                        overall_research_conclusion="Balanced multi-agent view grounded in verified data.",
                        ai_generated_interpretations=["All four agents ran in REAL_LLM mode."],
                        unverified_assumptions=["Historical volatility may shift under macro stress."],
                    )
            return _Runner()

    monkeypatch.setattr(
        llm_client,
        "get_settings",
        lambda: Settings(
            _env_file=None,
            llm_provider="openai",
            llm_base_url="",
            openai_api_key="sk-live-test-key",
            llm_model="gpt-4o-mini",
            llm_max_retries=1,
            llm_verify_connectivity=True,
        ),
    )
    monkeypatch.setattr(llm_client, "get_chat_llm", lambda **_kwargs: _ProbeLLM())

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
        retrieved_at="2026-12-26T10:00:00+00:00",
        market_data_timestamp="2026-12-25T21:00:00+00:00",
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
    monkeypatch.setattr(
        supervisor,
        "fetch_company_news",
        lambda s, company_name=None, market=None: {
            "ticker": s,
            "company_name": "Apple Inc.",
            "articles": [
                {
                    "title": "Apple beats quarterly expectations",
                    "source": "Reuters",
                    "published_at": "2026-12-25T12:00:00+00:00",
                    "url": "https://example.com/aapl",
                    "summary": "Apple earnings beat.",
                }
            ],
            "announcements": [],
            "retrieved_at": "2026-12-26T10:00:00+00:00",
            "limitations": [],
        },
    )

    final_state = supervisor.execute_research_workflow("AAPL", "NASDAQ", "1y")
    assert final_state["workflow_status"] == "completed"
    assert final_state["llm_connectivity"]["reachable"] is True
    report = final_state["report"]
    assert report is not None
    assert report["supervisor_summary"]["overall_llm_status"] == "ALL AGENTS USING REAL LLM"
    for agent_key in ("fundamental", "technical", "news", "risk"):
        out = final_state["agent_outputs"][agent_key]
        assert out["execution_mode"] == "REAL_LLM"
        assert out["llm_model"] == "gpt-4o-mini"
        assert out["schema_validation_status"] == "VALIDATED"

    assert report["generation_mode"] == "llm"
    assert report["evaluation_metrics"]["operational_cost_usd"] > 0.0
    assert report["agent_execution_modes"]["fundamental"]["execution_mode"] == "REAL_LLM"


def test_placeholder_api_key_rejected_and_key_redacted(monkeypatch):
    monkeypatch.delenv("LLM_PROVIDER", raising=False)
    monkeypatch.delenv("LLM_BASE_URL", raising=False)
    cfg = Settings(_env_file=None, llm_provider="openai", llm_base_url="", openai_api_key="sk-your-openai-api-key-here")
    assert cfg.is_placeholder_llm_key is True
    assert cfg.has_llm_key is False

    monkeypatch.setattr(llm_client, "get_settings", lambda: cfg)
    status = llm_client.check_llm_connectivity()
    assert status["configured"] is False
    assert status["reachable"] is False
    assert status["error_category"] == "placeholder_api_key"
    assert "sk-your-" not in (status.get("error_message") or "")

    # Verify raw key leakage from OpenAI 401 errors is redacted
    class AuthenticationError(Exception):
        pass

    class _LeakyAuthLLM:
        def invoke(self, _messages):
            raise AuthenticationError(
                "Error code: 401 - Incorrect API key provided: sk-secret1234567890abcdef."
            )

    monkeypatch.setattr(
        llm_client,
        "get_settings",
        lambda: Settings(
            _env_file=None,
            llm_provider="openai",
            llm_base_url="",
            openai_api_key="sk-secret1234567890abcdef",
            llm_verify_connectivity=True,
        ),
    )
    monkeypatch.setattr(llm_client, "get_chat_llm", lambda **_kwargs: _LeakyAuthLLM())
    err_status = llm_client.check_llm_connectivity()
    assert err_status["reachable"] is False
    assert err_status["error_category"] == "authentication_error"
    assert "sk-secret" not in (err_status.get("error_message") or "")


def test_masked_ellipses_key_rejected_as_placeholder(monkeypatch):
    monkeypatch.delenv("LLM_PROVIDER", raising=False)
    monkeypatch.delenv("LLM_BASE_URL", raising=False)
    cfg = Settings(_env_file=None, llm_provider="openai", llm_base_url="", openai_api_key="sk-...t-4A")
    assert cfg.is_placeholder_llm_key is True
    assert cfg.has_llm_key is False

    monkeypatch.setattr(llm_client, "get_settings", lambda: cfg)
    status = llm_client.check_llm_connectivity()
    assert status["configured"] is False
    assert status["reachable"] is False
    assert status["error_category"] == "placeholder_api_key"


def test_local_ollama_free_mode_requires_no_api_key_and_zero_cost(monkeypatch):
    cfg = Settings(
        _env_file=None,
        llm_provider="ollama",
        llm_model="llama3.2",
        openai_api_key="",
        llm_api_key="",
        llm_verify_connectivity=True,
    )
    assert cfg.is_local_ollama is True
    assert cfg.has_llm_key is False
    assert cfg.has_llm_config is True
    assert cfg.resolved_llm_base_url == "http://localhost:11434/v1"
    assert cfg.resolved_llm_api_key == "ollama"

    class _FakeOllamaLLM:
        def invoke(self, _messages):
            class _Msg:
                content = "OK"
            return _Msg()

    monkeypatch.setattr(llm_client, "get_settings", lambda: cfg)
    monkeypatch.setattr(llm_client, "get_chat_llm", lambda **_kwargs: _FakeOllamaLLM())
    status = llm_client.check_llm_connectivity()
    assert status["configured"] is True
    assert status["reachable"] is True
    assert status["provider"] == "ollama"
    assert status["is_free_local"] is True

    from app.services.evaluation_service import compute_evaluation_metrics

    metrics = compute_evaluation_metrics(
        agent_outputs={
            "fundamental": {"status": "completed", "generation_mode": "llm", "llm_model": "llama3.2"},
            "technical": {"status": "completed", "generation_mode": "llm", "llm_model": "llama3.2"},
            "news": {"status": "completed", "generation_mode": "llm", "llm_model": "llama3.2"},
            "risk": {"status": "completed", "generation_mode": "llm", "llm_model": "llama3.2"},
        },
        report_content={"generation_mode": "llm"},
        sources=[],
    )
    assert metrics["operational_cost_usd"] == 0.0


def test_wall_clock_deadline_interrupts_hanging_structured_llm_call(monkeypatch):
    """A transport that never returns must be abandoned at the deadline, not awaited forever."""
    import time as _time

    calls = {"n": 0}

    class _HangingStructured:
        def invoke(self, _messages):
            calls["n"] += 1
            _time.sleep(5.0)
            raise AssertionError("A hanging transport must never complete the call path.")

    class _FakeLLM:
        def with_structured_output(self, _schema):
            return _HangingStructured()

    monkeypatch.setattr(
        llm_client,
        "get_settings",
        lambda: Settings(
            _env_file=None,
            llm_provider="openai",
            llm_base_url="",
            openai_api_key="sk-valid-shape",
            llm_model="gpt-4o-mini",
            llm_max_retries=1,
            llm_timeout_seconds=0.25,
            llm_verify_connectivity=False,
        ),
    )
    monkeypatch.setattr(llm_client, "get_chat_llm", lambda **_kwargs: _FakeLLM())

    started = _time.perf_counter()
    res = llm_client.invoke_structured_llm(
        _TechnicalLLMOutput,
        "System prompt",
        {"ticker": "AAPL"},
    )
    elapsed = _time.perf_counter() - started

    assert elapsed < 4.0
    assert res.mode == "DETERMINISTIC_FALLBACK"
    assert res.data is None
    assert res.error_category == "timeout_error"
    assert "wall-clock deadline" in (res.error_detail or "")
    assert res.validation_status == "NOT_RUN"
    assert res.retries_used == 1
    assert calls["n"] == 2


def test_connectivity_probe_wall_clock_timeout_falls_back_fast(monkeypatch):
    """The pre-flight probe must honor the same hard deadline as structured calls."""
    import time as _time

    class _HangingProbeLLM:
        def invoke(self, _messages):
            _time.sleep(5.0)
            raise AssertionError("Probe must be abandoned at the deadline.")

    monkeypatch.setattr(
        llm_client,
        "get_settings",
        lambda: Settings(
            _env_file=None,
            llm_provider="openai",
            llm_base_url="",
            openai_api_key="sk-valid-shape",
            llm_model="gpt-4o-mini",
            llm_timeout_seconds=0.2,
            llm_verify_connectivity=True,
        ),
    )
    monkeypatch.setattr(llm_client, "get_chat_llm", lambda **_kwargs: _HangingProbeLLM())

    started = _time.perf_counter()
    status = llm_client.check_llm_connectivity()
    elapsed = _time.perf_counter() - started

    assert elapsed < 3.0
    assert status["configured"] is True
    assert status["reachable"] is False
    assert status["error_category"] == "timeout_error"
    assert "wall-clock deadline" in (status.get("error") or "")


def test_agent_timeout_reports_not_run_schema_status_and_falls_back(monkeypatch):
    """Agent-level timeout must degrade to deterministic output marked NOT_RUN, never VALIDATED."""

    class _TimingOutStructured:
        def invoke(self, _messages):
            raise TimeoutError("Request timed out after 45s")

    class _FakeLLM:
        def with_structured_output(self, _schema):
            return _TimingOutStructured()

    monkeypatch.setattr(
        llm_client,
        "get_settings",
        lambda: Settings(
            _env_file=None,
            llm_provider="openai",
            llm_base_url="",
            openai_api_key="sk-valid-shape",
            llm_model="gpt-4o-mini",
            llm_max_retries=1,
            llm_verify_connectivity=False,
        ),
    )
    monkeypatch.setattr(llm_client, "get_chat_llm", lambda **_kwargs: _FakeLLM())

    out = run_technical_analysis(
        "AAPL",
        {"provider": "yfinance", "retrieved_at": "2026-12-26T10:00:00+00:00"},
        compute_technical_indicators(make_synthetic_ohlcv_df(days=220)),
    )
    assert out.status == "completed"
    assert out.execution_mode == "DETERMINISTIC_FALLBACK"
    assert out.schema_validation_status == "NOT_RUN"
    assert "timed out" in (out.fallback_reason or "").lower()
    assert out.explanation  # deterministic narrative still produced


def test_news_agent_never_claims_validated_schema_when_llm_did_not_run():
    """Unavailable/empty news bundles must report NOT_RUN, not a fabricated VALIDATED status."""
    empty_bundle = {
        "articles": [],
        "announcements": [],
        "retrieved_at": "2026-12-26T10:00:00+00:00",
        "limitations": [],
    }
    out = run_news_analysis("AAPL", empty_bundle)
    assert out.status == "completed"
    assert out.execution_mode == "DETERMINISTIC_FALLBACK"
    assert out.schema_validation_status == "NOT_RUN"
    assert "No retrieved news" in (out.fallback_reason or "")
    assert out.positive_news == [] and out.negative_news == []

    failed_bundle = {
        "ticker": "AAPL",
        "articles": [],
        "announcements": [],
        "retrieval_failed": True,
        "error": "news provider timed out after retries",
        "retrieved_at": "2026-12-26T10:00:00+00:00",
        "limitations": [],
    }
    unavailable = run_news_analysis("AAPL", failed_bundle)
    assert unavailable.status == "unavailable"
    assert unavailable.schema_validation_status == "NOT_RUN"
    assert unavailable.execution_mode == "DETERMINISTIC_FALLBACK"
    assert unavailable.positive_news == [] and unavailable.negative_news == []
    assert "no headlines" in unavailable.explanation.lower() or "unavailable" in unavailable.explanation.lower()


def test_provider_specific_model_defaults(monkeypatch):
    monkeypatch.delenv("LLM_MODEL", raising=False)
    monkeypatch.delenv("LLM_PROVIDER", raising=False)

    ollama_default = Settings(_env_file=None, llm_provider="ollama")
    assert ollama_default.llm_model == "llama3.2"

    ollama_override = Settings(_env_file=None, llm_provider="ollama", llm_model="qwen2.5")
    assert ollama_override.llm_model == "qwen2.5"

    openai_default = Settings(_env_file=None, llm_provider="openai")
    assert openai_default.llm_model == "gpt-4o-mini"

    auto_default = Settings(_env_file=None)
    assert auto_default.llm_model == "gpt-4o-mini"


def test_ollama_unsupported_tool_calling_falls_back_to_validated_json_mode(monkeypatch):
    import json as _json

    # The module-level load_dotenv() may have injected LLM_MODEL/LLM_PROVIDER from
    # backend/.env into os.environ before this test runs.  Clear them so that
    # Settings(_env_file=None, llm_provider="ollama") sees the class defaults and
    # the Ollama model default validator sets llm_model="llama3.2" as expected.
    monkeypatch.delenv("LLM_MODEL", raising=False)
    monkeypatch.delenv("LLM_PROVIDER", raising=False)
    monkeypatch.delenv("LLM_BASE_URL", raising=False)

    class _NoToolsStructured:
        def invoke(self, _messages):
            raise RuntimeError("BadRequestError: llama3.2 does not support tools")

    class _JsonBoundLLM:
        def invoke(self, _messages):
            class _Msg:
                content = "```json\n" + _json.dumps(
                    {
                        "momentum_analysis": "RSI(14) near 52 indicates neutral-to-constructive momentum.",
                        "potential_scenarios": ["Range hold", "Upside breakout"],
                        "bullish_signals": ["Price above SMA 20"],
                        "bearish_signals": ["Near resistance"],
                        "historical_observations": ["Volatility remains contained."],
                        "explanation": "Technical indicators reflect balanced historical momentum without guarantees.",
                    }
                ) + "\n```"
            return _Msg()

    class _OllamaFakeLLM:
        def with_structured_output(self, _schema):
            return _NoToolsStructured()

        def bind(self, **_kwargs):
            return _JsonBoundLLM()

    monkeypatch.setattr(
        llm_client,
        "get_settings",
        lambda: Settings(_env_file=None, llm_provider="ollama", llm_verify_connectivity=False),
    )
    monkeypatch.setattr(llm_client, "get_chat_llm", lambda **_kwargs: _OllamaFakeLLM())

    res = llm_client.invoke_structured_llm(_TechnicalLLMOutput, "System prompt", {"ticker": "AAPL"})
    assert res.mode == "REAL_LLM"
    assert res.model_name == "llama3.2"
    assert res.validation_status == "VALIDATED"
    assert isinstance(res.data, _TechnicalLLMOutput)


def test_ollama_json_fallback_rejects_malformed_json_and_recovers_or_fails(monkeypatch):
    import json as _json

    attempts = {"n": 0}
    seen_prompts: list[str] = []

    class _RecoveringRawLLM:
        def with_structured_output(self, _schema):
            raise NotImplementedError("with_structured_output unavailable")

        def invoke(self, messages):
            attempts["n"] += 1
            seen_prompts.append(messages[-1].content)

            class _Msg:
                pass

            msg = _Msg()
            if attempts["n"] == 1:
                msg.content = "{malformed json"
            else:
                msg.content = _json.dumps(
                    {
                        "momentum_analysis": "RSI and MACD show balanced momentum across bars.",
                        "potential_scenarios": ["Hold range"],
                        "bullish_signals": [],
                        "bearish_signals": [],
                        "historical_observations": [],
                        "explanation": "Technical signals indicate mixed historical momentum only.",
                    }
                )
            return msg

    monkeypatch.setattr(
        llm_client,
        "get_settings",
        lambda: Settings(_env_file=None, llm_provider="ollama", llm_max_retries=1, llm_verify_connectivity=False),
    )
    monkeypatch.setattr(llm_client, "get_chat_llm", lambda **_kwargs: _RecoveringRawLLM())

    recovered = llm_client.invoke_structured_llm(_TechnicalLLMOutput, "System", {"ticker": "AAPL"})
    assert attempts["n"] == 2
    assert "VALIDATION FEEDBACK" in seen_prompts[1]
    assert recovered.mode == "REAL_LLM"
    assert recovered.retries_used == 1
    assert recovered.validation_status == "VALIDATED"

    class _AlwaysMalformedRawLLM:
        def with_structured_output(self, _schema):
            raise NotImplementedError("with_structured_output unavailable")

        def invoke(self, _messages):
            class _Msg:
                content = "not valid json at all"
            return _Msg()

    monkeypatch.setattr(llm_client, "get_chat_llm", lambda **_kwargs: _AlwaysMalformedRawLLM())
    failed = llm_client.invoke_structured_llm(_TechnicalLLMOutput, "System", {"ticker": "AAPL"})
    assert failed.mode == "DETERMINISTIC_FALLBACK"
    assert failed.data is None
    assert failed.validation_status == "VALIDATION_FAILED"
    assert failed.error_category == "validation_error"
    assert failed.retries_used == 1


def test_supervisor_status_distinguishes_unconfigured_vs_api_connection_failed():
    base_state = {
        "normalized_ticker": "AAPL",
        "market": "NASDAQ",
        "period": "1y",
        "quote_data": {"company_name": "Apple Inc.", "current_price": 195.0, "currency": "USD"},
        "agent_outputs": {
            "fundamental": {"agent_name": "Fundamental Analysis", "status": "completed", "execution_mode": "DETERMINISTIC_FALLBACK"},
            "technical": {"agent_name": "Technical Analysis", "status": "completed", "execution_mode": "DETERMINISTIC_FALLBACK"},
            "news": {"agent_name": "News Analysis", "status": "completed", "execution_mode": "DETERMINISTIC_FALLBACK"},
            "risk": {"agent_name": "Risk Analysis", "status": "completed", "execution_mode": "DETERMINISTIC_FALLBACK"},
        },
        "sources": [],
    }

    unconfigured_report = supervisor.generate_consolidated_report_node(
        {
            **base_state,
            "llm_connectivity": {
                "configured": False,
                "reachable": False,
                "error_category": "missing_api_key",
                "error": "No LLM configured.",
            },
        }
    )["report"]
    assert unconfigured_report["supervisor_summary"]["overall_llm_status"] == "DETERMINISTIC FALLBACK (LLM NOT CONFIGURED)"

    conn_failed_report = supervisor.generate_consolidated_report_node(
        {
            **base_state,
            "llm_connectivity": {
                "configured": True,
                "reachable": False,
                "error_category": "connection_error",
                "error": "Connection refused.",
            },
        }
    )["report"]
    assert conn_failed_report["supervisor_summary"]["overall_llm_status"] == "API CONNECTION FAILED"

    placeholder_report = supervisor.generate_consolidated_report_node(
        {
            **base_state,
            "llm_connectivity": {
                "configured": False,
                "reachable": False,
                "error_category": "placeholder_api_key",
                "error": "Placeholder key.",
            },
        }
    )["report"]
    assert placeholder_report["supervisor_summary"]["overall_llm_status"] == "INVALID / PLACEHOLDER API KEY"


def test_news_agent_retry_preserves_recovered_sec_announcements_in_extra_sources(monkeypatch):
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
        retrieved_at="2026-12-26T10:00:00+00:00",
        market_data_timestamp="2026-12-25T21:00:00+00:00",
        source_url="https://finance.yahoo.com/quote/AAPL",
        limitations=[],
    )

    monkeypatch.setattr(supervisor, "get_stock_quote", lambda s, m=None: _synthetic_quote(s))
    monkeypatch.setattr(supervisor, "get_stock_history", lambda s, period="1y", market=None: (hist_resp, tech_summary))
    monkeypatch.setattr(supervisor, "get_stock_financials", lambda s, market=None, include_peers=True: _synthetic_financials(s))
    monkeypatch.setattr(
        supervisor,
        "check_llm_connectivity",
        lambda: {"configured": False, "reachable": False, "error_category": "missing_api_key", "error": None},
    )

    calls = {"n": 0}

    def _flaky_news(symbol, company_name=None, market=None):
        calls["n"] += 1
        if calls["n"] <= 2:
            # First two attempts inside collect_stock_data_node _with_retries fail
            raise RuntimeError("Transient RSS timeout")
        # Retry inside run_news_agent_node succeeds with an article and an SEC announcement
        return {
            "ticker": symbol,
            "articles": [
                {
                    "title": "Apple announces new product cycle",
                    "source": "Reuters",
                    "published_at": "2026-12-25T10:00:00+00:00",
                    "url": "https://example.com/apple-news",
                    "summary": "Product expansion.",
                }
            ],
            "announcements": [
                {
                    "title": "[8-K] AAPL 8-K filing (2026-12-24)",
                    "source": "SEC EDGAR",
                    "published_at": "2026-12-24T00:00:00+00:00",
                    "url": "https://www.sec.gov/Archives/edgar/data/320193/000032019326000001/a8k.htm",
                    "summary": "Official SEC Form 8-K filing.",
                    "is_official_announcement": True,
                }
            ],
            "retrieved_at": "2026-12-26T10:00:00+00:00",
            "limitations": [],
        }

    monkeypatch.setattr(supervisor, "fetch_company_news", _flaky_news)

    final_state = supervisor.execute_research_workflow("AAPL", "NASDAQ", "1y")
    assert calls["n"] >= 3
    announcement_sources = [
        s for s in final_state["sources"] if s.get("source_type") == "announcement"
    ]
    assert any("[8-K] AAPL 8-K filing" in s.get("title", "") for s in announcement_sources)
    assert any(
        "sec.gov" in (s.get("source_url") or "") for s in announcement_sources
    )
    report_refs = final_state["report"]["data_source_references"]
    assert any("[8-K] AAPL 8-K filing" in ref.get("title", "") for ref in report_refs)


def test_local_ollama_concurrency_is_bounded_and_serializes_parallel_agents(monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    import threading
    import time as _time

    llm_client.reset_local_ollama_gate()
    lock = threading.Lock()
    state = {"active": 0, "max_active": 0, "calls": 0}

    class _SlowSerialOllamaStructured:
        def invoke(self, _messages):
            with lock:
                state["active"] += 1
                state["max_active"] = max(state["max_active"], state["active"])
                state["calls"] += 1
            try:
                _time.sleep(0.18)
                return _TechnicalLLMOutput(
                    momentum_analysis="RSI and MACD reflect balanced historical momentum.",
                    potential_scenarios=["Consolidation", "Breakout above resistance"],
                    bullish_signals=["Price above SMA 20"],
                    bearish_signals=["Resistance overhead"],
                    historical_observations=["Serialized Ollama inference succeeded cleanly."],
                    explanation="Indicators summarize historical price structure without guarantees.",
                )
            finally:
                with lock:
                    state["active"] -= 1

    class _FakeOllamaLLM:
        def with_structured_output(self, _schema):
            return _SlowSerialOllamaStructured()

    # Notice: each call takes 0.18s; 3 concurrent calls serialized = 0.54s > 0.30s per-call timeout,
    # so queued agents must receive their full per-call execution budget once inside the slot.
    monkeypatch.setattr(
        llm_client,
        "get_settings",
        lambda: Settings(
            _env_file=None,
            llm_provider="ollama",
            llm_model="llama3.2",
            llm_timeout_seconds=0.30,
            llm_max_retries=1,
            llm_verify_connectivity=False,
        ),
    )
    monkeypatch.setattr(llm_client, "get_chat_llm", lambda **_kwargs: _FakeOllamaLLM())

    try:
        with ThreadPoolExecutor(max_workers=3) as pool:
            futures = [
                pool.submit(
                    llm_client.invoke_structured_llm,
                    _TechnicalLLMOutput,
                    "System prompt",
                    {"ticker": "AAPL", "agent_slot": i},
                )
                for i in range(3)
            ]
            results = [f.result(timeout=5.0) for f in futures]

        assert state["calls"] == 3
        assert state["max_active"] == 1
        assert all(r.mode == "REAL_LLM" for r in results)
        assert all(r.validation_status == "VALIDATED" for r in results)
    finally:
        llm_client.reset_local_ollama_gate()


def test_local_ollama_timed_out_worker_prevents_retry_pileup_and_reports_clean_fallback(monkeypatch):
    import threading
    import time as _time

    llm_client.reset_local_ollama_gate()
    lock = threading.Lock()
    state = {"active": 0, "max_active": 0, "calls": 0}
    worker_finished = threading.Event()

    class _HangingOllamaStructured:
        def invoke(self, _messages):
            with lock:
                state["active"] += 1
                state["max_active"] = max(state["max_active"], state["active"])
                state["calls"] += 1
            try:
                _time.sleep(0.9)
                raise AssertionError("Hanging transport exceeded deadline.")
            finally:
                with lock:
                    state["active"] -= 1
                worker_finished.set()

    class _FakeHangingOllamaLLM:
        def with_structured_output(self, _schema):
            return _HangingOllamaStructured()

    monkeypatch.setattr(
        llm_client,
        "get_settings",
        lambda: Settings(
            _env_file=None,
            llm_provider="ollama",
            llm_model="llama3.2",
            llm_timeout_seconds=0.22,
            llm_max_retries=2,
            llm_verify_connectivity=False,
        ),
    )
    monkeypatch.setattr(llm_client, "get_chat_llm", lambda **_kwargs: _FakeHangingOllamaLLM())

    try:
        t0 = _time.perf_counter()
        first = llm_client.invoke_structured_llm(
            _TechnicalLLMOutput,
            "System prompt",
            {"ticker": "AAPL"},
        )
        first_elapsed = _time.perf_counter() - t0

        # Must fail fast to deterministic fallback with zero uncontrolled timeout retries
        assert first_elapsed < 0.7
        assert first.mode == "DETERMINISTIC_FALLBACK"
        assert first.validation_status == "NOT_RUN"
        assert first.error_category == "timeout_error"
        assert first.retries_used == 0
        assert state["calls"] == 1

        # A follow-up caller while the abandoned worker is still running must queue/timeout
        # cleanly rather than opening a second concurrent request onto Ollama.
        second = llm_client.invoke_structured_llm(
            _TechnicalLLMOutput,
            "System prompt",
            {"ticker": "AAPL"},
        )
        assert second.mode == "DETERMINISTIC_FALLBACK"
        assert second.error_category == "timeout_error"
        assert second.validation_status == "NOT_RUN"
        assert state["max_active"] == 1

        worker_finished.wait(timeout=2.0)
    finally:
        llm_client.reset_local_ollama_gate()


def test_local_ollama_connectivity_probe_wall_clock_timeout(monkeypatch):
    """Hanging local Ollama connectivity probes fail fast and guard the slot against concurrent probes."""
    import threading
    import time as _time

    worker_finished = threading.Event()

    class _HangingOllamaProbe:
        def invoke(self, _messages):
            try:
                _time.sleep(0.8)
                raise AssertionError("Hanging Ollama probe exceeded deadline.")
            finally:
                worker_finished.set()

    monkeypatch.setattr(
        llm_client,
        "get_settings",
        lambda: Settings(
            _env_file=None,
            llm_provider="ollama",
            llm_model="llama3.2",
            llm_timeout_seconds=0.2,
            llm_verify_connectivity=True,
        ),
    )
    monkeypatch.setattr(llm_client, "get_chat_llm", lambda **_kwargs: _HangingOllamaProbe())

    t0 = _time.perf_counter()
    first = llm_client.check_llm_connectivity()
    elapsed = _time.perf_counter() - t0
    assert elapsed < 0.7
    assert first["configured"] is True
    assert first["reachable"] is False
    assert first["error_category"] == "timeout_error"
    assert "wall-clock deadline" in (first.get("error") or "")

    # Second immediate probe while abandoned worker still runs must hit busy slot deadline cleanly
    second = llm_client.check_llm_connectivity()
    assert second["configured"] is True
    assert second["reachable"] is False
    assert second["error_category"] == "timeout_error"
    assert "wall-clock deadline" in (second.get("error") or "")

    worker_finished.wait(timeout=2.0)


def test_local_ollama_measures_queue_wait_separately_from_inference_time(monkeypatch):
    """Queued parallel agents must wait without losing inference deadline, and queue_wait_ms vs inference_ms are separated."""
    from concurrent.futures import ThreadPoolExecutor
    import time as _time

    class _SerialSlowOllamaLLM:
        def with_structured_output(self, _schema):
            class _Runner:
                def invoke(self, _messages):
                    _time.sleep(0.15)
                    return _TechnicalLLMOutput(
                        momentum_analysis="RSI and MACD remain balanced across sessions.",
                        potential_scenarios=["Consolidation", "Resistance test"],
                        bullish_signals=["Price above SMA 20"],
                        bearish_signals=["Resistance overhead"],
                        historical_observations=["Timed inference completed."],
                        explanation="Indicators summarize historical price structure without predictive guarantees.",
                    )
            return _Runner()

    monkeypatch.setattr(
        llm_client,
        "get_settings",
        lambda: Settings(
            _env_file=None,
            llm_provider="ollama",
            llm_model="llama3.2",
            llm_timeout_seconds=0.35,
            llm_max_retries=1,
            llm_verify_connectivity=False,
        ),
    )
    monkeypatch.setattr(llm_client, "get_chat_llm", lambda **_kwargs: _SerialSlowOllamaLLM())

    with ThreadPoolExecutor(max_workers=3) as pool:
        futures = [
            pool.submit(
                llm_client.invoke_structured_llm,
                _TechnicalLLMOutput,
                "System prompt",
                {"ticker": "AAPL", "slot": i},
            )
            for i in range(3)
        ]
        results = [f.result(timeout=5.0) for f in futures]

    assert all(r.mode == "REAL_LLM" for r in results)
    assert all(r.validation_status == "VALIDATED" for r in results)
    # Inference per call is ~150ms (< 350ms deadline), while queued calls accrue queue_wait_ms >= 100ms
    assert all(100.0 <= r.inference_ms < 350.0 for r in results)
    waits = sorted(r.queue_wait_ms for r in results)
    assert waits[0] < 80.0
    assert waits[-1] >= 150.0


def test_local_ollama_prefers_json_mode_and_compacts_news_payload(monkeypatch):
    """Local Ollama ChatOpenAI clients use direct JSON mode and compact news IDs while preserving full source URLs."""
    import json as _json

    captured = {"tool_called": False, "bind_kwargs": None, "user_prompt": ""}

    class _BoundJsonRunner:
        def invoke(self, messages):
            captured["user_prompt"] = messages[-1].content

            class _Msg:
                content = _json.dumps(
                    {
                        "classifications": [
                            {
                                "id": i,
                                "sentiment": "positive" if i % 2 == 0 else "neutral",
                                "category": "earnings" if i == 0 else "general",
                                "explanation": "Classified from headline.",
                            }
                            for i in range(6)
                        ],
                        "positive_catalysts": ["Strong quarterly revenue"],
                        "negative_catalysts": [],
                        "market_implications": "Constructive near-term earnings tone.",
                        "explanation": "Reviewed recent coverage and official filings for AAPL.",
                    }
                )
            return _Msg()

    class _ChatOpenAIShapedOllama:
        def with_structured_output(self, _schema):
            captured["tool_called"] = True
            raise AssertionError("Direct JSON mode should be preferred over tool calling on local Ollama.")

        def bind(self, **kwargs):
            captured["bind_kwargs"] = kwargs
            return _BoundJsonRunner()

        def invoke(self, _messages):
            return _BoundJsonRunner().invoke(_messages)

    monkeypatch.setattr(
        llm_client,
        "get_settings",
        lambda: Settings(
            _env_file=None,
            llm_provider="ollama",
            llm_model="llama3.2",
            llm_verify_connectivity=False,
        ),
    )
    monkeypatch.setattr(llm_client, "get_chat_llm", lambda **_kwargs: _ChatOpenAIShapedOllama())

    articles = [
        {
            "title": f"Apple quarterly headline {i}",
            "source": "Reuters",
            "published_at": f"2026-12-{10 + i:02d}T12:00:00+00:00",
            "url": f"https://example.com/very-long-redirect-path/{i}/" + ("x" * 120),
            "summary": "Long article summary " + ("detail " * 40),
        }
        for i in range(10)
    ]
    bundle = {
        "ticker": "AAPL",
        "company_name": "Apple Inc.",
        "articles": articles,
        "announcements": [],
        "retrieved_at": "2026-12-26T10:00:00+00:00",
        "limitations": [],
    }

    out = run_news_analysis("AAPL", bundle)
    assert captured["tool_called"] is False
    assert captured["bind_kwargs"] == {"response_format": {"type": "json_object"}}
    assert "very-long-redirect-path" not in captured["user_prompt"]
    assert out.execution_mode == "REAL_LLM"
    assert out.schema_validation_status == "VALIDATED"
    all_out_items = out.positive_news + out.negative_news + out.neutral_news
    assert len(all_out_items) == 10
    assert all(item.url and "very-long-redirect-path" in item.url for item in all_out_items)
    assert all(item.published_at for item in all_out_items)


def test_compact_schema_spec_expands_nested_models_and_literals():
    import json as _json
    from app.agents.news_agent import _CompactNewsLLMOutput
    from app.agents.risk_agent import _RiskLLMOutput

    news_spec = llm_client._compact_schema_spec(_CompactNewsLLMOutput)
    json_part = news_spec.split("Allowed enum values", 1)[0].strip()
    parsed_news_tpl = _json.loads(json_part)
    sample_item = parsed_news_tpl["classifications"][0]
    assert sample_item["sentiment"] in {"positive", "negative", "neutral"}
    assert "|" not in sample_item["sentiment"]
    assert sample_item["category"] in {
        "earnings",
        "acquisition_merger",
        "regulatory",
        "capital_allocation",
        "official_filing",
        "general",
    }
    assert "|" not in sample_item["category"]
    assert '["positive", "negative", "neutral"]' in news_spec

    risk_spec = llm_client._compact_schema_spec(_RiskLLMOutput)
    for required_key in ('"alternative_scenarios"', '"scenario"', '"trigger_conditions"', '"risk_implication"', '"caveat"'):
        assert required_key in risk_spec
    assert '["Bull Case", "Base Case", "Bear Case"]' in risk_spec


def test_pipe_separated_enum_values_are_rejected_and_fall_back_safely(monkeypatch):
    """Pipe-separated enum strings from small local models must never pass validation."""
    import json as _json

    calls = {"n": 0}
    prompts: list[str] = []

    class _PipeEnumOllamaLLM:
        def bind(self, **_kwargs):
            return self

        def invoke(self, messages):
            calls["n"] += 1
            prompts.append(messages[-1].content)

            class _Msg:
                content = _json.dumps(
                    {
                        "classifications": [
                            {
                                "id": 0,
                                "sentiment": "positive|negative|neutral",
                                "category": "earnings|acquisition_merger|official_filing",
                                "explanation": "Sample output copied enum placeholder.",
                            }
                        ],
                        "positive_catalysts": ["M&A announcement"],
                        "negative_catalysts": [],
                        "market_implications": "Market reaction depends on deal terms.",
                        "explanation": "Reviewed recent news coverage for the company.",
                    }
                )
            return _Msg()

    monkeypatch.setattr(
        llm_client,
        "get_settings",
        lambda: Settings(
            _env_file=None,
            llm_provider="ollama",
            llm_model="llama3.2",
            llm_max_retries=1,
            llm_verify_connectivity=False,
        ),
    )
    monkeypatch.setattr(llm_client, "get_chat_llm", lambda **_kwargs: _PipeEnumOllamaLLM())

    bundle = {
        "articles": [
            {
                "title": "SampleCo announces acquisition of BetaCloud for $1.5B",
                "source": "PR Newswire",
                "published_at": "2026-12-05T14:00:00+00:00",
                "url": "https://example.com/pr/acquisition",
                "summary": "SampleCo entered an agreement to acquire BetaCloud.",
                "is_official_announcement": True,
            }
        ],
        "announcements": [],
        "retrieved_at": "2026-12-08T10:00:00+00:00",
        "limitations": [],
    }

    out = run_news_analysis("SMPL", bundle)
    assert calls["n"] == 2
    assert "NEVER return pipe-separated choices" in prompts[1]
    assert out.execution_mode == "DETERMINISTIC_FALLBACK"
    assert out.schema_validation_status == "VALIDATION_FAILED"
    assert out.event_breakdown["acquisition_merger"] == 1
    assert any(evt.event_type == "acquisition_merger" for evt in out.corporate_events)


def test_compact_news_preserves_acquisition_category_over_generic_llm_label(monkeypatch):
    """If an official M&A announcement is labeled official_filing/general by the LLM, acquisition_merger is preserved."""
    import json as _json

    class _GenericBucketOllamaLLM:
        def bind(self, **_kwargs):
            return self

        def invoke(self, _messages):
            class _Msg:
                content = _json.dumps(
                    {
                        "classifications": [
                            {
                                "id": 0,
                                "sentiment": "positive",
                                "category": "official_filing",
                                "explanation": "Official press release on corporate transaction.",
                            }
                        ],
                        "positive_catalysts": ["Strategic acquisition"],
                        "negative_catalysts": [],
                        "market_implications": "May expand product footprint.",
                        "explanation": "Analyzed company acquisition announcement.",
                    }
                )
            return _Msg()

    monkeypatch.setattr(
        llm_client,
        "get_settings",
        lambda: Settings(
            _env_file=None,
            llm_provider="ollama",
            llm_model="llama3.2",
            llm_verify_connectivity=False,
        ),
    )
    monkeypatch.setattr(llm_client, "get_chat_llm", lambda **_kwargs: _GenericBucketOllamaLLM())

    bundle = {
        "articles": [
            {
                "title": "SampleCo announces acquisition of BetaCloud for $1.5B",
                "source": "PR Newswire",
                "published_at": "2026-12-05T14:00:00+00:00",
                "url": "https://example.com/pr/acquisition",
                "summary": "SampleCo entered a definitive agreement to acquire BetaCloud.",
                "is_official_announcement": True,
            }
        ],
        "announcements": [],
        "retrieved_at": "2026-12-08T10:00:00+00:00",
        "limitations": [],
    }

    out = run_news_analysis("SMPL", bundle)
    assert out.execution_mode == "REAL_LLM"
    assert out.schema_validation_status == "VALIDATED"
    assert out.event_breakdown["acquisition_merger"] == 1
    assert any(evt.event_type == "acquisition_merger" for evt in out.corporate_events)


def test_compact_news_preserves_acquisition_when_llm_returns_unsupported_specific_category(monkeypatch):
    """If an acquisition headline with zero earnings cues is mislabeled 'earnings' by the LLM, acquisition_merger survives."""
    import json as _json

    captured = {"user_prompt": "", "system_prompt": ""}

    class _MislabeledEarningsOllamaLLM:
        def bind(self, **_kwargs):
            return self

        def invoke(self, messages):
            captured["system_prompt"] = messages[0].content
            captured["user_prompt"] = messages[-1].content

            class _Msg:
                content = _json.dumps(
                    {
                        "classifications": [
                            {
                                "id": 0,
                                "sentiment": "positive",
                                "category": "earnings",
                                "explanation": "Expansion deal described as positive catalyst.",
                            }
                        ],
                        "positive_catalysts": ["Strategic acquisition"],
                        "negative_catalysts": [],
                        "market_implications": "May expand product footprint.",
                        "explanation": "Analyzed company acquisition announcement.",
                    }
                )
            return _Msg()

    monkeypatch.setattr(
        llm_client,
        "get_settings",
        lambda: Settings(
            _env_file=None,
            llm_provider="ollama",
            llm_model="llama3.2",
            llm_verify_connectivity=False,
        ),
    )
    monkeypatch.setattr(llm_client, "get_chat_llm", lambda **_kwargs: _MislabeledEarningsOllamaLLM())

    bundle = {
        "articles": [
            {
                "title": "SampleCo announces acquisition of BetaCloud for $1.5B growth expansion",
                "source": "PR Newswire",
                "published_at": "2026-12-05T14:00:00+00:00",
                "url": "https://example.com/pr/acquisition",
                "summary": "SampleCo entered a definitive agreement to acquire BetaCloud.",
                "is_official_announcement": True,
            }
        ],
        "announcements": [
            {
                "title": "[8-K] Current report filing for BetaCloud acquisition",
                "source": "SEC EDGAR",
                "published_at": "2026-12-05T14:30:00+00:00",
                "url": "https://www.sec.gov/Archives/edgar/data/example-8k",
                "summary": "Official SEC Form 8-K filing.",
                "is_official_announcement": True,
            }
        ],
        "retrieved_at": "2026-12-08T10:00:00+00:00",
        "limitations": [],
    }

    out = run_news_analysis("SMPL", bundle)
    assert '"category": "general"' in captured["system_prompt"]
    assert out.execution_mode == "REAL_LLM"
    assert out.schema_validation_status == "VALIDATED"
    assert out.event_breakdown["acquisition_merger"] == 1
    assert any(evt.event_type == "acquisition_merger" for evt in out.corporate_events)
    assert any(evt.source == "SEC EDGAR" for evt in out.corporate_events)


def test_news_pipeline_preserves_acquisition_despite_wrong_specific_llm_categories_and_word_substrings(monkeypatch):
    """Deterministic full-pipeline regression test: wrong LLM specific labels & word substrings never drop M&A."""
    import json as _json

    class _WrongSpecificCategoryLLM:
        def bind(self, **_kwargs):
            return self

        def invoke(self, _messages):
            class _Msg:
                content = _json.dumps(
                    {
                        "classifications": [
                            {
                                "id": 0,
                                # Bank/steps contain substrings 'ban'/'eps', and LLM picks regulatory/earnings wrongly
                                "sentiment": "positive",
                                "category": "regulatory",
                                "explanation": "Bank steps up M&A strategy.",
                            },
                            {
                                "id": 1,
                                "sentiment": "positive",
                                "category": "capital_allocation",
                                "explanation": "Strong quarterly earnings.",
                            },
                        ],
                        "positive_catalysts": ["Merger transaction announced"],
                        "negative_catalysts": [],
                        "market_implications": "Scale expansion catalyst.",
                        "explanation": "Reviewed merger and earnings headlines deterministically.",
                    }
                )
            return _Msg()

    monkeypatch.setattr(
        llm_client,
        "get_settings",
        lambda: Settings(
            _env_file=None,
            llm_provider="ollama",
            llm_model="llama3.2",
            llm_verify_connectivity=False,
        ),
    )
    monkeypatch.setattr(llm_client, "get_chat_llm", lambda **_kwargs: _WrongSpecificCategoryLLM())

    bundle = {
        "ticker": "BANK",
        "company_name": "BankCorp Regional",
        "articles": [
            {
                "title": "BankCorp (BANK) steps up merger and acquisition of FinTech Co",
                "source": "PR Newswire",
                "published_at": "2026-12-05T14:00:00+00:00",
                "url": "https://example.com/pr/bank-merger",
                "summary": "The bank keeps expanding via a definitive acquisition deal.",
                "is_official_announcement": True,
            },
            {
                "title": "BankCorp posts Q4 earnings beat with revenue growth",
                "source": "Reuters",
                "published_at": "2026-12-04T20:00:00+00:00",
                "url": "https://example.com/news/q4",
                "summary": "Quarterly profit rose 15%.",
                "is_official_announcement": False,
            },
        ],
        "announcements": [],
        "retrieved_at": "2026-12-08T10:00:00+00:00",
        "limitations": [],
    }

    out = run_news_analysis("BANK", bundle)
    assert out.execution_mode == "REAL_LLM"
    assert out.schema_validation_status == "VALIDATED"
    assert out.event_breakdown["acquisition_merger"] == 1
    assert out.event_breakdown["earnings"] == 1
    assert out.event_breakdown["regulatory"] == 0
    assert any(evt.event_type == "acquisition_merger" for evt in out.corporate_events)


def test_compact_news_schema_rejects_placeholder_and_short_explanations(monkeypatch):
    import json
    from app.agents.news_agent import _CompactNewsLLMOutput

    for bad_text in ("string", "N/A", "too short"):
        with pytest.raises(ValidationError):
            _CompactNewsLLMOutput.model_validate(
                {
                    "classifications": [
                        {
                            "id": 0,
                            "sentiment": "neutral",
                            "category": "general",
                            "explanation": "Company issued a routine press release.",
                        }
                    ],
                    "positive_catalysts": [],
                    "negative_catalysts": [],
                    "market_implications": "Limited near-term price reaction.",
                    "explanation": bad_text,
                }
            )

    class _PlaceholderThenValidNewsLLM:
        def __init__(self):
            self.calls = 0

        def bind(self, **_kwargs):
            return self

        def invoke(self, _messages):
            self.calls += 1

            class _Msg:
                content = ""

            msg = _Msg()
            if self.calls == 1:
                msg.content = json.dumps(
                    {
                        "classifications": [
                            {
                                "id": 0,
                                "sentiment": "positive",
                                "category": "acquisition_merger",
                                "explanation": "string",
                            }
                        ],
                        "positive_catalysts": ["Robotics acquisition strengthens manufacturing."],
                        "negative_catalysts": [],
                        "market_implications": "Potentially supportive for supply chain resilience.",
                        "explanation": "string",
                    }
                )
            else:
                msg.content = json.dumps(
                    {
                        "classifications": [
                            {
                                "id": 0,
                                "sentiment": "positive",
                                "category": "acquisition_merger",
                                "explanation": "The acquisition expands Apple's hardware supply chain capabilities.",
                            }
                        ],
                        "positive_catalysts": ["Robotics acquisition strengthens manufacturing."],
                        "negative_catalysts": [],
                        "market_implications": "Supports vertical integration and margin stability.",
                        "explanation": "Apple announced a manufacturing robotics acquisition viewed constructively by investors.",
                    }
                )
            return msg

    monkeypatch.setattr(
        llm_client,
        "get_settings",
        lambda: Settings(
            _env_file=None,
            llm_provider="ollama",
            llm_model="llama3.2",
            llm_verify_connectivity=False,
        ),
    )
    fake_llm = _PlaceholderThenValidNewsLLM()
    monkeypatch.setattr(llm_client, "get_chat_llm", lambda **_kwargs: fake_llm)

    bundle = {
        "ticker": "AAPL",
        "company_name": "Apple Inc.",
        "articles": [
            {
                "title": "Apple acquires robotics supplier to strengthen manufacturing",
                "source": "Reuters",
                "published_at": "2026-12-05T14:00:00+00:00",
                "url": "https://example.com/news/apple-acq",
                "summary": "The definitive acquisition adds precision robotics capabilities.",
                "is_official_announcement": False,
            }
        ],
        "announcements": [],
        "retrieved_at": "2026-12-08T10:00:00+00:00",
        "limitations": [],
    }

    out = run_news_analysis("AAPL", bundle)
    assert fake_llm.calls == 2
    assert out.execution_mode == "REAL_LLM"
    assert out.schema_validation_status == "VALIDATED"
    assert out.retry_count == 1
    assert out.event_breakdown["acquisition_merger"] == 1

    # Always-placeholder responses fall back deterministically without crashing or losing events.
    class _AlwaysPlaceholderNewsLLM:
        def bind(self, **_kwargs):
            return self

        def invoke(self, _messages):
            class _Msg:
                content = json.dumps(
                    {
                        "classifications": [
                            {
                                "id": 0,
                                "sentiment": "positive",
                                "category": "acquisition_merger",
                                "explanation": "string",
                            }
                        ],
                        "positive_catalysts": [],
                        "negative_catalysts": [],
                        "market_implications": "Limited evidence provided.",
                        "explanation": "string",
                    }
                )

            return _Msg()

    monkeypatch.setattr(llm_client, "get_chat_llm", lambda **_kwargs: _AlwaysPlaceholderNewsLLM())
    fallback_out = run_news_analysis("AAPL", bundle)
    assert fallback_out.execution_mode == "DETERMINISTIC_FALLBACK"
    assert fallback_out.schema_validation_status == "VALIDATION_FAILED"
    assert fallback_out.event_breakdown["acquisition_merger"] == 1
    assert "placeholder" in (fallback_out.fallback_reason or "").lower() or "15 characters" in (fallback_out.fallback_reason or "").lower()


def test_busy_ollama_slot_reports_active_owner_and_abandoned_workers(monkeypatch):
    monkeypatch.setattr(
        llm_client,
        "get_settings",
        lambda: Settings(
            _env_file=None,
            llm_provider="ollama",
            llm_model="llama3.2",
            llm_timeout_seconds=1,
            llm_max_retries=0,
            llm_verify_connectivity=False,
        ),
    )

    class _AnyLLM:
        def bind(self, **_kwargs):
            return self

        def invoke(self, _messages):
            raise AssertionError("Should not invoke while local Ollama slot is busy")

    monkeypatch.setattr(llm_client, "get_chat_llm", lambda **_kwargs: _AnyLLM())

    # Simulate an abandoned earlier Ollama worker still holding the single slot.
    assert llm_client._LOCAL_OLLAMA_SEMAPHORE.acquire(timeout=0.5) is True
    with llm_client._ACTIVE_OLLAMA_LOCK:
        llm_client._ACTIVE_OLLAMA_STATE["owner"] = "FundamentalAgent"
        llm_client._ACTIVE_OLLAMA_STATE["started_at"] = llm_client.time.monotonic() - 12.0
        llm_client._ACTIVE_OLLAMA_STATE["abandoned_workers"] = 1

    try:
        res = llm_client.invoke_structured_llm(
            _FundamentalLLMOutput,
            "system",
            {"ticker": "AAPL"},
        )
    finally:
        llm_client._LOCAL_OLLAMA_SEMAPHORE.release()
        llm_client.reset_local_ollama_gate()

    assert res.mode == "DETERMINISTIC_FALLBACK"
    assert res.error_category == "timeout_error"
    assert res.error_detail is not None
    assert "Local Ollama concurrency slot remained busy" in res.error_detail
    assert "active_request=FundamentalAgent" in res.error_detail
    assert "abandoned_workers=1" in res.error_detail


def test_supervisor_routes_local_ollama_agents_sequentially_with_zero_contention(monkeypatch):
    import threading
    from app.schemas.agent import (
        FundamentalAgentOutput,
        NewsAgentOutput,
        RiskAgentOutput,
        TechnicalAgentOutput,
    )

    lock = threading.Lock()
    state_tracker = {"active": 0, "max_active": 0, "order": []}

    ollama_settings = Settings(
        _env_file=None,
        llm_provider="ollama",
        llm_model="llama3.2",
        llm_verify_connectivity=True,
        supervisor_max_attempts=1,
    )
    monkeypatch.setattr(supervisor, "get_settings", lambda: ollama_settings)
    monkeypatch.setattr(llm_client, "get_settings", lambda: ollama_settings)
    monkeypatch.setattr(
        supervisor,
        "check_llm_connectivity",
        lambda: {"configured": True, "reachable": True, "provider": "ollama", "model": "llama3.2"},
    )
    monkeypatch.setattr(supervisor, "normalize_ticker", lambda t, _m="US": t.upper())
    monkeypatch.setattr(supervisor, "get_stock_quote", lambda s, m="US": _synthetic_quote(s))
    df = make_synthetic_ohlcv_df(60)
    tech_summary = compute_technical_indicators(df)
    monkeypatch.setattr(
        supervisor,
        "get_stock_history",
        lambda s, period="1y", market="US": (
            StockHistoryResponse(
                ticker=s,
                period=period,
                interval="1d",
                currency="USD",
                record_count=len(df),
                ohlcv=[],
                indicators=[],
                provider="yfinance",
                retrieved_at="2026-12-08T10:00:00+00:00",
                market_data_timestamp="2026-12-07T21:00:00+00:00",
                source_url=f"https://finance.yahoo.com/quote/{s}",
                limitations=[],
            ),
            tech_summary,
        ),
    )
    monkeypatch.setattr(
        supervisor,
        "get_stock_financials",
        lambda s, market="US", include_peers=True: _synthetic_financials(s),
    )
    monkeypatch.setattr(
        supervisor,
        "fetch_company_news",
        lambda s, company_name=None, market="US": {
            "ticker": s,
            "articles": [],
            "announcements": [],
            "retrieved_at": "2026-12-08T10:00:00+00:00",
            "limitations": [],
        },
    )

    def _enter(name: str):
        with lock:
            state_tracker["active"] += 1
            state_tracker["max_active"] = max(state_tracker["max_active"], state_tracker["active"])
            state_tracker["order"].append(name)

    def _exit():
        with lock:
            state_tracker["active"] -= 1

    def _fake_fundamental(*_args, **_kwargs):
        _enter("fundamental")
        try:
            return FundamentalAgentOutput(
                execution_mode="DETERMINISTIC_FALLBACK",
                llm_model="llama3.2",
                schema_validation_status="VALIDATION_FAILED",
                fallback_reason="Fallback triggered after validation failure",
                fundamental_outlook="moderate",
                strengths=["Solid revenue base"],
                weaknesses=["Margin pressure"],
                explanation="Fallback summary used after validation failure.",
            )
        finally:
            _exit()

    def _fake_technical(*_args, **_kwargs):
        _enter("technical")
        try:
            return TechnicalAgentOutput(
                execution_mode="REAL_LLM",
                llm_model="llama3.2",
                schema_validation_status="VALIDATED",
                trend_interpretation="bullish",
                momentum_analysis="Neutral momentum above medium-term averages.",
                indicator_values={"rsi_14": 54.0},
                explanation="Technical trend remains constructive above medium-term averages.",
            )
        finally:
            _exit()

    def _fake_news(*_args, **_kwargs):
        _enter("news")
        try:
            return NewsAgentOutput(
                execution_mode="REAL_LLM",
                llm_model="llama3.2",
                schema_validation_status="VALIDATED",
                overall_sentiment="neutral",
                sentiment_score=0.0,
                event_breakdown={"earnings": 0, "acquisition_merger": 0, "regulatory": 0},
                explanation="Limited news coverage was reported cleanly without fabrication.",
            )
        finally:
            _exit()

    def _fake_risk(*_args, **_kwargs):
        return RiskAgentOutput(
            execution_mode="REAL_LLM",
            llm_model="llama3.2",
            schema_validation_status="VALIDATED",
            overall_risk="medium",
            risk_score=45.0,
            max_drawdown_pct=12.0,
            uncertainty_explanation="Moderate uncertainty due to limited news coverage.",
            explanation="Moderate risk reflecting balanced trend and limited news.",
        )

    monkeypatch.setattr(supervisor, "run_fundamental_analysis", _fake_fundamental)
    monkeypatch.setattr(supervisor, "run_technical_analysis", _fake_technical)
    monkeypatch.setattr(supervisor, "run_news_analysis", _fake_news)
    monkeypatch.setattr(supervisor, "run_risk_analysis", _fake_risk)
    monkeypatch.setattr(
        supervisor,
        "invoke_structured_llm",
        lambda *_args, **_kwargs: llm_client.LLMInvocationResult(
            data=None,
            mode="DETERMINISTIC_FALLBACK",
            model_name="llama3.2",
            duration_ms=1.0,
            retries_used=0,
            validation_status="NOT_RUN",
        ),
    )

    final_state = supervisor.execute_research_workflow("AAPL", market="NASDAQ", period="1y")
    assert final_state["sequential_agents"] is True
    assert state_tracker["max_active"] == 1
    assert state_tracker["order"] == ["fundamental", "technical", "news"]
    # Fallback mode must never be mislabeled as REAL_LLM.
    assert final_state["agent_outputs"]["fundamental"]["execution_mode"] == "DETERMINISTIC_FALLBACK"
    assert final_state["agent_outputs"]["technical"]["execution_mode"] == "REAL_LLM"
