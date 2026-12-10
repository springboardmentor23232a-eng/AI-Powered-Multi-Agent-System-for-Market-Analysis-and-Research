from datetime import datetime, timezone
from uuid import uuid4

from app.models import ResearchReport, ResearchTask, SourceDocument, User
from app.schemas.agents import AgentResult, AgentStatus
from app.schemas.claims import CalcEvidence, ClaimDraft, ClaimType, FactEvidence, InterpretationEvidence
from app.evaluation.metrics import REQUIRED_SECTIONS, report_completeness
from app.services.report import build_report, evidence_score
from app.services.verifier import verify_claims


def make_task(db):
    u = User(email="u@x.com", password_hash="x"); db.add(u); db.commit()
    t = ResearchTask(user_id=u.user_id, ticker="TCS"); db.add(t); db.commit()
    source = SourceDocument(task_id=t.task_id, source_type="news", title="t", content_hash="h1",
                            source_url="https://news.test/t", content_excerpt="TCS profit rises sharply")
    db.add(source)
    db.commit()
    t.test_source_document_id = source.source_id
    return t


def claims(source_document_id):
    return [
        ClaimDraft(claim_id="a-1", agent="a", type=ClaimType.FACT, text="good fact",
                   evidence=FactEvidence(content_hash="h1", source_document_id=source_document_id,
                                         source_url="https://news.test/t", quote="profit rises")),
        ClaimDraft(claim_id="a-2", agent="a", type=ClaimType.FACT, text="bad quote",
                   evidence=FactEvidence(content_hash="h1", source_document_id=source_document_id,
                                         source_url="https://news.test/t", quote="profit collapses")),
        ClaimDraft(claim_id="a-3", agent="a", type=ClaimType.FACT, text="no source",
                   evidence=FactEvidence(content_hash="zzz", source_document_id=source_document_id,
                                         source_url="https://news.test/t", quote="x")),
        ClaimDraft(claim_id="a-4", agent="a", type=ClaimType.CALCULATED, text="margin",
                   evidence=CalcEvidence(function="margin", inputs={"numerator": 20, "revenue": 100}, result=0.2)),
        ClaimDraft(claim_id="a-5", agent="a", type=ClaimType.CALCULATED, text="tampered",
                   evidence=CalcEvidence(function="margin", inputs={"numerator": 20, "revenue": 100}, result=0.9)),
        ClaimDraft(claim_id="a-6", agent="a", type=ClaimType.CALCULATED, text="unknown tool",
                   evidence=CalcEvidence(function="nope", inputs={}, result=1.0)),
        ClaimDraft(claim_id="a-7", agent="a", type=ClaimType.INTERPRETATION, text="ok interp",
                   evidence=InterpretationEvidence(supports=["a-1", "a-4"])),
        ClaimDraft(claim_id="a-8", agent="a", type=ClaimType.INTERPRETATION, text="built on bad claim",
                   evidence=InterpretationEvidence(supports=["a-1", "a-5"])),
        ClaimDraft(claim_id="a-9", agent="a", type=ClaimType.INTERPRETATION, text="dangling",
                   evidence=InterpretationEvidence(supports=["missing"])),
        ClaimDraft(claim_id="a-10", agent="a", type=ClaimType.INTERPRETATION, text="interp on interp",
                   evidence=InterpretationEvidence(supports=["a-7"])),
    ]


def test_verifier_blocks_unsupported_claims(db):
    t = make_task(db)
    out = {c.claim_id: c for c in verify_claims(db, t.task_id, claims(t.test_source_document_id))}
    assert [k for k, v in out.items() if v.verified] == ["a-1", "a-4", "a-7"]
    assert "Quote not found" in out["a-2"].verification_note
    assert "content hash differs" in out["a-3"].verification_note
    assert "differs" in out["a-5"].verification_note
    assert "Tool re-run failed" in out["a-6"].verification_note
    assert "Unsupported by" in out["a-8"].verification_note


