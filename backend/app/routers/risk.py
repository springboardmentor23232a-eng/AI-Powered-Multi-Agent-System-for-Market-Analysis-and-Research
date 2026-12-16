import logging
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session, joinedload

from app.database import get_db
from app.dependencies import get_current_user
from app.models import ResearchAgentExecution, ResearchTask, User
from app.services.risk_analysis import get_risk_service
from app.services.technical_analysis import SUPPORTED_PERIODS

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/risk", tags=["Risk Analysis"])

PeriodQueryPattern = "^(1 Month|3 Months|6 Months|1 Year|5 Years|Max|Maximum)$"


def collect_user_agent_outputs(
    db: Session,
    user_id: str,
    ticker: str,
    market: str,
    task_id: str | None = None,
) -> tuple[dict[str, dict[str, Any] | None], dict[str, dict[str, Any]], str | None]:
    """Gather persisted Fundamental, Technical, and News reports strictly scoped to user_id."""
    reports: dict[str, dict[str, Any] | None] = {
        "fundamental": None,
        "technical": None,
        "news": None,
    }
    meta_map: dict[str, dict[str, Any]] = {
        "fundamental": {"status": "not_requested", "completed_at": None, "error_message": None},
        "technical": {"status": "not_requested", "completed_at": None, "error_message": None},
        "news": {"status": "not_requested", "completed_at": None, "error_message": None},
    }

    if task_id:
        task = (
            db.query(ResearchTask)
            .options(joinedload(ResearchTask.agent_executions), joinedload(ResearchTask.report))
            .filter(ResearchTask.id == task_id, ResearchTask.user_id == user_id)
            .first()
        )
        if not task:
            raise HTTPException(404, "Research task not found.")

        by_type = {ex.agent_type: ex for ex in (task.agent_executions or [])}
        for ag in ("fundamental", "technical", "news"):
            ex = by_type.get(ag)
            if ex is not None:
                meta_map[ag] = {
                    "status": ex.status,
                    "completed_at": ex.completed_at,
                    "error_message": ex.error_message,
                    "task_id": task.id,
                }
                if ex.status == "completed" and isinstance(ex.report_content, dict):
                    reports[ag] = ex.report_content
            elif ag == "fundamental" and task.report is not None and isinstance(task.report.report_content, dict):
                reports["fundamental"] = task.report.report_content
                meta_map["fundamental"] = {
                    "status": "completed" if task.status != "failed" else "failed",
                    "completed_at": task.completed_at or task.report.created_at,
                    "error_message": None,
                    "task_id": task.id,
                }
        return reports, meta_map, task.id

    clean_ticker = ticker.strip().upper()
    market_upper = market.strip().upper()

    tasks = (
        db.query(ResearchTask)
        .options(joinedload(ResearchTask.agent_executions), joinedload(ResearchTask.report))
        .filter(
            ResearchTask.user_id == user_id,
            ResearchTask.ticker == clean_ticker,
            ResearchTask.market == market_upper,
        )
        .order_by(ResearchTask.created_at.desc())
        .all()
    )

    latest_task_id: str | None = tasks[0].id if tasks else None

    for t in tasks:
        by_type = {ex.agent_type: ex for ex in (t.agent_executions or [])}
        for ag in ("fundamental", "technical", "news"):
            ex = by_type.get(ag)
            if ex is not None:
                # Prefer the newest completed report; if none completed yet, record newest status/error
                if reports[ag] is None and ex.status == "completed" and isinstance(ex.report_content, dict):
                    reports[ag] = ex.report_content
                    meta_map[ag] = {
                        "status": ex.status,
                        "completed_at": ex.completed_at,
                        "error_message": None,
                        "task_id": t.id,
                    }
                elif reports[ag] is None and meta_map[ag]["status"] == "not_requested":
                    meta_map[ag] = {
                        "status": ex.status,
                        "completed_at": ex.completed_at,
                        "error_message": ex.error_message,
                        "task_id": t.id,
                    }
            elif ag == "fundamental" and reports["fundamental"] is None and t.report is not None and isinstance(t.report.report_content, dict):
                if t.status != "failed":
                    reports["fundamental"] = t.report.report_content
                    meta_map["fundamental"] = {
                        "status": "completed",
                        "completed_at": t.completed_at or t.report.created_at,
                        "error_message": None,
                        "task_id": t.id,
                    }

    return reports, meta_map, latest_task_id


@router.get("/analyze")
def analyze_risk(
    ticker: str = Query(min_length=1, max_length=32),
    market: str = Query(pattern="^(NSE|BSE|NASDAQ|NYSE)$"),
    period: str = Query(default="1 Year", pattern=PeriodQueryPattern),
    task_id: str | None = Query(default=None, max_length=36),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Run Module 6 Risk Analysis combining live market risk metrics and persisted agent findings."""
    if period not in SUPPORTED_PERIODS:
        raise HTTPException(422, f"Unsupported historical period '{period}'.")

    reports, meta_map, resolved_task_id = collect_user_agent_outputs(
        db=db,
        user_id=user.id,
        ticker=ticker,
        market=market,
        task_id=task_id,
    )

    service = get_risk_service()
    try:
        return service.analyze_stock(
            ticker=ticker,
            market=market,
            period=period,
            fundamental_report=reports["fundamental"],
            fundamental_meta=meta_map["fundamental"],
            technical_report=reports["technical"],
            technical_meta=meta_map["technical"],
            news_report=reports["news"],
            news_meta=meta_map["news"],
            research_task_id=resolved_task_id,
        )
    except ValueError as ve:
        raise HTTPException(400, str(ve))
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Risk analysis endpoint failed for %s (%s)", ticker, market)
        raise HTTPException(502, f"Unable to complete risk analysis: {type(exc).__name__}")
