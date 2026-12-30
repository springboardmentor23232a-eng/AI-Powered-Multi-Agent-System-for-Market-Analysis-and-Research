"""LangGraph Supervisor orchestrating the multi-agent stock research workflow."""

from datetime import datetime, timezone
import logging
import operator
import time
from typing import Annotated, Any, TypedDict
from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel, Field

from app.agents.fundamental_agent import run_fundamental_analysis
from app.agents import llm_client
from app.agents.llm_client import check_llm_connectivity, invoke_structured_llm
from app.agents.news_agent import run_news_analysis
from app.agents.risk_agent import run_risk_analysis
from app.agents.technical_agent import run_technical_analysis
from app.schemas.agent import (
    ConsolidatedReportContent,
    FundamentalAgentOutput,
    NewsAgentOutput,
    RiskAgentOutput,
    SourceReference,
    TechnicalAgentOutput,
)
from app.config import get_settings
from app.services.evaluation_service import compute_evaluation_metrics
from app.services.financial_service import get_stock_financials
from app.services.news_service import fetch_company_news
from app.services.report_service import DISCLAIMER_TEXT
from app.services.stock_service import (
    MarketDataError,
    TickerNotFoundError,
    get_stock_history,
    get_stock_quote,
    normalize_ticker,
)
from app.utils.calculations import compute_content_hash

logger = logging.getLogger(__name__)


def _merge_dicts(left: dict[str, Any], right: dict[str, Any]) -> dict[str, Any]:
    merged = dict(left or {})
    merged.update(right or {})
    return merged


class ResearchGraphState(TypedDict):
    ticker: str
    normalized_ticker: str
    market: str
    period: str
    quote_data: dict[str, Any]
    history_data: dict[str, Any]
    tech_summary: dict[str, Any]
    financials_data: dict[str, Any]
    news_bundle: dict[str, Any]
    data_valid: bool
    fatal_error: str | None
    workflow_status: str
    llm_connectivity: dict[str, Any]
    sequential_agents: bool
    execution_plan: list[str]
    task_assignments: dict[str, str]
    retry_counts: Annotated[dict[str, int], _merge_dicts]
    validation_notes: Annotated[list[str], operator.add]
    workflow_warnings: Annotated[list[str], operator.add]
    agent_outputs: Annotated[dict[str, dict[str, Any]], _merge_dicts]
    agent_errors: Annotated[dict[str, str], _merge_dicts]
    sources: Annotated[list[dict[str, Any]], operator.add]
    report: dict[str, Any] | None


class _ConsolidatedNarrative(BaseModel):
    executive_summary: str
    company_overview: str
    overall_research_conclusion: str
    ai_generated_interpretations: list[str] = Field(default_factory=list)
    unverified_assumptions: list[str] = Field(default_factory=list)


def _with_retries(fn, max_attempts: int | None = None) -> tuple[Any, int]:
    attempts_limit = max(1, max_attempts or get_settings().supervisor_max_attempts)
    last_exc: Exception | None = None
    for attempt in range(1, attempts_limit + 1):
        try:
            return fn(), attempt
        except Exception as exc:
            last_exc = exc
    if last_exc:
        raise last_exc
    raise RuntimeError("Execution failed without exception details.")


def plan_research_node(state: ResearchGraphState) -> dict[str, Any]:
    """Interpret the user's research request, plan workflow steps, and assign specialized agents."""
    raw_ticker = state["ticker"].strip().upper()
    market = state["market"].strip().upper()
    period = state["period"].strip()
    llm_connectivity = check_llm_connectivity()
    cfg = get_settings()
    # Use sequential agent dispatch when:
    # - local Ollama: single inference slot
    # - Groq (or any provider with sequential_llm_calls=True): avoid TPM exhaustion
    sequential_agents = bool(
        (cfg.is_local_ollama or cfg.sequential_llm_calls)
        and llm_connectivity.get("reachable", True)
    )
    if cfg.is_local_ollama:
        dispatch_reason = "sequential for local Ollama stability"
    elif cfg.sequential_llm_calls:
        dispatch_reason = "sequential to avoid provider TPM rate limits"
    else:
        dispatch_reason = "in parallel"
    dispatch_step = f"4. Dispatch Fundamental, Technical, and News agents {dispatch_reason}"
    execution_plan = [
        "1. Understand request & normalize ticker/market",
        "2. Collect quote, historical OHLCV, financial statements, and news/filings",
        "3. Validate minimum viable market data",
        dispatch_step,
        "5. Execute Risk Analysis agent (volatility, drawdown, conflicts, scenarios, uncertainty)",
        "6. Validate structured agent outputs against Pydantic schemas",
        "7. Generate consolidated multi-agent research report",
    ]
    task_assignments = {
        "Fundamental Analysis": f"Evaluate valuation, profitability, leverage, and growth for {raw_ticker}",
        "Technical Analysis": f"Compute SMA/EMA/RSI/MACD/volatility over {period} for {raw_ticker}",
        "News Analysis": f"Retrieve and classify recent news, SEC/official filings, events, and conflicts for {raw_ticker}",
        "Risk Analysis": f"Score risks, detect cross-agent conflicts, analyze scenarios, and flag missing/outdated data for {raw_ticker}",
    }
    warnings: list[str] = []
    if llm_connectivity.get("configured") and not llm_connectivity.get("reachable"):
        warnings.append(
            f"LLM pre-flight check failed ({llm_connectivity.get('error_category')}): "
            f"{llm_connectivity.get('error')}. Falling back to deterministic logic."
        )

    try:
        symbol = normalize_ticker(raw_ticker, market)
    except TickerNotFoundError as exc:
        return {
            "normalized_ticker": raw_ticker,
            "llm_connectivity": llm_connectivity,
            "sequential_agents": sequential_agents,
            "execution_plan": execution_plan,
            "task_assignments": task_assignments,
            "data_valid": False,
            "fatal_error": str(exc),
            "workflow_status": "failed",
            "workflow_warnings": warnings,
        }
    return {
        "normalized_ticker": symbol,
        "llm_connectivity": llm_connectivity,
        "sequential_agents": sequential_agents,
        "execution_plan": execution_plan,
        "task_assignments": task_assignments,
        "workflow_warnings": warnings,
    }


