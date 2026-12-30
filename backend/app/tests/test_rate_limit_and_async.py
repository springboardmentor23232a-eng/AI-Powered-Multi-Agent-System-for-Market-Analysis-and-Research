"""Tests for Groq rate-limit handling, sequential LLM gate, Retry-After extraction,
and the async research task creation + status polling endpoints.

All tests are fully offline — no real API keys or live services are used.
"""

import json as _json
import time
import threading
from typing import Any

import pytest
from pydantic import BaseModel

from app.agents import llm_client
from app.agents.llm_client import (
    _classify_llm_exception,
    _extract_retry_after,
    reset_local_ollama_gate,
)
from app.config import Settings, get_settings


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _groq_settings(**overrides) -> Settings:
    defaults = dict(
        llm_provider="groq",
        groq_api_key="gsk_test_fake_key_not_real_do_not_use",
        openai_api_key="",
        llm_api_key="",
        llm_base_url="",
        llm_model="llama-3.3-70b-versatile",
        llm_verify_connectivity=False,
        llm_max_retries=1,
        llm_timeout_seconds=5.0,
        _env_file=None,
    )
    defaults.update(overrides)
    return Settings(**defaults)


# ---------------------------------------------------------------------------
# 1. _extract_retry_after — parses Retry-After from exception bodies
# ---------------------------------------------------------------------------

class TestExtractRetryAfter:
    def test_parses_try_again_in_message(self):
        exc = Exception("Rate limit exceeded. Try again in 7.5s.")
        assert _extract_retry_after(exc) == pytest.approx(7.5)

    def test_parses_retry_after_message(self):
        exc = Exception("retry after 12s")
        assert _extract_retry_after(exc) == pytest.approx(12.0)

    def test_parses_resets_in_message(self):
        exc = Exception("Rate limit resets in 30s, please wait.")
        assert _extract_retry_after(exc) == pytest.approx(30.0)

    def test_returns_none_for_non_rate_limit_error(self):
        exc = Exception("Authentication error: invalid_api_key")
        assert _extract_retry_after(exc) is None

    def test_returns_none_for_empty_message(self):
        exc = Exception("")
        assert _extract_retry_after(exc) is None

    def test_reads_retry_after_from_response_headers(self):
        class _FakeResponse:
            headers = {"retry-after": "20"}

        exc = Exception("429 Too Many Requests")
        exc.response = _FakeResponse()
        result = _extract_retry_after(exc)
        assert result == pytest.approx(20.0)

    def test_reads_x_ratelimit_reset_requests_header(self):
        class _FakeResponse:
            headers = {"x-ratelimit-reset-requests": "15"}

        exc = Exception("429 Too Many Requests")
        exc.response = _FakeResponse()
        result = _extract_retry_after(exc)
        assert result == pytest.approx(15.0)


# ---------------------------------------------------------------------------
# 2. _classify_llm_exception — provider-specific messages
# ---------------------------------------------------------------------------

class TestClassifyExceptionProviderMessages:
    def test_groq_rate_limit_says_groq_not_openai(self, monkeypatch):
        monkeypatch.setattr(llm_client, "get_settings", lambda: _groq_settings())
        cat, msg, retryable = _classify_llm_exception(
            Exception("RateLimitError: 429 rate limit exceeded")
        )
        assert cat == "rate_limit_error"
        assert "Groq" in msg
        assert "OpenAI" not in msg
        assert retryable is True

    def test_openai_rate_limit_says_openai(self, monkeypatch):
        monkeypatch.setattr(
            llm_client,
            "get_settings",
            lambda: Settings(
                _env_file=None,
                llm_provider="openai",
                openai_api_key="sk-test",
                groq_api_key="",
                llm_model="gpt-4o-mini",
            ),
        )
        cat, msg, retryable = _classify_llm_exception(
            Exception("RateLimitError: 429 rate limit exceeded")
        )
        assert cat == "rate_limit_error"
        assert "OpenAI" in msg

    def test_groq_auth_error_says_groq(self, monkeypatch):
        monkeypatch.setattr(llm_client, "get_settings", lambda: _groq_settings())
        cat, msg, retryable = _classify_llm_exception(
            Exception("AuthenticationError: 401 incorrect api key")
        )
        assert cat == "authentication_error"
        assert "Groq" in msg
        assert retryable is False

    def test_groq_connection_error_says_groq(self, monkeypatch):
        monkeypatch.setattr(llm_client, "get_settings", lambda: _groq_settings())
        cat, msg, retryable = _classify_llm_exception(
            Exception("APIConnectionError: connection refused")
        )
        assert cat == "connection_error"
        assert "Groq" in msg


