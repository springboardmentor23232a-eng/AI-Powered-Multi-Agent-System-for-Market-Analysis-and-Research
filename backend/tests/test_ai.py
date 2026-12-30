"""The AI layer is tested with a fake model: what matters is that bad model output can never reach a report."""
import copy
import json

import pytest

from app import ai_narrative as ai
from app import llm
from app import report_builder as rb
from app import supervisor_core as sc
from tests import test_report_builder as trb
from tests.test_supervisor_core import OK_FUND, OK_NEWS, OK_TECH, REQ, Script


def fake(data, usage=None):
    calls = []

    def caller(system, prompt):
        calls.append((system, prompt))
        d = data.pop(0) if isinstance(data, list) else data
        if isinstance(d, Exception):
            raise d
        return {"data": d, "model": "fake-model", "usage": usage or {"calls": 1, "prompt_tokens": 1000, "output_tokens": 200, "cost_usd": 0.003}}
    caller.calls = calls
    return caller


def report():
    return trb.make()


GOOD = {"summary": [{"text": "The technical trend is Upward trend as of 2026-11-18, while the latest net margin fell to 9.0% from 20.0% [1].", "refs": [1]},
                    {"text": "The two analyses point in different directions, so the findings should be read together.", "refs": []}],
        "sections": {"technical": {"text": "Six of nine conditions are bullish and one is bearish [1].", "refs": [1]}}}


def test_guard_accepts_supported_text_and_rejects_the_rest():
    allowed = llm.allowed_numbers({"net_margin": 15.3, "ratio": 0.153, "date": "2026-11-18", "close": 1234.5678})
    ok = lambda t, refs=(1,): llm.check_text(t, allowed, refs) == []
    assert ok("Net margin is 15.3% [1].") and ok("Close was 1,234.57.") and ok("Margin is 15.3% on 2026-11-18.")
    assert not ok("Net margin is 99%.")                                  # invented number
    assert not ok("Margin 15.3% [9].")                                   # citation that does not exist
    assert not ok("The stock will rise next week.") and not ok("You should buy this stock.") and not ok("This is a safe investment.")
    assert not ok("") and not ok(None) and not ok("x" * 800)


def test_valid_narrative_is_applied_and_labelled():
    rep = report()
    narr = ai.write_narrative(rep, fake(copy.deepcopy(GOOD)))
    out = rb.apply_narrative(rep, narr)
    assert out["executive_summary"][0]["kind"] == "ai" and out["executive_summary"][-1]["kind"] != "ai"
    tech = trb.sec(out, "technical")
    assert tech["blocks"][0]["kind"] == "ai" and "Six of nine" in tech["blocks"][0]["text"]
    assert out["ai"]["used"] and out["ai"]["model"] == "fake-model" and out["ai"]["usage"]["cost_usd"] == 0.003
    assert any(x["kind"] == "ai" for x in out["legend"]) and "fake-model" in out["generator"]
    assert not any(rb.RULE_LIMIT == x for x in out["limitations"])         # the "no AI was used" sentence must be replaced
    md = rb.to_markdown(out)
    assert "AI-generated" in md and "Six of nine" in md
    assert rb.to_pdf(out)[:4] == b"%PDF"


def test_invented_numbers_and_advice_are_dropped_not_published():
    bad = copy.deepcopy(GOOD)
    bad["summary"].append({"text": "Revenue grew 87% last year, so buy now.", "refs": [1]})
    bad["sections"]["news"] = {"text": "Sentiment will rise to 95.", "refs": []}
    narr = ai.write_narrative(report(), fake(bad))
    assert len(narr["summary"]) == 2 and "news" not in narr["sections"] and narr["dropped"] == 2
    assert all("87" not in s["text"] for s in narr["summary"])


def test_section_for_an_unavailable_analysis_is_refused():
    a = trb.agents(news={"status": "unavailable", "output": None, "reason": "No news"})
    rep = trb.make(a)
    data = copy.deepcopy(GOOD)
    data["sections"]["news"] = {"text": "News was calm.", "refs": []}
    narr = ai.write_narrative(rep, fake(data))
    assert "news" not in narr["sections"]


def test_too_little_usable_text_raises_after_one_repair_attempt():
    junk = {"summary": [{"text": "Prices will rise 40%.", "refs": []}], "sections": {}}
    caller = fake([junk, junk])
    with pytest.raises(llm.LLMError):
        ai.write_narrative(report(), caller)
    assert len(caller.calls) == 2 and "problems" in caller.calls[1][1]       # the second call carried the problems back to the model


def test_repair_attempt_can_succeed_and_usage_adds_up():
    caller = fake([{"summary": [], "sections": {}}, copy.deepcopy(GOOD)])
    narr = ai.write_narrative(report(), caller)
    assert narr["usage"]["calls"] == 2 and narr["usage"]["cost_usd"] == 0.006


def test_model_failure_leaves_the_report_rule_based():
    rep = rb.apply_ai_status(report(), "AI wording was not used: boom")
    assert rep["ai"]["used"] is False and rep["generator"] == rb.GENERATOR and rb.RULE_LIMIT in rep["limitations"]
    assert not any(s["kind"] == "ai" for s in rep["executive_summary"])


def test_prompt_contains_only_stored_data_and_the_rules():
    caller = fake(copy.deepcopy(GOOD))
    ai.write_narrative(report(), caller)
    system, prompt = caller.calls[0]
    assert "never give investment advice" in system and "Acme Corporation" in prompt and "api" not in prompt.lower().replace("capital", "")