def collect_stock_data_node(state: ResearchGraphState) -> dict[str, Any]:
    """Collect market quote, OHLCV history, financials, and news."""
    raw_ticker = state["ticker"]
    market = state["market"]
    period = state["period"]
    warnings: list[str] = []
    collected_sources: list[dict[str, Any]] = []
    retry_counts: dict[str, int] = {}

    if state.get("fatal_error"):
        return {}

    symbol = state.get("normalized_ticker") or raw_ticker

    quote_data: dict[str, Any] = {}
    history_data: dict[str, Any] = {}
    tech_summary: dict[str, Any] = {}
    financials_data: dict[str, Any] = {}
    news_bundle: dict[str, Any] = {"articles": [], "announcements": [], "limitations": []}

    try:
        quote_resp, attempts = _with_retries(lambda: get_stock_quote(symbol, market))
        retry_counts["quote_retrieval"] = attempts - 1
        quote_data = quote_resp.model_dump()
        collected_sources.append(
            {
                "source_type": "market_data",
                "title": f"{symbol} Quote & Profile ({quote_resp.provider})",
                "source_url": quote_resp.source_url,
                "published_at": quote_resp.market_data_timestamp,
                "retrieved_at": quote_resp.retrieved_at,
                "content_hash": compute_content_hash(quote_data),
            }
        )
    except (TickerNotFoundError, MarketDataError) as exc:
        return {
            "normalized_ticker": symbol,
            "data_valid": False,
            "fatal_error": str(exc),
            "workflow_status": "failed",
            "retry_counts": {"quote_retrieval": 1},
        }

    try:
        (hist_resp, tech_summary), attempts = _with_retries(
            lambda: get_stock_history(symbol, period=period, market=market),
        )
        retry_counts["history_retrieval"] = attempts - 1
        history_data = hist_resp.model_dump(exclude={"ohlcv", "indicators"})
        collected_sources.append(
            {
                "source_type": "market_data",
                "title": f"{symbol} Historical OHLCV ({period})",
                "source_url": hist_resp.source_url,
                "published_at": hist_resp.market_data_timestamp,
                "retrieved_at": hist_resp.retrieved_at,
                "content_hash": compute_content_hash(history_data),
            }
        )
    except Exception as exc:
        retry_counts["history_retrieval"] = 1
        warnings.append(f"Historical price collection issue after retry: {exc}")

    try:
        fin_resp, attempts = _with_retries(
            lambda: get_stock_financials(symbol, market=market, include_peers=True),
        )
        retry_counts["financials_retrieval"] = attempts - 1
        financials_data = fin_resp.model_dump()
        collected_sources.append(
            {
                "source_type": "financials",
                "title": f"{symbol} Financial Statements ({fin_resp.provider})",
                "source_url": fin_resp.source_url,
                "published_at": None,
                "retrieved_at": fin_resp.retrieved_at,
                "content_hash": compute_content_hash(financials_data),
            }
        )
    except Exception as exc:
        retry_counts["financials_retrieval"] = 1
        warnings.append(f"Financial statement retrieval limited after retry: {exc}")

    try:
        news_bundle, attempts = _with_retries(
            lambda: fetch_company_news(
                symbol,
                company_name=quote_data.get("company_name"),
                market=market,
            ),
        )
        retry_counts["news_retrieval"] = attempts - 1
        for art in news_bundle.get("articles", []):
            collected_sources.append(
                {
                    "source_type": "announcement" if art.get("is_official_announcement") else "news",
                    "title": art["title"],
                    "source_url": art.get("url"),
                    "published_at": art.get("published_at"),
                    "retrieved_at": news_bundle.get("retrieved_at"),
                    "content_hash": compute_content_hash(art),
                }
            )
        for ann in news_bundle.get("announcements", []):
            collected_sources.append(
                {
                    "source_type": "announcement",
                    "title": ann["title"],
                    "source_url": ann.get("url"),
                    "published_at": ann.get("published_at"),
                    "retrieved_at": news_bundle.get("retrieved_at"),
                    "content_hash": compute_content_hash(ann),
                }
            )
    except Exception as exc:
        retry_counts["news_retrieval"] = 1
        news_bundle = {
            "ticker": symbol,
            "articles": [],
            "announcements": [],
            "retrieval_failed": True,
            "error": str(exc),
            "limitations": [f"News retrieval failed after retries: {exc}"],
        }
        warnings.append(f"News feed retrieval failed after retry: {exc}")

    return {
        "normalized_ticker": symbol,
        "quote_data": quote_data,
        "history_data": history_data,
        "tech_summary": tech_summary,
        "financials_data": financials_data,
        "news_bundle": news_bundle,
        "retry_counts": retry_counts,
        "workflow_warnings": warnings,
        "sources": collected_sources,
    }


def validate_data_node(state: ResearchGraphState) -> dict[str, Any]:
    """Verify minimum viable market data before launching specialized agents."""
    if state.get("fatal_error"):
        return {"data_valid": False, "workflow_status": "failed"}

    quote_data = state.get("quote_data") or {}
    if not quote_data or quote_data.get("current_price") is None:
        return {
            "data_valid": False,
            "fatal_error": f"No valid price quote available for {state.get('normalized_ticker', state['ticker'])}.",
            "workflow_status": "failed",
        }

    warnings: list[str] = []
    if not state.get("tech_summary", {}).get("latest"):
        warnings.append("Historical OHLCV series was empty; technical analysis will be limited.")
    if not state.get("financials_data"):
        warnings.append("Financial statements unavailable; fundamental analysis will note missing data.")

    return {
        "data_valid": True,
        "workflow_warnings": warnings,
    }