# ---------------------------------------------------------------------------
# 3. sequential_llm_calls config property
# ---------------------------------------------------------------------------

class TestSequentialLlmCallsConfig:
    def test_groq_sequential_calls_true_by_default(self, monkeypatch):
        monkeypatch.delenv("LLM_SEQUENTIAL_AGENTS", raising=False)
        cfg = _groq_settings()
        assert cfg.sequential_llm_calls is True

    def test_ollama_sequential_calls_false(self, monkeypatch):
        monkeypatch.delenv("LLM_SEQUENTIAL_AGENTS", raising=False)
        monkeypatch.delenv("LLM_MODEL", raising=False)
        monkeypatch.delenv("LLM_BASE_URL", raising=False)
        cfg = Settings(_env_file=None, llm_provider="ollama", groq_api_key="")
        assert cfg.sequential_llm_calls is False

    def test_explicit_true_overrides_provider(self, monkeypatch):
        monkeypatch.delenv("LLM_SEQUENTIAL_AGENTS", raising=False)
        cfg = Settings(
            _env_file=None,
            llm_provider="openai",
            openai_api_key="sk-test",
            groq_api_key="",
            llm_sequential_agents=True,
        )
        assert cfg.sequential_llm_calls is True


# ---------------------------------------------------------------------------
# 4. Sequential LLM gate — concurrent calls are serialised
# ---------------------------------------------------------------------------

class TestSequentialLlmGate:
    def test_concurrent_groq_calls_are_serialised(self, monkeypatch):
        """Two concurrent invoke_structured_llm calls with sequential_llm_calls=True
        must NOT run simultaneously — the gate ensures one completes before the other starts."""
        get_settings.cache_clear()
        reset_local_ollama_gate()

        cfg = _groq_settings(llm_timeout_seconds=10.0, llm_max_retries=0)
        call_times: list[float] = []
        call_lock = threading.Lock()

        class _SlowLLM:
            # Raise NotImplementedError so the client falls back to JSON mode.
            def with_structured_output(self, _schema):
                raise NotImplementedError("use json mode")

            def bind(self, **_kw):
                return self

            def invoke(self, _messages):
                start = time.perf_counter()
                time.sleep(0.05)  # simulate 50 ms inference
                with call_lock:
                    call_times.append(start)
                content = _json.dumps({
                    "summary": "Test summary with more than fifteen chars here.",
                    "explanation": "Test explanation text that is long enough.",
                })

                class _Msg:
                    pass
                _Msg.content = content
                return _Msg()

        class _SimpleSchema(BaseModel):
            summary: str = ""
            explanation: str = ""

        monkeypatch.setattr(llm_client, "get_settings", lambda: cfg)
        monkeypatch.setattr(llm_client, "get_chat_llm", lambda **_kw: _SlowLLM())

        results: list[Any] = [None, None]
        errors: list[Exception | None] = [None, None]

        def _invoke(idx: int) -> None:
            try:
                results[idx] = llm_client.invoke_structured_llm(
                    _SimpleSchema, "Test", {"tick": "AAPL"}
                )
            except Exception as exc:
                errors[idx] = exc

        t1 = threading.Thread(target=_invoke, args=(0,))
        t2 = threading.Thread(target=_invoke, args=(1,))
        t1.start()
        # Small delay to let t1 acquire the gate first.
        time.sleep(0.01)
        t2.start()
        t1.join(timeout=15)
        t2.join(timeout=15)

        # Both should succeed (no errors)
        assert errors[0] is None, f"Thread 0 failed: {errors[0]}"
        assert errors[1] is None, f"Thread 1 failed: {errors[1]}"

        # Calls must be serialised: start times should differ by at least the
        # simulated 50 ms inference time (40 ms threshold to allow timing jitter).
        assert len(call_times) == 2, f"Expected 2 call_times, got {call_times}"
        gap = abs(call_times[1] - call_times[0])
        assert gap >= 0.04, (
            f"Calls ran concurrently (gap={gap * 1000:.1f} ms < 40 ms) — "
            f"sequential gate did not serialise them"
        )

        reset_local_ollama_gate()
        get_settings.cache_clear()


# ---------------------------------------------------------------------------
# 5. Rate-limit backoff — sleep duration follows Retry-After
# ---------------------------------------------------------------------------

