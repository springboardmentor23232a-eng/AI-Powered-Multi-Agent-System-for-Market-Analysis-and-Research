"""Tool-calling LLM integration for Supervisor planning and report synthesis.

Uses LangChain tool definitions (`langchain_core.tools`) with OpenAI or Gemini
when an API key is configured, and falls back to deterministic synthesis when
no LLM key is available or the provider is unreachable.
"""
from __future__ import annotations

import json
import logging
from typing import Any

import httpx
from langchain_core.tools import tool
from langchain_core.utils.function_calling import convert_to_openai_tool

from ..config import settings

logger = logging.getLogger(__name__)


@tool
def lookup_company_fundamentals(ticker: str, year: int | None = None, market: str = "ALL") -> str:
    """Retrieve annual financial statements, ratios, and peer comparisons for a ticker."""
    from .fundamentals import fundamental_report

    report = fundamental_report(ticker, year, market)
    if not report:
        return json.dumps({"status": "unavailable", "ticker": ticker})
    latest = (report.get("history") or [{}])[0]
    return json.dumps({
        "status": "ready",
        "company": report.get("company", {}),
        "year": report.get("year"),
        "latest": {k: latest.get(k) for k in ("revenue", "net_income", "roe", "debt_equity", "pe", "pb")},
        "peer_count": len(report.get("peers") or []),
    })


@tool
def lookup_technical_indicators(ticker: str, market: str = "NASDAQ") -> str:
    """Compute SMA, EMA, RSI, MACD, volatility, and trend signals for a ticker."""
    from .technical import technical_analysis

    data = technical_analysis(ticker, market)
    return json.dumps({
        "status": data.get("status"),
        "as_of": data.get("as_of"),
        "latest": data.get("latest"),
        "signal_summary": data.get("signal_summary"),
    })


@tool
def lookup_news_sentiment(ticker: str, market: str = "NASDAQ") -> str:
    """Fetch recent financial news, official disclosures, and sentiment classifications."""
    from .news_sentiment import analyze_news

    data = analyze_news(ticker, market)
    return json.dumps({
        "status": data.get("status"),
        "item_count": len(data.get("items") or []),
        "events": data.get("events") or [],
        "conflicting_reports": data.get("conflicting_reports") or [],
    })


@tool
def lookup_risk_assessment(ticker: str, year: int | None = None, market: str = "NASDAQ", period: str = "1 Year") -> str:
    """Evaluate volatility, maximum drawdown, financial flags, and cross-agent conflicts."""
    from .fundamentals import fundamental_report
    from .risk import assess_public_risk

    base = fundamental_report(ticker, year, market)
    if not base:
        return json.dumps({"status": "unavailable"})
    risk = assess_public_risk({**base, "technical": {}, "news_sentiment": {}, "prices": {"period": period, "bars": []}})
    return json.dumps({
        "metrics": risk.get("metrics"),
        "flags": risk.get("flags"),
        "conflicts": risk.get("conflicts"),
    })


SUPERVISOR_TOOLS = [
    lookup_company_fundamentals,
    lookup_technical_indicators,
    lookup_news_sentiment,
    lookup_risk_assessment,
]
TOOL_MAP = {t.name: t for t in SUPERVISOR_TOOLS}


def _resolve_provider() -> tuple[str, str, str] | None:
    provider = (settings.llm_provider or "auto").strip().lower()
    if provider in {"auto", "openai"} and settings.openai_api_key.strip():
        model = settings.llm_model.strip() or "gpt-4o-mini"
        return "openai", settings.openai_api_key.strip(), model
    if provider in {"auto", "gemini"} and settings.gemini_api_key.strip():
        model = settings.llm_model.strip() or "gemini-2.0-flash"
        return "gemini", settings.gemini_api_key.strip(), model
    return None


def _call_openai_with_tools(api_key: str, model: str, system_prompt: str, user_prompt: str, allow_tools: bool = True) -> str:
    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
    messages: list[dict[str, Any]] = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_prompt},
    ]
    tools_payload = [convert_to_openai_tool(t) for t in SUPERVISOR_TOOLS] if allow_tools else None

    with httpx.Client(timeout=25.0) as client:
        for _ in range(3):
            body: dict[str, Any] = {"model": model, "messages": messages, "temperature": 0.2}
            if tools_payload:
                body["tools"] = tools_payload
                body["tool_choice"] = "auto"
            resp = client.post("https://api.openai.com/v1/chat/completions", headers=headers, json=body)
            resp.raise_for_status()
            msg = resp.json()["choices"][0]["message"]
            tool_calls = msg.get("tool_calls") or []
            if not tool_calls:
                return (msg.get("content") or "").strip()
            messages.append(msg)
            for call in tool_calls:
                fn_name = call["function"]["name"]
                args = json.loads(call["function"].get("arguments") or "{}")
                tool_fn = TOOL_MAP.get(fn_name)
                result = tool_fn.invoke(args) if tool_fn else json.dumps({"error": f"Unknown tool {fn_name}"})
                messages.append({"role": "tool", "tool_call_id": call["id"], "content": str(result)})
    return ""