def _route_after_validation(state: ResearchGraphState) -> list[str] | str:
    if not state.get("data_valid"):
        return "finalize_failure"
    if state.get("sequential_agents"):
        # Sequential: local Ollama (single slot) or Groq (TPM rate-limit avoidance).
        return "run_fundamental_agent"
    # Parallel fan-out of Fundamental, Technical, and News agents
    return ["run_fundamental_agent", "run_technical_agent", "run_news_agent"]


def _route_after_fundamental(state: ResearchGraphState) -> str:
    if state.get("sequential_agents"):
        return "run_technical_agent"
    return "run_risk_agent"


def _route_after_technical(state: ResearchGraphState) -> str:
    if state.get("sequential_agents"):
        return "run_news_agent"
    return "run_risk_agent"


def run_fundamental_agent_node(state: ResearchGraphState) -> dict[str, Any]:
    symbol = state["normalized_ticker"]
    preflight = state.get("llm_connectivity")
    try:
        output, attempts = _with_retries(
            lambda: run_fundamental_analysis(
                symbol,
                state.get("quote_data", {}),
                state.get("financials_data", {}),
                preflight_status=preflight,
            ),
        )
        out_dict = output.model_dump()
        out_dict["retry_count"] = max(out_dict.get("retry_count", 0), attempts - 1)
        return {
            "agent_outputs": {"fundamental": out_dict},
            "retry_counts": {"fundamental_agent": out_dict["retry_count"]},
        }
    except Exception as exc:
        logger.exception("Fundamental agent failed for %s", symbol)
        return {
            "agent_outputs": {
                "fundamental": {
                    "agent_name": "Fundamental Analysis",
                    "status": "failed",
                    "execution_mode": "FAILED",
                    "llm_model": None,
                    "duration_ms": 0.0,
                    "retry_count": 1,
                    "schema_validation_status": "VALIDATION_FAILED",
                    "fallback_reason": str(exc),
                    "financial_metrics": {},
                    "observations": [],
                    "strengths": [],
                    "weaknesses": [],
                    "missing_data": ["Fundamental analysis execution failed"],
                    "explanation": str(exc),
                    "sources": [],
                }
            },
            "retry_counts": {"fundamental_agent": 1},
            "agent_errors": {"fundamental": str(exc)},
            "workflow_warnings": [f"Fundamental Analysis agent failed: {exc}"],
        }


def run_technical_agent_node(state: ResearchGraphState) -> dict[str, Any]:
    symbol = state["normalized_ticker"]
    preflight = state.get("llm_connectivity")
    try:
        if not state.get("tech_summary") or not state["tech_summary"].get("latest"):
            raise ValueError("Historical OHLCV data unavailable for technical indicator calculations.")
        output, attempts = _with_retries(
            lambda: run_technical_analysis(
                symbol,
                state.get("history_data", {}),
                state.get("tech_summary", {}),
                preflight_status=preflight,
            ),
        )
        out_dict = output.model_dump()
        out_dict["retry_count"] = max(out_dict.get("retry_count", 0), attempts - 1)
        return {
            "agent_outputs": {"technical": out_dict},
            "retry_counts": {"technical_agent": out_dict["retry_count"]},
        }
    except Exception as exc:
        logger.exception("Technical agent failed for %s", symbol)
        return {
            "agent_outputs": {
                "technical": {
                    "agent_name": "Technical Analysis",
                    "status": "failed",
                    "execution_mode": "FAILED",
                    "llm_model": None,
                    "duration_ms": 0.0,
                    "retry_count": 1,
                    "schema_validation_status": "VALIDATION_FAILED",
                    "fallback_reason": str(exc),
                    "indicator_values": {},
                    "trend_interpretation": "unavailable",
                    "detected_conditions": [],
                    "bullish_signals": [],
                    "bearish_signals": [],
                    "historical_observations": [],
                    "limitations": [str(exc)],
                    "explanation": str(exc),
                    "sources": [],
                }
            },
            "retry_counts": {"technical_agent": 1},
            "agent_errors": {"technical": str(exc)},
            "workflow_warnings": [f"Technical Analysis agent failed: {exc}"],
        }


