"""Unit tests for Groq provider configuration, client creation, and provider detection.

All tests are fully offline — no real Groq API key is used. External network calls are
blocked via monkeypatching so the suite never makes live requests.
"""

import pytest
from app.agents import llm_client
from app.config import Settings, get_settings


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _groq_settings(**overrides) -> Settings:
    """Return a Settings instance configured for Groq with no .env file loaded."""
    defaults = dict(
        llm_provider="groq",
        groq_api_key="gsk_test_fake_key_not_real_do_not_use",
        openai_api_key="",
        llm_api_key="",
        llm_base_url="",
        _env_file=None,
    )
    defaults.update(overrides)
    return Settings(**defaults)


def _ollama_settings(**overrides) -> Settings:
    """Return a Settings instance configured for Ollama."""
    defaults = dict(
        llm_provider="ollama",
        openai_api_key="",
        llm_api_key="",
        groq_api_key="",
        llm_base_url="",
        _env_file=None,
    )
    defaults.update(overrides)
    return Settings(**defaults)


# ---------------------------------------------------------------------------
# 1. Provider detection — is_groq / is_local_ollama mutual exclusion
# ---------------------------------------------------------------------------

class TestProviderDetection:
    def test_groq_provider_flag(self):
        cfg = _groq_settings()
        assert cfg.is_groq is True
        assert cfg.is_local_ollama is False

    def test_ollama_provider_flag(self):
        cfg = _ollama_settings()
        assert cfg.is_groq is False
        assert cfg.is_local_ollama is True

    def test_openai_provider_flag(self):
        cfg = Settings(
            llm_provider="openai",
            openai_api_key="sk-real-looking-key-abcdef",
            groq_api_key="",
            llm_api_key="",
            _env_file=None,
        )
        assert cfg.is_groq is False
        assert cfg.is_local_ollama is False

    def test_auto_provider_with_ollama_base_url_is_not_groq(self):
        cfg = Settings(
            llm_provider="auto",
            llm_base_url="http://localhost:11434/v1",
            openai_api_key="",
            groq_api_key="",
            llm_api_key="",
            _env_file=None,
        )
        assert cfg.is_groq is False
        assert cfg.is_local_ollama is True

    def test_groq_is_never_local_ollama_even_with_ollama_base_url(self):
        """Explicit LLM_PROVIDER=groq must win over any base_url heuristic."""
        cfg = Settings(
            llm_provider="groq",
            groq_api_key="gsk_test_fake_key_not_real_do_not_use",
            llm_base_url="http://localhost:11434/v1",
            openai_api_key="",
            llm_api_key="",
            _env_file=None,
        )
        assert cfg.is_groq is True
        assert cfg.is_local_ollama is False


# ---------------------------------------------------------------------------
# 2. API key resolution — Groq key isolation from OpenAI/Ollama keys
# ---------------------------------------------------------------------------

class TestGroqApiKeyResolution:
    def test_groq_uses_groq_api_key_field(self):
        cfg = _groq_settings(groq_api_key="gsk_my_actual_key")
        assert cfg.effective_llm_api_key == "gsk_my_actual_key"

    def test_groq_ignores_openai_api_key(self):
        """OPENAI_API_KEY=ollama must not bleed through when LLM_PROVIDER=groq."""
        cfg = _groq_settings(
            groq_api_key="gsk_my_actual_key",
            openai_api_key="ollama",   # the value present in backend/.env
            llm_api_key="ollama",
        )
        assert cfg.effective_llm_api_key == "gsk_my_actual_key"
        assert cfg.is_local_ollama is False

    def test_groq_no_key_has_no_llm_config(self):
        cfg = _groq_settings(groq_api_key="", openai_api_key="", llm_api_key="")
        assert cfg.has_llm_key is False
        assert cfg.has_llm_config is False

    def test_groq_placeholder_key_detected(self):
        cfg = _groq_settings(groq_api_key="your-api-key-here")
        assert cfg.is_placeholder_llm_key is True
        assert cfg.has_llm_config is False

    def test_ollama_key_resolution_unchanged(self):
        """Ollama resolution must be unaffected by the new groq_api_key field."""
        cfg = _ollama_settings(openai_api_key="", llm_api_key="")
        # Ollama uses a dummy key internally
        assert cfg.resolved_llm_api_key == "ollama"
        assert cfg.has_llm_config is True

    def test_resolved_llm_api_key_returns_groq_key(self):
        cfg = _groq_settings(groq_api_key="gsk_my_actual_key")
        assert cfg.resolved_llm_api_key == "gsk_my_actual_key"


# ---------------------------------------------------------------------------
# 3. Model defaults
# ---------------------------------------------------------------------------