def test_report_contains_only_verified_claims_and_marks_unavailable(db):
    t = make_task(db)
    vc = verify_claims(db, t.task_id, claims(t.test_source_document_id))
    results = {
        "fundamental": AgentResult(agent="fundamental", status=AgentStatus.success, data={"signal": "bullish"}),
        "news": AgentResult(agent="news", status=AgentStatus.unavailable, error="news down",
                            limitations=["news data could not be retrieved"]),
    }
    for c in vc:
        c.agent = "fundamental"
    rep = build_report(ticker="TCS", market="NSE", period="2y", as_of=None,
                       generated_at=datetime(2026, 11, 2, tzinfo=timezone.utc), results=results, claims=vc,
                       contradictions=[], sources=[], company_name="Tata Consultancy Services")
    text = rep["content"]
    assert "good fact" in text and "**20.00%**" in text and "ok interp" in text
    for blocked in ("bad quote", "no source", "tampered", "unknown tool", "built on bad claim", "dangling"):
        assert blocked not in text
    assert "> **Unavailable.** news down" in text
    assert "7 claim(s) failed verification" in rep["limitations"]
    assert rep["score"] == evidence_score(vc) and rep["score"]["verified"] == 3
    assert "not investment advice" in text


def test_report_sources_show_links_as_of_dates_and_ist_retrieval_times(db):
    task = make_task(db)
    price_source = SourceDocument(
        task_id=task.task_id,
        source_type="price",
        title="TCS.NS OHLCV",
        source_url="https://finance.yahoo.com/quote/TCS.NS/history/",
        retrieved_at=datetime(2026, 11, 2, 8, 20, tzinfo=timezone.utc),
        content_hash="price-hash",
        content_excerpt="last_close=2026-11-02:249.5",
    )
    db.add(price_source)
    db.commit()

    report = build_report(
        ticker="TCS", market="NSE", period="2y", as_of=None,
        generated_at=datetime(2026, 11, 2, tzinfo=timezone.utc), results={}, claims=[],
        contradictions=[], sources=[price_source],
    )["content"]

    assert "Price data as of last completed session (2026-11-02)" in report
    assert "Price data retrieved at 2026-11-02 13:50 IST." in report
    assert "[TCS.NS OHLCV](https://finance.yahoo.com/quote/TCS.NS/history/)" in report
    assert ("| price | [TCS.NS OHLCV](https://finance.yahoo.com/quote/TCS.NS/history/) | "
            "2026-11-02 | 2026-11-02 13:50 IST |") in report


def test_company_overview_is_immediately_after_summary(db):
    t = make_task(db)
    overview = ClaimDraft(
        claim_id="fundamental-overview-name", agent="fundamental", type=ClaimType.FACT,
        text="Company name: Fixture Company Ltd",
        evidence=FactEvidence(content_hash="h1", source_document_id=t.test_source_document_id,
                              source_url="https://news.test/t", quote="TCS profit rises sharply"),
    )
    verified = verify_claims(db, t.task_id, [overview])
    results = {
        "fundamental": AgentResult(agent="fundamental", status=AgentStatus.success,
                                   data={"company_overview_claim_ids": {"company_name": overview.claim_id}}),
    }

    report = build_report(ticker="TCS", market="NSE", period="2y", as_of=None,
                          generated_at=datetime(2026, 11, 2, tzinfo=timezone.utc), results=results,
                          claims=verified, contradictions=[], sources=[], company_name="Tata Consultancy Services")

    content = report["content"]
    assert content.index("## Summary") < content.index("## Company Overview")
    assert content.index("## Company Overview") < content.index("## Fundamental Analysis")
    assert "Company name: Fixture Company Ltd" in content


def test_verifier_requires_valid_source_document_reference(db):
    task = make_task(db)
    source_id = task.test_source_document_id

    def claim(source_document_id, content_hash="h1", source_url="https://news.test/t"):
        return ClaimDraft(
            claim_id="fact", agent="test", type=ClaimType.FACT, text="verified source fact",
            evidence=FactEvidence(content_hash=content_hash, source_document_id=source_document_id,
                                  source_url=source_url, quote="profit rises"),
        )

    assert verify_claims(db, task.task_id, [claim(source_id)])[0].verified
    missing_ref = verify_claims(db, task.task_id, [claim(None)])[0]
    assert not missing_ref.verified and "No source document reference" in missing_ref.verification_note
    nonexistent_ref = verify_claims(db, task.task_id, [claim(uuid4())])[0]
    assert not nonexistent_ref.verified and "No source document with this ID" in nonexistent_ref.verification_note

    other_user = User(email="cross-task@x.com", password_hash="x")
    db.add(other_user); db.commit()
    other_task = ResearchTask(user_id=other_user.user_id, ticker="INFY")
    db.add(other_task); db.commit()
    cross_task = verify_claims(db, other_task.task_id, [claim(source_id)])[0]
    assert not cross_task.verified and "No source document with this ID" in cross_task.verification_note

    wrong_hash = verify_claims(db, task.task_id, [claim(source_id, content_hash="wrong")])[0]
    assert not wrong_hash.verified and "content hash differs" in wrong_hash.verification_note
    wrong_url = verify_claims(db, task.task_id, [claim(source_id, source_url="https://wrong.test")])[0]
    assert not wrong_url.verified and "URL differs" in wrong_url.verification_note