def run_news_agent_node(state: ResearchGraphState) -> dict[str, Any]:
    symbol = state["normalized_ticker"]
    bundle = dict(state.get("news_bundle") or {})
    # Always propagate the company name from the quote into the bundle so the
    # news-agent relevance gate can build company-name tokens even when the
    # news-service bundle was collected before quote data was enriched.
    company_name_from_quote = (state.get("quote_data") or {}).get("company_name")
    if company_name_from_quote and not bundle.get("company_name"):
        bundle["company_name"] = company_name_from_quote
    extra_retry = 0
    extra_sources: list[dict[str, Any]] = []

    # If initial news retrieval failed, Supervisor allows one final retry inside the News Agent
    if bundle.get("retrieval_failed"):
        try:
            bundle = fetch_company_news(
                symbol,
                company_name=(state.get("quote_data") or {}).get("company_name"),
                market=state.get("market"),
            )
            extra_retry = 1
            seen_hashes: set[str] = set()
            for art in bundle.get("articles", []):
                art_hash = compute_content_hash(art)
                if art_hash in seen_hashes:
                    continue
                seen_hashes.add(art_hash)
                extra_sources.append(
                    {
                        "source_type": "announcement" if art.get("is_official_announcement") else "news",
                        "title": art["title"],
                        "source_url": art.get("url"),
                        "published_at": art.get("published_at"),
                        "retrieved_at": bundle.get("retrieved_at"),
                        "content_hash": art_hash,
                    }
                )
            for ann in bundle.get("announcements", []):
                ann_hash = compute_content_hash(ann)
                if ann_hash in seen_hashes:
                    continue
                seen_hashes.add(ann_hash)
                extra_sources.append(
                    {
                        "source_type": "announcement",
                        "title": ann["title"],
                        "source_url": ann.get("url"),
                        "published_at": ann.get("published_at"),
                        "retrieved_at": bundle.get("retrieved_at"),
                        "content_hash": ann_hash,
                    }
                )
        except Exception as retry_exc:
            extra_retry = 1
            bundle["error"] = str(retry_exc)

    try:
        output, attempts = _with_retries(
            lambda: run_news_analysis(symbol, bundle, preflight_status=state.get("llm_connectivity")),
        )
        out_dict = output.model_dump()
        out_dict["retry_count"] = max(out_dict.get("retry_count", 0), (attempts - 1) + extra_retry)
        res_payload: dict[str, Any] = {
            "agent_outputs": {"news": out_dict},
            "retry_counts": {"news_agent": out_dict["retry_count"]},
        }
        if extra_sources:
            res_payload["sources"] = extra_sources
        if output.status == "unavailable":
            res_payload["agent_errors"] = {
                "news": bundle.get("error") or "Permitted news sources unavailable."
            }
            res_payload["workflow_warnings"] = [
                f"News Analysis marked unavailable for {symbol}; no news fabricated."
            ]
        return res_payload
    except Exception as exc:
        logger.exception("News agent failed for %s", symbol)
        return {
            "agent_outputs": {
                "news": {
                    "agent_name": "News Analysis",
                    "status": "unavailable",
                    "execution_mode": "FAILED",
                    "llm_model": None,
                    "duration_ms": 0.0,
                    "retry_count": 1 + extra_retry,
                    "schema_validation_status": "VALIDATION_FAILED",
                    "fallback_reason": str(exc),
                    "overall_sentiment": "neutral",
                    "sentiment_score": 0,
                    "positive_news": [],
                    "negative_news": [],
                    "neutral_news": [],
                    "company_announcements": [],
                    "corporate_events": [],
                    "important_events": [],
                    "uncertain_information": [
                        f"News agent failed after retries: {exc}; no headlines fabricated."
                    ],
                    "sources": [],
                    "limitations": [str(exc)],
                    "explanation": f"News analysis unavailable ({exc}).",
                }
            },
            "retry_counts": {"news_agent": 1 + extra_retry},
            "agent_errors": {"news": str(exc)},
            "workflow_warnings": [f"News Analysis marked unavailable: {exc}"],
        }


def run_risk_agent_node(state: ResearchGraphState) -> dict[str, Any]:
    symbol = state["normalized_ticker"]
    outputs = state.get("agent_outputs", {})
    try:
        output, attempts = _with_retries(
            lambda: run_risk_analysis(
                symbol,
                state.get("quote_data", {}),
                outputs.get("fundamental", {}),
                outputs.get("technical", {}),
                outputs.get("news", {}),
                preflight_status=state.get("llm_connectivity"),
            ),
        )
        out_dict = output.model_dump()
        out_dict["retry_count"] = max(out_dict.get("retry_count", 0), attempts - 1)
        return {
            "agent_outputs": {"risk": out_dict},
            "retry_counts": {"risk_agent": out_dict["retry_count"]},
        }
    except Exception as exc:
        logger.exception("Risk agent failed for %s", symbol)
        return {
            "agent_outputs": {
                "risk": {
                    "agent_name": "Risk Analysis",
                    "status": "failed",
                    "execution_mode": "FAILED",
                    "llm_model": None,
                    "duration_ms": 0.0,
                    "retry_count": 1,
                    "schema_validation_status": "VALIDATION_FAILED",
                    "fallback_reason": str(exc),
                    "overall_risk": "medium",
                    "risk_score": 50,
                    "identified_risks": [],
                    "sector_risks": [],
                    "risk_factors": [],
                    "conflicting_evidence": [],
                    "missing_or_outdated_data": ["Risk agent execution failed."],
                    "alternative_scenarios": [],
                    "uncertainty_explanation": str(exc),
                    "limitations": [str(exc)],
                    "explanation": str(exc),
                }
            },
            "retry_counts": {"risk_agent": 1},
            "agent_errors": {"risk": str(exc)},
            "workflow_warnings": [f"Risk Analysis agent failed: {exc}"],
        }


def validate_agent_results_node(state: ResearchGraphState) -> dict[str, Any]:
    """Validate structured agent outputs against Pydantic schemas and record execution modes."""
    outputs = state.get("agent_outputs", {})
    schema_map = {
        "fundamental": FundamentalAgentOutput,
        "technical": TechnicalAgentOutput,
        "news": NewsAgentOutput,
        "risk": RiskAgentOutput,
    }

    incomplete_agents: list[str] = []
    validation_notes: list[str] = []
    updated_outputs: dict[str, dict[str, Any]] = {}
    completed_count = 0

    for key, schema_cls in schema_map.items():
        raw_out = outputs.get(key)
        if not raw_out:
            incomplete_agents.append(f"{key} (missing)")
            validation_notes.append(f"{key}: output missing from state.")
            continue
        try:
            validated = schema_cls.model_validate(raw_out)
            mode_label = validated.execution_mode
            reason = f" ({validated.fallback_reason})" if validated.fallback_reason else ""
            if validated.status == "completed":
                completed_count += 1
                validation_notes.append(
                    f"{validated.agent_name}: VALIDATED · status=completed · mode={mode_label}{reason}"
                )
            else:
                incomplete_agents.append(f"{key} ({validated.status})")
                validation_notes.append(
                    f"{validated.agent_name}: VALIDATED · status={validated.status} · mode={mode_label}{reason}"
                )
        except Exception as exc:
            incomplete_agents.append(f"{key} (schema_invalid)")
            validation_notes.append(f"{key}: VALIDATION_FAILED ({exc}).")
            bad = dict(raw_out)
            bad["schema_validation_status"] = "VALIDATION_FAILED"
            updated_outputs[key] = bad

    warnings: list[str] = []
    if completed_count == 0:
        status = "failed"
        warnings.append("All specialized agents failed; consolidated report cannot be generated.")
    elif incomplete_agents:
        warnings.append(
            f"Incomplete/unavailable agent outputs detected for: {', '.join(incomplete_agents)}."
        )
        status = "completed_with_warnings"
    else:
        status = "completed_with_warnings" if state.get("workflow_warnings") else "completed"

    result_payload: dict[str, Any] = {
        "workflow_status": status,
        "validation_notes": validation_notes,
        "workflow_warnings": warnings,
    }
    if updated_outputs:
        result_payload["agent_outputs"] = updated_outputs
    return result_payload


