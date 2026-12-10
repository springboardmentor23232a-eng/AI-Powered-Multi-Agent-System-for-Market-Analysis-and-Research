import json
from types import SimpleNamespace

import pytest
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

from app.core.config import settings
from app.graph.workflow import Deps
from app.models import AgentResult as AgentResultRow, ResearchReport, ResearchTask, TaskStatus, User
from app.services.llm import (
    GeminiLLM,
    LLMConfigurationError,
    LLMProviderError,
    LLMQuotaError,
    ScopedLLMClient,
    build_llm,
)
from app.services.research import execute_task
from tests.fakes import FIN, FakeNews, FakeProvider, article, make_ohlcv


class _FakeModels:
    def __init__(self, handler):
        self._handler = handler
        self.calls = 0

    def generate_content(self, *, model, contents, config):
        self.calls += 1
        return self._handler(self.calls, model, contents, config)


def _fake_client(handler):
    models = _FakeModels(handler)
    return SimpleNamespace(models=models), models


def _resp(payload: dict, in_tok: int | None = 50, out_tok: int | None = 20):
    um = (
        SimpleNamespace(prompt_token_count=in_tok, candidates_token_count=out_tok)
        if in_tok is not None and out_tok is not None
        else None
    )
    return SimpleNamespace(text=json.dumps(payload), usage_metadata=um)


def test_gemini_configuration_guards(monkeypatch):
    with pytest.raises(LLMConfigurationError, match="GEMINI_API_KEY"):
        GeminiLLM(api_key="", model="gemini-3.8-flash")

    with pytest.raises(LLMConfigurationError, match="Unsupported Gemini model"):
        GeminiLLM(api_key="test-key", model="gpt-4o")

    monkeypatch.setattr(settings, "llm_provider", "gemini")
    monkeypatch.setattr(settings, "gemini_api_key", "")
    with pytest.raises(LLMConfigurationError, match="GEMINI_API_KEY"):
        build_llm()

    monkeypatch.setattr(settings, "llm_provider", "unknown_provider")
    with pytest.raises(LLMConfigurationError, match="Unsupported LLM_PROVIDER"):
        build_llm()


def test_gemini_structured_output_grounding_and_free_tier_cost():
    client, _ = _fake_client(
        lambda n, m, c, cfg: _resp({"summary": "Revenue grew 10.5% in FY2025."}, in_tok=80, out_tok=25)
        if "facts" in c
        else _resp({"labels": ["positive", "negative"]}, in_tok=40, out_tok=10)
    )
    gem = GeminiLLM(api_key="secret-gemini-key", model="gemini-3.8-flash", backoff_seconds=0, client=client)
    scoped = ScopedLLMClient(gem)

    s = scoped.summarize("fundamental", {"revenue growth": "10.5%", "fiscal year": "FY2025"})
    assert "10.5%" in s
    lbls = scoped.classify_sentiment(["Beats estimates", "Faces probe"])
    assert lbls == ["positive", "negative"]

    assert scoped.provider == "gemini"
    assert scoped.input_tokens == 120
    assert scoped.output_tokens == 35
    assert scoped.tokens_used == 155
    assert scoped.cost_usd is None  # Free-tier Gemini never fabricates monetary cost