def test_market_cap_claim_stays_raw_while_report_groups_digits(db):
    task = make_task(db)
    raw = "1234567890123"
    claim = ClaimDraft(
        claim_id="fundamental-market-cap", agent="fundamental", type=ClaimType.FACT,
        text=f"Market capitalisation: {raw}",
        evidence=FactEvidence(content_hash="h1", source_document_id=task.test_source_document_id,
                              source_url="https://news.test/t", quote="profit rises"),
    )
    verified = verify_claims(db, task.task_id, [claim])
    assert verified[0].verified
    assert verified[0].text == f"Market capitalisation: {raw}"

    report = build_report(ticker="TCS", market="NSE", period="2y", as_of=None,
                          generated_at=datetime(2026, 11, 2, tzinfo=timezone.utc),
                          results={"fundamental": AgentResult(
                              agent="fundamental", status=AgentStatus.success,
                              data={"company_overview_claim_ids": {"market_cap": claim.claim_id}})},
                          claims=verified, contradictions=[], sources=[])

    assert "Market capitalisation: 12,34,56,78,90,123" in report["content"]
    assert f"Market capitalisation: {raw} `" not in report["content"]


def test_report_completeness_marks_legacy_report_incomplete(db):
    user = User(email="complete@x.com", password_hash="x")
    db.add(user); db.commit()
    legacy_task = ResearchTask(user_id=user.user_id, ticker="OLD")
    current_task = ResearchTask(user_id=user.user_id, ticker="NEW")
    db.add_all([legacy_task, current_task]); db.commit()
    old_content = "\n".join(section for section in REQUIRED_SECTIONS if section != "## Company Overview")
    new_content = "\n".join(REQUIRED_SECTIONS)
    db.add_all([
        ResearchReport(task_id=legacy_task.task_id, report_content=old_content, summary="", limitations=""),
        ResearchReport(task_id=current_task.task_id, report_content=new_content, summary="", limitations=""),
    ])
    db.commit()

    result = report_completeness(db, [legacy_task.task_id, current_task.task_id])

    assert "## Company Overview" in result["required_sections"]
    assert result["reports"] == 2
    assert result["complete_percent"] == 50.0