def _route_after_agent_validation(state: ResearchGraphState) -> str:
    if state.get("workflow_status") == "failed":
        return "finalize_failure"
    return "generate_consolidated_report"


# ---------------------------------------------------------------------------
# Report-quality helpers
# ---------------------------------------------------------------------------

_PROVIDER_UNAVAILABLE_MARKERS = (
    "unavailable", "not configured", "feed", "provider", "could not be retrieved",
    "retrieval failed", "outage", "no verifiable news",
)
_DATA_QUALITY_MARKERS = (
    "outdated", "days old", "stale", "timestamp", "duplicate", "invalid",
    "missing publication", "lag", "gap", "completeness note", "speculative",
    "lacked", "did not include", "excluded from",
)


def _classify_limitation(text: str) -> str:
    """Tag each limitation entry as missing data, provider unavailability, or data quality."""
    lower = str(text).lower()
    if any(marker in lower for marker in _PROVIDER_UNAVAILABLE_MARKERS):
        return "Provider unavailable"
    if any(marker in lower for marker in _DATA_QUALITY_MARKERS):
        return "Data quality"
    return "Missing data"


def _tag_limitations(entries: list[str]) -> list[str]:
    tagged: list[str] = []
    seen: set[str] = set()
    for entry in entries:
        cleaned = str(entry).strip()
        if not cleaned:
            continue
        tag = _classify_limitation(cleaned)
        line = f"[{tag}] {cleaned}"
        if line.lower() not in seen:
            seen.add(line.lower())
            tagged.append(line)
    return tagged


def _pct(ratio: float | None) -> str:
    return f"{ratio * 100:.2f}%" if ratio is not None else "Unavailable"


def _x(value: float | None) -> str:
    return f"{value:.2f}x" if value is not None else "Unavailable"


def _verified_metric_displays(
    fund_metrics: dict[str, Any],
    tech_indicators: dict[str, Any],
) -> dict[str, str]:
    """Unit-labelled display strings for ratio metrics so no surface shows a bare decimal."""
    displays: dict[str, str] = {
        "roe_display": _pct(fund_metrics.get("roe")),
        "profit_margin_display": _pct(fund_metrics.get("profit_margin")),
        "pe_ratio_display": _x(fund_metrics.get("pe_ratio")),
        "pb_ratio_display": _x(fund_metrics.get("pb_ratio")),
        "debt_to_equity_display": _x(fund_metrics.get("debt_to_equity")),
    }
    vol_trend = tech_indicators.get("volume_trend") or {}
    avg_vol = vol_trend.get("avg_volume_20d")
    if avg_vol is not None:
        displays["avg_volume_20d_display"] = f"{avg_vol:,.0f} shares"
    return displays


def _liquidity_line(
    tech_indicators: dict[str, Any],
    fund_metrics: dict[str, Any],
) -> str:
    """Liquidity wording shared verbatim by the risk agent output and the consolidated report."""
    vol_trend = tech_indicators.get("volume_trend") or {}
    avg_vol = vol_trend.get("avg_volume_20d")
    current_ratio = fund_metrics.get("current_ratio")
    if avg_vol is None:
        volume_phrase = "20-day average trading volume unavailable from the provider."
    elif avg_vol < 100_000:
        volume_phrase = f"Low 20-day average trading volume ({avg_vol:,.0f} shares)."
    else:
        volume_phrase = f"Adequate 20-day average trading volume ({avg_vol:,.0f} shares)."
    ratio_phrase = (
        f" Balance-sheet liquidity (current ratio): {_x(current_ratio)}."
        if current_ratio is not None
        else ""
    )
    return f"{volume_phrase}{ratio_phrase}"


def _validate_consolidated_narrative(parsed: Any, ctx: dict[str, Any]) -> None:
    """Reject supervisor narratives containing unsupported peer or valuation claims.

    Raises ValueError so the structured-LLM retry loop feeds the message back as
    validation feedback; deterministic fallback remains untouched.
    """
    from app.agents.fundamental_agent import (
        _extract_ticker_tokens,
        _has_raw_roe_decimal,
    )

    text = " ".join(
        str(getattr(parsed, field) or "")
        for field in ("executive_summary", "company_overview", "overall_research_conclusion")
    )

    if _has_raw_roe_decimal(text):
        raise ValueError(
            "ROE must be expressed as a labelled percentage (e.g. 'ROE is 142.26%'), never a bare decimal such as 1.42."
        )

    peers = set(ctx.get("peer_tickers") or [])
    unsupported = _extract_ticker_tokens(text, subject=ctx.get("ticker"), allowed=peers)
    if unsupported:
        raise ValueError(
            f"Unsupported peer comparison: narrative mentions ticker(s) {sorted(unsupported)} "
            "that were not present in the retrieved peer-comparison data."
        )

    if not ctx.get("has_pe") and not ctx.get("has_pb"):
        lowered = text.lower()
        valuation_claim_markers = (
            "undervalued", "overvalued", "attractive valuation", "trading at",
            "rich valuation", "discounted valuation",
        )
        if any(marker in lowered for marker in valuation_claim_markers):
            raise ValueError(
                "Unsupported valuation claim: P/E and P/B were both unavailable, so no valuation verdict may be issued."
            )


