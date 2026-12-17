"""Runs one research task end to end and records every step in the database.

Current steps (Modules 2-6):
  1. market_data           - price history + validation
  2. technical_analysis    - Technical Analysis Agent
  3. fundamental_analysis  - Fundamental Analysis Agent
  4. news_analysis         - News and Sentiment Agent
  5. risk_analysis         - Risk Analysis Agent (uses the results above)
  6. report                - Markdown report from the results above

Module 7 replaces this sequence with the LangGraph Supervisor Agent; the
database records it writes stay the same.
"""

import logging
from datetime import datetime, timezone
from typing import Any

from app import database
from app.agents.fundamental_agent import AGENT_NAME as FUNDAMENTAL_AGENT
from app.agents.fundamental_agent import FundamentalAgentError, FundamentalAnalysisAgent
from app.agents.llm import StructuredLLM, get_llm
from app.agents.news_agent import AGENT_NAME as NEWS_AGENT
from app.agents.news_agent import NewsAgentError, NewsAnalysisAgent
from app.agents.risk_agent import AGENT_NAME as RISK_AGENT
from app.agents.risk_agent import RiskAgentError, RiskAnalysisAgent
from app.agents.technical_agent import AGENT_NAME as TECHNICAL_AGENT
from app.agents.technical_agent import TechnicalAgentError, TechnicalAnalysisAgent
from app.config import get_settings
from app.market_data.base import MarketDataProvider, ProviderError, SourceInfo, content_hash
from app.market_data.markets import AnalysisPeriod, Market
from app.market_data.provider import get_market_data_provider
from app.market_data.validation import summarize_prices, validate_price_history
from app.models import AgentResult, ResearchReport, ResearchTask, SourceDocument, TaskStatus
from app.workflow.report import build_report

log = logging.getLogger(__name__)
MARKET_DATA_AGENT = "market_data"
_USE_DEFAULT = object()


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _add_source(db, task: ResearchTask, src: SourceInfo, seen: set[tuple]) -> None:
    key = (src.source_type, src.url, src.title)
    if key in seen:
        return
    seen.add(key)
    db.add(
        SourceDocument(
            task_id=task.task_id,
            source_type=src.source_type,
            title=src.title[:500],
            source_url=src.url,
            published_at=src.published_at,
            data_as_of=src.data_as_of,
            retrieved_at=src.retrieved_at,
            content_hash=src.content_hash or content_hash(src.model_dump(mode="json")),
        )
    )