# ---------------------------------------------------------------- Gemini call (HTTP faked)
def test_generate_parses_json_usage_and_sends_the_key_in_a_header(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "k-test")
    monkeypatch.delenv("LLM_ENABLED", raising=False)
    seen = {}

    def http(url, headers, body, timeout):
        seen.update(url=url, headers=headers, body=body)
        return {"candidates": [{"content": {"parts": [{"text": "```json\n{\"a\": 1}\n```"}]}}],
                "usageMetadata": {"promptTokenCount": 2000, "candidatesTokenCount": 300, "thoughtsTokenCount": 100}}
    res = llm.generate("sys", "prompt", http=http)
    assert res["data"] == {"a": 1} and res["model"] == "gemini-helium"
    assert "gemini-helium:generateContent" in seen["url"] and seen["headers"]["x-goog-api-key"] == "k-test" and "key=" not in seen["url"]
    assert res["usage"]["output_tokens"] == 400 and res["usage"]["cost_usd"] == round(2000 * 1.5 / 1e6 + 400 * 7.5 / 1e6, 6)
    assert seen["body"]["generationConfig"]["responseMimeType"] == "application/json" and seen["body"]["generationConfig"]["thinkingConfig"] == {"thinkingLevel": "low"}


def test_generate_errors_are_llm_errors(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    with pytest.raises(llm.LLMError):
        llm.generate("s", "p")
    monkeypatch.setenv("GEMINI_API_KEY", "k")
    with pytest.raises(llm.LLMError):
        llm.generate("s", "p", http=lambda *a: {"candidates": []})
    with pytest.raises(llm.LLMError):
        llm.generate("s", "p", http=lambda *a: {"candidates": [{"content": {"parts": [{"text": "not json"}]}}]})
    monkeypatch.setenv("LLM_ENABLED", "0")
    assert not llm.available() and llm.status()["active"] is False


def test_status_never_exposes_the_key(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "super-secret")
    assert "super-secret" not in json.dumps(llm.status())


# ---------------------------------------------------------------- supervisor planning
def run_with(plan_llm):
    s = Script(fundamental=[OK_FUND], technical=[OK_TECH], news=[OK_NEWS])
    d = s.deps()
    d.plan_llm = plan_llm
    return sc.run_supervisor({**REQ, "question": "Is the company financially healthy?"}, d, use_langgraph=False)


def test_ai_planning_adds_focus_but_never_changes_the_agents():
    caller = fake({"interpretation": "The user wants to know about the financial health of AAPL.", "focus": {"fundamental": "Look at debt and margins.", "bogus": "x", "news": "Check filings."}})
    final = run_with(lambda req, purposes: ai.plan_with_model(req, purposes, caller))
    assert final["ai_plan"]["used"] and final["ai_plan"]["model"] == "fake-model"
    assert [p["agent"] for p in final["plan"]] == ["fundamental", "technical", "news", "risk", "report"]
    focus = {p["agent"]: p.get("focus") for p in final["plan"]}
    assert focus["fundamental"] == "Look at debt and margins." and focus["news"] == "Check filings." and focus["technical"] is None
    assert "AI-assisted planning" in final["interpretation"] and final["status"] == "completed"


@pytest.mark.parametrize("answer", [{"interpretation": "Buy it, the price will rise to 500.", "focus": {}}, "nope", {"focus": {}}])
def test_bad_planning_answer_falls_back_to_rules(answer):
    caller = fake(answer)
    final = run_with(lambda req, purposes: ai.plan_with_model(req, purposes, caller))
    assert final["ai_plan"]["used"] is False and "rule-based" in final["ai_plan"]["reason"] and final["status"] == "completed"
    assert "Planning is rule-based" in final["interpretation"]


def test_planning_failure_never_stops_the_research():
    def boom(req, purposes):
        raise llm.LLMError("The language model could not be reached.")
    final = run_with(boom)
    assert final["status"] == "completed" and final["ai_plan"]["used"] is False and "could not be reached" in final["ai_plan"]["reason"]


def test_without_a_model_planning_is_rule_based():
    s = Script(fundamental=[OK_FUND], technical=[OK_TECH], news=[OK_NEWS])
    final = sc.run_supervisor(REQ, s.deps(), use_langgraph=False)
    assert final["ai_plan"]["used"] is False and "No language model" in final["ai_plan"]["reason"]


# ---------------------------------------------------------------- production safety checks
def test_production_configuration_is_checked():
    from app.observability import production_problems as pp
    assert pp("development", "dev-only-change-me", ["*"]) == []
    assert len(pp("production", "dev-only-change-me", ["*"])) == 2
    assert pp("production", "x" * 40, ["https://app.example.com"]) == []
    assert pp("production", "short", ["https://app.example.com"]) and pp("production", "x" * 40, [])


def test_thinking_level_can_be_changed_or_switched_off(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "k")
    body = {}
    ok = {"candidates": [{"content": {"parts": [{"text": "{}"}]}}], "usageMetadata": {}}

    def http(url, headers, b, timeout):
        body.update(b)
        return ok
    monkeypatch.setenv("LLM_THINKING_LEVEL", "medium")
    llm.generate("s", "p", http=http)
    assert body["generationConfig"]["thinkingConfig"]["thinkingLevel"] == "medium"
    body.clear()
    monkeypatch.setenv("LLM_THINKING_LEVEL", "off")
    llm.generate("s", "p", http=http)
    assert "thinkingConfig" not in body["generationConfig"]


def test_a_truncated_answer_is_explained(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "k")
    cut = {"candidates": [{"finishReason": "MAX_TOKENS", "content": {"parts": [{"text": "{\"summary\": [{\"text\": \"The"}]}}]}
    with pytest.raises(llm.LLMError, match="cut off"):
        llm.generate("s", "p", http=lambda *a: cut)