def generate_consolidated_report_node(state: ResearchGraphState) -> dict[str, Any]:
    """Synthesize verified multi-agent findings into the consolidated 13-section report."""
    symbol = state["normalized_ticker"]
    quote = state.get("quote_data", {})
    outputs = state.get("agent_outputs", {})
    fund = outputs.get("fundamental", {})
    tech = outputs.get("technical", {})
    news = outputs.get("news", {})
    risk = outputs.get("risk", {})

    company_name = quote.get("company_name") or symbol
    price = quote.get("current_price")
    currency = quote.get("currency") or ""
    exchange = quote.get("exchange") or state["market"]
    retrieved_ts = datetime.now(timezone.utc).isoformat()

    bullish_factors = list(
        dict.fromkeys(
            fund.get("strengths", [])
            + tech.get("bullish_signals", [])
            + [f"Positive news catalyst: {n['title']}" for n in news.get("positive_news", [])[:3]]
        )
    )
    bearish_factors = list(
        dict.fromkeys(
            fund.get("weaknesses", [])
            + tech.get("bearish_signals", [])
            + risk.get("identified_risks", [])
            + [f"Negative news item: {n['title']}" for n in news.get("negative_news", [])[:3]]
        )
    )
    conflicting = list(
        dict.fromkeys(
            risk.get("conflicting_evidence", [])
            + news.get("contradictory_news", [])
        )
    )
    missing_info = _tag_limitations(
        [
            *[f"Quote missing field: {f}" for f in quote.get("missing_fields", [])],
            *[f"Fundamental missing field: {f}" for f in fund.get("missing_data", [])],
            *tech.get("limitations", []),
            *news.get("limitations", []),
            *news.get("uncertain_information", []),
            *risk.get("missing_or_outdated_data", []),
            *state.get("workflow_warnings", []),
        ]
    )

    fund_metrics = fund.get("financial_metrics", {})
    tech_indicators = tech.get("indicator_values", {})
    vol_trend = tech_indicators.get("volume_trend") or {}
    avg_volume_20d = vol_trend.get("avg_volume_20d")

    verified_numerical = {
        "latest_price": price,
        "previous_close": quote.get("previous_close"),
        "price_change_percent": quote.get("price_change_percent"),
        "market_cap": quote.get("market_cap"),
        "currency": currency,
        "pe_ratio": fund_metrics.get("pe_ratio"),
        "pb_ratio": fund_metrics.get("pb_ratio"),
        "roe": fund_metrics.get("roe"),
        "profit_margin": fund_metrics.get("profit_margin"),
        "debt_to_equity": fund_metrics.get("debt_to_equity"),
        "rsi_14": tech_indicators.get("rsi_14"),
        "sma_20": tech_indicators.get("sma_20"),
        "sma_50": tech_indicators.get("sma_50"),
        "sma_200": tech_indicators.get("sma_200"),
        "historical_volatility_pct": tech_indicators.get("historical_volatility_pct"),
        "max_drawdown_pct": tech_indicators.get("max_drawdown_pct"),
        "avg_volume_20d": avg_volume_20d,
        "rule_based_risk_score": risk.get("risk_score"),
        "overall_risk": risk.get("overall_risk"),
        "news_sentiment_score": news.get("sentiment_score"),
    }
    # Unit-labelled display companions ensure every downstream surface (report JSON,
    # Markdown, PDF, frontend) can render ratios with explicit units.
    verified_numerical.update(_verified_metric_displays(fund_metrics, tech_indicators))

    historical_observations = list(
        dict.fromkeys(
            fund.get("observations", [])
            + tech.get("historical_observations", [])
        )
    )

    source_refs = [
        SourceReference(
            source_type=s.get("source_type", "market_data"),
            title=s.get("title", "Source"),
            source_url=s.get("source_url"),
            published_at=s.get("published_at"),
            retrieved_at=s.get("retrieved_at") or retrieved_ts,
            content_hash=s.get("content_hash") or compute_content_hash(s),
        ).model_dump()
        for s in state.get("sources", [])
    ]

    deterministic_exec_summary = (
        f"Multi-agent research on {company_name} ({symbol}, {exchange}) over period '{state['period']}': "
        f"Latest observed price is {f'{currency} {price:.2f}' if price is not None else 'Unavailable'} "
        f"(market timestamp: {quote.get('market_data_timestamp') or 'Unavailable'}). "
        f"Technical regime is '{tech.get('trend_interpretation', 'unavailable')}', "
        f"news sentiment is '{news.get('overall_sentiment', 'neutral')}', and "
        f"rule-based risk is '{risk.get('overall_risk', 'medium')}' (score {risk.get('risk_score', 'N/A')}/100)."
    )
    deterministic_overview = (
        f"{company_name} ({symbol}) trades on {exchange} ({state['market']} market)"
        + (f" in the {quote.get('sector')} / {quote.get('industry')} industry." if quote.get("sector") else ".")
        + (f" {quote.get('summary')}" if quote.get("summary") else "")
    )
    deterministic_conclusion = (
        f"Evidence summary: {len(bullish_factors)} bullish factor(s) and {len(bearish_factors)} bearish/risk factor(s) "
        f"were identified across fundamental, technical, news, and risk agents. "
        f"Investors should weigh conflicting signals and missing data independently before making decisions."
    )

    ai_interpretations = [
        f"Fundamental view ({fund.get('execution_mode', 'DETERMINISTIC_FALLBACK')}): {fund.get('explanation', '')}",
        f"Technical view ({tech.get('execution_mode', 'DETERMINISTIC_FALLBACK')}): {tech.get('explanation', '')}",
        f"News sentiment view ({news.get('execution_mode', 'DETERMINISTIC_FALLBACK')}): {news.get('explanation', '')}",
        f"Risk assessment ({risk.get('execution_mode', 'DETERMINISTIC_FALLBACK')}): {risk.get('explanation', '')}",
    ]
    unverified_assumptions = [
        "Past historical volatility, drawdowns, and moving-average trends are assumed non-stationary and may change abruptly.",
        "Market prices and financial statements from third-party feeds may reflect reporting lags or delayed updates.",
    ]

    generation_mode = "deterministic_fallback"
    # Grounding context for narrative validation: only retrieved peers may be
    # referenced, and valuation verdicts require at least one retrieved multiple.
    peer_tickers = [
        str(p.get("ticker"))
        for p in (fund_metrics.get("peer_comparison") or [])
        if p.get("ticker")
    ]
    narrative_ctx = {
        "ticker": symbol,
        "peer_tickers": peer_tickers,
        "has_pe": verified_numerical.get("pe_ratio") is not None,
        "has_pb": verified_numerical.get("pb_ratio") is not None,
        "has_roe": verified_numerical.get("roe") is not None,
    }
    if llm_client.get_settings().is_local_ollama:
        report_payload = {
            "ticker": symbol,
            "company_name": company_name,
            "verified_numerical_data": verified_numerical,
            "bullish_factors": bullish_factors[:4],
            "bearish_factors": bearish_factors[:4],
            "conflicting_evidence": conflicting[:3],
            "missing_information": missing_info[:3],
        }
    else:
        report_payload = {
            "ticker": symbol,
            "company_name": company_name,
            "verified_numerical_data": verified_numerical,
            "bullish_factors": bullish_factors,
            "bearish_factors": bearish_factors,
            "conflicting_evidence": conflicting,
            "missing_information": missing_info,
        }

    llm_res = invoke_structured_llm(
        _ConsolidatedNarrative,
        (
            "You are the Lead Research Supervisor. Synthesize the 4 specialized agent reports "
            "into a concise objective executive summary, company overview, and balanced conclusion. "
            "Do NOT issue buy/sell recommendations or price targets. Do NOT invent figures. "
            "Express ratio metrics with explicit units (ROE and margins as percentages such as "
            "'ROE is 142.26%', multiples as '38.24x'), reference ONLY the peer tickers supplied in "
            "verified_numerical_data/peer data, and avoid valuation verdicts when P/E and P/B are unavailable."
        ),
        report_payload,
        validator_fn=lambda p: _validate_consolidated_narrative(p, narrative_ctx),
        preflight_status=state.get("llm_connectivity"),
    )
    if llm_res.mode == "REAL_LLM" and isinstance(llm_res.data, _ConsolidatedNarrative) and llm_res.data.executive_summary:
        llm_synthesis = llm_res.data
        generation_mode = "llm"
        exec_summary = llm_synthesis.executive_summary
        company_overview = llm_synthesis.company_overview or deterministic_overview
        conclusion = llm_synthesis.overall_research_conclusion or deterministic_conclusion
        if llm_synthesis.ai_generated_interpretations:
            ai_interpretations = llm_synthesis.ai_generated_interpretations
        if llm_synthesis.unverified_assumptions:
            unverified_assumptions = llm_synthesis.unverified_assumptions
    else:
        exec_summary = deterministic_exec_summary
        company_overview = deterministic_overview
        conclusion = deterministic_conclusion

    corporate_events = news.get("corporate_events", [])
    news_narrative = news.get("explanation", "News analysis unavailable.")
    if corporate_events:
        top_event = corporate_events[0]
        news_narrative = (
            f"{news_narrative} Key corporate event ({top_event.get('event_type', 'event')}): "
            f"{top_event.get('title')} [{top_event.get('source')}]. "
            f"{top_event.get('investor_relevance', '')}"
        ).strip()

    # Liquidity wording mirrors the Risk agent's liquidity factor verbatim so the
    # consolidated report and the risk assessment can never disagree.
    risk_assessment_text = (risk.get("explanation") or "Risk assessment unavailable.").strip()
    liquidity = _liquidity_line(tech_indicators, fund_metrics)
    if liquidity:
        risk_assessment_text = f"{risk_assessment_text}\n\nLiquidity: {liquidity}"

    agent_execution_modes = {
        key: {
            "agent_name": val.get("agent_name", key),
            "status": val.get("status", "unknown"),
            "execution_mode": val.get("execution_mode", "DETERMINISTIC_FALLBACK"),
            "llm_model": val.get("llm_model"),
            "duration_ms": val.get("duration_ms", 0.0),
            "retry_count": val.get("retry_count", 0),
            "schema_validation_status": val.get("schema_validation_status", "VALIDATED"),
            "fallback_reason": val.get("fallback_reason"),
        }
        for key, val in outputs.items()
    }

    real_llm_count = sum(
        1 for meta in agent_execution_modes.values() if meta.get("execution_mode") == "REAL_LLM"
    )
    llm_conn = state.get("llm_connectivity") or {}
    err_cat = llm_conn.get("error_category")
    if agent_execution_modes and real_llm_count == len(agent_execution_modes):
        overall_llm_status = "ALL AGENTS USING REAL LLM"
    elif real_llm_count > 0:
        overall_llm_status = "PARTIAL FALLBACK"
    elif llm_conn.get("configured") is False and err_cat == "placeholder_api_key":
        overall_llm_status = "INVALID / PLACEHOLDER API KEY"
    elif not llm_conn or (llm_conn.get("configured") is False and err_cat in (None, "missing_api_key")):
        overall_llm_status = "DETERMINISTIC FALLBACK (LLM NOT CONFIGURED)"
    elif llm_conn.get("configured") and not llm_conn.get("reachable"):
        overall_llm_status = "API CONNECTION FAILED"
    else:
        overall_llm_status = "DETERMINISTIC FALLBACK (LLM ERRORS)"

    supervisor_summary = {
        "execution_plan": state.get("execution_plan", []),
        "task_assignments": state.get("task_assignments", {}),
        "retry_counts": state.get("retry_counts", {}),
        "validation_notes": state.get("validation_notes", []),
        "llm_connectivity": state.get("llm_connectivity", {}),
        "overall_llm_status": overall_llm_status,
        "agent_statuses": {
            k: v.get("status", "unknown") for k, v in outputs.items()
        },
        "agent_execution_modes": agent_execution_modes,
    }

    report = ConsolidatedReportContent(
        ticker=symbol,
        market=state["market"],
        company_name=company_name,
        requested_period=state["period"],
        executive_summary=exec_summary,
        company_overview=company_overview,
        fundamental_analysis=fund.get("explanation", "Fundamental analysis unavailable."),
        technical_analysis=tech.get("explanation", "Technical analysis unavailable."),
        news_and_sentiment_analysis=news_narrative,
        risk_assessment=risk_assessment_text,
        conflicting_evidence=conflicting,
        bullish_factors=bullish_factors,
        bearish_factors=bearish_factors,
        missing_information=missing_info,
        data_source_references=source_refs,
        research_timestamp=retrieved_ts,
        overall_research_conclusion=conclusion,
        verified_numerical_data=verified_numerical,
        historical_observations=historical_observations,
        ai_generated_interpretations=ai_interpretations,
        unverified_assumptions=unverified_assumptions,
        supervisor_summary=supervisor_summary,
        agent_execution_modes=agent_execution_modes,
        generation_mode=generation_mode,
        disclaimer=DISCLAIMER_TEXT,
    )
    return {"report": report.model_dump()}


