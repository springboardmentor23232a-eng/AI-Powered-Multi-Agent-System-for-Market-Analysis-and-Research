import logging
import math
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from typing import Any, Callable, TypedDict

from langgraph.graph import END, START, StateGraph

from app.services.risk_analysis import RiskAnalysisService

logger = logging.getLogger(__name__)

VALID_MARKETS = {"NSE", "BSE", "NASDAQ", "NYSE"}
VALID_AGENTS = ("fundamental", "technical", "news", "risk")
INDEPENDENT_AGENTS = ("fundamental", "technical", "news")
MIN_RISK_PREREQUISITES = 2


class OutputValidationError(ValueError):
    """Raised internally when an agent produces structurally invalid or inconsistent output."""


class SupervisorState(TypedDict, total=False):
    research_session_id: str
    user_id: str
    stock_symbol: str
    company_name: str
    exchange: str
    research_request: dict[str, Any]
    selected_agents: list[str]
    execution_plan: list[str]
    current_batch: list[str]
    batch_results: dict[str, Any]
    batch_errors: dict[str, dict[str, Any]]
    market_context: dict[str, Any]
    agent_statuses: dict[str, str]
    agent_results: dict[str, Any]
    agent_errors: dict[str, str]
    agent_timestamps: dict[str, dict[str, str | None]]
    retry_counts: dict[str, int]
    retry_candidates: list[str]
    permanent_failures: dict[str, bool]
    validation_results: dict[str, dict[str, Any]]
    request_valid: bool
    request_error: str | None
    missing_information: list[dict[str, Any]]
    conflict_findings: dict[str, Any]
    final_report: dict[str, Any] | None
    final_report_status: str
    final_report_error: str | None
    execution_log: list[dict[str, Any]]
    max_retries: int
    simulate_final_report_error: bool


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _clean_ticker_base(symbol: str | None) -> str:
    return str(symbol or "").strip().upper().replace(".NS", "").replace(".BO", "")


def _is_finite_num(val: Any) -> bool:
    if val is None or isinstance(val, bool):
        return False
    try:
        num = float(val)
        return not (math.isnan(num) or math.isinf(num))
    except (TypeError, ValueError):
        return False


def _is_permanent_error(exc: Exception) -> bool:
    """Return True when retrying cannot resolve the underlying error."""
    if isinstance(exc, (OutputValidationError, ValueError, LookupError, TypeError, KeyError)):
        return True
    msg = str(exc).lower()
    permanent_phrases = (
        "not found",
        "empty",
        "unsupported",
        "mismatch",
        "invalid ticker",
        "listed on",
        "could not be resolved",
        "validation failed",
        "must be",
    )
    return any(p in msg for p in permanent_phrases)


def validate_agent_output(agent_type: str, result: Any, expected_ticker: str, expected_market: str) -> dict[str, Any]:
    """Verify structure, required fields, symbol consistency, numeric validity, and timestamps."""
    issues: list[str] = []
    if not isinstance(result, dict) or not result:
        return {"valid": False, "issues": [f"{agent_type} returned empty or non-dictionary output."]}

    if result.get("error"):
        return {"valid": False, "issues": [f"{agent_type} reported error: {result.get('error')}"]}
    if result.get("status") == "failed":
        return {"valid": False, "issues": [f"{agent_type} output indicates failed execution status."]}

    meta = result.get("meta")
    if not isinstance(meta, dict):
        meta = {}

    exp_clean = _clean_ticker_base(expected_ticker)
    out_ticker = (
        meta.get("ticker")
        or (result.get("company_overview") or {}).get("ticker")
    )
    if out_ticker is not None and _clean_ticker_base(out_ticker) != exp_clean:
        issues.append(f"Ticker mismatch: expected '{exp_clean}', received '{out_ticker}'.")

    if agent_type == "fundamental":
        if not isinstance(result.get("company_overview"), dict):
            issues.append("Missing 'company_overview' section.")
        assess = result.get("overall_fundamental_assessment")
        if not isinstance(assess, dict) or not (assess.get("verdict") or assess.get("synopsis")):
            issues.append("Missing 'overall_fundamental_assessment' summary/verdict.")
        ml_sec = result.get("ml_financial_health_classification")
        if isinstance(ml_sec, dict) and ml_sec.get("status") == "error":
            issues.append(f"Fundamental ML execution error: {ml_sec.get('message')}")
        prof = (result.get("profitability_analysis") or {}).get("latest_metrics") or {}
        for k in ("net_profit_margin_percent", "roe_percent", "roa_percent"):
            if prof.get(k) is not None and not _is_finite_num(prof.get(k)):
                issues.append(f"Non-finite profitability metric '{k}'.")

    elif agent_type == "technical":
        sig = result.get("technical_signals")
        if not isinstance(sig, dict) or not sig.get("overall_trend"):
            issues.append("Missing 'technical_signals.overall_trend'.")
        if not isinstance(result.get("volatility"), dict):
            issues.append("Missing 'volatility' block.")
        latest_px = meta.get("latest_actual_price")
        if latest_px is not None and (not _is_finite_num(latest_px) or float(latest_px) <= 0):
            issues.append(f"Invalid latest_actual_price '{latest_px}'.")

    elif agent_type == "news":
        ov = result.get("sentiment_overview")
        if not isinstance(ov, dict) or not ov.get("overall_sentiment"):
            issues.append("Missing 'sentiment_overview.overall_sentiment'.")
        else:
            net_s = ov.get("net_sentiment_score")
            if net_s is not None and (not _is_finite_num(net_s) or not (-1.0 <= float(net_s) <= 1.0)):
                issues.append(f"Out-of-range net_sentiment_score '{net_s}'.")
        if not isinstance(result.get("official_announcements"), list) or not isinstance(result.get("news_articles"), list):
            issues.append("Missing 'official_announcements' or 'news_articles' lists.")

    elif agent_type == "risk":
        ov = result.get("overall_risk_assessment")
        allowed_cats = {"Low Risk", "Moderate Risk", "High Risk", "Insufficient Data"}
        if not isinstance(ov, dict) or ov.get("category") not in allowed_cats:
            issues.append("Missing or invalid 'overall_risk_assessment.category'.")
        elif ov.get("normalized_risk_score") is not None:
            sc = ov["normalized_risk_score"]
            if not _is_finite_num(sc) or not (0.0 <= float(sc) <= 100.0):
                issues.append(f"Invalid normalized_risk_score '{sc}'.")
        if not isinstance(result.get("historical_volatility"), dict) or not isinstance(result.get("maximum_drawdown"), dict):
            issues.append("Missing quantitative risk sections ('historical_volatility' / 'maximum_drawdown').")
        if not isinstance(result.get("missing_or_outdated_info"), dict):
            issues.append("Missing 'missing_or_outdated_info' audit block.")

    return {"valid": len(issues) == 0, "issues": issues}


