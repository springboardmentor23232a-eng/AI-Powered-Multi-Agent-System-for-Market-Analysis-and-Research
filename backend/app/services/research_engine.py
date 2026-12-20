import abc
import asyncio
import json
import logging
import time
from datetime import datetime, timezone
from typing import Any, Awaitable, Callable, Dict, List, Optional, Tuple, TypedDict

from langgraph.graph import END, START, StateGraph
from sqlalchemy.orm import Session

from app.database import SessionLocal
from app.models.agent_result import AgentResult
from app.models.research_report import ResearchReport
from app.models.research_task import ResearchTask
from app.models.source_document import SourceDocument
from app.services.agents import (
    BaseResearchAgent,
    FundamentalAnalysisAgent,
    NewsSentimentAnalysisAgent,
    RiskAnalysisAgent,
    TechnicalAnalysisAgent,
)
from app.services.market_data_service import MarketDataCollector

logger = logging.getLogger(__name__)


class MultiAgentResearchCoordinatorInterface(abc.ABC):
    """Orchestration interface for the multi-agent stock analysis system."""

    @abc.abstractmethod
    def register_agent(self, agent: BaseResearchAgent) -> None:
        pass

    @abc.abstractmethod
    async def run_pipeline(self, task: ResearchTask) -> Dict[str, Any]:
        pass


class SupervisorState(TypedDict, total=False):
    task_id: int
    ticker: str
    company_name: str
    market: str
    analysis_period: str
    include_peers: bool
    selected_agents: List[str]
    market_data_override: Optional[Dict[str, Any]]
    plan: List[Dict[str, Any]]
    routing_trace: List[Dict[str, Any]]
    retries: Dict[str, int]
    max_retries: int
    market_data: Dict[str, Any]
    fundamental_result: Dict[str, Any]
    technical_result: Dict[str, Any]
    news_result: Dict[str, Any]
    risk_result: Dict[str, Any]
    agent_records: List[Dict[str, Any]]
    sources: List[Dict[str, Any]]
    validation_errors: List[str]
    report_payload: Dict[str, Any]