class TestGroqModelDefaults:
    def test_groq_default_model_is_llama33_70b(self, monkeypatch):
        # Clear env vars that the module-level load_dotenv() may have injected so
        # the Groq model default logic sees an unset LLM_MODEL.
        monkeypatch.delenv("LLM_MODEL", raising=False)
        monkeypatch.delenv("LLM_BASE_URL", raising=False)
        cfg = _groq_settings()
        assert cfg.llm_model == "llama-3.3-70b-versatile"

    def test_groq_explicit_model_is_honoured(self):
        cfg = _groq_settings(llm_model="llama-3.1-8b-instant")
        assert cfg.llm_model == "llama-3.1-8b-instant"

    def test_ollama_default_model_still_llama32(self, monkeypatch):
        monkeypatch.delenv("LLM_MODEL", raising=False)
        monkeypatch.delenv("LLM_BASE_URL", raising=False)
        cfg = _ollama_settings()
        assert cfg.llm_model == "llama3.2"

    def test_groq_default_does_not_override_ollama_model(self, monkeypatch):
        monkeypatch.delenv("LLM_MODEL", raising=False)
        monkeypatch.delenv("LLM_BASE_URL", raising=False)
        cfg_ollama = _ollama_settings(llm_model="llama3.2")
        assert cfg_ollama.llm_model == "llama3.2"
        cfg_groq = _groq_settings()
        assert cfg_groq.llm_model == "llama-3.3-70b-versatile"


# ---------------------------------------------------------------------------
# 4. ChatGroq client creation (offline — real instantiation, no live calls)
# ---------------------------------------------------------------------------

class TestGetChatLlmGroq:
    def test_get_chat_llm_returns_chatgroq_for_groq_provider(self, monkeypatch):
        get_settings.cache_clear()
        monkeypatch.setattr(llm_client, "get_settings", lambda: _groq_settings())
        client = llm_client.get_chat_llm()
        from langchain_groq import ChatGroq
        assert isinstance(client, ChatGroq)
        get_settings.cache_clear()

    def test_chatgroq_model_name_matches_settings(self, monkeypatch):
        get_settings.cache_clear()
        cfg = _groq_settings(llm_model="llama-3.1-8b-instant")
        monkeypatch.setattr(llm_client, "get_settings", lambda: cfg)
        client = llm_client.get_chat_llm()
        from langchain_groq import ChatGroq
        assert isinstance(client, ChatGroq)
        # ChatGroq stores model in model_name field (Pydantic field alias)
        assert client.model_name == "llama-3.1-8b-instant"
        get_settings.cache_clear()

    def test_get_chat_llm_returns_none_when_groq_has_no_key(self, monkeypatch):
        get_settings.cache_clear()
        cfg = _groq_settings(groq_api_key="", openai_api_key="", llm_api_key="")
        monkeypatch.setattr(llm_client, "get_settings", lambda: cfg)
        client = llm_client.get_chat_llm()
        assert client is None
        get_settings.cache_clear()

    def test_ollama_provider_still_returns_chatopenai(self, monkeypatch):
        get_settings.cache_clear()
        monkeypatch.setattr(llm_client, "get_settings", lambda: _ollama_settings())
        client = llm_client.get_chat_llm()
        from langchain_openai import ChatOpenAI
        assert isinstance(client, ChatOpenAI)
        get_settings.cache_clear()

    def test_timeout_override_propagates_to_chatgroq(self, monkeypatch):
        get_settings.cache_clear()
        monkeypatch.setattr(llm_client, "get_settings", lambda: _groq_settings())
        client = llm_client.get_chat_llm(timeout_override=20)
        from langchain_groq import ChatGroq
        assert isinstance(client, ChatGroq)
        # ChatGroq stores timeout in request_timeout field
        assert client.request_timeout == 20
        get_settings.cache_clear()

    def test_max_retries_override_propagates_to_chatgroq(self, monkeypatch):
        get_settings.cache_clear()
        monkeypatch.setattr(llm_client, "get_settings", lambda: _groq_settings())
        client = llm_client.get_chat_llm(max_retries_override=3)
        from langchain_groq import ChatGroq
        assert isinstance(client, ChatGroq)
        assert client.max_retries == 3
        get_settings.cache_clear()


# ---------------------------------------------------------------------------
# 5. Connectivity check — offline (mocked LLM)
# ---------------------------------------------------------------------------