def test_anthropic_llm_token_telemetry(monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    import httpx
    from app.services.llm import AnthropicLLM, ScopedLLMClient, TemplateLLM, compute_cost_usd

    assert TemplateLLM().tokens_used == 0
    assert TemplateLLM().cost_usd is None

    # 1. Unknown model pricing returns None (never 0.0)
    assert compute_cost_usd("unknown-unlisted-model", 1000, 500) is None
    # 2. Active claude-sonnet-5-5 ($2/M in, $10/M out) & retired claude-3-5-haiku-20241022 ($1/M in, $5/M out)
    from app.services.llm import MODEL_PRICING_PER_MTOK
    assert MODEL_PRICING_PER_MTOK["claude-sonnet-5-5"]["status"] == "active"
    assert MODEL_PRICING_PER_MTOK["claude-3-5-haiku-20241022"]["status"] == "retired"
    assert compute_cost_usd("claude-sonnet-5-5", 1_000_000, 1_000_000) == 12.0
    assert compute_cost_usd("claude-3-5-haiku-20241022", 1_000_000, 1_000_000) == 6.0
    assert compute_cost_usd("claude-3-5-sonnet-20241022", 1_000_000, 1_000_000) == 18.0

    class FakeResp:
        def __init__(self, body):
            self._body = body

        def raise_for_status(self):
            return None

        def json(self):
            return self._body

    # 3. Multiple calls from one agent + concurrent agents sharing one AnthropicLLM
    def fake_post(*args, **kwargs):
        return FakeResp({
            "usage": {"input_tokens": 100, "output_tokens": 50},
            "content": [{"type": "text", "text": "Summary with 10.5% growth."}],
        })

    monkeypatch.setattr(httpx, "post", fake_post)
    shared = AnthropicLLM(api_key="test-key", model="claude-3-5-sonnet-20241022")

    def run_agent(n_calls: int):
        scoped = ScopedLLMClient(shared)
        for _ in range(n_calls):
            scoped.summarize("fundamental", {"growth": "10.5%"})
        return scoped.input_tokens, scoped.output_tokens, scoped.tokens_used, scoped.cost_usd

    with ThreadPoolExecutor(max_workers=2) as pool:
        f1 = pool.submit(run_agent, 1)
        f2 = pool.submit(run_agent, 2)
        r1, r2 = f1.result(), f2.result()

    assert r1 == (100, 50, 150, 0.00105)
    assert r2 == (200, 100, 300, 0.0021)
    assert shared.tokens_used == 450

    # 4. Unknown pricing model records tokens but keeps cost_usd=None
    unpriced = ScopedLLMClient(AnthropicLLM(api_key="test-key", model="unknown-unlisted-model"))
    unpriced.summarize("risk", {"growth": "10.5%"})
    assert unpriced.tokens_used == 150
    assert unpriced.cost_usd is None

    # 5. Missing provider usage metadata keeps tokens_used=None and cost_usd=None
    monkeypatch.setattr(
        httpx,
        "post",
        lambda *a, **kw: FakeResp({"content": [{"type": "text", "text": "Summary with 10.5% growth."}]}),
    )
    missing_usage = ScopedLLMClient(AnthropicLLM(api_key="test-key", model="claude-3-5-sonnet-20241022"))
    missing_usage.summarize("technical", {"growth": "10.5%"})
    assert missing_usage.tokens_used is None
    assert missing_usage.cost_usd is None


def test_task_persists_per_agent_and_aggregated_tokens(db, monkeypatch):
    import httpx
    from sqlalchemy import select
    from app.graph.workflow import Deps
    from app.models import AgentResult as AgentResultRow
    from app.services.llm import AnthropicLLM
    from app.services.research import execute_task
    from tests.fakes import FIN, FakeNews, FakeProvider, article, make_ohlcv

    def fake_post(*args, **kwargs):
        body = kwargs.get("json", {})
        if "Classify each headline" in body.get("system", ""):
            return type("R", (), {
                "raise_for_status": lambda s: None,
                "json": lambda s: {"usage": {"input_tokens": 40, "output_tokens": 10},
                                   "content": [{"type": "text", "text": '["positive"]'}]},
            })()
        return type("R", (), {
            "raise_for_status": lambda s: None,
            "json": lambda s: {"usage": {"input_tokens": 100, "output_tokens": 20},
                               "content": [{"type": "text", "text": "Summary."}]},
        })()

    monkeypatch.setattr(httpx, "post", fake_post)
    u = User(email="tok@x.com", password_hash="x"); db.add(u); db.commit()
    t = ResearchTask(user_id=u.user_id, ticker="TCS"); db.add(t); db.commit()

    from sqlalchemy.orm import sessionmaker
    factory = sessionmaker(bind=db.get_bind(), expire_on_commit=False)
    execute_task(
        t.task_id,
        Deps(
            session_factory=factory,
            market=FakeProvider(df=make_ohlcv(400), financials=FIN),
            news=FakeNews([article("TCS wins deal", 1)]),
            llm=AnthropicLLM(api_key="k", model="claude-3-5-sonnet-20241022"),
            backoff_seconds=0,
        ),
    )
    db.expire_all()
    task_row = db.get(ResearchTask, t.task_id)
    agent_rows = {a.agent_name: a for a in db.scalars(select(AgentResultRow).where(AgentResultRow.task_id == t.task_id))}
    # fundamental(120) + technical(120) + news(50+120=170) + risk(120) = 530
    assert agent_rows["fundamental"].input_tokens == 100
    assert agent_rows["fundamental"].output_tokens == 20
    assert agent_rows["fundamental"].tokens_used == 120
    assert agent_rows["technical"].tokens_used == 120
    assert agent_rows["news"].input_tokens == 140
    assert agent_rows["news"].output_tokens == 30
    assert agent_rows["news"].tokens_used == 170
    assert agent_rows["risk"].tokens_used == 120
    assert all(a.cost_usd is not None and a.cost_usd > 0 for a in agent_rows.values())
    assert task_row.tokens_used == sum(a.tokens_used for a in agent_rows.values()) == 530


def test_execute_task_all_unknown_and_empty_results_no_nameerror(db):
    from sqlalchemy.orm import sessionmaker
    from app.graph.workflow import Deps
    from app.models import AgentResult as AgentResultRow, TaskStatus
    from app.services.market_data import ProviderError
    from app.services.research import execute_task
    from tests.fakes import FIN, FakeNews, FakeProvider, article, make_ohlcv

    class UnknownUsageLLM:
        tokens_used = None

        def summarize(self, agent, facts):
            return f"{agent} summary"

        def classify_sentiment(self, headlines):
            return ["neutral"] * len(headlines)

    u = User(email="unk@x.com", password_hash="x"); db.add(u); db.commit()
    t1 = ResearchTask(user_id=u.user_id, ticker="TCS"); db.add(t1); db.commit()
    factory = sessionmaker(bind=db.get_bind(), expire_on_commit=False)

    # 1. All agents return unknown token usage -> task.tokens_used stays None (not 0 or NameError)
    execute_task(
        t1.task_id,
        Deps(
            session_factory=factory,
            market=FakeProvider(df=make_ohlcv(400), financials=FIN),
            news=FakeNews([article("TCS deal", 1)]),
            llm=UnknownUsageLLM(),
            backoff_seconds=0,
        ),
    )
    db.expire_all()
    assert db.get(ResearchTask, t1.task_id).tokens_used is None
    for row in db.query(AgentResultRow).filter(AgentResultRow.task_id == t1.task_id).all():
        assert row.input_tokens is None and row.output_tokens is None and row.tokens_used is None

    # 2. All providers fail -> task fails gracefully with tokens_used=None (no NameError)
    t2 = ResearchTask(user_id=u.user_id, ticker="INFY"); db.add(t2); db.commit()
    execute_task(
        t2.task_id,
        Deps(
            session_factory=factory,
            market=FakeProvider(fail=True),
            news=FakeNews(fail=True),
            llm=UnknownUsageLLM(),
            max_retries=0,
            backoff_seconds=0,
        ),
    )
    db.expire_all()
    t2_row = db.get(ResearchTask, t2.task_id)
    assert t2_row.status == TaskStatus.failed
    assert t2_row.tokens_used is None


def test_retry_accounting_counts_actual_calls_once(monkeypatch):
    import httpx
    from app.graph.workflow import Deps, run_with_retry
    from app.services.llm import AnthropicLLM, ScopedLLMClient
    from app.services.market_data import ProviderError

    monkeypatch.setattr(
        httpx,
        "post",
        lambda *a, **kw: type("R", (), {
            "raise_for_status": lambda s: None,
            "json": lambda s: {"usage": {"input_tokens": 60, "output_tokens": 15},
                               "content": [{"type": "text", "text": "Summary."}]},
        })(),
    )
    shared = AnthropicLLM(api_key="k", model="claude-sonnet-5-5")
    scoped = ScopedLLMClient(shared)
    deps = Deps(session_factory=lambda: None, market=None, news=None, llm=shared, max_retries=2, backoff_seconds=0)  # type: ignore[arg-type]

    # Attempt 1 makes 1 LLM call then raises ProviderError; Attempt 2 succeeds with 1 LLM call
    calls = {"n": 0}

    def attempt_succeeds_on_retry():
        calls["n"] += 1
        scoped.summarize("fundamental", {"rev": "10"})
        if calls["n"] == 1:
            raise ProviderError("transient")
        return AgentResult(
            agent="fundamental",
            status=AgentStatus.success,
            data={"metrics": {}, "signal": "neutral", "summary": "ok"},
        )

    res = run_with_retry("fundamental", attempt_succeeds_on_retry, deps)
    assert res.status == AgentStatus.success and res.attempts == 2
    assert scoped.input_tokens == 120 and scoped.output_tokens == 30 and scoped.tokens_used == 150
    assert shared.tokens_used == 150

    # Exhausting retries without LLM call does not fabricate usage
    scoped_fail = ScopedLLMClient(shared)

    def attempt_always_fails():
        raise ProviderError("down")

    res_fail = run_with_retry("news", attempt_always_fails, deps)
    assert res_fail.status == AgentStatus.unavailable and res_fail.attempts == 3
    assert scoped_fail.tokens_used is None and scoped_fail.cost_usd is None