class TestRateLimitBackoff:
    def test_rate_limit_uses_retry_after_from_provider(self, monkeypatch):
        """When a 429 response carries Retry-After, invoke_structured_llm sleeps that
        duration before retrying, then succeeds on the second attempt."""
        get_settings.cache_clear()
        reset_local_ollama_gate()

        cfg = _groq_settings(llm_timeout_seconds=20.0, llm_max_retries=1)
        attempts = {"n": 0}
        sleep_calls: list[float] = []

        class _FakeResponse:
            headers = {"retry-after": "0.05"}  # tiny value so the test stays fast

        class _RateLimitThenOk:
            def with_structured_output(self, _schema):
                raise NotImplementedError("use json mode")

            def bind(self, **_kw):
                return self

            def invoke(self, _messages):
                attempts["n"] += 1
                if attempts["n"] == 1:
                    exc = Exception(
                        "RateLimitError: 429 rate limit exceeded. Try again in 0.05s."
                    )
                    exc.response = _FakeResponse()
                    raise exc
                content = _json.dumps({"summary": "Second attempt succeeded fine."})

                class _Msg:
                    pass
                _Msg.content = content
                return _Msg()

        class _Dummy(BaseModel):
            summary: str = ""

        # Capture sleep calls; still actually sleep so thread timing is realistic.
        original_sleep = time.sleep

        def _fake_sleep(s: float) -> None:
            sleep_calls.append(s)
            original_sleep(min(s, 0.1))

        monkeypatch.setattr(llm_client.time, "sleep", _fake_sleep)
        monkeypatch.setattr(llm_client, "get_settings", lambda: cfg)
        monkeypatch.setattr(llm_client, "get_chat_llm", lambda **_kw: _RateLimitThenOk())

        result = llm_client.invoke_structured_llm(_Dummy, "test", {})

        assert result.mode == "REAL_LLM", (
            f"Expected REAL_LLM, got {result.mode}: {result.error_detail}"
        )
        assert result.retries_used == 1
        assert attempts["n"] == 2
        # A sleep call should have been made (the Retry-After value is 0.05 s)
        assert len(sleep_calls) >= 1, f"No rate-limit sleep recorded: {sleep_calls}"
        assert sleep_calls[0] == pytest.approx(0.05, abs=0.01)

        reset_local_ollama_gate()
        get_settings.cache_clear()

    def test_rate_limit_exhausts_retries_and_falls_back(self, monkeypatch):
        """If all retries are rate-limited the result must be DETERMINISTIC_FALLBACK."""
        get_settings.cache_clear()
        reset_local_ollama_gate()

        cfg = _groq_settings(llm_timeout_seconds=10.0, llm_max_retries=1)

        class _AlwaysRateLimit:
            def with_structured_output(self, _schema):
                raise NotImplementedError("use json mode")

            def bind(self, **_kw):
                return self

            def invoke(self, _messages):
                raise Exception(
                    "RateLimitError: 429 rate limit exceeded. Try again in 0.01s."
                )

        class _Dummy(BaseModel):
            summary: str = ""

        monkeypatch.setattr(llm_client.time, "sleep", lambda _s: None)
        monkeypatch.setattr(llm_client, "get_settings", lambda: cfg)
        monkeypatch.setattr(llm_client, "get_chat_llm", lambda **_kw: _AlwaysRateLimit())

        result = llm_client.invoke_structured_llm(_Dummy, "test", {})

        assert result.mode == "DETERMINISTIC_FALLBACK"
        assert result.error_category == "rate_limit_error"
        assert result.retries_used >= 1

        reset_local_ollama_gate()
        get_settings.cache_clear()


# ---------------------------------------------------------------------------
# 6. Async research task creation + status polling (HTTP API)
# ---------------------------------------------------------------------------

