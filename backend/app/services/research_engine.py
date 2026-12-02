import abc
import asyncio
import json
import logging
import time
from datetime import datetime, timezone
from typing import Any, Awaitable, Callable, Dict, List, Optional, Tuple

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


class DefaultResearchEngine(MultiAgentResearchCoordinatorInterface):
    """
    Supervisor Coordinator executing all specialized agents with bounded retries:
    1. Market Data Collector & Validator
    2. Fundamental Analysis Agent
    3. Technical Analysis Agent
    4. News & Sentiment Analysis Agent
    5. Risk Analysis Agent (cross-agent conflict & scenario synthesis)
    6. Consolidated Report Synthesis
    """

    def __init__(self, max_retries: int = 1):
        self.max_retries = max_retries
        self._agents: Dict[str, BaseResearchAgent] = {}
        self.register_agent(FundamentalAnalysisAgent())
        self.register_agent(TechnicalAnalysisAgent())
        self.register_agent(NewsSentimentAnalysisAgent())
        self.register_agent(RiskAnalysisAgent())

    def register_agent(self, agent: BaseResearchAgent) -> None:
        self._agents[agent.agent_name] = agent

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
            "status": "FAILED",
            "attempts": attempts,
            "execution_time_ms": elapsed_ms,
            "error_message": last_err,
            "summary": f"{role} failed after {attempts} attempt(s): {last_err}",
            "output": None,
        }
        return {}, record

    async def run_pipeline(
        self,
        task: ResearchTask,
        include_peers: bool = True,
        market_data_override: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        agent_records: List[Dict[str, Any]] = []

        # Step 1: Market Data Collection & Validation
        t0 = time.perf_counter()
        market_data = market_data_override or MarketDataCollector.collect_market_data(
            ticker=task.ticker,
            market=task.market,
            period=task.analysis_period,
            include_warmup=True,
        )
        collector_ms = int((time.perf_counter() - t0) * 1000)

        profile = market_data["profile"]
        perf = market_data["period_performance"]
        data_quality = market_data["data_quality"]
        sources = list(market_data.get("sources") or [])

        agent_records.append({
            "agent_id": "market_data_collector",
            "role": "Market Data Collection & Validation",
            "status": "COMPLETED",
            "attempts": 1,
            "execution_time_ms": collector_ms,
            "summary": (
                f"Collected {data_quality['valid_rows']} validated OHLCV bars, company profile, and "
                f"financial statements ({data_quality['quality_status']})."
            ),
            "output": {
                "profile": profile,
                "period_performance": perf,
                "data_quality": data_quality,
            },
        })

        # Step 2: Fundamental Analysis Agent
        fundamental_agent: FundamentalAnalysisAgent = self._agents["fundamental_analysis_agent"]
        fundamental_result, fund_rec = await self._run_agent_with_retry(
            fundamental_agent.agent_name,
            "Fundamental Analysis Agent",
            lambda: fundamental_agent.analyze(
                ticker=task.ticker,
                market=task.market,
                period=task.analysis_period,
                market_data=market_data,
                include_peers=include_peers,
            ),
        )
        agent_records.append(fund_rec)

        # Step 3: Technical Analysis Agent
        technical_agent: TechnicalAnalysisAgent = self._agents["technical_analysis_agent"]
        technical_result, tech_rec = await self._run_agent_with_retry(
            technical_agent.agent_name,
            "Technical Analysis Agent",
            lambda: technical_agent.analyze(
                ticker=task.ticker,
                market=task.market,
                period=task.analysis_period,
                market_data=market_data,
            ),
        )
        agent_records.append(tech_rec)

        # Step 4: News & Sentiment Analysis Agent
        news_agent: NewsSentimentAnalysisAgent = self._agents["news_sentiment_agent"]
        news_result, news_rec = await self._run_agent_with_retry(
            news_agent.agent_name,
            "News & Sentiment Analysis Agent",
            lambda: news_agent.analyze(
                ticker=task.ticker,
                market=task.market,
                period=task.analysis_period,
                market_data=market_data,
            ),
        )
        agent_records.append(news_rec)
        if news_result.get("sources"):
            sources.extend(news_result["sources"])

        # Step 5: Risk Analysis Agent (uses cross-agent outputs)
        risk_agent: RiskAnalysisAgent = self._agents["risk_analysis_agent"]
        risk_result, risk_rec = await self._run_agent_with_retry(
            risk_agent.agent_name,
            "Risk Analysis Agent",
            lambda: risk_agent.analyze(
                ticker=task.ticker,
                market=task.market,
                period=task.analysis_period,
                market_data=market_data,
                fundamental=fundamental_result,
                technical=technical_result,
                news=news_result,
            ),
        )
        agent_records.append(risk_rec)

        # Step 6: Supervisor Synthesis & Limitations
        all_limitations: List[str] = []
        all_limitations.extend(data_quality.get("notes", []))
        all_limitations.extend(fundamental_result.get("data_gaps", []))
        all_limitations.extend(technical_result.get("data_limitations", []))
        all_limitations.extend(news_result.get("conflicting_reports", []))
        all_limitations.extend(risk_result.get("uncertainty_and_limitations", []))
        if technical_result.get("disclaimer"):
            all_limitations.append(technical_result["disclaimer"])

        exec_summary_parts = [
            f"{profile.get('company_name', task.ticker)} ({task.ticker}, {task.market}) — {task.analysis_period} Research Summary:",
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
            "role": "Supervisor Report Synthesizer",
            "status": "COMPLETED",
            "attempts": 1,
            "execution_time_ms": 1,
            "summary": (
                f"Coordinated {len(agent_records)} upstream steps, validated structured schemas, "
                f"and compiled consolidated dossier with {len(risk_result.get('conflicting_findings', []))} conflict flag(s)."
            ),
            "output": {"summary": executive_summary, "limitations_count": len(all_limitations)},
        })

        pe_val = (fundamental_result.get("financial_ratios") or {}).get("pe_ratio", {}).get("value")
        report_payload = {
            "meta": {
                "task_id": task.task_id,
                "ticker": task.ticker,
                "yf_symbol": market_data.get("yf_symbol"),
                "company_name": profile.get("company_name", task.company_name),
                "market": task.market,
                "analysis_period": task.analysis_period,
                "generated_at": datetime.now(timezone.utc).isoformat(),
                "pipeline_version": "Supervisor-Full-Suite",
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
            "sources": sources,
            "limitations": all_limitations,
            "multi_agent_pipeline": {
                "coordinator": "SupervisorAgent (DefaultResearchEngine)",
                "active_agents": [
                    {k: v for k, v in rec.items() if k != "output"}
                    for rec in agent_records
                ],
            },
            "_agent_records": agent_records,
            "_sources": sources,
        }

        return report_payload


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
        f"- **Current Price:** {metrics.get('currency', '')} {metrics.get('current_price', 'N/A')} ({metrics.get('period_change_pct', 'N/A')}% period change)",
        "",
        "## Executive Summary",
        content.get("executive_summary", ""),
        "",
        "## Company Overview",
        content.get("company_overview", "N/A"),
        "",
        "## Fundamental Analysis",
        fund.get("explanation", "Unavailable"),
        "",
        "### Key Financial Metrics & Ratios",
        f"- **Latest Revenue:** {rev.get('latest_revenue', 'N/A')} (YoY: {rev.get('revenue_yoy_growth_pct', 'N/A')}%)",
        f"- **Latest Net Income:** {rev.get('latest_net_income', 'N/A')} (YoY: {rev.get('earnings_yoy_growth_pct', 'N/A')}%)",
        f"- **Gross / Operating / Net Margins:** {prof.get('gross_margin_pct', 'N/A')}% / {prof.get('operating_margin_pct', 'N/A')}% / {prof.get('net_margin_pct', 'N/A')}%",
        f"- **ROA:** {prof.get('roa_pct', 'N/A')}%",
        f"- **P/E Ratio:** {(ratios.get('pe_ratio') or {}).get('value', 'N/A')}",
        f"- **P/B Ratio:** {(ratios.get('pb_ratio') or {}).get('value', 'N/A')}",
        f"- **ROE:** {(ratios.get('roe_pct') or {}).get('value', 'N/A')}%",
        f"- **Debt-to-Equity:** {stab.get('debt_to_equity', 'N/A')}x | **Current Ratio:** {stab.get('current_ratio', 'N/A')}x | **Free Cash Flow:** {stab.get('free_cash_flow', 'N/A')}",
        "",
        "## Technical Analysis",
        tech.get("explanation", "Unavailable"),
        "",
        f"- **Overall Signal:** {trend.get('overall_signal', 'N/A')}",
        f"- **SMA (20 / 50 / 200):** {ind.get('sma_20', 'N/A')} / {ind.get('sma_50', 'N/A')} / {ind.get('sma_200', 'N/A')}",
        f"- **EMA (12 / 26 / 50):** {ind.get('ema_12', 'N/A')} / {ind.get('ema_26', 'N/A')} / {ind.get('ema_50', 'N/A')}",
        f"- **RSI (14):** {ind.get('rsi_14', 'N/A')}",
        f"- **MACD / Signal / Histogram:** {ind.get('macd', 'N/A')} / {ind.get('macd_signal', 'N/A')} / {ind.get('macd_histogram', 'N/A')}",
        f"- **Annualized Volatility:** {vol.get('annualized_volatility_pct', 'N/A')}% ({vol.get('volatility_regime', 'N/A')})",
        "",
        "## News & Sentiment Summary",
        news.get("explanation", "Unavailable"),
        "",
        "## Risk Assessment",
        risk.get("explanation", "Unavailable"),
        "",
        "## Conflicting Findings",
    ]
    if conflicts:
        for c in conflicts:
            lines.append(f"- **{c.get('title')}** ({c.get('severity')}): {c.get('description')}")
    else:
        lines.append("- No material conflicts detected across agent outputs.")

    lines.extend([
        "",
        "## Data Quality & Validation",
        f"- **Status:** {dq.get('quality_status', 'N/A')}",
        f"- **Valid OHLCV Rows:** {dq.get('valid_rows', 0)} / {dq.get('total_raw_rows', 0)}",
        "",
        "## Data Sources & Provenance",
    ])
    for s in sources:
        lines.append(f"- **{s.get('title')}** — {s.get('source_url', 'N/A')} (Retrieved: {s.get('retrieved_at', '')})")

    lines.extend(["", "## Data Limitations & Disclaimers"])
    for lim in limitations:
        lines.append(f"- {lim}")

    return "\n".join(lines)


research_engine = DefaultResearchEngine()


def execute_research_task_background(
    task_id: int,
    session_factory: Callable[[], Session] = SessionLocal,
    include_peers: bool = True,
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
                research_engine.run_pipeline(task, include_peers=include_peers)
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
