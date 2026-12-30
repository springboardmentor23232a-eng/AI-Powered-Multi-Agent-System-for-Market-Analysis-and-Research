import logging

from fastapi import APIRouter, Depends, HTTPException, Path, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import SavedStock, User
from ..schemas import TICKER_PATTERN, Market, Period, SaveStock
from ..security import current_user
from ..services import market_data as md

router = APIRouter(prefix="/api", tags=["stocks"])
log = logging.getLogger("stocks")


@router.get("/stocks/search")
def search(q: str = Query(min_length=1, max_length=60), market: Market = "NSE", user: User = Depends(current_user)):
    try:
        return md.get_provider().search(q, market)
    except Exception:
        log.exception("search failed")
        raise HTTPException(502, "Stock search provider failed")


@router.get("/stocks/{ticker}/prices")
def prices(ticker: str = Path(pattern=TICKER_PATTERN), market: Market = "NSE", period: Period = "1y",
           user: User = Depends(current_user)):
    try:
        df, issues, meta = md.price_history(md.to_symbol(ticker, market), period)
    except Exception:
        log.exception("price retrieval failed")
        raise HTTPException(502, "Price provider failed")
    if df.empty:
        raise HTTPException(404, "No price data for this ticker")
    rows = [{"date": i.strftime("%Y-%m-%d"), "open": r.Open, "high": r.High, "low": r.Low,
             "close": r.Close, "volume": int(r.Volume)} for i, r in zip(df.index, df.itertuples())]
    return {"rows": rows, "issues": issues, **meta}


@router.get("/watchlist")
def watchlist(user: User = Depends(current_user), db: Session = Depends(get_db)):
    q = select(SavedStock.ticker).where(SavedStock.user_id == user.user_id).order_by(SavedStock.ticker)
    return list(db.scalars(q))


@router.post("/watchlist", status_code=201)
def add(body: SaveStock, user: User = Depends(current_user), db: Session = Depends(get_db)):
    t = body.ticker.upper()
    if not db.scalar(select(SavedStock).where(SavedStock.user_id == user.user_id, SavedStock.ticker == t)):
        db.add(SavedStock(user_id=user.user_id, ticker=t))
        db.commit()
    return {"ticker": t}


@router.delete("/watchlist/{ticker}", status_code=204)
def remove(ticker: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    row = db.scalar(select(SavedStock).where(SavedStock.user_id == user.user_id, SavedStock.ticker == ticker.upper()))
    if row:
        db.delete(row)
        db.commit()