class TestAsyncResearchEndpoints:
    """Verify async=true returns 202 immediately, /status polling works, and
    the synchronous path (default) still returns 201."""

    def test_status_endpoint_returns_404_for_unknown_task(self, client, auth_headers):
        resp = client.get("/api/research/nonexistent-task-id/status", headers=auth_headers)
        assert resp.status_code == 404

    def test_status_endpoint_requires_authentication(self, client):
        resp = client.get("/api/research/some-task-id/status")
        assert resp.status_code == 401

    def test_async_create_returns_202_and_status_polling_works(
        self, client, auth_headers, test_db_session, monkeypatch
    ):
        """async=true must return 202 immediately.  Polling /status must reflect
        the running → completed transition once the background thread finishes."""
        from unittest.mock import patch
        from sqlalchemy.orm import sessionmaker
        from app.routers import research as _research_router

        # Build a session factory that uses the same engine as test_db_session so
        # the background thread's DB writes are visible in the same test database.
        TestSessionFactory = sessionmaker(
            autocommit=False,
            autoflush=False,
            bind=test_db_session.get_bind(),
            future=True,
        )
        monkeypatch.setattr(_research_router, "_bg_session_factory", TestSessionFactory)

        minimal_state = {
            "workflow_status": "completed",
            "fatal_error": None,
            "agent_outputs": {},
            "agent_errors": {},
            "sources": [],
            "report": None,
        }

        with patch(
            "app.routers.research.execute_research_workflow",
            return_value=minimal_state,
        ):
            resp = client.post(
                "/api/research?async=true",
                json={"ticker": "AAPL", "market": "NASDAQ", "period": "1y"},
                headers=auth_headers,
            )

        assert resp.status_code == 202, (
            f"Expected 202, got {resp.status_code}: {resp.text[:300]}"
        )
        data = resp.json()
        task_id = data["task_id"]
        assert data["status"] == "running"

        # Poll until the background thread completes (up to 5 s).
        for _ in range(50):
            time.sleep(0.1)
            status_resp = client.get(
                f"/api/research/{task_id}/status", headers=auth_headers
            )
            assert status_resp.status_code == 200
            if status_resp.json()["status"] != "running":
                break

        final = client.get(
            f"/api/research/{task_id}/status", headers=auth_headers
        ).json()
        assert final["status"] == "completed", (
            f"Task still running after 5 s: {final}"
        )

    def test_status_response_has_correct_schema(
        self, client, auth_headers, test_db_session, monkeypatch
    ):
        """ResearchTaskStatusResponse fields must all be present and typed correctly."""
        from unittest.mock import patch
        from sqlalchemy.orm import sessionmaker
        from app.routers import research as _research_router

        TestSessionFactory = sessionmaker(
            autocommit=False,
            autoflush=False,
            bind=test_db_session.get_bind(),
            future=True,
        )
        monkeypatch.setattr(_research_router, "_bg_session_factory", TestSessionFactory)

        minimal_state = {
            "workflow_status": "completed",
            "fatal_error": None,
            "agent_outputs": {},
            "agent_errors": {},
            "sources": [],
            "report": None,
        }

        with patch(
            "app.routers.research.execute_research_workflow",
            return_value=minimal_state,
        ):
            create_resp = client.post(
                "/api/research?async=true",
                json={"ticker": "MSFT", "market": "NASDAQ", "period": "1y"},
                headers=auth_headers,
            )

        assert create_resp.status_code == 202
        task_id = create_resp.json()["task_id"]

        # Allow background thread to finish
        for _ in range(30):
            time.sleep(0.1)
            sr = client.get(f"/api/research/{task_id}/status", headers=auth_headers)
            if sr.json().get("status") != "running":
                break

        status_resp = client.get(
            f"/api/research/{task_id}/status", headers=auth_headers
        )
        assert status_resp.status_code == 200
        body = status_resp.json()

        # Required fields
        assert "task_id" in body
        assert "status" in body
        assert "has_report" in body
        assert isinstance(body["has_report"], bool)
        assert body["task_id"] == task_id


# ---------------------------------------------------------------------------
# 7. News agent compact schema selection
# ---------------------------------------------------------------------------