def _summarize_agent_for_final_report(agent_type: str, result: dict[str, Any]) -> dict[str, Any]:
    """Extract concise verified summary fields for the consolidated final report without duplicating giant arrays."""
    meta = result.get("meta") or {}
    if agent_type == "fundamental":
        ov = result.get("overall_fundamental_assessment") or {}
        prof = (result.get("profitability_analysis") or {}).get("latest_metrics") or {}
        stab = (result.get("debt_and_financial_stability") or {}).get("latest_metrics") or {}
        return {
            "status": "completed",
            "verdict": ov.get("verdict"),
            "financial_health_status": ov.get("financial_health_status"),
            "synopsis": ov.get("synopsis"),
            "reporting_basis": meta.get("reporting_basis"),
            "latest_financial_year": meta.get("latest_financial_year"),
            "generated_at": meta.get("generated_at"),
            "key_metrics": {
                "net_profit_margin_percent": prof.get("net_profit_margin_percent"),
                "roe_percent": prof.get("roe_percent"),
                "debt_to_equity_ratio": stab.get("debt_to_equity_ratio"),
                "current_ratio": stab.get("current_ratio"),
                "operating_cash_flow": stab.get("operating_cash_flow"),
            },
            "key_risks_and_weaknesses": list(ov.get("key_risks_and_weaknesses") or [])[:5],
        }
    if agent_type == "technical":
        sig = result.get("technical_signals") or {}
        fc = result.get("forecast") or {}
        vol = result.get("volatility") or {}
        return {
            "status": "completed",
            "overall_trend": sig.get("overall_trend"),
            "trend_direction": sig.get("trend_direction"),
            "rsi_condition": sig.get("rsi_condition"),
            "latest_actual_price": meta.get("latest_actual_price"),
            "latest_trading_date": meta.get("latest_trading_date"),
            "currency": meta.get("currency"),
            "annualized_volatility": vol.get("latest_annualized_volatility"),
            "forecast_status": fc.get("status"),
            "forecast_horizon": fc.get("horizon"),
            "forecast_outlook": fc.get("forecast_outlook"),
            "expected_direction": fc.get("expected_direction"),
            "summary": (sig.get("plain_language") or {}).get("summary") or sig.get("explanation"),
            "retrieved_at": meta.get("retrieval_timestamp"),
        }
    if agent_type == "news":
        ov = result.get("sentiment_overview") or {}
        return {
            "status": "completed",
            "overall_sentiment": ov.get("overall_sentiment"),
            "net_sentiment_score": ov.get("net_sentiment_score"),
            "total_items_analyzed": ov.get("total_items_analyzed"),
            "official_announcement_count": ov.get("official_announcement_count"),
            "news_count": ov.get("news_count"),
            "lookback_days": meta.get("lookback_days"),
            "corporate_business_sentiment": ov.get("corporate_business_sentiment"),
            "market_investor_sentiment": ov.get("market_investor_sentiment"),
            "executive_summary": ov.get("executive_summary"),
            "retrieved_at": meta.get("retrieved_at"),
        }
    if agent_type == "risk":
        ov = result.get("overall_risk_assessment") or {}
        hv = result.get("historical_volatility") or {}
        mdd = result.get("maximum_drawdown") or {}
        return {
            "status": "completed",
            "category": ov.get("category"),
            "normalized_risk_score": ov.get("normalized_risk_score"),
            "data_completeness_percent": ov.get("data_completeness_percent"),
            "annualized_volatility_percent": hv.get("annualized_volatility_percent"),
            "volatility_classification": hv.get("classification"),
            "maximum_drawdown_percent": mdd.get("maximum_drawdown_percent"),
            "peak_date": mdd.get("peak_date"),
            "trough_date": mdd.get("trough_date"),
            "financial_risk_count": len((result.get("financial_risks") or {}).get("risks") or []),
            "sector_risk_count": len((result.get("sector_and_business_risks") or {}).get("risks") or []),
            "reasons": list(ov.get("reasons") or [])[:5],
            "generated_at": meta.get("generated_at"),
        }
    return {"status": "completed"}


