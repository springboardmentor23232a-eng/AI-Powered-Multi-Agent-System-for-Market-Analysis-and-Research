import datetime
import json
import logging
from typing import Dict, Any, Optional
from sqlalchemy.orm import Session

from app.agents.fundamental_agent import FundamentalAnalysisAgent
from app.agents.technical_agent import TechnicalAnalysisAgent
from app.agents.news_agent import NewsSentimentAgent
from app.agents.risk_agent import RiskAnalysisAgent
from app.models import AgentResult, ResearchTask

logger = logging.getLogger(__name__)

class MultiAgentOrchestrator:
    """
    Coordinates individual agent runs for Module 2 / Milestone 2.
    Executes Fundamental, Technical, News & Sentiment, and Risk agents,
    cross-references their outputs, and optionally persists results to PostgreSQL.
    """
    def __init__(self):
        self.fundamental_agent = FundamentalAnalysisAgent()
        self.technical_agent = TechnicalAnalysisAgent()
        self.news_agent = NewsSentimentAgent()
        self.risk_agent = RiskAnalysisAgent()

    def run_all_agents(
        self,
        ticker: str,
        market: str = "NSE",
        period: str = "1 Year",
        task_id: Optional[int] = None,
        db: Optional[Session] = None
    ) -> Dict[str, Any]:
        clean_ticker = ticker.strip().upper()
        clean_market = market.strip().upper()
        logger.info(f"Orchestrating agents for {clean_ticker} on {clean_market} ({period})...")

        # 1. Execute Fundamental Agent
        fundamental_output = self.fundamental_agent.analyze(
            ticker=clean_ticker,
            market=clean_market,
            period=period
        )

        # 2. Execute Technical Agent
        technical_output = self.technical_agent.analyze(
            ticker=clean_ticker,
            market=clean_market,
            period=period
        )

        # 3. Execute News & Sentiment Agent
        news_output = self.news_agent.analyze(
            ticker=clean_ticker,
            market=clean_market,
            period=period
        )

        # 4. Execute Risk Agent (with cross-agent context for conflict detection)
        risk_output = self.risk_agent.analyze(
            ticker=clean_ticker,
            market=clean_market,
            period=period,
            fundamental_data=fundamental_output,
            technical_data=technical_output,
            sentiment_data=news_output
        )

        # 5. Persist to PostgreSQL `agent_results` table if task_id & db session are present
        if task_id and db:
            try:
                results_to_save = [
                    (self.fundamental_agent.name, fundamental_output),
                    (self.technical_agent.name, technical_output),
                    (self.news_agent.name, news_output),
                    (self.risk_agent.name, risk_output),
                ]
                for agent_name, out in results_to_save:
                    db_result = AgentResult(
                        task_id=task_id,
                        agent_name=agent_name,
                        status="Completed",
                        output_json=json.dumps(out)
                    )
                    db.add(db_result)
                
                # Also mark task status as Completed
                task = db.query(ResearchTask).filter(ResearchTask.task_id == task_id).first()
                if task:
                    task.status = "Completed"
                    task.completed_at = datetime.datetime.now(datetime.timezone.utc)
                
                db.commit()
                logger.info(f"Successfully persisted agent outputs to DB for task_id={task_id}")
            except Exception as e:
                logger.error(f"Failed to persist agent results to database: {e}")
                db.rollback()

        return {
            "ticker": clean_ticker,
            "market": clean_market,
            "period": period,
            "fundamental": fundamental_output,
            "technical": technical_output,
            "news_sentiment": news_output,
            "risk_analysis": risk_output,
            "status": "Completed",
            "completed_at": datetime.datetime.now(datetime.timezone.utc).isoformat()
        }