class TestNewsAgentCompactSchemaSelection:
    """Verify that the news agent selects the compact schema for providers
    that cannot handle large nested JSON via tool-calling (Groq, Ollama)."""

    def test_groq_uses_compact_schema(self, monkeypatch):
        """is_groq=True must trigger compact news schema (not _LLMNewsClassification)."""
        from app.agents import news_agent
        from app.agents.news_agent import run_news_analysis, _CompactNewsLLMOutput
        from app.agents import llm_client as _lc
        from app.agents.llm_client import LLMInvocationResult

        get_settings.cache_clear()

        schema_used = {}

        def _fake_invoke(schema_cls, system_prompt, context_payload, **kwargs):
            schema_used['cls'] = schema_cls.__name__
            return LLMInvocationResult(
                data=None,
                mode="DETERMINISTIC_FALLBACK",
                model_name="openai/gpt-oss-120b",
                duration_ms=1.0,
                retries_used=0,
                validation_status="NOT_RUN",
                error_category="missing_api_key",
                error_detail="offline test",
            )

        monkeypatch.setattr(_lc, "get_settings", lambda: _groq_settings())
        monkeypatch.setattr(news_agent, "invoke_structured_llm", _fake_invoke)

        bundle = {
            "articles": [
                {"title": "AAPL reports record revenue", "source": "Reuters",
                 "published_at": "2026-12-01T12:00:00Z",
                 "url": "https://reuters.com/aapl-revenue", "summary": "Record revenue Q4."},
            ],
            "announcements": [],
            "limitations": [],
            "retrieved_at": "2026-12-01T12:00:00Z",
        }
        run_news_analysis("AAPL", bundle)

        assert schema_used.get('cls') == "_CompactNewsLLMOutput", (
            f"Groq should use _CompactNewsLLMOutput, got: {schema_used.get('cls')}"
        )
        get_settings.cache_clear()

    def test_ollama_uses_compact_schema(self, monkeypatch):
        """is_local_ollama=True must also trigger compact news schema."""
        from app.agents import news_agent
        from app.agents.news_agent import run_news_analysis
        from app.agents import llm_client as _lc
        from app.agents.llm_client import LLMInvocationResult

        get_settings.cache_clear()

        schema_used = {}

        def _fake_invoke(schema_cls, system_prompt, context_payload, **kwargs):
            schema_used['cls'] = schema_cls.__name__
            return LLMInvocationResult(
                data=None,
                mode="DETERMINISTIC_FALLBACK",
                model_name="llama3.2",
                duration_ms=1.0,
                retries_used=0,
                validation_status="NOT_RUN",
                error_category="missing_api_key",
                error_detail="offline test",
            )

        monkeypatch.setattr(
            _lc, "get_settings",
            lambda: Settings(
                _env_file=None,
                llm_provider="ollama",
                groq_api_key="",
                openai_api_key="",
                llm_api_key="",
                llm_model="llama3.2",
                llm_verify_connectivity=False,
            )
        )
        monkeypatch.delenv("LLM_MODEL", raising=False)
        monkeypatch.delenv("LLM_BASE_URL", raising=False)
        monkeypatch.setattr(news_agent, "invoke_structured_llm", _fake_invoke)

        bundle = {
            "articles": [
                {"title": "AAPL reports record revenue", "source": "Reuters",
                 "published_at": "2026-12-01T12:00:00Z",
                 "url": "https://reuters.com/aapl-revenue", "summary": "Record revenue."},
            ],
            "announcements": [],
            "limitations": [],
            "retrieved_at": "2026-12-01T12:00:00Z",
        }
        run_news_analysis("AAPL", bundle)

        assert schema_used.get('cls') == "_CompactNewsLLMOutput", (
            f"Ollama should use _CompactNewsLLMOutput, got: {schema_used.get('cls')}"
        )
        get_settings.cache_clear()

    def test_openai_uses_full_schema(self, monkeypatch):
        """Standard OpenAI provider must use the full _LLMNewsClassification schema."""
        from app.agents import news_agent
        from app.agents.news_agent import run_news_analysis, _LLMNewsClassification
        from app.agents import llm_client as _lc
        from app.agents.llm_client import LLMInvocationResult

        get_settings.cache_clear()

        schema_used = {}

        def _fake_invoke(schema_cls, system_prompt, context_payload, **kwargs):
            schema_used['cls'] = schema_cls.__name__
            return LLMInvocationResult(
                data=None,
                mode="DETERMINISTIC_FALLBACK",
                model_name="gpt-4o-mini",
                duration_ms=1.0,
                retries_used=0,
                validation_status="NOT_RUN",
                error_category="missing_api_key",
                error_detail="offline test",
            )

        monkeypatch.setattr(
            _lc, "get_settings",
            lambda: Settings(
                _env_file=None,
                llm_provider="openai",
                openai_api_key="sk-test-not-real",
                groq_api_key="",
                llm_api_key="",
                llm_model="gpt-4o-mini",
                llm_verify_connectivity=False,
            )
        )
        monkeypatch.setattr(news_agent, "invoke_structured_llm", _fake_invoke)

        bundle = {
            "articles": [
                {"title": "AAPL reports record revenue", "source": "Reuters",
                 "published_at": "2026-12-01T12:00:00Z",
                 "url": "https://reuters.com/aapl-revenue", "summary": "Record revenue."},
            ],
            "announcements": [],
            "limitations": [],
            "retrieved_at": "2026-12-01T12:00:00Z",
        }
        run_news_analysis("AAPL", bundle)

        assert schema_used.get('cls') == "_LLMNewsClassification", (
            f"OpenAI should use _LLMNewsClassification, got: {schema_used.get('cls')}"
        )
        get_settings.cache_clear()