def run_research_task(
    task_id: int,
    provider: MarketDataProvider | None = None,
    llm: StructuredLLM | None | object = _USE_DEFAULT,
) -> None:
    provider = provider or get_market_data_provider()
    llm = get_llm() if llm is _USE_DEFAULT else llm
    db = database.new_session()
    try:
        task = db.get(ResearchTask, task_id)
        if task is None or task.status != TaskStatus.PENDING:
            return
        task.status = TaskStatus.PROCESSING
        task.started_at = _now()
        db.commit()

        market = Market(task.market)
        period = AnalysisPeriod(task.requested_period)
        seen_sources: set[tuple] = set()
        tech_obj = fund_obj = news_obj = None  # agent outputs handed to the risk agent
        failures: dict[str, str] = {}

        # ---- Step 1: market data ----
        market_output: dict[str, Any] | None = None
        try:
            history = provider.get_price_history(task.ticker, market, period)
            cleaned, report = validate_price_history(history)
            if not cleaned.bars:
                raise ProviderError("No valid price rows after validation")
            market_output = {
                "ticker": cleaned.ticker,
                "market": market.value,
                "period": period.value,
                "currency": cleaned.currency,
                "summary": summarize_prices(cleaned),
                "validation": report.model_dump(),
                "bars": [b.model_dump() for b in cleaned.bars],
                "source": cleaned.source.model_dump(mode="json"),
            }
            db.add(AgentResult(task_id=task.task_id, agent_name=MARKET_DATA_AGENT, status="completed", output_json=market_output))
            _add_source(db, task, cleaned.source, seen_sources)
        except ProviderError as exc:
            failures[MARKET_DATA_AGENT] = str(exc)
            db.add(AgentResult(task_id=task.task_id, agent_name=MARKET_DATA_AGENT, status="failed", error_message=str(exc)))
            task.status = TaskStatus.FAILED
            task.error_message = f"Market data unavailable for {task.ticker} on {market.value}: {exc}"
            task.completed_at = _now()
            db.commit()
            return
        db.commit()

        # ---- Step 2: technical analysis ----
        technical_output: dict[str, Any] | None = None
        try:
            tech = TechnicalAnalysisAgent(provider, llm).run(task.ticker, market, period)
            tech_obj = tech
            technical_output = tech.model_dump(mode="json")
            db.add(AgentResult(task_id=task.task_id, agent_name=TECHNICAL_AGENT, status="completed", output_json=technical_output))
            for src in tech.sources:
                _add_source(db, task, src, seen_sources)
        except TechnicalAgentError as exc:
            failures[TECHNICAL_AGENT] = str(exc)
            db.add(AgentResult(task_id=task.task_id, agent_name=TECHNICAL_AGENT, status="failed", error_message=str(exc)))
        except Exception as exc:
            log.exception("Technical agent crashed for task %s", task_id)
            failures[TECHNICAL_AGENT] = f"Unexpected error: {exc}"
            db.add(AgentResult(task_id=task.task_id, agent_name=TECHNICAL_AGENT, status="failed", error_message=failures[TECHNICAL_AGENT]))
        db.commit()

        # ---- Step 3: fundamental analysis ----
        fundamental_output: dict[str, Any] | None = None
        try:
            agent = FundamentalAnalysisAgent(provider, llm, max_peers=get_settings().max_peers)
            result = agent.run(task.ticker, market, task.peers)
            fund_obj = result
            fundamental_output = result.model_dump(mode="json")
            task.company_name = result.company_name
            db.add(
                AgentResult(
                    task_id=task.task_id, agent_name=FUNDAMENTAL_AGENT, status="completed", output_json=fundamental_output
                )
            )
            for src in result.sources:
                _add_source(db, task, src, seen_sources)
        except FundamentalAgentError as exc:
            failures[FUNDAMENTAL_AGENT] = str(exc)
            db.add(AgentResult(task_id=task.task_id, agent_name=FUNDAMENTAL_AGENT, status="failed", error_message=str(exc)))
        except Exception as exc:  # an agent bug must not leave the task stuck in Processing
            log.exception("Fundamental agent crashed for task %s", task_id)
            failures[FUNDAMENTAL_AGENT] = f"Unexpected error: {exc}"
            db.add(
                AgentResult(task_id=task.task_id, agent_name=FUNDAMENTAL_AGENT, status="failed", error_message=failures[FUNDAMENTAL_AGENT])
            )
        db.commit()

        # ---- Step 4: news and sentiment ----
        news_output: dict[str, Any] | None = None
        try:
            news = NewsAnalysisAgent(provider).run(task.ticker, market, company_name=task.company_name)
            news_obj = news
            news_output = news.model_dump(mode="json")
            db.add(AgentResult(task_id=task.task_id, agent_name=NEWS_AGENT, status="completed", output_json=news_output))
            for src in news.sources:
                _add_source(db, task, src, seen_sources)
        except NewsAgentError as exc:
            failures[NEWS_AGENT] = str(exc)
            db.add(AgentResult(task_id=task.task_id, agent_name=NEWS_AGENT, status="failed", error_message=str(exc)))
        except Exception as exc:
            log.exception("News agent crashed for task %s", task_id)
            failures[NEWS_AGENT] = f"Unexpected error: {exc}"
            db.add(AgentResult(task_id=task.task_id, agent_name=NEWS_AGENT, status="failed", error_message=failures[NEWS_AGENT]))
        db.commit()

        # ---- Step 5: risk analysis (reads the earlier agents' outputs; a missing one becomes a data issue) ----
        risk_output: dict[str, Any] | None = None
        try:
            risk = RiskAnalysisAgent(provider).run(
                task.ticker, market, technical=tech_obj, fundamental=fund_obj, news=news_obj, failures=dict(failures))
            risk_output = risk.model_dump(mode="json")
            db.add(AgentResult(task_id=task.task_id, agent_name=RISK_AGENT, status="completed", output_json=risk_output))
            for src in risk.sources:
                _add_source(db, task, src, seen_sources)
        except RiskAgentError as exc:
            failures[RISK_AGENT] = str(exc)
            db.add(AgentResult(task_id=task.task_id, agent_name=RISK_AGENT, status="failed", error_message=str(exc)))
        except Exception as exc:
            log.exception("Risk agent crashed for task %s", task_id)
            failures[RISK_AGENT] = f"Unexpected error: {exc}"
            db.add(AgentResult(task_id=task.task_id, agent_name=RISK_AGENT, status="failed", error_message=failures[RISK_AGENT]))
        db.commit()

        # ---- Step 6: report ----
        db.refresh(task)
        # News items are listed with their links and dates in the news section, not repeated under Sources
        sources = [
            {"title": s.title, "source_url": s.source_url, "retrieved_at": s.retrieved_at.isoformat()}
            for s in task.source_documents
            if s.source_type not in ("news", "press_release", "third_party_release")
        ]
        markdown, summary, limitations = build_report(
            task.ticker, task.market, task.requested_period, task.company_name,
            market_output, fundamental_output, failures, sources, technical=technical_output, news=news_output, risk=risk_output,
        )
        db.add(ResearchReport(task_id=task.task_id, report_content=markdown, summary=summary, limitations=limitations))
        task.status = TaskStatus.COMPLETED
        task.completed_at = _now()
        if failures:
            task.error_message = "; ".join(f"{k}: {v}" for k, v in failures.items())
        db.commit()
    except Exception as exc:
        log.exception("Research task %s failed", task_id)
        db.rollback()
        task = db.get(ResearchTask, task_id)
        if task is not None:
            task.status = TaskStatus.FAILED
            task.error_message = f"Unexpected error: {exc}"
            task.completed_at = _now()
            db.commit()
    finally:
        db.close()