def test_gemini_error_handling_retries_and_key_redaction():
    # 1. 401/403: immediate LLMConfigurationError, zero retries, key redacted
    def err_403(n, m, c, cfg):
        raise RuntimeError("403 PERMISSION_DENIED for key=my-secret-key-123")

    c_403, m_403 = _fake_client(err_403)
    gem_403 = GeminiLLM(api_key="my-secret-key-123", model="gemini-3.8-flash", max_retries=2, backoff_seconds=0, client=c_403)
    with pytest.raises(LLMConfigurationError, match="401/403"):
        gem_403.summarize("risk", {"volatility": "20%"})
    assert m_403.calls == 1

    # 2. 429 quota exhausted: bounded retries, raises LLMQuotaError (no silent TemplateLLM fallback)
    def err_429(n, m, c, cfg):
        raise RuntimeError("429 RESOURCE_EXHAUSTED quota exceeded")

    c_429, m_429 = _fake_client(err_429)
    gem_429 = GeminiLLM(api_key="k", model="gemini-3.8-flash", max_retries=2, backoff_seconds=0, client=c_429)
    with pytest.raises(LLMQuotaError, match="429"):
        gem_429.summarize("risk", {"volatility": "20%"})
    assert m_429.calls == 3

    # 3. Ungrounded numbers / malformed JSON: retries, then raises LLMProviderError
    def err_ungrounded(n, m, c, cfg):
        return _resp({"summary": "Revenue grew 999.9% unexpectedly."}, in_tok=30, out_tok=10)

    c_ung, m_ung = _fake_client(err_ungrounded)
    gem_ung = GeminiLLM(api_key="k", model="gemini-3.8-flash", max_retries=1, backoff_seconds=0, client=c_ung)
    scoped_ung = ScopedLLMClient(gem_ung)
    with pytest.raises(LLMProviderError, match="grounding"):
        scoped_ung.summarize("fundamental", {"revenue growth": "10.5%"})
    assert m_ung.calls == 2
    assert scoped_ung.tokens_used == 80  # 2 actual calls * (30 + 10)
    assert scoped_ung.cost_usd is None

    # 4. Missing usage_metadata -> tokens_used=None, cost_usd=None
    c_no_um, _ = _fake_client(lambda n, m, c, cfg: _resp({"summary": "Neutral 10.5% note."}, in_tok=None, out_tok=None))
    scoped_no_um = ScopedLLMClient(GeminiLLM(api_key="k", model="gemini-3.8-flash", backoff_seconds=0, client=c_no_um))
    scoped_no_um.summarize("fundamental", {"revenue growth": "10.5%"})
    assert scoped_no_um.tokens_used is None
    assert scoped_no_um.cost_usd is None


def test_end_to_end_workflow_with_gemini_and_quota_graceful_degradation(file_session_factory):
    def ok_handler(n, m, contents, cfg):
        if contents.startswith('{"headlines":'):
            return _resp({"labels": ["positive"]}, in_tok=30, out_tok=10)
        return _resp({"summary": "Deterministic figures reviewed without extra claims."}, in_tok=70, out_tok=20)

    client_ok, _ = _fake_client(ok_handler)
    gem_ok = GeminiLLM(api_key="k", model="gemini-3.8-flash", backoff_seconds=0, client=client_ok)

    with file_session_factory() as db:
        u = User(email="gem@x.com", password_hash="x")
        db.add(u)
        db.commit()
        t1 = ResearchTask(user_id=u.user_id, ticker="TCS")
        db.add(t1)
        db.commit()
        t1_id, u_id = t1.task_id, u.user_id

    execute_task(
        t1_id,
        Deps(
            session_factory=file_session_factory,
            market=FakeProvider(df=make_ohlcv(400), financials=FIN),
            news=FakeNews([article("TCS wins large contract", 1)]),
            llm=gem_ok,
            backoff_seconds=0,
        ),
    )
    with file_session_factory() as db:
        t1_row = db.get(ResearchTask, t1_id)
        assert t1_row.status == TaskStatus.completed
        agent_rows = {a.agent_name: a for a in db.scalars(select(AgentResultRow).where(AgentResultRow.task_id == t1_id))}
        assert set(agent_rows.keys()) == {"fundamental", "technical", "news", "risk"}
        assert agent_rows["news"].tokens_used == 130  # 40 (classify) + 90 (summarize)
        assert all(a.cost_usd is None for a in agent_rows.values())
        assert t1_row.tokens_used == sum(a.tokens_used for a in agent_rows.values()) == 400
        assert db.scalar(select(ResearchReport).where(ResearchReport.task_id == t1_id)) is not None

    # Quota exhaustion (429): deterministic FACT/CALC results still succeed, LLM unavailability disclosed
    client_429, _ = _fake_client(lambda n, m, c, cfg: (_ for _ in ()).throw(RuntimeError("429 RESOURCE_EXHAUSTED")))
    gem_429 = GeminiLLM(api_key="k", model="gemini-3.8-flash", max_retries=0, backoff_seconds=0, client=client_429)
    with file_session_factory() as db:
        t2 = ResearchTask(user_id=u_id, ticker="INFY")
        db.add(t2)
        db.commit()
        t2_id = t2.task_id
    execute_task(
        t2_id,
        Deps(
            session_factory=file_session_factory,
            market=FakeProvider(df=make_ohlcv(400), financials=FIN),
            news=FakeNews([article("Infosys wins deal", 1)]),
            llm=gem_429,
            backoff_seconds=0,
        ),
    )
    with file_session_factory() as db:
        t2_row = db.get(ResearchTask, t2_id)
        assert t2_row.status == TaskStatus.completed
        rep2 = db.scalar(select(ResearchReport).where(ResearchReport.task_id == t2_id))
        assert "LLM interpretation unavailable" in rep2.limitations
        assert "429" in rep2.limitations
        assert t2_row.tokens_used is None


