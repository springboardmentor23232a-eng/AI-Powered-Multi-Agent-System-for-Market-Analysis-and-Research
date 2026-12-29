from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import market as mkt
from ..database import get_db
from ..deps import get_current_user
from ..marketdata import get_provider
from ..models import FundamentalAnalysis, NewsAnalysis, ResearchTask, RiskAnalysis, TechnicalAnalysis, User
from ..schemas import Market

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


@router.get("/stock/{ticker}")
def stock_dashboard(ticker: str, market: Market = "NASDAQ", user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Everything the user has researched on one stock (latest result of each agent) plus a live quote, for the stock dashboard."""
    try:
        t = mkt.normalize_symbol(ticker, market)
    except ValueError as e:
        raise HTTPException(422, str(e))

    def latest(model):
        row = db.scalar(select(model).where(model.user_id == user.user_id, model.ticker == t, model.market == market).order_by(model.created_at.desc()).limit(1))
        return {"id": row.analysis_id, "created_at": row.created_at, "result": row.result} if row else None
    quote = None
    q = getattr(get_provider(), "quote", None)
    if q:
        try:
            quote = q(t)
        except Exception:  # noqa: BLE001  a missing live quote must not hide the saved analyses
            quote = None
    task = db.scalar(select(ResearchTask).where(ResearchTask.user_id == user.user_id, ResearchTask.ticker == t, ResearchTask.market == market, ResearchTask.request.is_not(None))
                     .order_by(ResearchTask.created_at.desc()).limit(1))
    return {"ticker": t, "market": market, "quote": quote, "fundamental": latest(FundamentalAnalysis), "technical": latest(TechnicalAnalysis), "news": latest(NewsAnalysis), "risk": latest(RiskAnalysis),
            "task": {"task_id": task.task_id, "status": task.status, "created_at": task.created_at, "has_report": bool(task.report)} if task else None}