def _call_gemini_with_tools(api_key: str, model: str, system_prompt: str, user_prompt: str, allow_tools: bool = True) -> str:
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
    contents: list[dict[str, Any]] = [{"role": "user", "parts": [{"text": user_prompt}]}]
    fn_decls = [convert_to_openai_tool(t)["function"] for t in SUPERVISOR_TOOLS] if allow_tools else None

    with httpx.Client(timeout=25.0) as client:
        for _ in range(3):
            body: dict[str, Any] = {
                "systemInstruction": {"parts": [{"text": system_prompt}]},
                "contents": contents,
                "generationConfig": {"temperature": 0.2},
            }
            if fn_decls:
                body["tools"] = [{"functionDeclarations": fn_decls}]
            resp = client.post(url, json=body)
            resp.raise_for_status()
            parts = resp.json()["candidates"][0]["content"]["parts"]
            fn_calls = [p["functionCall"] for p in parts if "functionCall" in p]
            if not fn_calls:
                return " ".join(p.get("text", "") for p in parts).strip()
            contents.append({"role": "model", "parts": parts})
            fn_responses = []
            for call in fn_calls:
                tool_fn = TOOL_MAP.get(call["name"])
                result = tool_fn.invoke(call.get("args") or {}) if tool_fn else json.dumps({"error": "Unknown tool"})
                fn_responses.append({"functionResponse": {"name": call["name"], "response": {"result": str(result)}}})
            contents.append({"role": "user", "parts": fn_responses})
    return ""


def invoke_tool_calling_llm(system_prompt: str, user_prompt: str, *, allow_tools: bool = True) -> tuple[str | None, str]:
    """Run a tool-calling LLM if configured; returns (response_text, mode)."""
    resolved = _resolve_provider()
    if resolved is None:
        return None, "deterministic_fallback"
    provider, api_key, model = resolved
    try:
        if provider == "openai":
            text = _call_openai_with_tools(api_key, model, system_prompt, user_prompt, allow_tools=allow_tools)
        else:
            text = _call_gemini_with_tools(api_key, model, system_prompt, user_prompt, allow_tools=allow_tools)
        if text:
            return text, f"llm_tool_calling:{provider}:{model}"
    except Exception:
        logger.warning("LLM tool-calling invocation failed; using deterministic fallback.", exc_info=True)
    return None, "deterministic_fallback"


def llm_plan_research(ticker: str, year: int | None, period: str, market: str | None) -> dict[str, Any]:
    """Generate a Supervisor research plan using a tool-calling LLM with deterministic fallback."""
    default_steps = [
        "Fundamental Analysis",
        "Technical Analysis",
        "News and Sentiment Analysis",
        "Risk Analysis",
        "Report synthesis",
    ]
    system_prompt = (
        "You are the Supervisor Agent for a multi-agent stock research platform. "
        "Plan a concise 1-2 sentence research strategy covering fundamental, technical, news/sentiment, and risk checks. "
        "Do not invent financial numbers."
    )
    user_prompt = (
        f"Create a research execution rationale for ticker={ticker}, market={market or 'auto'}, "
        f"period={period}, fiscal_year={year or 'latest'}."
    )
    rationale, mode = invoke_tool_calling_llm(system_prompt, user_prompt, allow_tools=False)
    return {
        "steps": default_steps,
        "planner_mode": mode,
        "rationale": rationale or (
            f"Execute sequential fundamental retrieval for {ticker}, followed by parallel technical and news/sentiment "
            f"analysis, cross-agent risk validation, and consolidated report synthesis."
        ),
    }


def llm_synthesize_report(consolidated: dict[str, Any]) -> dict[str, Any]:
    """Generate an AI-written executive synthesis grounded strictly in saved agent outputs."""
    company = consolidated.get("company") or {}
    brief = consolidated.get("report_brief") or {}
    system_prompt = (
        "You are the Report Generation Agent. Write a concise 3-4 sentence executive synthesis strictly grounded "
        "in the provided facts, calculated metrics, agent interpretations, conflicts, and limitations. "
        "Clearly distinguish factual metrics from interpretations and never invent figures or sources."
    )
    payload = {
        "company": {k: company.get(k) for k in ("ticker", "company_name", "market", "currency")},
        "year": consolidated.get("year"),
        "facts": brief.get("facts", [])[:6],
        "calculated_metrics": brief.get("calculated_metrics", [])[:6],
        "interpretations": brief.get("interpretations", [])[:6],
        "conflicts": brief.get("conflicts", [])[:4],
        "limitations": brief.get("limitations", [])[:4],
    }
    narrative, mode = invoke_tool_calling_llm(system_prompt, json.dumps(payload), allow_tools=True)
    return {
        "synthesis_mode": mode,
        "narrative": narrative,
        "available_tools": [t.name for t in SUPERVISOR_TOOLS],
    }
