import logging
from datetime import datetime, timezone
from typing import Any, Callable, Dict, Optional
from sqlalchemy.orm import Session
from app.models.research import ResearchReport, ResearchSession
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
from app.services.ai_report_generator import AIReportGenerator
from app.services.langgraph_supervisor import FinCrewLangGraphSupervisor
from app.services.market_data import fetch_stock_market_data
from app.services.market_data_cache import get_cached_stock_market_data

logger = logging.getLogger("fincrew.orchestrator")


class ResearchOrchestrator:
    """
    Coordinates the multi-agent stock research pipeline using a genuine compiled
    LangGraph StateGraph Supervisor (FinCrewLangGraphSupervisor).
    """

    def __init__(
        self,
        market_agent: Optional[MarketResearchAgent] = None,
        financial_agent: Optional[FinancialAnalysisAgent] = None,
        technical_agent: Optional[TechnicalAnalysisAgent] = None,
        sentiment_agent: Optional[SentimentAnalysisAgent] = None,
        risk_agent: Optional[RiskAnalysisAgent] = None,
        market_data_service: Optional[Callable[..., StockMarketData]] = None,
        llm_caller: Optional[Callable[..., str]] = None,
        max_retries: int = 2,
    ):
        self.market_agent = market_agent or MarketResearchAgent()
        self.financial_agent = financial_agent or FinancialAnalysisAgent()
        self.technical_agent = technical_agent or TechnicalAnalysisAgent()
        self.sentiment_agent = sentiment_agent or SentimentAnalysisAgent()
        self.risk_agent = risk_agent or RiskAnalysisAgent()
        self.market_data_service = market_data_service or get_cached_stock_market_data
        self.llm_caller = llm_caller
        self.max_retries = max_retries
        self.supervisor = FinCrewLangGraphSupervisor(
            market_agent=self.market_agent,
            financial_agent=self.financial_agent,
            technical_agent=self.technical_agent,
            sentiment_agent=self.sentiment_agent,
            risk_agent=self.risk_agent,
            market_data_service=self.market_data_service,
            max_retries=self.max_retries,
        )

    def run(self, session_id: int, db: Session) -> Optional[ResearchReport]:
        """
        Executes the compiled LangGraph research workflow for an existing ResearchSession.
        Updates session status through IN_PROGRESS to COMPLETED or FAILED and persists report + supervisor telemetry.
        """
        session = db.query(ResearchSession).filter(ResearchSession.id == session_id).first()
        if not session:
            raise ValueError(f"Research session with ID {session_id} not found.")

        ticker = session.ticker
        period = getattr(session, "analysis_period", None) or "1y"

        # 1. Update session status to IN_PROGRESS & initialize genuine 6-agent telemetry
        session.status = "IN_PROGRESS"
        session.error_message = None
        session.workflow_telemetry = FinCrewLangGraphSupervisor.build_telemetry_snapshot(
            {"ticker": ticker, "analysis_period": period, "agent_status": {k: "PENDING" for k in ("market_research", "financial_analysis", "technical_analysis", "sentiment_analysis", "risk_analysis")}},
            last_node="supervisor_plan",
        )
        db.commit()
        db.refresh(session)
        logger.info("Started LangGraph research pipeline for session %d (Ticker: %s, Period: %s)", session.id, ticker, period)

        def _persist_telemetry(snapshot: Dict[str, Any]) -> None:
            try:
                session.workflow_telemetry = snapshot
                db.add(session)
                db.commit()
            except Exception as tele_exc:
                db.rollback()
                logger.debug("Telemetry commit skipped: %s", tele_exc)

        # 2. Invoke Compiled LangGraph StateGraph with live telemetry updates
        final_state = self.supervisor.invoke(
            {
                "session_id": session.id,
                "ticker": ticker,
                "analysis_period": period,
                "max_retries": self.max_retries,
            },
            progress_callback=_persist_telemetry,
        )

        # 3. Handle Market Data Retrieval Failure
        market_data: Optional[StockMarketData] = final_state.get("market_data")
        if market_data is None:
            error_msg = final_state.get("market_data_error") or "Failed to acquire market data."
            logger.error("LangGraph pipeline aborted market data acquisition for session %d (%s): %s", session.id, ticker, error_msg)
            session.status = "FAILED"
            session.error_message = error_msg
            session.workflow_telemetry = FinCrewLangGraphSupervisor.build_telemetry_snapshot(
                final_state, last_node="acquire_market_data"
            )
            session.completed_at = datetime.now(timezone.utc)
            db.commit()
            return None

        session.company_name = final_state.get("company_name") or market_data.profile.company_name or ticker
        db.commit()

        # 4. Extract Evaluated Agent Outputs & Supervisor Consensus
        market_output: MarketResearchOutput = final_state["market_output"]
        financial_output: FinancialAnalysisOutput = final_state["financial_output"]
        technical_output: TechnicalAnalysisOutput = final_state["technical_output"]
        sentiment_output: SentimentAnalysisOutput = final_state["sentiment_output"]
        risk_output: RiskAnalysisOutput = final_state["risk_output"]
        consensus: Dict[str, Any] = final_state["consensus_decision"]

        recommendation = consensus["recommendation"]
        target_price = consensus["target_price"]
        confidence_score = consensus["confidence_score"]
        executive_summary = consensus["executive_summary"]
        current_price = market_data.price.current_price

        # 5. Persist Research Report in PostgreSQL
        existing_report = (
            db.query(ResearchReport)
            .filter(ResearchReport.session_id == session.id)
            .first()
        )
        if existing_report:
            db.delete(existing_report)
            db.flush()

        fundamental_payload = financial_output.model_dump()
        market_research_payload = market_output.model_dump()
        fundamental_payload["market_research"] = market_research_payload
        technical_payload = technical_output.model_dump()
        sentiment_payload = sentiment_output.model_dump()
        risk_payload = risk_output.model_dump()

        fetched_dt = None
        try:
            if getattr(market_data, "fetched_at", None):
                fetched_dt = datetime.fromisoformat(str(market_data.fetched_at).replace("Z", "+00:00"))
        except Exception:
            fetched_dt = datetime.now(timezone.utc)

        supervisor_payload = {
            "orchestrator": "LangGraph StateGraph Supervisor",
            "request_understanding": final_state.get("request_understanding", {}),
            "workflow_plan": final_state.get("workflow_plan", []),
            "agent_status": final_state.get("agent_status", {}),
            "agent_timings_ms": final_state.get("agent_timings_ms", {}),
            "agent_retry_counts": final_state.get("agent_retry_counts", {}),
            "agent_errors": final_state.get("agent_errors", {}),
            "validation_passed": final_state.get("validation_passed", True),
            "validation_notes": final_state.get("validation_notes", []),
            "detected_conflicts": final_state.get("detected_conflicts", []),
            "execution_trace": final_state.get("execution_trace", []),
            "data_quality": market_data.data_quality.model_dump() if getattr(market_data, "data_quality", None) else {},
        }

        # Generate Module 8 Consolidated AI Research Dossier ONLY after LangGraph synthesis finishes
        req_info = final_state.get("request_understanding") or {}
        ai_report_payload = AIReportGenerator.generate(
            ticker=ticker,
            company_name=session.company_name or ticker,
            market=req_info.get("market"),
            currency=req_info.get("currency") or getattr(market_data.price, "currency", None),
            exchange=None,
            analysis_period=period,
            current_price=current_price,
            target_price=target_price,
            recommendation=recommendation,
            confidence_score=confidence_score,
            executive_summary_facts=executive_summary,
            fundamental_data=fundamental_payload,
            market_research_data=market_research_payload,
            technical_data=technical_payload,
            sentiment_data=sentiment_payload,
            risk_data=risk_payload,
            supervisor_data=supervisor_payload,
            data_source=getattr(market_data, "data_source", "Yahoo Finance (yfinance)"),
            data_fetched_at=getattr(market_data, "fetched_at", None),
            llm_caller=self.llm_caller,
        )

        report = ResearchReport(
            session_id=session.id,
            ticker=ticker,
            company_name=session.company_name or ticker,
            current_price=current_price,
            target_price=target_price,
            recommendation=recommendation,
            confidence_score=confidence_score,
            executive_summary=executive_summary,
            fundamental_data=fundamental_payload,
            technical_data=technical_payload,
            sentiment_data=sentiment_payload,
            risk_data=risk_payload,
            supervisor_data=supervisor_payload,
            ai_report_data=ai_report_payload,
            data_source=getattr(market_data, "data_source", "Yahoo Finance (yfinance)"),
            data_fetched_at=fetched_dt,
        )
        db.add(report)

        # 6. Mark Session COMPLETED
        session.status = "COMPLETED"
        session.error_message = None
        session.completed_at = datetime.now(timezone.utc)

        db.commit()
        db.refresh(session)
        db.refresh(report)

        logger.info(
            "LangGraph pipeline completed for session %d (%s): %s (conflicts=%d)",
            session.id,
            ticker,
            recommendation,
            len(supervisor_payload["detected_conflicts"]),
        )
        return report


def run_research_background(session_id: int) -> None:
    """
    Background worker task executed by FastAPI BackgroundTasks.
    Spawns an isolated database session, triggers the orchestrator,
    and guarantees proper database connection cleanup.
    """
    from app.database import SessionLocal

    db = SessionLocal()
    try:
        orchestrator = ResearchOrchestrator()
        orchestrator.run(session_id=session_id, db=db)
    except Exception as exc:
        logger.exception("Unexpected background research failure for session %d: %s", session_id, exc)
        try:
            session = db.query(ResearchSession).filter(ResearchSession.id == session_id).first()
            if session:
                session.status = "FAILED"
                session.error_message = f"Background execution error: {str(exc)}"
                session.completed_at = datetime.now(timezone.utc)
                db.commit()
        except Exception:
            db.rollback()
    finally:
        db.close()

