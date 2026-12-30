"""Run one agent on its own (useful for demos and debugging)."""
import logging

from fastapi import APIRouter, Depends, HTTPException

from ..agents import fundamental, news, technical
from ..agents.schemas import Request
from ..models import User
from ..schemas import TICKER_PATTERN, Market, Period
from ..security import current_user
from fastapi import Path

router = APIRouter(prefix="/api/analysis", tags=["analysis"])
AGENTS = {"fundamental": fundamental.run, "technical": technical.run, "news": news.run}


@router.get("/{agent}/{ticker}")
def analyse(agent: str, ticker: str = Path(pattern=TICKER_PATTERN), market: Market = "NSE", period: Period = "2y",
            user: User = Depends(current_user)):
    if agent not in AGENTS:
        raise HTTPException(404, "Unknown agent")
    try:
        return AGENTS[agent](Request(ticker=ticker, market=market, period=period))
    except Exception:
        logging.getLogger("analysis").exception("agent failed")
        raise HTTPException(502, "Data retrieval failed for this agent")