class SupervisorGraphService:
    """Deterministic LangGraph StateGraph orchestrating EquityLens Modules 2–6 agents."""

    def __init__(
        self,
        agent_runners: dict[str, Callable[[SupervisorState], dict[str, Any]]] | None = None,
        market_validator: Callable[[str, str], dict[str, Any]] | None = None,
        status_callback: Callable[[str, str, dict[str, Any]], None] | None = None,
        trace_callback: Callable[[SupervisorState], None] | None = None,
        max_parallel_workers: int = 3,
    ):
        self.agent_runners = agent_runners or {}
        self.market_validator = market_validator
        self.status_callback = status_callback
        self.trace_callback = trace_callback
        self.max_parallel_workers = max(1, max_parallel_workers)
        self.graph = self._compile_graph()

    def _append_log(self, state: SupervisorState, node: str, detail: str) -> list[dict[str, Any]]:
        logs = list(state.get("execution_log") or [])
        logs.append({
            "node": node,
            "timestamp": _now_iso(),
            "detail": detail,
        })
        return logs

    def _emit_status(self, agent_type: str, status: str, payload: dict[str, Any]) -> None:
        if self.status_callback:
            try:
                self.status_callback(agent_type, status, payload)
            except Exception as exc:
                logger.warning("Supervisor status_callback error for %s (%s): %s", agent_type, status, exc)

    # ------------------------------------------------------------------
    # Node 1: Request Validation
    # ------------------------------------------------------------------
    def node_request_validation(self, state: SupervisorState) -> dict[str, Any]:
        session_id = str(state.get("research_session_id") or "").strip()
        user_id = str(state.get("user_id") or "").strip()
        symbol = str(state.get("stock_symbol") or "").strip().upper()
        exchange = str(state.get("exchange") or "").strip().upper()
        selected = list(state.get("selected_agents") or [])

        errors: list[str] = []
        if not session_id:
            errors.append("Missing research_session_id.")
        if not user_id:
            errors.append("Missing authorized user_id context.")
        if not symbol:
            errors.append("Stock symbol cannot be empty.")
        if exchange not in VALID_MARKETS:
            errors.append(f"Unsupported exchange '{exchange}'. Allowed: {sorted(VALID_MARKETS)}.")

        deduped_selected: list[str] = []
        invalid_agents: list[str] = []
        for ag in selected:
            if ag not in VALID_AGENTS:
                invalid_agents.append(str(ag))
            elif ag not in deduped_selected:
                deduped_selected.append(ag)

        if invalid_agents:
            errors.append(f"Unsupported agent type(s): {', '.join(invalid_agents)}.")
        if not deduped_selected:
            errors.append("At least one research agent must be selected.")

        market_ctx = dict(state.get("market_context") or {})
        if not errors and self.market_validator is not None:
            try:
                m_info = self.market_validator(symbol, exchange)
                if isinstance(m_info, dict):
                    market_ctx.update(m_info)
            except Exception as exc:
                errors.append(f"Stock validation failed for {symbol} ({exchange}): {exc}")

        if errors:
            err_msg = " ".join(errors)
            logs = self._append_log(state, "request_validation", f"Rejected: {err_msg}")
            return {
                "request_valid": False,
                "request_error": err_msg,
                "final_report_status": "validation_failed",
                "final_report_error": err_msg,
                "execution_log": logs,
            }

        # Initialize maps preserving any pre-existing valid completed reports supplied by session
        statuses = dict(state.get("agent_statuses") or {})
        retry_counts = dict(state.get("retry_counts") or {})
        permanent = dict(state.get("permanent_failures") or {})
        timestamps = dict(state.get("agent_timestamps") or {})

        for ag in VALID_AGENTS:
            if ag in deduped_selected:
                statuses.setdefault(ag, "pending")
                retry_counts.setdefault(ag, 0)
                permanent.setdefault(ag, False)
                timestamps.setdefault(ag, {"started_at": None, "completed_at": None})
            else:
                statuses[ag] = "not_requested"

        logs = self._append_log(
            state,
            "request_validation",
            f"Validated session {session_id} for {symbol} ({exchange}); selected={deduped_selected}.",
        )
        return {
            "stock_symbol": symbol,
            "exchange": exchange,
            "selected_agents": deduped_selected,
            "market_context": market_ctx,
            "agent_statuses": statuses,
            "retry_counts": retry_counts,
            "permanent_failures": permanent,
            "agent_timestamps": timestamps,
            "request_valid": True,
            "request_error": None,
            "execution_log": logs,
        }

    # ------------------------------------------------------------------
    # Node 2: Research Planner
    # ------------------------------------------------------------------
    def node_research_planner(self, state: SupervisorState) -> dict[str, Any]:
        selected = list(state.get("selected_agents") or [])
        statuses = dict(state.get("agent_statuses") or {})
        results = dict(state.get("agent_results") or {})
        errors = dict(state.get("agent_errors") or {})
        missing = list(state.get("missing_information") or [])
        force_rerun = bool((state.get("research_request") or {}).get("force_rerun", False))
        raw_targets = (state.get("research_request") or {}).get("target_agents")
        allowed_targets = set(raw_targets) if raw_targets else None

        reused: list[str] = []
        pending_indep: list[str] = []
        pending_risk = False

        for ag in selected:
            if ag in INDEPENDENT_AGENTS:
                has_valid_existing = (
                    not force_rerun
                    and statuses.get(ag) == "completed"
                    and isinstance(results.get(ag), dict)
                    and validate_agent_output(ag, results[ag], state["stock_symbol"], state["exchange"])["valid"]
                )
                if has_valid_existing:
                    reused.append(ag)
                elif allowed_targets is not None and ag not in allowed_targets:
                    continue
                elif statuses.get(ag) in {"pending", "running"}:
                    pending_indep.append(ag)
                elif force_rerun:
                    statuses[ag] = "pending"
                    pending_indep.append(ag)
            elif ag == "risk":
                has_valid_risk = (
                    not force_rerun
                    and statuses.get("risk") == "completed"
                    and isinstance(results.get("risk"), dict)
                    and validate_agent_output("risk", results["risk"], state["stock_symbol"], state["exchange"])["valid"]
                )
                if has_valid_risk:
                    reused.append("risk")
                elif allowed_targets is not None and "risk" not in allowed_targets:
                    continue
                elif statuses.get("risk") in {"pending", "running"} or force_rerun:
                    statuses["risk"] = "pending"
                    pending_risk = True

        # Build human-readable ordered plan
        plan: list[str] = [a for a in INDEPENDENT_AGENTS if a in selected]
        if "risk" in selected:
            plan.append("risk")

        current_batch: list[str] = []
        if pending_indep:
            current_batch = pending_indep
            detail = f"Planned independent batch={current_batch}; reused={reused}."
        elif pending_risk:
            # Verify Risk Analysis prerequisites (>= 2 valid completed analytical agents)
            valid_prereqs = [
                ag for ag in INDEPENDENT_AGENTS
                if statuses.get(ag) == "completed" and isinstance(results.get(ag), dict)
            ]
            if len(valid_prereqs) >= MIN_RISK_PREREQUISITES:
                current_batch = ["risk"]
                detail = f"Prerequisites satisfied ({valid_prereqs}); scheduled Risk Analysis."
            else:
                statuses["risk"] = "unavailable"
                req_err = (
                    f"Risk Analysis could not execute because prerequisite agent reports are unavailable "
                    f"({len(valid_prereqs)}/{MIN_RISK_PREREQUISITES} completed: {valid_prereqs or 'none'})."
                )
                errors["risk"] = req_err
                missing.append({
                    "agent": "risk",
                    "status": "unavailable",
                    "reason": req_err,
                })
                self._emit_status("risk", "unavailable", {"error_message": req_err})
                detail = f"Marked risk unavailable due to missing prerequisites ({len(valid_prereqs)}/{MIN_RISK_PREREQUISITES})."
        else:
            detail = f"All requested agents already resolved; reused={reused}."

        logs = self._append_log(state, "research_planner", detail)
        return {
            "execution_plan": plan,
            "current_batch": current_batch,
            "agent_statuses": statuses,
            "agent_errors": errors,
            "missing_information": missing,
            "execution_log": logs,
        }

    # ------------------------------------------------------------------
    # Node 3: Agent Dispatcher
    # ------------------------------------------------------------------
    def node_agent_dispatcher(self, state: SupervisorState) -> dict[str, Any]:
        batch = list(state.get("current_batch") or [])
        statuses = dict(state.get("agent_statuses") or {})
        timestamps = {k: dict(v) for k, v in (state.get("agent_timestamps") or {}).items()}
        batch_results: dict[str, Any] = {}
        batch_errors: dict[str, dict[str, Any]] = {}

        if not batch:
            return {
                "batch_results": batch_results,
                "batch_errors": batch_errors,
                "execution_log": self._append_log(state, "agent_dispatcher", "No agents in batch."),
            }

        # Mark batch running before executing
        for ag in batch:
            started_iso = (timestamps.get(ag) or {}).get("started_at") or _now_iso()
            timestamps[ag] = {"started_at": started_iso, "completed_at": None}
            statuses[ag] = "running"
            self._emit_status(ag, "running", {"started_at": started_iso})

        # Pass shallow immutable snapshot of state to workers
        snapshot: SupervisorState = {**state, "agent_statuses": dict(statuses)}

        def _invoke_one(ag: str) -> tuple[str, Any, dict[str, Any] | None, str]:
            runner = self.agent_runners.get(ag)
            if runner is None:
                err = RuntimeError(f"No runner registered for agent '{ag}'.")
                return ag, None, {"message": str(err), "permanent": True, "type": "ConfigurationError"}, _now_iso()
            try:
                out = runner(snapshot)
                return ag, out, None, _now_iso()
            except Exception as exc:
                return (
                    ag,
                    None,
                    {
                        "message": str(exc),
                        "permanent": _is_permanent_error(exc),
                        "type": type(exc).__name__,
                    },
                    _now_iso(),
                )

        if len(batch) > 1 and self.max_parallel_workers > 1:
            with ThreadPoolExecutor(max_workers=min(len(batch), self.max_parallel_workers)) as pool:
                futures = [pool.submit(_invoke_one, ag) for ag in batch]
                for fut in as_completed(futures):
                    ag, out, err_info, done_iso = fut.result()
                    timestamps[ag]["completed_at"] = done_iso
                    if err_info is not None:
                        batch_errors[ag] = err_info
                    else:
                        batch_results[ag] = out
        else:
            for ag in batch:
                ag_out, out, err_info, done_iso = _invoke_one(ag)
                timestamps[ag_out]["completed_at"] = done_iso
                if err_info is not None:
                    batch_errors[ag_out] = err_info
                else:
                    batch_results[ag_out] = out

        logs = self._append_log(
            state,
            "agent_dispatcher",
            f"Dispatched {batch}; succeeded={list(batch_results.keys())}, raised={list(batch_errors.keys())}.",
        )
        return {
            "agent_statuses": statuses,
            "agent_timestamps": timestamps,
            "batch_results": batch_results,
            "batch_errors": batch_errors,
            "execution_log": logs,
        }

    # ------------------------------------------------------------------
    # Node 4: Result Collector
    # ------------------------------------------------------------------
    def node_result_collector(self, state: SupervisorState) -> dict[str, Any]:
        batch_results = dict(state.get("batch_results") or {})
        batch_errors = dict(state.get("batch_errors") or {})
        results = dict(state.get("agent_results") or {})
        errors = dict(state.get("agent_errors") or {})
        permanent = dict(state.get("permanent_failures") or {})

        for ag, payload in batch_results.items():
            results[ag] = payload
            errors.pop(ag, None)

        for ag, err_info in batch_errors.items():
            errors[ag] = str(err_info.get("message") or f"{ag.title()} agent failed.")
            permanent[ag] = bool(err_info.get("permanent", False))

        logs = self._append_log(
            state,
            "result_collector",
            f"Collected {len(batch_results)} result(s) and {len(batch_errors)} error(s) for session {state.get('research_session_id')}.",
        )
        return {
            "agent_results": results,
            "agent_errors": errors,
            "permanent_failures": permanent,
            "execution_log": logs,
        }

    # ------------------------------------------------------------------
    # Node 5: Output Validator
    # ------------------------------------------------------------------
    def node_output_validator(self, state: SupervisorState) -> dict[str, Any]:
        batch_results = dict(state.get("batch_results") or {})
        results = dict(state.get("agent_results") or {})
        statuses = dict(state.get("agent_statuses") or {})
        errors = dict(state.get("agent_errors") or {})
        permanent = dict(state.get("permanent_failures") or {})
        val_results = dict(state.get("validation_results") or {})
        timestamps = state.get("agent_timestamps") or {}
        retries = state.get("retry_counts") or {}
        batch_errors = dict(state.get("batch_errors") or {})

        validated_ok: list[str] = []
        rejected: list[str] = []

        for ag, out in batch_results.items():
            check = validate_agent_output(ag, out, state["stock_symbol"], state["exchange"])
            val_results[ag] = check
            if check["valid"]:
                statuses[ag] = "completed"
                validated_ok.append(ag)
                self._emit_status(ag, "completed", {
                    "report_content": out,
                    "completed_at": (timestamps.get(ag) or {}).get("completed_at"),
                    "retry_count": retries.get(ag, 0),
                })
            else:
                reason = f"Output validation failed for {ag}: {'; '.join(check['issues'])}"
                results.pop(ag, None)
                errors[ag] = reason
                permanent[ag] = True
                batch_errors[ag] = {"message": reason, "permanent": True, "type": "OutputValidationError"}
                rejected.append(ag)

        logs = self._append_log(
            state,
            "output_validator",
            f"Validated OK={validated_ok}; rejected={rejected}.",
        )
        return {
            "agent_results": results,
            "agent_statuses": statuses,
            "agent_errors": errors,
            "permanent_failures": permanent,
            "validation_results": val_results,
            "batch_errors": batch_errors,
            "execution_log": logs,
        }

    # ------------------------------------------------------------------
    # Node 6: Failure Handler
    # ------------------------------------------------------------------
    def node_failure_handler(self, state: SupervisorState) -> dict[str, Any]:
        batch_errors = dict(state.get("batch_errors") or {})
        statuses = dict(state.get("agent_statuses") or {})
        errors = dict(state.get("agent_errors") or {})
        retries = dict(state.get("retry_counts") or {})
        permanent = dict(state.get("permanent_failures") or {})
        timestamps = state.get("agent_timestamps") or {}
        missing = list(state.get("missing_information") or [])
        max_retries = int(state.get("max_retries", 1))

        retry_candidates: list[str] = []
        exhausted: list[str] = []

        for ag, err_info in batch_errors.items():
            is_perm = bool(permanent.get(ag) or err_info.get("permanent"))
            used_retries = int(retries.get(ag, 0))
            if not is_perm and used_retries < max_retries:
                retry_candidates.append(ag)
            else:
                statuses[ag] = "failed"
                exhausted.append(ag)
                err_msg = errors.get(ag) or str(err_info.get("message") or f"{ag.title()} analysis failed.")
                missing.append({
                    "agent": ag,
                    "status": "failed",
                    "retry_count": used_retries,
                    "reason": err_msg,
                })
                self._emit_status(ag, "failed", {
                    "error_message": err_msg,
                    "completed_at": (timestamps.get(ag) or {}).get("completed_at"),
                    "retry_count": used_retries,
                })

        logs = self._append_log(
            state,
            "failure_handler",
            f"Retry candidates={retry_candidates}; finalized failures={exhausted}.",
        )
        return {
            "agent_statuses": statuses,
            "retry_candidates": retry_candidates,
            "missing_information": missing,
            "batch_errors": {},
            "execution_log": logs,
        }

    # ------------------------------------------------------------------
    # Node 7: Retry Controller
    # ------------------------------------------------------------------
    def node_retry_controller(self, state: SupervisorState) -> dict[str, Any]:
        candidates = list(state.get("retry_candidates") or [])
        retries = dict(state.get("retry_counts") or {})
        statuses = dict(state.get("agent_statuses") or {})
        max_retries = int(state.get("max_retries", 1))

        approved: list[str] = []
        for ag in candidates:
            if retries.get(ag, 0) < max_retries:
                retries[ag] = retries.get(ag, 0) + 1
                statuses[ag] = "pending"
                approved.append(ag)
                self._emit_status(ag, "pending", {"retry_count": retries[ag]})

        logs = self._append_log(
            state,
            "retry_controller",
            f"Scheduled retry attempt for {approved} (counts={ {a: retries[a] for a in approved} }).",
        )
        return {
            "retry_counts": retries,
            "agent_statuses": statuses,
            "current_batch": approved,
            "retry_candidates": [],
            "execution_log": logs,
        }

    # ------------------------------------------------------------------
    # Node 8: Conflict Review
    # ------------------------------------------------------------------
    def node_conflict_review(self, state: SupervisorState) -> dict[str, Any]:
        results = state.get("agent_results") or {}
        statuses = state.get("agent_statuses") or {}

        f_rep = results.get("fundamental") if statuses.get("fundamental") == "completed" else None
        t_rep = results.get("technical") if statuses.get("technical") == "completed" else None
        n_rep = results.get("news") if statuses.get("news") == "completed" else None
        r_rep = results.get("risk") if statuses.get("risk") == "completed" else None

        if isinstance(r_rep, dict) and isinstance(r_rep.get("conflicting_findings"), dict):
            conflict_findings = r_rep["conflicting_findings"]
        else:
            fin_risks = RiskAnalysisService.extract_financial_risks(f_rep) if f_rep else None
            sec_risks = RiskAnalysisService.extract_sector_and_business_risks(n_rep, f_rep) if n_rep else None
            conflict_findings = RiskAnalysisService.detect_cross_agent_conflicts(
                fundamental_report=f_rep,
                technical_report=t_rep,
                news_report=n_rep,
                financial_risks=fin_risks,
                sector_risks=sec_risks,
            )

        logs = self._append_log(
            state,
            "conflict_review",
            f"Completed conflict review across {conflict_findings.get('agents_compared', [])}; conflicts={conflict_findings.get('conflict_count', 0)}.",
        )
        return {
            "conflict_findings": conflict_findings,
            "execution_log": logs,
        }

    # ------------------------------------------------------------------
    # Node 9: Final Report Generator
    # ------------------------------------------------------------------
    def node_final_report_generator(self, state: SupervisorState) -> dict[str, Any]:
        selected = list(state.get("selected_agents") or [])
        statuses = dict(state.get("agent_statuses") or {})
        results = state.get("agent_results") or {}
        errors = state.get("agent_errors") or {}
        retries = state.get("retry_counts") or {}
        timestamps = state.get("agent_timestamps") or {}
        missing_info = list(state.get("missing_information") or [])
        conflict_findings = state.get("conflict_findings") or {}

        try:
            if state.get("simulate_final_report_error"):
                raise RuntimeError("Simulated final report generation failure.")

            if not selected:
                raise ValueError("No requested agents present for final report synthesis.")

            def _agent_section(ag: str) -> dict[str, Any]:
                st = statuses.get(ag, "not_requested")
                if st == "completed" and isinstance(results.get(ag), dict):
                    return {
                        **_summarize_agent_for_final_report(ag, results[ag]),
                        "retry_count": retries.get(ag, 0),
                        "timestamps": timestamps.get(ag),
                    }
                if st == "not_requested":
                    return {
                        "status": "not_requested",
                        "note": f"{ag.title()} Analysis was not requested for this research session.",
                    }
                return {
                    "status": st,
                    "reason": errors.get(ag) or f"{ag.title()} analysis did not complete ({st}).",
                    "retry_count": retries.get(ag, 0),
                    "timestamps": timestamps.get(ag),
                }

            completed_req = [ag for ag in selected if statuses.get(ag) == "completed" and isinstance(results.get(ag), dict)]
            failed_or_unavail = [ag for ag in selected if statuses.get(ag) in {"failed", "unavailable"}]

            if len(completed_req) == len(selected):
                final_status = "completed"
            elif completed_req:
                final_status = "partially_completed"
            else:
                final_status = "failed"

            limitations: list[str] = [
                "Orchestration coordinates existing specialized agents deterministically; no LLM hallucination or synthetic metric generation is performed."
            ]
            if failed_or_unavail:
                limitations.append(
                    f"Partial execution: {', '.join(a.title() for a in failed_or_unavail)} could not complete cleanly and is excluded from synthesis."
                )
            unrequested = [ag for ag in VALID_AGENTS if ag not in selected]
            if unrequested:
                limitations.append(
                    f"Unrequested agents ({', '.join(a.title() for a in unrequested)}) were skipped as instructed by the user."
                )
            r_rep = results.get("risk") if statuses.get("risk") == "completed" else None
            if isinstance(r_rep, dict):
                for lim in (r_rep.get("uncertainty_and_limitations") or [])[:3]:
                    if isinstance(lim, dict) and lim.get("detail"):
                        limitations.append(f"{lim.get('area', 'Risk')}: {lim['detail']}")

            summary_parts: list[str] = []
            company_label = state.get("company_name") or state.get("stock_symbol")
            summary_parts.append(
                f"LangGraph Supervisor completed orchestration for {company_label} ({state.get('stock_symbol')} · {state.get('exchange')}) "
                f"with overall status '{final_status}' ({len(completed_req)}/{len(selected)} requested agents succeeded)."
            )
            if "fundamental" in completed_req:
                f_ov = results["fundamental"].get("overall_fundamental_assessment") or {}
                summary_parts.append(f"Fundamental: {f_ov.get('verdict')} ({f_ov.get('financial_health_status')}).")
            if "technical" in completed_req:
                t_sig = results["technical"].get("technical_signals") or {}
                summary_parts.append(f"Technical: {t_sig.get('overall_trend')}.")
            if "news" in completed_req:
                n_ov = results["news"].get("sentiment_overview") or {}
                summary_parts.append(f"News: {n_ov.get('overall_sentiment')} sentiment.")
            if "risk" in completed_req:
                r_ov = results["risk"].get("overall_risk_assessment") or {}
                summary_parts.append(f"Risk: {r_ov.get('category')} ({r_ov.get('normalized_risk_score')}/100).")
            if failed_or_unavail:
                summary_parts.append(f"Missing/Unavailable: {', '.join(failed_or_unavail)}.")

            final_report = {
                "stock_information": {
                    "research_session_id": state.get("research_session_id"),
                    "user_id": state.get("user_id"),
                    "company_name": company_label,
                    "ticker": state.get("stock_symbol"),
                    "market": state.get("exchange"),
                    "analysis_period": (state.get("research_request") or {}).get("analysis_period"),
                    "reporting_basis": (state.get("research_request") or {}).get("reporting_basis"),
                    "news_lookback_days": (state.get("research_request") or {}).get("news_lookback_days"),
                    "selected_agents": selected,
                    "execution_plan": state.get("execution_plan") or [],
                    "generated_at": _now_iso(),
                },
                "fundamental_analysis": _agent_section("fundamental"),
                "technical_analysis": _agent_section("technical"),
                "news_and_sentiment_analysis": _agent_section("news"),
                "risk_analysis": _agent_section("risk"),
                "conflicting_findings": conflict_findings,
                "missing_or_unavailable_information": {
                    "missing_agents": missing_info,
                    "not_requested_agents": unrequested,
                },
                "research_limitations": limitations,
                "overall_research_summary": " ".join(summary_parts),
                "final_status": final_status,
                "retry_counts": dict(retries),
                "execution_trace": self._append_log(state, "final_report_generator", f"Final report generated ({final_status})."),
            }

            logs = final_report["execution_trace"]
            return {
                "final_report": final_report,
                "final_report_status": final_status,
                "final_report_error": None,
                "execution_log": logs,
            }
        except Exception as exc:
            err_msg = f"Final report generation failed ({type(exc).__name__}): {exc}"
            logs = self._append_log(state, "final_report_generator", err_msg)
            return {
                "final_report": None,
                "final_report_status": "failed",
                "final_report_error": err_msg,
                "execution_log": logs,
            }

    # ------------------------------------------------------------------
    # Conditional Edge Routers
    # ------------------------------------------------------------------
    @staticmethod
    def _route_after_validation(state: SupervisorState) -> str:
        return "research_planner" if state.get("request_valid") else END

    @staticmethod
    def _route_after_planner(state: SupervisorState) -> str:
        return "agent_dispatcher" if state.get("current_batch") else "conflict_review"

    @staticmethod
    def _route_after_collector(state: SupervisorState) -> str:
        if state.get("batch_results"):
            return "output_validator"
        if state.get("batch_errors"):
            return "failure_handler"
        return "conflict_review"

    @staticmethod
    def _route_after_validator(state: SupervisorState) -> str:
        if state.get("batch_errors"):
            return "failure_handler"
        statuses = state.get("agent_statuses") or {}
        if "risk" in (state.get("selected_agents") or []) and statuses.get("risk") == "pending":
            return "research_planner"
        return "conflict_review"

    @staticmethod
    def _route_after_failure(state: SupervisorState) -> str:
        if state.get("retry_candidates"):
            return "retry_controller"
        statuses = state.get("agent_statuses") or {}
        if "risk" in (state.get("selected_agents") or []) and statuses.get("risk") == "pending":
            return "research_planner"
        return "conflict_review"

    # ------------------------------------------------------------------
    # Graph Construction
    # ------------------------------------------------------------------
    def _compile_graph(self):
        builder = StateGraph(SupervisorState)

        builder.add_node("request_validation", self.node_request_validation)
        builder.add_node("research_planner", self.node_research_planner)
        builder.add_node("agent_dispatcher", self.node_agent_dispatcher)
        builder.add_node("result_collector", self.node_result_collector)
        builder.add_node("output_validator", self.node_output_validator)
        builder.add_node("failure_handler", self.node_failure_handler)
        builder.add_node("retry_controller", self.node_retry_controller)
        builder.add_node("conflict_review", self.node_conflict_review)
        builder.add_node("final_report_generator", self.node_final_report_generator)

        builder.add_edge(START, "request_validation")
        builder.add_conditional_edges(
            "request_validation",
            self._route_after_validation,
            {"research_planner": "research_planner", END: END},
        )
        builder.add_conditional_edges(
            "research_planner",
            self._route_after_planner,
            {"agent_dispatcher": "agent_dispatcher", "conflict_review": "conflict_review"},
        )
        builder.add_edge("agent_dispatcher", "result_collector")
        builder.add_conditional_edges(
            "result_collector",
            self._route_after_collector,
            {
                "output_validator": "output_validator",
                "failure_handler": "failure_handler",
                "conflict_review": "conflict_review",
            },
        )
        builder.add_conditional_edges(
            "output_validator",
            self._route_after_validator,
            {
                "failure_handler": "failure_handler",
                "research_planner": "research_planner",
                "conflict_review": "conflict_review",
            },
        )
        builder.add_conditional_edges(
            "failure_handler",
            self._route_after_failure,
            {
                "retry_controller": "retry_controller",
                "research_planner": "research_planner",
                "conflict_review": "conflict_review",
            },
        )
        builder.add_edge("retry_controller", "agent_dispatcher")
        builder.add_edge("conflict_review", "final_report_generator")
        builder.add_edge("final_report_generator", END)

        return builder.compile()

    def run(self, initial_state: SupervisorState) -> SupervisorState:
        """Execute the compiled LangGraph workflow synchronously and return the final state."""
        state_in: SupervisorState = {
            "max_retries": 1,
            "execution_log": [],
            "missing_information": [],
            "agent_results": {},
            "agent_errors": {},
            "validation_results": {},
            "permanent_failures": {},
            **initial_state,
        }
        final_state = self.graph.invoke(state_in, {"recursion_limit": 40})
        if self.trace_callback:
            try:
                self.trace_callback(final_state)
            except Exception as exc:
                logger.warning("Supervisor trace_callback failed: %s", exc)
        return final_state