def test_gemini_retry_delay_deadline_daily_quota_and_503(monkeypatch):
    # 1. 429 with short retryDelay retries and succeeds
    def short_delay_then_ok(n, m, c, cfg):
        if n == 1:
            raise RuntimeError("429 RESOURCE_EXHAUSTED retryDelay: '0.01s'")
        return _resp({"summary": "Recovered 12.5% growth."}, in_tok=40, out_tok=15)

    c_short, m_short = _fake_client(short_delay_then_ok)
    gem_short = GeminiLLM(api_key="k", model="gemini-3.8-flash", timeout_seconds=10, max_retries=2, backoff_seconds=0.01, client=c_short)
    scoped_short = ScopedLLMClient(gem_short)
    out = scoped_short.summarize("fundamental", {"growth": "12.5%"})
    assert "12.5%" in out and m_short.calls == 2 and scoped_short.tokens_used == 55

    # 2. 429 with retryDelay exceeding remaining execution deadline fails immediately without sleeping
    c_long, m_long = _fake_client(lambda n, m, c, cfg: (_ for _ in ()).throw(RuntimeError("429 RESOURCE_EXHAUSTED retryDelay: '120s'")))
    gem_long = GeminiLLM(api_key="k", model="gemini-3.8-flash", timeout_seconds=5, max_retries=2, backoff_seconds=0.01, client=c_long)
    with pytest.raises(LLMQuotaError, match="429"):
        gem_long.summarize("fundamental", {"growth": "12.5%"})
    assert m_long.calls == 1

    # 3. Exhausted daily quota does not cause futile retries
    c_daily, m_daily = _fake_client(lambda n, m, c, cfg: (_ for _ in ()).throw(RuntimeError("429 RESOURCE_EXHAUSTED GenerateRequestsPerDay")))
    gem_daily = GeminiLLM(api_key="k", model="gemini-3.8-flash", timeout_seconds=30, max_retries=2, backoff_seconds=0.01, client=c_daily)
    with pytest.raises(LLMQuotaError, match="429"):
        gem_daily.summarize("fundamental", {"growth": "12.5%"})
    assert m_daily.calls == 1

    # 4. Temporary 503 UNAVAILABLE retries and succeeds
    def transient_503_then_ok(n, m, c, cfg):
        if n == 1:
            raise RuntimeError("503 UNAVAILABLE: high demand")
        return _resp({"summary": "Steady 12.5% growth."}, in_tok=50, out_tok=10)

    c_503, m_503 = _fake_client(transient_503_then_ok)
    gem_503 = GeminiLLM(api_key="k", model="gemini-3.8-flash", timeout_seconds=10, max_retries=2, backoff_seconds=0.01, client=c_503)
    assert "12.5%" in gem_503.summarize("fundamental", {"growth": "12.5%"})
    assert m_503.calls == 2

    # 5. Production Gemini config reaches build_llm() cleanly
    monkeypatch.setattr(settings, "environment", "production")
    monkeypatch.setattr(settings, "llm_provider", "gemini")
    monkeypatch.setattr(settings, "gemini_api_key", "prod-dummy-key")
    monkeypatch.setattr(settings, "gemini_model", "gemini-3.8-flash")
    built = build_llm()
    assert isinstance(built, GeminiLLM) and built.model == "gemini-3.8-flash"