def finalize_failure_node(state: ResearchGraphState) -> dict[str, Any]:
    """Handle early termination when stock data cannot be collected or validated."""
    return {
        "workflow_status": "failed",
        "report": None,
    }


def build_research_graph():
    """Construct and compile the LangGraph multi-agent supervisor workflow."""
    builder = StateGraph(ResearchGraphState)

    builder.add_node("plan_research", plan_research_node)
    builder.add_node("collect_stock_data", collect_stock_data_node)
    builder.add_node("validate_data", validate_data_node)
    builder.add_node("run_fundamental_agent", run_fundamental_agent_node)
    builder.add_node("run_technical_agent", run_technical_agent_node)
    builder.add_node("run_news_agent", run_news_agent_node)
    builder.add_node("run_risk_agent", run_risk_agent_node)
    builder.add_node("validate_agent_results", validate_agent_results_node)
    builder.add_node("generate_consolidated_report", generate_consolidated_report_node)
    builder.add_node("finalize_failure", finalize_failure_node)

    builder.add_edge(START, "plan_research")
    builder.add_edge("plan_research", "collect_stock_data")
    builder.add_edge("collect_stock_data", "validate_data")
    builder.add_conditional_edges(
        "validate_data",
        _route_after_validation,
        {
            "finalize_failure": "finalize_failure",
            "run_fundamental_agent": "run_fundamental_agent",
            "run_technical_agent": "run_technical_agent",
            "run_news_agent": "run_news_agent",
        },
    )

    # Converge specialized agents into Risk Agent (sequentially for local Ollama, parallel otherwise)
    builder.add_conditional_edges(
        "run_fundamental_agent",
        _route_after_fundamental,
        {
            "run_technical_agent": "run_technical_agent",
            "run_risk_agent": "run_risk_agent",
        },
    )
    builder.add_conditional_edges(
        "run_technical_agent",
        _route_after_technical,
        {
            "run_news_agent": "run_news_agent",
            "run_risk_agent": "run_risk_agent",
        },
    )
    builder.add_edge("run_news_agent", "run_risk_agent")
    builder.add_edge("run_risk_agent", "validate_agent_results")
    builder.add_conditional_edges(
        "validate_agent_results",
        _route_after_agent_validation,
        {
            "generate_consolidated_report": "generate_consolidated_report",
            "finalize_failure": "finalize_failure",
        },
    )
    builder.add_edge("generate_consolidated_report", END)
    builder.add_edge("finalize_failure", END)

    return builder.compile()


