from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from ..database import User, get_db
from ..market_data import (MARKETS, PERIODS, DataError, fetch_financials, fetch_history, fetch_profile,
                           search_companies)
from ..security import get_current_user

router = APIRouter(prefix="/api/stocks", tags=["stocks"])


def call(fn, *a, **kw):
    try:
        return fn(*a, **kw)
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    except DataError as exc:
        raise HTTPException(exc.status_code, str(exc))


@router.get("/search")
def search(q: str = Query(..., min_length=2), market: Optional[str] = None, user: User = Depends(get_current_user)):
    if market and market not in MARKETS:
        raise HTTPException(400, f"Unsupported market. Use one of {list(MARKETS)}.")
    return {"query": q, "market": market, "results": call(search_companies, q, market)}


@router.get("/{symbol}/history")
def history(symbol: str, market: str = "NSE", period: str = "1y",
            user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return call(fetch_history, db, symbol, market, period, user.user_id)


@router.get("/{symbol}/profile")
def profile(symbol: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return call(fetch_profile, db, symbol, user.user_id)


@router.get("/{symbol}/financials")
def financials(symbol: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return call(fetch_financials, db, symbol, user.user_id)
