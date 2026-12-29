import logging
import time
from typing import Any, Callable, Dict, List, Optional, TypedDict
from langgraph.graph import END, START, StateGraph
from app.schemas.agent_outputs import (
    FinancialAnalysisOutput,
    MarketResearchOutput,
    RiskAnalysisOutput,
    SentimentAnalysisOutput,
    TechnicalAnalysisOutput,
)
from app.schemas.market_data import StockMarketData
from app.services.agents import (
    FinancialAnalysisAgent,
    MarketResearchAgent,
    RiskAnalysisAgent,
    SentimentAnalysisAgent,
    TechnicalAnalysisAgent,
)

logger = logging.getLogger("fincrew.langgraph_supervisor")

AGENT_KEYS = (
    "market_research",
    "financial_analysis",
    "technical_analysis",
    "sentiment_analysis",
    "risk_analysis",
)


class ResearchWorkflowState(TypedDict, total=False):
    """Typed shared LangGraph state propagated across supervisor and specialist nodes."""
    session_id: int
    ticker: str
    company_name: str
    analysis_period: str
    market: str
    currency: str
    max_retries: int
    request_understanding: Dict[str, Any]
    workflow_plan: List[str]
    market_data: Optional[StockMarketData]
    market_data_error: Optional[str]
    market_data_attempts: int
    market_output: Optional[MarketResearchOutput]
    financial_output: Optional[FinancialAnalysisOutput]
    technical_output: Optional[TechnicalAnalysisOutput]
    sentiment_output: Optional[SentimentAnalysisOutput]
    risk_output: Optional[RiskAnalysisOutput]
    agent_status: Dict[str, str]
    agent_timings_ms: Dict[str, float]
    agent_retry_counts: Dict[str, int]
    agent_errors: Dict[str, str]
    failed_agents: List[str]
    validation_passed: bool
    validation_notes: List[str]
    detected_conflicts: List[Dict[str, str]]
    consensus_decision: Optional[Dict[str, Any]]
    execution_trace: List[Dict[str, Any]]