class DefaultResearchEngine(MultiAgentResearchCoordinatorInterface):
    """
    Module 7 Supervisor Agent powered by LangGraph (StateGraph):
    1. Understands request & builds structured research plan
    2. Collects & validates market data (OHLCV, profile, financials)
    3. Dispatches Fundamental, Technical, and News & Sentiment Agents
    4. Validates structured outputs & retries failed steps within bounded limits
    5. Runs Risk Analysis Agent to detect cross-agent conflicts & scenarios
    6. Triggers final report synthesis
    """

    def __init__(self, max_retries: int = 1):
        self.max_retries = max_retries
        self._agents: Dict[str, BaseResearchAgent] = {}
        self.register_agent(FundamentalAnalysisAgent())
        self.register_agent(TechnicalAnalysisAgent())
        self.register_agent(NewsSentimentAnalysisAgent())
        self.register_agent(RiskAnalysisAgent())
        self._graph = self._build_supervisor_graph()

    def register_agent(self, agent: BaseResearchAgent) -> None:
        self._agents[agent.agent_name] = agent

    @staticmethod
    def _validate_structured_output(agent_id: str, result: Dict[str, Any], required_keys: List[str]) -> List[str]:
        """Validate that an agent returned the expected structured fields."""
        if not isinstance(result, dict):
            return [f"{agent_id}: output is not a JSON object."]
        if result.get("status") == "UNAVAILABLE":
            return []
        missing = [k for k in required_keys if k not in result]
        return [f"{agent_id}: missing structured key(s) {', '.join(missing)}"] if missing else []

    async def _run_agent_with_retry(
        self,
        agent_id: str,
        role: str,
        coro_factory: Callable[[], Awaitable[Dict[str, Any]]],
    ) -> Tuple[Dict[str, Any], Dict[str, Any]]:
        """Execute an agent with bounded retries and return (output, execution_record)."""
        t_start = time.perf_counter()
        last_err: Optional[str] = None
        attempts = 0
        for attempt in range(self.max_retries + 1):
            attempts = attempt + 1
            try:
                result = await coro_factory()
                elapsed_ms = int((time.perf_counter() - t_start) * 1000)
                status = result.get("status", "COMPLETED")
                if status not in {"COMPLETED", "UNAVAILABLE", "INSUFFICIENT_DATA"}:
                    status = "COMPLETED"
                record = {
                    "agent_id": agent_id,
                    "role": role,
                    "status": status,
                    "attempts": attempts,
                    "execution_time_ms": elapsed_ms,
                    "error_message": None,
                    "summary": result.get("explanation") or f"{role} completed.",
                    "output": result,
                }
                return result, record
            except Exception as e:
                last_err = str(e)
                logger.warning(f"Agent {agent_id} attempt {attempts} failed: {e}")

        elapsed_ms = int((time.perf_counter() - t_start) * 1000)
        record = {
            "agent_id": agent_id,
            "role": role,
            "status": "UNAVAILABLE",
            "attempts": attempts,
            "execution_time_ms": elapsed_ms,
            "error_message": last_err,
            "summary": f"{role} marked UNAVAILABLE after {attempts} attempt(s): {last_err}",
            "output": {"status": "UNAVAILABLE", "explanation": f"{role} unavailable: {last_err}"},
        }
        return {"status": "UNAVAILABLE", "explanation": f"{role} unavailable: {last_err}"}, record

    def _build_supervisor_graph(self):
        graph = StateGraph(SupervisorState)

        async def supervisor_plan_node(state: SupervisorState) -> Dict[str, Any]:
            selected = state.get("selected_agents") or ["fundamental", "technical", "news", "risk"]
            plan = [
                {"step": 1, "node": "collect_market_data", "agent": "Market Data Collector", "enabled": True},
                {"step": 2, "node": "run_fundamental", "agent": "Fundamental Analysis Agent", "enabled": "fundamental" in selected},
                {"step": 3, "node": "run_technical", "agent": "Technical Analysis Agent", "enabled": "technical" in selected},
                {"step": 4, "node": "run_news", "agent": "News & Sentiment Analysis Agent", "enabled": "news" in selected},
                {"step": 5, "node": "run_risk", "agent": "Risk Analysis Agent", "enabled": "risk" in selected},
                {"step": 6, "node": "supervisor_synthesize", "agent": "Supervisor Report Synthesizer", "enabled": True},
            ]
            trace = [{
                "node": "supervisor_plan",
                "status": "COMPLETED",
                "detail": f"Planned {sum(1 for p in plan if p['enabled'])} active steps for {state['ticker']} ({state['market']}, {state['analysis_period']}).",
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }]
            return {
                "selected_agents": selected,
                "plan": plan,
                "routing_trace": trace,
                "retries": {"fundamental": 0, "technical": 0, "news": 0, "risk": 0},
                "max_retries": self.max_retries,
                "agent_records": [],
                "sources": [],
                "validation_errors": [],
            }

        async def collect_market_data_node(state: SupervisorState) -> Dict[str, Any]:
            t0 = time.perf_counter()
            override = state.get("market_data_override")
            market_data = override or MarketDataCollector.collect_market_data(
                ticker=state["ticker"],
                market=state["market"],
                period=state["analysis_period"],
                include_warmup=True,
            )
            collector_ms = int((time.perf_counter() - t0) * 1000)
            profile = market_data["profile"]
            perf = market_data["period_performance"]
            data_quality = market_data["data_quality"]
            sources = list(market_data.get("sources") or [])

            rec = {
                "agent_id": "market_data_collector",
                "role": "Market Data Collection & Validation",
                "status": "COMPLETED",
                "attempts": 1,
                "execution_time_ms": collector_ms,
                "summary": (
                    f"Collected {data_quality['valid_rows']} validated OHLCV bars, company profile, and "
                    f"financial statements ({data_quality['quality_status']})."
                ),
                "output": {"profile": profile, "period_performance": perf, "data_quality": data_quality},
            }
            trace = list(state.get("routing_trace") or [])
            trace.append({
                "node": "collect_market_data",
                "status": "COMPLETED",
                "detail": f"Validated {data_quality['valid_rows']} bars ({data_quality['quality_status']}).",
                "timestamp": datetime.now(timezone.utc).isoformat(),
            })
            return {
                "market_data": market_data,
                "agent_records": list(state.get("agent_records") or []) + [rec],
                "sources": list(state.get("sources") or []) + sources,
                "routing_trace": trace,
            }

        async def run_fundamental_node(state: SupervisorState) -> Dict[str, Any]:
            records = list(state.get("agent_records") or [])
            trace = list(state.get("routing_trace") or [])
            val_errors = list(state.get("validation_errors") or [])

            if "fundamental" not in (state.get("selected_agents") or []):
                skipped = {"status": "UNAVAILABLE", "explanation": "Fundamental Analysis skipped by user configuration."}
                records.append({
                    "agent_id": "fundamental_analysis_agent",
                    "role": "Fundamental Analysis Agent",
                    "status": "SKIPPED",
                    "attempts": 0,
                    "execution_time_ms": 0,
                    "summary": "Skipped by user selection.",
                    "output": skipped,
                })
                trace.append({"node": "run_fundamental", "status": "SKIPPED", "detail": "Skipped by configuration.", "timestamp": datetime.now(timezone.utc).isoformat()})
                return {"fundamental_result": skipped, "agent_records": records, "routing_trace": trace}

            agent: FundamentalAnalysisAgent = self._agents["fundamental_analysis_agent"]
            result, rec = await self._run_agent_with_retry(
                agent.agent_name,
                "Fundamental Analysis Agent",
                lambda: agent.analyze(
                    ticker=state["ticker"],
                    market=state["market"],
                    period=state["analysis_period"],
                    market_data=state["market_data"],
                    include_peers=state.get("include_peers", True),
                ),
            )
            val_errors.extend(self._validate_structured_output(agent.agent_name, result, ["revenue_and_earnings", "profitability", "financial_ratios"]))
            records.append(rec)
            trace.append({
                "node": "run_fundamental",
                "status": rec["status"],
                "detail": f"Attempts: {rec['attempts']}; time: {rec['execution_time_ms']}ms.",
                "timestamp": datetime.now(timezone.utc).isoformat(),
            })
            return {"fundamental_result": result, "agent_records": records, "routing_trace": trace, "validation_errors": val_errors}

        async def run_technical_node(state: SupervisorState) -> Dict[str, Any]:
            records = list(state.get("agent_records") or [])
            trace = list(state.get("routing_trace") or [])
            val_errors = list(state.get("validation_errors") or [])

            if "technical" not in (state.get("selected_agents") or []):
                skipped = {"status": "UNAVAILABLE", "explanation": "Technical Analysis skipped by user configuration."}
                records.append({
                    "agent_id": "technical_analysis_agent",
                    "role": "Technical Analysis Agent",
                    "status": "SKIPPED",
                    "attempts": 0,
                    "execution_time_ms": 0,
                    "summary": "Skipped by user selection.",
                    "output": skipped,
                })
                trace.append({"node": "run_technical", "status": "SKIPPED", "detail": "Skipped by configuration.", "timestamp": datetime.now(timezone.utc).isoformat()})
                return {"technical_result": skipped, "agent_records": records, "routing_trace": trace}

            agent: TechnicalAnalysisAgent = self._agents["technical_analysis_agent"]
            result, rec = await self._run_agent_with_retry(
                agent.agent_name,
                "Technical Analysis Agent",
                lambda: agent.analyze(
                    ticker=state["ticker"],
                    market=state["market"],
                    period=state["analysis_period"],
                    market_data=state["market_data"],
                ),
            )
            val_errors.extend(self._validate_structured_output(agent.agent_name, result, ["trend_summary", "latest_indicators", "volatility"]))
            records.append(rec)
            trace.append({
                "node": "run_technical",
                "status": rec["status"],
                "detail": f"Attempts: {rec['attempts']}; time: {rec['execution_time_ms']}ms.",
                "timestamp": datetime.now(timezone.utc).isoformat(),
            })
            return {"technical_result": result, "agent_records": records, "routing_trace": trace, "validation_errors": val_errors}

        async def run_news_node(state: SupervisorState) -> Dict[str, Any]:
            records = list(state.get("agent_records") or [])
            trace = list(state.get("routing_trace") or [])
            retries = dict(state.get("retries") or {})
            sources = list(state.get("sources") or [])
            val_errors = list(state.get("validation_errors") or [])

            if "news" not in (state.get("selected_agents") or []):
                skipped = {"status": "UNAVAILABLE", "overall_sentiment": "Neutral", "articles": [], "sources": [], "explanation": "News & Sentiment Analysis skipped by user configuration."}
                records.append({
                    "agent_id": "news_sentiment_agent",
                    "role": "News & Sentiment Analysis Agent",
                    "status": "SKIPPED",
                    "attempts": 0,
                    "execution_time_ms": 0,
                    "summary": "Skipped by user selection.",
                    "output": skipped,
                })
                trace.append({"node": "run_news", "status": "SKIPPED", "detail": "Skipped by configuration.", "timestamp": datetime.now(timezone.utc).isoformat()})
                return {"news_result": skipped, "agent_records": records, "routing_trace": trace}

            agent: NewsSentimentAnalysisAgent = self._agents["news_sentiment_agent"]
            attempt_num = retries.get("news", 0) + 1
            t_start = time.perf_counter()
            try:
                result = await agent.analyze(
                    ticker=state["ticker"],
                    market=state["market"],
                    period=state["analysis_period"],
                    market_data=state["market_data"],
                )
                elapsed_ms = int((time.perf_counter() - t_start) * 1000)
                status = result.get("status", "COMPLETED")
                if status not in {"COMPLETED", "UNAVAILABLE", "INSUFFICIENT_DATA"}:
                    status = "COMPLETED"
                val_errors.extend(self._validate_structured_output(agent.agent_name, result, ["overall_sentiment", "articles"]))
                rec = {
                    "agent_id": agent.agent_name,
                    "role": "News & Sentiment Analysis Agent",
                    "status": status,
                    "attempts": attempt_num,
                    "execution_time_ms": elapsed_ms,
                    "error_message": None,
                    "summary": result.get("explanation") or "News & Sentiment Analysis completed.",
                    "output": result,
                }
                records.append(rec)
                if result.get("sources"):
                    sources.extend(result["sources"])
                trace.append({
                    "node": "run_news",
                    "status": status,
                    "detail": f"Attempt {attempt_num}: {status} ({len(result.get('articles') or [])} articles).",
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                })
                return {
                    "news_result": result,
                    "agent_records": records,
                    "sources": sources,
                    "routing_trace": trace,
                    "validation_errors": val_errors,
                }
            except Exception as exc:
                elapsed_ms = int((time.perf_counter() - t_start) * 1000)
                logger.warning(f"LangGraph Supervisor: news agent attempt {attempt_num} failed: {exc}")
                retries["news"] = attempt_num
                if attempt_num <= state.get("max_retries", self.max_retries):
                    trace.append({
                        "node": "run_news",
                        "status": "RETRYING",
                        "detail": f"Attempt {attempt_num} failed ({exc}); routing back for bounded retry.",
                        "timestamp": datetime.now(timezone.utc).isoformat(),
                    })
                    return {
                        "news_result": {"_retry_needed": True, "_error": str(exc)},
                        "retries": retries,
                        "routing_trace": trace,
                    }

                # Exhausted retries: mark UNAVAILABLE without fabricating news
                unavailable = {
                    "agent_name": agent.agent_name,
                    "status": "UNAVAILABLE",
                    "overall_sentiment": "Neutral",
                    "articles": [],
                    "sources": [],
                    "conflicting_reports": ["News feed retrieval failed after bounded retries; marked UNAVAILABLE without fabrication."],
                    "explanation": f"News & Sentiment Agent unavailable after {attempt_num} attempt(s): {exc}",
                }
                records.append({
                    "agent_id": agent.agent_name,
                    "role": "News & Sentiment Analysis Agent",
                    "status": "UNAVAILABLE",
                    "attempts": attempt_num,
                    "execution_time_ms": elapsed_ms,
                    "error_message": str(exc),
                    "summary": unavailable["explanation"],
                    "output": unavailable,
                })
                trace.append({
                    "node": "run_news",
                    "status": "UNAVAILABLE",
                    "detail": f"Exhausted {attempt_num} attempt(s); marked UNAVAILABLE without fabricating news.",
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                })
                return {
                    "news_result": unavailable,
                    "retries": retries,
                    "agent_records": records,
                    "routing_trace": trace,
                }

        def should_retry_news(state: SupervisorState) -> str:
            news_res = state.get("news_result") or {}
            if news_res.get("_retry_needed"):
                return "retry_news"
            return "continue_risk"

        async def run_risk_node(state: SupervisorState) -> Dict[str, Any]:
            records = list(state.get("agent_records") or [])
            trace = list(state.get("routing_trace") or [])
            val_errors = list(state.get("validation_errors") or [])

            if "risk" not in (state.get("selected_agents") or []):
                skipped = {
                    "status": "UNAVAILABLE",
                    "overall_risk_rating": "Moderate",
                    "overall_risk_level": "Moderate",
                    "conflicting_findings": [],
                    "uncertainty_and_limitations": [],
                    "explanation": "Risk Analysis skipped by user configuration.",
                }
                records.append({
                    "agent_id": "risk_analysis_agent",
                    "role": "Risk Analysis Agent",
                    "status": "SKIPPED",
                    "attempts": 0,
                    "execution_time_ms": 0,
                    "summary": "Skipped by user selection.",
                    "output": skipped,
                })
                trace.append({"node": "run_risk", "status": "SKIPPED", "detail": "Skipped by configuration.", "timestamp": datetime.now(timezone.utc).isoformat()})
                return {"risk_result": skipped, "agent_records": records, "routing_trace": trace}

            agent: RiskAnalysisAgent = self._agents["risk_analysis_agent"]
            result, rec = await self._run_agent_with_retry(
                agent.agent_name,
                "Risk Analysis Agent",
                lambda: agent.analyze(
                    ticker=state["ticker"],
                    market=state["market"],
                    period=state["analysis_period"],
                    market_data=state["market_data"],
                    fundamental=state.get("fundamental_result"),
                    technical=state.get("technical_result"),
                    news=state.get("news_result"),
                ),
            )
            val_errors.extend(self._validate_structured_output(agent.agent_name, result, ["overall_risk_level", "risk_factors", "alternative_scenarios"]))
            records.append(rec)
            trace.append({
                "node": "run_risk",
                "status": rec["status"],
                "detail": f"Risk={result.get('overall_risk_level', 'N/A')}; conflicts={len(result.get('conflicting_findings') or [])}.",
                "timestamp": datetime.now(timezone.utc).isoformat(),
            })
            return {"risk_result": result, "agent_records": records, "routing_trace": trace, "validation_errors": val_errors}

        async def supervisor_synthesize_node(state: SupervisorState) -> Dict[str, Any]:
            market_data = state["market_data"]
            profile = market_data["profile"]
            perf = market_data["period_performance"]
            data_quality = market_data["data_quality"]
            fundamental_result = state.get("fundamental_result") or {}
            technical_result = state.get("technical_result") or {}
            news_result = state.get("news_result") or {}
            risk_result = state.get("risk_result") or {}
            agent_records = list(state.get("agent_records") or [])
            sources = list(state.get("sources") or [])
            trace = list(state.get("routing_trace") or [])
            val_errors = list(state.get("validation_errors") or [])

            all_limitations: List[str] = []
            all_limitations.extend(data_quality.get("notes", []))
            all_limitations.extend(fundamental_result.get("data_gaps", []))
            all_limitations.extend(technical_result.get("data_limitations", []))
            all_limitations.extend(news_result.get("conflicting_reports", []))
            all_limitations.extend(risk_result.get("uncertainty_and_limitations", []))
            all_limitations.extend(val_errors)
            if technical_result.get("disclaimer"):
                all_limitations.append(technical_result["disclaimer"])

            exec_summary_parts = [
                f"{profile.get('company_name', state['ticker'])} ({state['ticker']}, {state['market']}) — {state['analysis_period']} Research Summary:",
            ]
            if perf.get("change_percent") is not None:
                exec_summary_parts.append(f"Period return: {perf['change_percent']:+.2f}%.")
            if fundamental_result.get("explanation"):
                exec_summary_parts.append(fundamental_result["explanation"])
            if technical_result.get("trend_summary", {}).get("overall_signal"):
                exec_summary_parts.append(
                    f"Technical posture: {technical_result['trend_summary']['overall_signal']}."
                )
            if news_result.get("overall_sentiment"):
                exec_summary_parts.append(f"News sentiment: {news_result['overall_sentiment']}.")
            if risk_result.get("overall_risk_level"):
                exec_summary_parts.append(f"Overall risk: {risk_result['overall_risk_level']}.")
            executive_summary = " ".join(exec_summary_parts)

            agent_records.append({
                "agent_id": "synthesis_officer",
                "role": "LangGraph Supervisor Synthesizer",
                "status": "COMPLETED",
                "attempts": 1,
                "execution_time_ms": 1,
                "summary": (
                    f"Coordinated {len(agent_records)} upstream steps via LangGraph StateGraph, validated schemas, "
                    f"and compiled consolidated dossier with {len(risk_result.get('conflicting_findings', []))} conflict flag(s)."
                ),
                "output": {"summary": executive_summary, "limitations_count": len(all_limitations)},
            })

            trace.append({
                "node": "supervisor_synthesize",
                "status": "COMPLETED",
                "detail": f"Compiled final dossier ({len(all_limitations)} limitations, {len(risk_result.get('conflicting_findings', []))} conflicts).",
                "timestamp": datetime.now(timezone.utc).isoformat(),
            })

            pe_val = (fundamental_result.get("financial_ratios") or {}).get("pe_ratio", {}).get("value")
            report_payload = {
                "meta": {
                    "task_id": state["task_id"],
                    "ticker": state["ticker"],
                    "yf_symbol": market_data.get("yf_symbol"),
                    "company_name": profile.get("company_name", state["company_name"]),
                    "market": state["market"],
                    "analysis_period": state["analysis_period"],
                    "generated_at": datetime.now(timezone.utc).isoformat(),
                    "pipeline_version": "LangGraph-Supervisor-Full-Suite",
                },
                "executive_summary": executive_summary,
                "market_metrics": {
                    "current_price": profile.get("current_price"),
                    "currency": profile.get("currency"),
                    "period_change_pct": perf.get("change_percent"),
                    "pe_ratio": pe_val if pe_val is not None else "N/A",
                    "market_cap": profile.get("market_cap"),
                    "fifty_two_week_high": profile.get("fifty_two_week_high"),
                    "fifty_two_week_low": profile.get("fifty_two_week_low"),
                    "sector": profile.get("sector"),
                    "industry": profile.get("industry"),
                    "beta": profile.get("beta"),
                },
                "company_overview": profile.get("description"),
                "period_performance": perf,
                "data_quality": data_quality,
                "financial_statements": market_data.get("financial_statements"),
                "fundamental_analysis": fundamental_result,
                "technical_analysis": technical_result,
                "news_sentiment": news_result,
                "risk_assessment": risk_result,
                "conflicting_findings": risk_result.get("conflicting_findings", []),
                "epistemic_classification": {
                    "factual_data": [
                        f"Company Profile & Exchange: {profile.get('company_name', state['ticker'])} ({state['ticker']}, {state['market']})",
                        f"Current Market Price: {profile.get('currency', '')} {profile.get('current_price', 'N/A')}",
                        f"Market Cap: {profile.get('market_cap', 'N/A')}",
                        f"Sector / Industry: {profile.get('sector', 'N/A')} / {profile.get('industry', 'N/A')}",
                        f"52-Week Range: {profile.get('fifty_two_week_low', 'N/A')} - {profile.get('fifty_two_week_high', 'N/A')}",
                        f"Validated Historical OHLCV Bars: {data_quality.get('valid_rows', 0)} ({data_quality.get('quality_status', 'N/A')})",
                        f"Retrieved News Headlines & Official Announcements: {len(news_result.get('articles') or [])} article(s)",
                    ],
                    "calculated_metrics": [
                        f"Period Return: {perf.get('change_percent', 'N/A')}%",
                        f"Valuation Ratios: P/E={pe_val if pe_val is not None else 'N/A'}, P/B={(fundamental_result.get('financial_ratios') or {}).get('pb_ratio', {}).get('value', 'N/A')}, ROE={(fundamental_result.get('financial_ratios') or {}).get('roe_pct', {}).get('value', 'N/A')}%",
                        f"Margins: Gross/Op/Net={(fundamental_result.get('profitability') or {}).get('gross_margin_pct', 'N/A')}% / {(fundamental_result.get('profitability') or {}).get('operating_margin_pct', 'N/A')}% / {(fundamental_result.get('profitability') or {}).get('net_margin_pct', 'N/A')}%",
                        f"Technical Indicators: SMA20/50/200, EMA12/26/50, RSI-14={(technical_result.get('latest_indicators') or {}).get('rsi_14', 'N/A')}, MACD={(technical_result.get('latest_indicators') or {}).get('macd', 'N/A')}",
                        f"Risk Metrics: Annual Vol={(risk_result.get('risk_metrics') or {}).get('annualized_volatility_pct', 'N/A')}%, Max DD={(risk_result.get('risk_metrics') or {}).get('max_drawdown_pct', 'N/A')}%, Daily VaR 95%={(risk_result.get('risk_metrics') or {}).get('daily_var_95_pct', 'N/A')}%",
                    ],
                    "ai_interpretations": [
                        "Executive Summary synthesis across all active agents",
                        f"Technical Posture Classification: {(technical_result.get('trend_summary') or {}).get('overall_signal', 'N/A')}",
                        f"News Sentiment Interpretation: {news_result.get('overall_sentiment', 'N/A')}",
                        f"Overall Risk Rating: {risk_result.get('overall_risk_level', 'N/A')}",
                        f"Cross-Agent Conflict Detection: {len(risk_result.get('conflicting_findings') or [])} conflict flag(s)",
                        "Bull / Base / Bear Alternative Scenarios",
                    ],
                },
                "sources": sources,
                "limitations": all_limitations,
                "multi_agent_pipeline": {
                    "coordinator": "LangGraph SupervisorAgent (StateGraph)",
                    "plan": state.get("plan", []),
                    "routing_trace": trace,
                    "validation_errors": val_errors,
                    "active_agents": [
                        {k: v for k, v in rec.items() if k != "output"}
                        for rec in agent_records
                    ],
                },
                "_agent_records": agent_records,
                "_sources": sources,
            }
            return {"report_payload": report_payload, "routing_trace": trace}

        graph.add_node("supervisor_plan", supervisor_plan_node)
        graph.add_node("collect_market_data", collect_market_data_node)
        graph.add_node("run_fundamental", run_fundamental_node)
        graph.add_node("run_technical", run_technical_node)
        graph.add_node("run_news", run_news_node)
        graph.add_node("run_risk", run_risk_node)
        graph.add_node("supervisor_synthesize", supervisor_synthesize_node)

        graph.add_edge(START, "supervisor_plan")
        graph.add_edge("supervisor_plan", "collect_market_data")
        graph.add_edge("collect_market_data", "run_fundamental")
        graph.add_edge("run_fundamental", "run_technical")
        graph.add_edge("run_technical", "run_news")
        graph.add_conditional_edges(
            "run_news",
            should_retry_news,
            {
                "retry_news": "run_news",
                "continue_risk": "run_risk",
            },
        )
        graph.add_edge("run_risk", "supervisor_synthesize")
        graph.add_edge("supervisor_synthesize", END)

        return graph.compile()

    async def run_pipeline(
        self,
        task: ResearchTask,
        include_peers: bool = True,
        market_data_override: Optional[Dict[str, Any]] = None,
        selected_agents: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        initial_state: SupervisorState = {
            "task_id": task.task_id,
            "ticker": task.ticker,
            "company_name": task.company_name,
            "market": task.market,
            "analysis_period": task.analysis_period,
            "include_peers": include_peers,
            "selected_agents": selected_agents or ["fundamental", "technical", "news", "risk"],
            "market_data_override": market_data_override,
        }
        final_state = await self._graph.ainvoke(initial_state)
        return final_state["report_payload"]


def render_markdown_report(task: ResearchTask, content: Dict[str, Any]) -> str:
    """Render a clean downloadable Markdown report from a structured ResearchReport payload."""
    meta = content.get("meta", {})
    metrics = content.get("market_metrics", {})
    fund = content.get("fundamental_analysis", {})
    tech = content.get("technical_analysis", {})
    news = content.get("news_sentiment", {})
    risk = content.get("risk_assessment", {})
    conflicts = content.get("conflicting_findings", [])
    dq = content.get("data_quality", {})
    sources = content.get("sources", [])
    limitations = content.get("limitations", [])

    rev = fund.get("revenue_and_earnings", {})
    prof = fund.get("profitability", {})
    stab = fund.get("debt_and_stability", {})
    ratios = fund.get("financial_ratios", {})
    trend = tech.get("trend_summary", {})
    ind = tech.get("latest_indicators", {})
    vol = tech.get("volatility", {})

    lines = [
        f"# Stock Research Report: {meta.get('company_name', task.company_name)} ({task.ticker})",
        "",
        f"- **Market:** {task.market}",
        f"- **Analysis Period:** {task.analysis_period}",
        f"- **Generated At:** {meta.get('generated_at', '')}",
        f"- **Pipeline:** {meta.get('pipeline_version', 'LangGraph-Supervisor-Full-Suite')}",
        f"- **Current Price [FACTUAL]:** {metrics.get('currency', '')} {metrics.get('current_price', 'N/A')} ({metrics.get('period_change_pct', 'N/A')}% period change [CALCULATED])",
        "",
        "> **Information Classification Legend**",
        "> - `[FACTUAL DATA]`: Directly retrieved from exchange quotes, financial statements, company profiles, or news feeds.",
        "> - `[CALCULATED METRIC]`: Computed deterministically using documented financial/technical formulas.",
        "> - `[AI INTERPRETATION]`: Synthesized multi-agent explanation, sentiment label, scenario, or conflict flag.",
        "",
        "## Executive Summary `[AI INTERPRETATION]`",
        content.get("executive_summary", ""),
        "",
        "## Company Overview `[FACTUAL DATA]`",
        content.get("company_overview", "N/A"),
        "",
        "## Fundamental Analysis",
        f"**`[AI INTERPRETATION]`** {fund.get('explanation', 'Unavailable')}",
        "",
        "### Key Financial Metrics & Ratios",
        f"- **Latest Revenue `[FACTUAL DATA]`:** {rev.get('latest_revenue', 'N/A')} (YoY `[CALCULATED]`: {rev.get('revenue_yoy_growth_pct', 'N/A')}%)",
        f"- **Latest Net Income `[FACTUAL DATA]`:** {rev.get('latest_net_income', 'N/A')} (YoY `[CALCULATED]`: {rev.get('earnings_yoy_growth_pct', 'N/A')}%)",
        f"- **Gross / Operating / Net Margins `[CALCULATED]`:** {prof.get('gross_margin_pct', 'N/A')}% / {prof.get('operating_margin_pct', 'N/A')}% / {prof.get('net_margin_pct', 'N/A')}%",
        f"- **ROA `[CALCULATED]`:** {prof.get('roa_pct', 'N/A')}%",
        f"- **P/E Ratio `[CALCULATED]`:** {(ratios.get('pe_ratio') or {}).get('value', 'N/A')}",
        f"- **P/B Ratio `[CALCULATED]`:** {(ratios.get('pb_ratio') or {}).get('value', 'N/A')}",
        f"- **ROE `[CALCULATED]`:** {(ratios.get('roe_pct') or {}).get('value', 'N/A')}%",
        f"- **Debt-to-Equity `[CALCULATED]`:** {stab.get('debt_to_equity', 'N/A')}x | **Current Ratio `[CALCULATED]`:** {stab.get('current_ratio', 'N/A')}x | **Free Cash Flow `[CALCULATED]`:** {stab.get('free_cash_flow', 'N/A')}",
        "",
        "## Technical Analysis",
        f"**`[AI INTERPRETATION]`** {tech.get('explanation', 'Unavailable')}",
        "",
        f"- **Overall Signal `[AI INTERPRETATION]`:** {trend.get('overall_signal', 'N/A')}",
        f"- **SMA (20 / 50 / 200) `[CALCULATED]`:** {ind.get('sma_20', 'N/A')} / {ind.get('sma_50', 'N/A')} / {ind.get('sma_200', 'N/A')}",
        f"- **EMA (12 / 26 / 50) `[CALCULATED]`:** {ind.get('ema_12', 'N/A')} / {ind.get('ema_26', 'N/A')} / {ind.get('ema_50', 'N/A')}",
        f"- **RSI (14) `[CALCULATED]`:** {ind.get('rsi_14', 'N/A')}",
        f"- **MACD / Signal / Histogram `[CALCULATED]`:** {ind.get('macd', 'N/A')} / {ind.get('macd_signal', 'N/A')} / {ind.get('macd_histogram', 'N/A')}",
        f"- **Annualized Volatility `[CALCULATED]`:** {vol.get('annualized_volatility_pct', 'N/A')}% ({vol.get('volatility_regime', 'N/A')})",
        "",
        "## News & Sentiment Summary",
        f"**`[AI INTERPRETATION]`** {news.get('explanation', 'Unavailable')}",
        "",
    ]
    articles = news.get("articles") or []
    if articles:
        lines.append("### Recent Headlines & Source Links `[FACTUAL DATA]`")
        for a in articles[:10]:
            lines.append(
                f"- **[{a.get('sentiment', 'Neutral')}]** {a.get('title')} — *{a.get('publisher', 'Source')}* "
                f"({str(a.get('published_at') or 'N/A')[:10]}) — {a.get('source_url') or 'No URL'}"
            )
        lines.append("")

    risk_metrics = risk.get("risk_metrics") or {}
    lines.extend([
        "## Risk Assessment",
        f"**`[AI INTERPRETATION]`** Overall Risk: **{risk.get('overall_risk_level') or risk.get('overall_risk_rating', 'N/A')}** — {risk.get('explanation', 'Unavailable')}",
        "",
        f"- **Annualized Volatility `[CALCULATED]`:** {risk_metrics.get('annualized_volatility_pct', 'N/A')}%",
        f"- **Maximum Drawdown `[CALCULATED]`:** {risk_metrics.get('max_drawdown_pct', 'N/A')}%",
        f"- **Daily VaR (95%) `[CALCULATED]`:** {risk_metrics.get('daily_var_95_pct', 'N/A')}%",
        f"- **Annualized Sharpe Proxy `[CALCULATED]`:** {risk_metrics.get('annualized_sharpe_proxy', 'N/A')}",
        "",
    ])
    scenarios = risk.get("alternative_scenarios") or []
    if scenarios:
        lines.append("### Alternative Scenarios `[AI INTERPRETATION]`")
        for sc in scenarios:
            lines.append(f"- **{sc.get('scenario')}:** {sc.get('assumption')} — {sc.get('implication')}")
        lines.append("")

    lines.append("## Conflicting Findings `[AI INTERPRETATION]`")
    if conflicts:
        for c in conflicts:
            if isinstance(c, dict):
                lines.append(f"- **{c.get('title')}** ({c.get('severity')}): {c.get('description')}")
            else:
                lines.append(f"- {c}")
    else:
        lines.append("- No material conflicts detected across agent outputs.")

    epistemic = content.get("epistemic_classification") or {}
    if epistemic:
        lines.extend(["", "## Epistemic Classification Summary"])
        for heading, key in [
            ("### Factual Data", "factual_data"),
            ("### Calculated Metrics", "calculated_metrics"),
            ("### AI-Generated Interpretations", "ai_interpretations"),
        ]:
            items = epistemic.get(key) or []
            if items:
                lines.append(heading)
                for item in items:
                    lines.append(f"- {item}")

    lines.extend([
        "",
        "## Data Quality & Validation `[FACTUAL DATA]`",
        f"- **Status:** {dq.get('quality_status', 'N/A')}",
        f"- **Valid OHLCV Rows:** {dq.get('valid_rows', 0)} / {dq.get('total_raw_rows', 0)}",
        "",
        "## Supporting Source Links & Timestamps `[FACTUAL DATA]`",
    ])
    for s in sources:
        lines.append(f"- **{s.get('title')}** — {s.get('source_url', 'N/A')} (Published: {s.get('published_at', 'N/A')} | Retrieved: {s.get('retrieved_at', '')})")

    lines.extend(["", "## Data Limitations & Uncertainty"])
    for lim in limitations:
        lines.append(f"- {lim}")

    return "\n".join(lines)


research_engine = DefaultResearchEngine()


def execute_research_task_background(
    task_id: int,
    session_factory: Callable[[], Session] = SessionLocal,
    include_peers: bool = True,
    selected_agents: Optional[List[str]] = None,
) -> None:
    """
    Background worker that transitions task status:
    Pending -> Processing -> Completed (or Failed on error)
    and persists AgentResult, SourceDocument, and ResearchReport rows.
    """
    db: Session = session_factory()
    try:
        task = db.query(ResearchTask).filter(ResearchTask.task_id == task_id).first()
        if not task:
            logger.error(f"Research task {task_id} not found in background worker.")
            return

        task.status = "Processing"
        task.updated_at = datetime.now(timezone.utc)
        db.commit()

        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            report_data = loop.run_until_complete(
                research_engine.run_pipeline(
                    task,
                    include_peers=include_peers,
                    selected_agents=selected_agents,
                )
            )

            agent_records = report_data.pop("_agent_records", [])
            source_records = report_data.pop("_sources", [])

            if report_data.get("meta", {}).get("company_name"):
                task.company_name = report_data["meta"]["company_name"]

            for rec in agent_records:
                db.add(AgentResult(
                    task_id=task.task_id,
                    agent_name=rec["agent_id"],
                    status=rec["status"],
                    output_json=json.dumps(rec.get("output"), default=str) if rec.get("output") is not None else None,
                    error_message=rec.get("error_message"),
                    execution_time_ms=rec.get("execution_time_ms"),
                ))

            for src in source_records:
                pub_dt = None
                if src.get("published_at"):
                    try:
                        pub_dt = datetime.fromisoformat(str(src["published_at"]).replace("Z", "+00:00"))
                    except Exception:
                        pub_dt = None
                db.add(SourceDocument(
                    task_id=task.task_id,
                    source_type=src["source_type"],
                    title=src["title"],
                    source_url=src.get("source_url"),
                    published_at=pub_dt,
                    content_hash=src.get("content_hash"),
                ))

            report = ResearchReport(
                task_id=task.task_id,
                report_content=json.dumps(report_data, default=str),
                summary=report_data.get("executive_summary"),
                limitations="\n".join(report_data.get("limitations", [])),
            )
            db.add(report)

            now_utc = datetime.now(timezone.utc)
            task.status = "Completed"
            task.completed_at = now_utc
            task.updated_at = now_utc
            db.commit()
            logger.info(f"Research task {task_id} successfully completed.")
        except Exception as exec_err:
            logger.exception(f"Error during research execution for task {task_id}: {exec_err}")
            task.status = "Failed"
            task.error_message = f"Analysis pipeline failed: {str(exec_err)}"
            task.updated_at = datetime.now(timezone.utc)
            db.commit()
        finally:
            loop.close()

    except Exception as db_err:
        logger.exception(f"Database error in background research worker for task {task_id}: {db_err}")
    finally:
        db.close()