class TestGroqConnectivityCheck:
    def test_groq_provider_label_in_connectivity_result(self, monkeypatch):
        get_settings.cache_clear()
        cfg = _groq_settings(llm_verify_connectivity=False)
        monkeypatch.setattr(llm_client, "get_settings", lambda: cfg)
        result = llm_client.check_llm_connectivity()
        assert result["provider"] == "groq"
        assert result["configured"] is True
        assert result["reachable"] is True
        assert result["is_free_local"] is False
        get_settings.cache_clear()

    def test_groq_missing_key_reports_missing_api_key(self, monkeypatch):
        get_settings.cache_clear()
        cfg = _groq_settings(groq_api_key="", openai_api_key="", llm_api_key="")
        monkeypatch.setattr(llm_client, "get_settings", lambda: cfg)
        result = llm_client.check_llm_connectivity()
        assert result["configured"] is False
        assert result["reachable"] is False
        assert result["error_category"] == "missing_api_key"
        get_settings.cache_clear()

    def test_groq_placeholder_key_blocked_by_preflight(self, monkeypatch):
        """A placeholder GROQ_API_KEY has the same effect as no key: has_llm_config=False
        because has_llm_key is False for placeholder strings, so the error surfaces
        as missing_api_key (which is the accurate description — no usable key was given)."""
        get_settings.cache_clear()
        cfg = _groq_settings(groq_api_key="your-api-key-here")
        monkeypatch.setattr(llm_client, "get_settings", lambda: cfg)
        result = llm_client.check_llm_connectivity()
        assert result["configured"] is False
        assert result["reachable"] is False
        # Placeholder keys are treated as absent for Groq: has_llm_key=False → missing_api_key
        assert result["error_category"] in ("placeholder_api_key", "missing_api_key")
        get_settings.cache_clear()

    def test_groq_auth_failure_produces_authentication_error(self, monkeypatch):
        get_settings.cache_clear()

        class _FakeAuthError(Exception):
            pass

        class _BadAuthGroqLLM:
            def invoke(self, _messages):
                raise _FakeAuthError("Error code: 401 - invalid_api_key")

        monkeypatch.setattr(llm_client, "get_settings", lambda: _groq_settings())
        monkeypatch.setattr(llm_client, "get_chat_llm", lambda **_kw: _BadAuthGroqLLM())
        result = llm_client.check_llm_connectivity()
        assert result["configured"] is True
        assert result["reachable"] is False
        assert result["error_category"] == "authentication_error"
        get_settings.cache_clear()

    def test_groq_connection_error_message_mentions_groq(self, monkeypatch):
        get_settings.cache_clear()

        class _ConnError(Exception):
            pass

        class _ConnFailLLM:
            def invoke(self, _messages):
                raise _ConnError("Connection refused: api.groq.com")

        monkeypatch.setattr(llm_client, "get_settings", lambda: _groq_settings())
        monkeypatch.setattr(llm_client, "get_chat_llm", lambda **_kw: _ConnFailLLM())
        result = llm_client.check_llm_connectivity()
        assert result["reachable"] is False
        assert result["error_category"] == "connection_error"
        assert "groq" in result["error"].lower()
        get_settings.cache_clear()

    def test_ollama_connectivity_check_still_uses_ollama_label(self, monkeypatch):
        get_settings.cache_clear()
        cfg = _ollama_settings(llm_verify_connectivity=False)
        monkeypatch.setattr(llm_client, "get_settings", lambda: cfg)
        result = llm_client.check_llm_connectivity()
        assert result["provider"] == "ollama"
        assert result["is_free_local"] is True
        get_settings.cache_clear()


# ---------------------------------------------------------------------------
# 6. invoke_structured_llm deterministic fallback with Groq placeholder key
# ---------------------------------------------------------------------------

class TestGroqStructuredLlmFallback:
    def test_placeholder_groq_key_triggers_deterministic_fallback(self, monkeypatch):
        """A placeholder GROQ_API_KEY results in DETERMINISTIC_FALLBACK with either
        placeholder_api_key or missing_api_key — both indicate no usable key is configured."""
        get_settings.cache_clear()
        cfg = _groq_settings(groq_api_key="your-api-key-here")
        monkeypatch.setattr(llm_client, "get_settings", lambda: cfg)
        from pydantic import BaseModel

        class _Dummy(BaseModel):
            value: str = ""

        result = llm_client.invoke_structured_llm(
            schema_cls=_Dummy,
            system_prompt="test",
            context_payload={},
        )
        assert result.mode == "DETERMINISTIC_FALLBACK"
        assert result.error_category in ("placeholder_api_key", "missing_api_key")
        get_settings.cache_clear()

    def test_no_groq_key_triggers_missing_api_key_fallback(self, monkeypatch):
        get_settings.cache_clear()
        cfg = _groq_settings(groq_api_key="", openai_api_key="", llm_api_key="")
        monkeypatch.setattr(llm_client, "get_settings", lambda: cfg)
        from pydantic import BaseModel

        class _Dummy(BaseModel):
            value: str = ""

        result = llm_client.invoke_structured_llm(
            schema_cls=_Dummy,
            system_prompt="test",
            context_payload={},
        )
        assert result.mode == "DETERMINISTIC_FALLBACK"
        assert result.error_category == "missing_api_key"
        get_settings.cache_clear()