class FinCrewLangGraphSupervisor:
    """
    Genuine LangGraph StateGraph Supervisor orchestrating FinCrew's 5 specialist agents.
    Provides:
    - Request understanding & dynamic workflow planning
    - Typed shared workflow state management
    - Dedicated specialist LangGraph nodes with per-agent status & latency tracking
    - Validation gates with bounded retry conditional routing
    - Cross-agent conflict detection with detailed explanations
    - Consensus synthesis gated on evaluated specialist outputs
    """

    def __init__(
        self,
        market_agent: Optional[Any] = None,
        financial_agent: Optional[Any] = None,
        technical_agent: Optional[Any] = None,
        sentiment_agent: Optional[Any] = None,
        risk_agent: Optional[Any] = None,
        market_data_service: Optional[Callable[..., StockMarketData]] = None,
        max_retries: int = 2,
    ):
        self.market_agent = market_agent or MarketResearchAgent()
        self.financial_agent = financial_agent or FinancialAnalysisAgent()
        self.technical_agent = technical_agent or TechnicalAnalysisAgent()
        self.sentiment_agent = sentiment_agent or SentimentAnalysisAgent()
        self.risk_agent = risk_agent or RiskAnalysisAgent()
        self.market_data_service = market_data_service
        self.max_retries = max(0, int(max_retries))
        self.graph = self._build_graph()

    # -------------------------------------------------------------------------
    # Graph Construction
    # -------------------------------------------------------------------------

    def _build_graph(self):
        builder = StateGraph(ResearchWorkflowState)

        builder.add_node("supervisor_plan", self._node_supervisor_plan)
        builder.add_node("acquire_market_data", self._node_acquire_market_data)
        builder.add_node("run_market_agent", self._node_market_agent)
        builder.add_node("run_financial_agent", self._node_financial_agent)
        builder.add_node("run_technical_agent", self._node_technical_agent)
        builder.add_node("run_sentiment_agent", self._node_sentiment_agent)
        builder.add_node("validate_primary_agents", self._node_validate_primary)
        builder.add_node("retry_failed_agents", self._node_retry_primary)
        builder.add_node("run_risk_agent", self._node_risk_agent)
        builder.add_node("validate_all_and_conflicts", self._node_validate_all_and_conflicts)
        builder.add_node("retry_risk_agent", self._node_retry_risk)
        builder.add_node("supervisor_synthesize", self._node_supervisor_synthesize)

        builder.add_edge(START, "supervisor_plan")
        builder.add_edge("supervisor_plan", "acquire_market_data")

        builder.add_conditional_edges(
            "acquire_market_data",
            self._route_after_market_data,
            {
                "retry_data": "acquire_market_data",
                "proceed": "run_market_agent",
                "abort": END,
            },
        )

        builder.add_edge("run_market_agent", "run_financial_agent")
        builder.add_edge("run_financial_agent", "run_technical_agent")
        builder.add_edge("run_technical_agent", "run_sentiment_agent")
        builder.add_edge("run_sentiment_agent", "validate_primary_agents")

        builder.add_conditional_edges(
            "validate_primary_agents",
            self._route_after_primary_validation,
            {
                "retry": "retry_failed_agents",
                "risk": "run_risk_agent",
            },
        )

        builder.add_edge("retry_failed_agents", "validate_primary_agents")
        builder.add_edge("run_risk_agent", "validate_all_and_conflicts")

        builder.add_conditional_edges(
            "validate_all_and_conflicts",
            self._route_after_risk_validation,
            {
                "retry_risk": "retry_risk_agent",
                "synthesize": "supervisor_synthesize",
            },
        )

        builder.add_edge("retry_risk_agent", "validate_all_and_conflicts")
        builder.add_edge("supervisor_synthesize", END)

        return builder.compile()

    @staticmethod
    def build_telemetry_snapshot(
        state: Dict[str, Any],
        last_node: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Builds a structured 6-agent LangGraph workflow telemetry snapshot."""
        statuses = dict(state.get("agent_status") or {})
        timings = dict(state.get("agent_timings_ms") or {})
        retries = dict(state.get("agent_retry_counts") or {})
        errors = dict(state.get("agent_errors") or {})
        trace = list(state.get("execution_trace") or [])

        # Determine active/running states cleanly from real graph transitions
        primary_keys = ("market_research", "financial_analysis", "technical_analysis", "sentiment_analysis")
        if last_node in ("acquire_market_data", "run_market_agent", "run_financial_agent", "run_technical_agent", "run_sentiment_agent"):
            if state.get("market_data") is not None:
                for k in primary_keys:
                    if statuses.get(k, "PENDING") == "PENDING":
                        statuses[k] = "RUNNING"
            else:
                statuses["supervisor"] = (
                    "FAILED"
                    if int(state.get("market_data_attempts") or 0) > int(state.get("max_retries") or 0)
                    else "RUNNING"
                )
        elif last_node == "validate_primary_agents" and statuses.get("risk_analysis", "PENDING") == "PENDING":
            statuses["risk_analysis"] = "RUNNING"

        if last_node == "supervisor_synthesize" or state.get("consensus_decision"):
            statuses["supervisor"] = "COMPLETED"
        elif state.get("market_data_error") and not state.get("market_data") and int(state.get("market_data_attempts") or 0) > int(state.get("max_retries") or 0):
            statuses["supervisor"] = "FAILED"
        else:
            statuses.setdefault("supervisor", "RUNNING")

        return {
            "orchestrator": "LangGraph StateGraph Supervisor",
            "current_node": last_node or "initializing",
            "agent_status": {k: statuses.get(k, "PENDING") for k in (*AGENT_KEYS, "supervisor")},
            "agent_timings_ms": timings,
            "agent_retry_counts": retries,
            "agent_errors": errors,
            "execution_trace": trace,
        }

    def invoke(
        self,
        initial_state: ResearchWorkflowState,
        progress_callback: Optional[Callable[[Dict[str, Any]], None]] = None,
    ) -> ResearchWorkflowState:
        """Executes the compiled LangGraph StateGraph workflow with optional live telemetry streaming."""
        if progress_callback is None:
            return self.graph.invoke(initial_state)

        merged_state: Dict[str, Any] = dict(initial_state)
        for update in self.graph.stream(initial_state, stream_mode="updates"):
            if not isinstance(update, dict):
                continue
            for node_name, delta in update.items():
                if isinstance(delta, dict):
                    merged_state.update(delta)
                try:
                    progress_callback(self.build_telemetry_snapshot(merged_state, last_node=node_name))
                except Exception as cb_exc:
                    logger.debug("Non-fatal telemetry callback issue: %s", cb_exc)

        return merged_state  # type: ignore[return-value]

    # -------------------------------------------------------------------------
    # Trace Helper
    # -------------------------------------------------------------------------

    @staticmethod
    def _append_trace(state: ResearchWorkflowState, node: str, detail: str) -> List[Dict[str, Any]]:
        trace = list(state.get("execution_trace") or [])
        trace.append({
            "step": len(trace) + 1,
            "node": node,
            "detail": detail,
        })
        return trace

    # -------------------------------------------------------------------------
    # LangGraph Nodes
    # -------------------------------------------------------------------------

    def _node_supervisor_plan(self, state: ResearchWorkflowState) -> Dict[str, Any]:
        ticker = str(state["ticker"]).strip().upper()
        period = str(state.get("analysis_period") or "1y").strip().lower()
        is_indian = ticker.endswith((".NS", ".BO"))
        market = "IN" if is_indian else "US"
        currency = "INR" if is_indian else "USD"
        max_retries = int(state.get("max_retries") if state.get("max_retries") is not None else self.max_retries)

        request_understanding = {
            "ticker": ticker,
            "market": market,
            "currency": currency,
            "analysis_period": period,
            "research_goal": f"Full institutional equity dossier for {ticker} ({market} / {currency}, {period} window)",
            "max_retries": max_retries,
        }
        workflow_plan = list(AGENT_KEYS)
        agent_status = {k: "PENDING" for k in AGENT_KEYS}
        agent_timings_ms = {k: 0.0 for k in AGENT_KEYS}
        agent_retry_counts = {k: 0 for k in AGENT_KEYS}

        logger.info("LangGraph Supervisor planned workflow for %s (%s, %s)", ticker, market, period)
        return {
            "ticker": ticker,
            "market": market,
            "currency": currency,
            "analysis_period": period,
            "max_retries": max_retries,
            "request_understanding": request_understanding,
            "workflow_plan": workflow_plan,
            "market_data_attempts": 0,
            "market_data_error": None,
            "agent_status": agent_status,
            "agent_timings_ms": agent_timings_ms,
            "agent_retry_counts": agent_retry_counts,
            "agent_errors": {},
            "failed_agents": [],
            "validation_passed": False,
            "validation_notes": [],
            "detected_conflicts": [],
            "execution_trace": self._append_trace(
                state,
                "supervisor_plan",
                f"Planned 5-agent workflow for {ticker} ({market}, {period})",
            ),
        }

    def _node_acquire_market_data(self, state: ResearchWorkflowState) -> Dict[str, Any]:
        ticker = state["ticker"]
        period = state.get("analysis_period") or "1y"
        attempts = int(state.get("market_data_attempts") or 0) + 1

        try:
            try:
                data = self.market_data_service(ticker, period=period)
            except TypeError:
                data = self.market_data_service(ticker)

            company_name = (
                (data.profile.company_name if data and data.profile else None)
                or (data.company_name if data else None)
                or ticker
            )
            currency = (
                data.price.currency
                if data and data.price and data.price.currency
                else state.get("currency", "USD")
            )
            return {
                "market_data": data,
                "company_name": company_name,
                "currency": currency,
                "market_data_error": None,
                "market_data_attempts": attempts,
                "execution_trace": self._append_trace(
                    state,
                    "acquire_market_data",
                    f"Acquired verified market data on attempt {attempts}",
                ),
            }
        except Exception as exc:
            err_msg = f"Failed to acquire market data: {str(exc)}"
            logger.error("Market data acquisition attempt %d failed for %s: %s", attempts, ticker, exc)
            return {
                "market_data": None,
                "market_data_error": err_msg,
                "market_data_attempts": attempts,
                "execution_trace": self._append_trace(
                    state,
                    "acquire_market_data",
                    f"Attempt {attempts} failed: {str(exc)}",
                ),
            }

    @staticmethod
    def _route_after_market_data(state: ResearchWorkflowState) -> str:
        if state.get("market_data") is not None:
            return "proceed"
        err = (state.get("market_data_error") or "").lower()
        attempts = int(state.get("market_data_attempts") or 0)
        max_retries = int(state.get("max_retries") or 0)
        # Only retry transient network errors, never invalid/not-found tickers
        is_permanent_missing = "not found" in err or "invalid ticker" in err
        if not is_permanent_missing and attempts <= max_retries:
            return "retry_data"
        return "abort"

    # Specialist Runner Helpers
    def _exec_market_agent(self, market_data: StockMarketData, ticker: str, company_name: str) -> tuple[MarketResearchOutput, float, Optional[str]]:
        t0 = time.perf_counter()
        try:
            out = self.market_agent.analyze(market_data)
            return out, round((time.perf_counter() - t0) * 1000.0, 2), None
        except Exception as exc:
            logger.warning("MarketResearchAgent failed for %s: %s", ticker, exc)
            fallback = MarketResearchOutput(
                agent_name="Market Research Specialist",
                ticker=ticker,
                company_name=company_name or ticker,
                sector=market_data.profile.sector,
                industry=market_data.profile.industry,
                market_cap_category="Unknown",
                analysis=f"Market research analysis could not be completed: {str(exc)}",
                key_findings=["Agent encountered an execution error."],
                supporting_data={"error": str(exc)},
                warnings_and_limitations=["Analysis incomplete due to agent failure."],
                confidence_level=0.0,
            )
            return fallback, round((time.perf_counter() - t0) * 1000.0, 2), str(exc)

    def _exec_financial_agent(self, market_data: StockMarketData, ticker: str) -> tuple[FinancialAnalysisOutput, float, Optional[str]]:
        t0 = time.perf_counter()
        try:
            out = self.financial_agent.analyze(market_data)
            return out, round((time.perf_counter() - t0) * 1000.0, 2), None
        except Exception as exc:
            logger.warning("FinancialAnalysisAgent failed for %s: %s", ticker, exc)
            fallback = FinancialAnalysisOutput(
                agent_name="Financial Analysis Specialist",
                valuation_status="INSUFFICIENT_DATA",
                profitability_grade="LOW",
                solvency_risk="INSUFFICIENT_DATA",
                analysis=f"Financial fundamental analysis could not be completed: {str(exc)}",
                key_findings=["Agent encountered an execution error."],
                supporting_data={"error": str(exc)},
                warnings_and_limitations=["Analysis incomplete due to agent failure."],
                confidence_level=0.0,
            )
            return fallback, round((time.perf_counter() - t0) * 1000.0, 2), str(exc)

    def _exec_technical_agent(self, market_data: StockMarketData, ticker: str) -> tuple[TechnicalAnalysisOutput, float, Optional[str]]:
        t0 = time.perf_counter()
        try:
            out = self.technical_agent.analyze(market_data)
            return out, round((time.perf_counter() - t0) * 1000.0, 2), None
        except Exception as exc:
            logger.warning("TechnicalAnalysisAgent failed for %s: %s", ticker, exc)
            fallback = TechnicalAnalysisOutput(
                agent_name="Technical Analysis Specialist",
                trend_direction="NEUTRAL",
                momentum_state="NEUTRAL",
                key_support=None,
                key_resistance=None,
                analysis=f"Technical analysis could not be completed: {str(exc)}",
                key_findings=["Agent encountered an execution error."],
                supporting_data={"error": str(exc)},
                warnings_and_limitations=["Analysis incomplete due to agent failure."],
                confidence_level=0.0,
            )
            return fallback, round((time.perf_counter() - t0) * 1000.0, 2), str(exc)

    def _exec_sentiment_agent(self, market_data: StockMarketData, ticker: str) -> tuple[SentimentAnalysisOutput, float, Optional[str]]:
        t0 = time.perf_counter()
        try:
            out = self.sentiment_agent.analyze(market_data)
            return out, round((time.perf_counter() - t0) * 1000.0, 2), None
        except Exception as exc:
            logger.warning("SentimentAnalysisAgent failed for %s: %s", ticker, exc)
            fallback = SentimentAnalysisOutput(
                agent_name="Sentiment Analysis Specialist",
                sentiment_score=0.0,
                sentiment_label="NEUTRAL",
                positive_catalysts=[],
                negative_concerns=[],
                news_sample_size=0,
                analysis=f"Sentiment analysis could not be completed: {str(exc)}",
                key_findings=["Agent encountered an execution error."],
                supporting_data={"error": str(exc)},
                warnings_and_limitations=["Analysis incomplete due to agent failure."],
                confidence_level=0.0,
            )
            return fallback, round((time.perf_counter() - t0) * 1000.0, 2), str(exc)

    def _exec_risk_agent(
        self,
        market_data: StockMarketData,
        ticker: str,
        market_out: Optional[MarketResearchOutput],
        fin_out: Optional[FinancialAnalysisOutput],
        tech_out: Optional[TechnicalAnalysisOutput],
        sent_out: Optional[SentimentAnalysisOutput],
    ) -> tuple[RiskAnalysisOutput, float, Optional[str]]:
        t0 = time.perf_counter()
        try:
            try:
                out = self.risk_agent.analyze(
                    market_data,
                    market_output=market_out,
                    financial_output=fin_out,
                    technical_output=tech_out,
                    sentiment_output=sent_out,
                )
            except TypeError:
                out = self.risk_agent.analyze(market_data)
            return out, round((time.perf_counter() - t0) * 1000.0, 2), None
        except Exception as exc:
            logger.warning("RiskAnalysisAgent failed for %s: %s", ticker, exc)
            fallback = RiskAnalysisOutput(
                agent_name="Risk Analysis Specialist",
                risk_level="HIGH",
                risk_score=7.0,
                primary_risk_factors=["Risk analysis execution failed."],
                bear_case_scenario="Risk assessment could not be finalized due to agent execution error.",
                analysis=f"Risk analysis could not be completed: {str(exc)}",
                key_findings=["Agent encountered an execution error."],
                supporting_data={"error": str(exc)},
                warnings_and_limitations=["Analysis incomplete due to agent failure."],
                confidence_level=0.0,
            )
            return fallback, round((time.perf_counter() - t0) * 1000.0, 2), str(exc)

    # Individual Agent Nodes
    def _node_market_agent(self, state: ResearchWorkflowState) -> Dict[str, Any]:
        out, ms, err = self._exec_market_agent(
            state["market_data"], state["ticker"], state.get("company_name") or state["ticker"]
        )
        statuses = dict(state.get("agent_status") or {})
        timings = dict(state.get("agent_timings_ms") or {})
        errors = dict(state.get("agent_errors") or {})
        statuses["market_research"] = "FAILED_DEGRADED" if err else "COMPLETED"
        timings["market_research"] = ms
        if err:
            errors["market_research"] = err
        return {
            "market_output": out,
            "agent_status": statuses,
            "agent_timings_ms": timings,
            "agent_errors": errors,
            "execution_trace": self._append_trace(state, "run_market_agent", f"{statuses['market_research']} in {ms}ms"),
        }

    def _node_financial_agent(self, state: ResearchWorkflowState) -> Dict[str, Any]:
        out, ms, err = self._exec_financial_agent(state["market_data"], state["ticker"])
        statuses = dict(state.get("agent_status") or {})
        timings = dict(state.get("agent_timings_ms") or {})
        errors = dict(state.get("agent_errors") or {})
        statuses["financial_analysis"] = "FAILED_DEGRADED" if err else "COMPLETED"
        timings["financial_analysis"] = ms
        if err:
            errors["financial_analysis"] = err
        return {
            "financial_output": out,
            "agent_status": statuses,
            "agent_timings_ms": timings,
            "agent_errors": errors,
            "execution_trace": self._append_trace(state, "run_financial_agent", f"{statuses['financial_analysis']} in {ms}ms"),
        }

    def _node_technical_agent(self, state: ResearchWorkflowState) -> Dict[str, Any]:
        out, ms, err = self._exec_technical_agent(state["market_data"], state["ticker"])
        statuses = dict(state.get("agent_status") or {})
        timings = dict(state.get("agent_timings_ms") or {})
        errors = dict(state.get("agent_errors") or {})
        statuses["technical_analysis"] = "FAILED_DEGRADED" if err else "COMPLETED"
        timings["technical_analysis"] = ms
        if err:
            errors["technical_analysis"] = err
        return {
            "technical_output": out,
            "agent_status": statuses,
            "agent_timings_ms": timings,
            "agent_errors": errors,
            "execution_trace": self._append_trace(state, "run_technical_agent", f"{statuses['technical_analysis']} in {ms}ms"),
        }

    def _node_sentiment_agent(self, state: ResearchWorkflowState) -> Dict[str, Any]:
        out, ms, err = self._exec_sentiment_agent(state["market_data"], state["ticker"])
        statuses = dict(state.get("agent_status") or {})
        timings = dict(state.get("agent_timings_ms") or {})
        errors = dict(state.get("agent_errors") or {})
        statuses["sentiment_analysis"] = "FAILED_DEGRADED" if err else "COMPLETED"
        timings["sentiment_analysis"] = ms
        if err:
            errors["sentiment_analysis"] = err
        return {
            "sentiment_output": out,
            "agent_status": statuses,
            "agent_timings_ms": timings,
            "agent_errors": errors,
            "execution_trace": self._append_trace(state, "run_sentiment_agent", f"{statuses['sentiment_analysis']} in {ms}ms"),
        }

    # Primary Validation & Bounded Retry Nodes
    def _node_validate_primary(self, state: ResearchWorkflowState) -> Dict[str, Any]:
        checks = {
            "market_research": state.get("market_output"),
            "financial_analysis": state.get("financial_output"),
            "technical_analysis": state.get("technical_output"),
            "sentiment_analysis": state.get("sentiment_output"),
        }
        statuses = dict(state.get("agent_status") or {})
        failed_agents: List[str] = []
        notes: List[str] = list(state.get("validation_notes") or [])

        for key, output in checks.items():
            if output is None or output.confidence_level == 0.0 or statuses.get(key) == "FAILED_DEGRADED":
                failed_agents.append(key)
                note = f"Validation flagged {key} as incomplete/degraded."
                if note not in notes:
                    notes.append(note)

        return {
            "failed_agents": failed_agents,
            "validation_passed": len(failed_agents) == 0,
            "validation_notes": notes,
            "execution_trace": self._append_trace(
                state,
                "validate_primary_agents",
                f"Failed/degraded: {failed_agents}" if failed_agents else "All 4 primary specialists validated",
            ),
        }

    @staticmethod
    def _route_after_primary_validation(state: ResearchWorkflowState) -> str:
        failed = state.get("failed_agents") or []
        retries = state.get("agent_retry_counts") or {}
        max_retries = int(state.get("max_retries") or 0)

        for key in failed:
            if int(retries.get(key, 0)) < max_retries:
                return "retry"
        return "risk"

    def _node_retry_primary(self, state: ResearchWorkflowState) -> Dict[str, Any]:
        failed = list(state.get("failed_agents") or [])
        max_retries = int(state.get("max_retries") or 0)
        retries = dict(state.get("agent_retry_counts") or {})
        statuses = dict(state.get("agent_status") or {})
        timings = dict(state.get("agent_timings_ms") or {})
        errors = dict(state.get("agent_errors") or {})
        notes = list(state.get("validation_notes") or [])

        updates: Dict[str, Any] = {}
        retried_labels: List[str] = []
        md = state["market_data"]
        ticker = state["ticker"]
        company = state.get("company_name") or ticker

        for key in failed:
            current_retries = int(retries.get(key, 0))
            if current_retries >= max_retries:
                continue
            retries[key] = current_retries + 1
            retried_labels.append(f"{key}#{retries[key]}")

            if key == "market_research":
                out, ms, err = self._exec_market_agent(md, ticker, company)
                updates["market_output"] = out
            elif key == "financial_analysis":
                out, ms, err = self._exec_financial_agent(md, ticker)
                updates["financial_output"] = out
            elif key == "technical_analysis":
                out, ms, err = self._exec_technical_agent(md, ticker)
                updates["technical_output"] = out
            elif key == "sentiment_analysis":
                out, ms, err = self._exec_sentiment_agent(md, ticker)
                updates["sentiment_output"] = out
            else:
                continue

            timings[key] = round(timings.get(key, 0.0) + ms, 2)
            if err:
                statuses[key] = "FAILED_DEGRADED"
                errors[key] = err
                notes.append(f"Retry {retries[key]}/{max_retries} failed for {key}: {err}")
            else:
                statuses[key] = "COMPLETED"
                errors.pop(key, None)
                notes.append(f"Retry {retries[key]}/{max_retries} recovered {key} successfully.")

        updates.update({
            "agent_retry_counts": retries,
            "agent_status": statuses,
            "agent_timings_ms": timings,
            "agent_errors": errors,
            "validation_notes": notes,
            "execution_trace": self._append_trace(
                state,
                "retry_failed_agents",
                f"Retried {', '.join(retried_labels)}" if retried_labels else "No retries eligible",
            ),
        })
        return updates

    # Risk Agent + Retry + Conflict Detection
    def _node_risk_agent(self, state: ResearchWorkflowState) -> Dict[str, Any]:
        out, ms, err = self._exec_risk_agent(
            state["market_data"],
            state["ticker"],
            state.get("market_output"),
            state.get("financial_output"),
            state.get("technical_output"),
            state.get("sentiment_output"),
        )
        statuses = dict(state.get("agent_status") or {})
        timings = dict(state.get("agent_timings_ms") or {})
        errors = dict(state.get("agent_errors") or {})
        statuses["risk_analysis"] = "FAILED_DEGRADED" if err else "COMPLETED"
        timings["risk_analysis"] = ms
        if err:
            errors["risk_analysis"] = err
        return {
            "risk_output": out,
            "agent_status": statuses,
            "agent_timings_ms": timings,
            "agent_errors": errors,
            "execution_trace": self._append_trace(state, "run_risk_agent", f"{statuses['risk_analysis']} in {ms}ms"),
        }

    def _node_retry_risk(self, state: ResearchWorkflowState) -> Dict[str, Any]:
        retries = dict(state.get("agent_retry_counts") or {})
        statuses = dict(state.get("agent_status") or {})
        timings = dict(state.get("agent_timings_ms") or {})
        errors = dict(state.get("agent_errors") or {})
        notes = list(state.get("validation_notes") or [])

        retries["risk_analysis"] = int(retries.get("risk_analysis", 0)) + 1
        out, ms, err = self._exec_risk_agent(
            state["market_data"],
            state["ticker"],
            state.get("market_output"),
            state.get("financial_output"),
            state.get("technical_output"),
            state.get("sentiment_output"),
        )
        timings["risk_analysis"] = round(timings.get("risk_analysis", 0.0) + ms, 2)
        if err:
            statuses["risk_analysis"] = "FAILED_DEGRADED"
            errors["risk_analysis"] = err
            notes.append(f"Risk retry {retries['risk_analysis']} failed: {err}")
        else:
            statuses["risk_analysis"] = "COMPLETED"
            errors.pop("risk_analysis", None)
            notes.append(f"Risk retry {retries['risk_analysis']} recovered successfully.")

        return {
            "risk_output": out,
            "agent_retry_counts": retries,
            "agent_status": statuses,
            "agent_timings_ms": timings,
            "agent_errors": errors,
            "validation_notes": notes,
            "execution_trace": self._append_trace(
                state,
                "retry_risk_agent",
                f"Risk retry #{retries['risk_analysis']} -> {statuses['risk_analysis']}",
            ),
        }

    def _node_validate_all_and_conflicts(self, state: ResearchWorkflowState) -> Dict[str, Any]:
        mkt = state.get("market_output")
        fin = state.get("financial_output")
        tech = state.get("technical_output")
        sent = state.get("sentiment_output")
        risk = state.get("risk_output")
        statuses = dict(state.get("agent_status") or {})

        all_failed = [
            key
            for key, out in (
                ("market_research", mkt),
                ("financial_analysis", fin),
                ("technical_analysis", tech),
                ("sentiment_analysis", sent),
                ("risk_analysis", risk),
            )
            if out is None or out.confidence_level == 0.0 or statuses.get(key) == "FAILED_DEGRADED"
        ]

        conflicts: List[Dict[str, str]] = []

        if fin and tech:
            if fin.valuation_status == "UNDERVALUED" and tech.trend_direction == "BEARISH":
                conflicts.append({
                    "type": "FUNDAMENTAL_VS_TECHNICAL",
                    "severity": "MODERATE",
                    "summary": "Undervalued fundamentals conflict with bearish technical downtrend.",
                    "explanation": (
                        f"Financial Analysis rates {state['ticker']} as UNDERVALUED, but Technical Analysis detects "
                        "price trading below key moving averages (BEARISH), creating potential value-trap timing risk."
                    ),
                })
            elif fin.valuation_status == "OVERVALUED" and tech.trend_direction == "BULLISH":
                conflicts.append({
                    "type": "FUNDAMENTAL_VS_TECHNICAL",
                    "severity": "MODERATE",
                    "summary": "Overvalued fundamentals conflict with bullish price momentum.",
                    "explanation": (
                        f"Technical Analysis shows BULLISH momentum, whereas Financial Analysis flags OVERVALUED "
                        "multiples with reduced margin of safety."
                    ),
                })

        if sent and tech:
            if "BULLISH" in sent.sentiment_label and tech.trend_direction == "BEARISH":
                conflicts.append({
                    "type": "SENTIMENT_VS_TECHNICAL",
                    "severity": "MODERATE",
                    "summary": "Bullish news sentiment diverges from bearish chart structure.",
                    "explanation": (
                        f"News sentiment is {sent.sentiment_label.replace('_', ' ')} (score {sent.sentiment_score:+.2f}), "
                        "yet technical indicators confirm downward trend momentum."
                    ),
                })
            elif "BEARISH" in sent.sentiment_label and tech.trend_direction == "BULLISH":
                conflicts.append({
                    "type": "SENTIMENT_VS_TECHNICAL",
                    "severity": "LOW",
                    "summary": "Bearish headlines diverge from resilient technical uptrend.",
                    "explanation": (
                        "Media coverage leans negative while price action stays structurally bullish."
                    ),
                })

        if fin and risk and fin.valuation_status in ("UNDERVALUED", "FAIRLY_VALUED") and risk.risk_level in ("HIGH", "CRITICAL"):
            conflicts.append({
                "type": "VALUATION_VS_RISK",
                "severity": "HIGH",
                "summary": "Attractive valuation offset by elevated risk severity.",
                "explanation": (
                    f"Although valuation is {fin.valuation_status}, Risk Analysis assigns a {risk.risk_level} "
                    f"risk tier ({risk.risk_score:.1f}/10), requiring capital preservation caution."
                ),
            })

        if sent and getattr(sent, "conflicting_news_detected", False):
            conflicts.append({
                "type": "INTERNAL_NEWS_CONFLICT",
                "severity": "LOW",
                "summary": "Competing bullish and bearish headlines inside recent news coverage.",
                "explanation": (
                    "Recent media articles contain mixed positive catalysts and negative risk headlines."
                ),
            })

        if all_failed:
            conflicts.append({
                "type": "PARTIAL_AGENT_COVERAGE",
                "severity": "MODERATE",
                "summary": f"{len(all_failed)} specialist agent(s) returned degraded outputs.",
                "explanation": (
                    f"Supervisor continued with partial specialist coverage because {', '.join(all_failed)} "
                    "remained degraded after bounded retries."
                ),
            })

        return {
            "failed_agents": all_failed,
            "validation_passed": len(all_failed) == 0,
            "detected_conflicts": conflicts,
            "execution_trace": self._append_trace(
                state,
                "validate_all_and_conflicts",
                f"Detected {len(conflicts)} conflict(s); degraded agents={all_failed}",
            ),
        }

    @staticmethod
    def _route_after_risk_validation(state: ResearchWorkflowState) -> str:
        risk = state.get("risk_output")
        statuses = state.get("agent_status") or {}
        retries = state.get("agent_retry_counts") or {}
        max_retries = int(state.get("max_retries") or 0)
        risk_failed = risk is None or risk.confidence_level == 0.0 or statuses.get("risk_analysis") == "FAILED_DEGRADED"
        if risk_failed and int(retries.get("risk_analysis", 0)) < max_retries:
            return "retry_risk"
        return "synthesize"

    # Consensus Synthesis Node
    def _node_supervisor_synthesize(self, state: ResearchWorkflowState) -> Dict[str, Any]:
        market_data: StockMarketData = state["market_data"]
        mkt: MarketResearchOutput = state["market_output"]
        fin: FinancialAnalysisOutput = state["financial_output"]
        tech: TechnicalAnalysisOutput = state["technical_output"]
        sent: SentimentAnalysisOutput = state["sentiment_output"]
        risk: RiskAnalysisOutput = state["risk_output"]
        conflicts = state.get("detected_conflicts") or []

        # Consensus recommendation with conflict & risk guardrails
        score = 0.0
        if fin.valuation_status == "UNDERVALUED":
            score += 2.0
        elif fin.valuation_status == "FAIRLY_VALUED":
            score += 0.5
        elif fin.valuation_status == "OVERVALUED":
            score -= 1.5
        elif fin.valuation_status == "SPECULATIVE":
            score -= 1.0

        if fin.profitability_grade == "HIGH":
            score += 1.0
        elif fin.profitability_grade == "MODERATE":
            score += 0.2
        elif fin.profitability_grade == "NEGATIVE":
            score -= 1.0

        if tech.trend_direction == "BULLISH":
            score += 1.5
        elif tech.trend_direction == "BEARISH":
            score -= 1.5

        score += round(sent.sentiment_score * 1.5, 2)

        if risk.risk_level == "LOW":
            score += 0.5
        elif risk.risk_level == "HIGH":
            score -= 1.0
        elif risk.risk_level == "CRITICAL":
            score -= 2.5

        if score >= 3.0:
            rec = "STRONG_BUY"
        elif score >= 1.0:
            rec = "BUY"
        elif score >= -1.0:
            rec = "HOLD"
        elif score >= -3.0:
            rec = "SELL"
        else:
            rec = "STRONG_SELL"

        if risk.risk_level == "CRITICAL" and rec in ("STRONG_BUY", "BUY"):
            rec = "HOLD"

        current_price = market_data.price.current_price
        if current_price is None or current_price <= 0:
            target_price = None
        elif rec in ("STRONG_BUY", "BUY"):
            if tech.key_resistance and tech.key_resistance > current_price:
                target_price = round(tech.key_resistance, 2)
            else:
                target_price = round(current_price * 1.15, 2)
        elif rec == "HOLD":
            target_price = round(current_price, 2)
        else:
            if tech.key_support and tech.key_support < current_price:
                target_price = round(tech.key_support, 2)
            else:
                target_price = round(current_price * 0.85, 2)

        confidences = [
            mkt.confidence_level,
            fin.confidence_level,
            tech.confidence_level,
            sent.confidence_level,
            risk.confidence_level,
        ]
        confidence_score = round(sum(confidences) / len(confidences), 2)

        curr_sym = "₹" if market_data.price.currency == "INR" else ("$" if market_data.price.currency == "USD" else f"{market_data.price.currency} ")
        price_str = f"{curr_sym}{current_price:.2f}" if current_price is not None else "N/A"
        target_str = f"{curr_sym}{target_price:.2f}" if target_price is not None else "N/A"
        confidence_pct = int(confidence_score * 100)

        limitations = list(getattr(risk, "data_limitations", []) or [])
        conflict_text = (
            " | ".join(f"{c['summary']} ({c['explanation']})" for c in conflicts)
            if conflicts
            else "No material inter-agent contradictions detected."
        )

        parts = [
            f"FinCrew Investment Committee Consensus for {state.get('company_name') or state['ticker']} ({state['ticker']}).",
            f"Consensus Rating: {rec} | Confidence Level: {confidence_pct}% | Current Price: {price_str} | Target Price: {target_str}.",
            f"1. Market Profile: {mkt.market_cap_category} capitalisation in the {mkt.sector or 'General'} sector ({mkt.industry or 'Diversified'}).",
            f"2. Fundamental Health: Evaluated as {fin.valuation_status.replace('_', ' ')} with {fin.profitability_grade} profitability margins and {fin.solvency_risk} solvency risk.",
            f"3. Technical Posture: Primary trend is {tech.trend_direction} with {tech.momentum_state} momentum (RSI-14: {market_data.technicals.rsi_14 or 'N/A'}).",
            f"4. Market Sentiment: Media tone is {sent.sentiment_label.replace('_', ' ')} based on {sent.news_sample_size} financial publications.",
            f"5. Risk Assessment: {risk.risk_level} risk classification (Score: {risk.risk_score:.1f}/10). Key vulnerability: {risk.bear_case_scenario}",
            f"6. Supervisor Conflict & Limitations Review: {conflict_text}",
        ]
        if current_price and target_price:
            implied_pct = round(((target_price - current_price) / current_price) * 100, 1)
            parts.append(
                f"Investment Thesis: A 12-month target of {target_str} offers an implied price potential of {implied_pct:+.1f}%."
            )

        executive_summary = "\n\n".join(parts)

        consensus_decision = {
            "recommendation": rec,
            "target_price": target_price,
            "confidence_score": confidence_score,
            "executive_summary": executive_summary,
            "limitations": limitations,
            "conflict_count": len(conflicts),
        }

        return {
            "consensus_decision": consensus_decision,
            "execution_trace": self._append_trace(
                state,
                "supervisor_synthesize",
                f"Final consensus={rec}, target={target_str}, confidence={confidence_score}",
            ),
        }