research_graph = build_research_graph()


def execute_research_workflow(
    ticker: str,
    market: str = "US",
    period: str = "1y",
) -> dict[str, Any]:
    """Execute the compiled LangGraph supervisor workflow synchronously."""
    initial_state: ResearchGraphState = {
        "ticker": ticker,
        "normalized_ticker": ticker.strip().upper(),
        "market": market.upper(),
        "period": period,
        "quote_data": {},
        "history_data": {},
        "tech_summary": {},
        "financials_data": {},
        "news_bundle": {},
        "data_valid": False,
        "fatal_error": None,
        "workflow_status": "running",
        "llm_connectivity": {},
        "sequential_agents": False,
        "execution_plan": [],
        "task_assignments": {},
        "retry_counts": {},
        "validation_notes": [],
        "workflow_warnings": [],
        "agent_outputs": {},
        "agent_errors": {},
        "sources": [],
        "report": None,
    }
    started_at = time.perf_counter()
    final_state = research_graph.invoke(initial_state)
    elapsed_seconds = time.perf_counter() - started_at

    if final_state.get("report"):
        eval_metrics = compute_evaluation_metrics(
            agent_outputs=final_state.get("agent_outputs", {}),
            report_content=final_state["report"],
            sources=final_state.get("sources", []),
            retry_counts=final_state.get("retry_counts", {}),
            workflow_warnings=final_state.get("workflow_warnings", []),
            response_time_seconds=elapsed_seconds,
        )
        final_state["report"]["evaluation_metrics"] = eval_metrics

    return final_state
