import re

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import current_user
from app.core.database import get_db
from app.data.universe import UNIVERSE
from app.models import MarketSnapshot, SavedStock, User
from app.schemas.research import ALLOWED_PERIODS
from app.services.market_data import extract_last_completed_price, normalize_ticker, provider_symbol

router = APIRouter(tags=["workspace"])


class WatchlistAdd(BaseModel):
    ticker: str = Field(min_length=1, max_length=32)


class Preferences(BaseModel):
    market: str = Field(default="NSE")
    analysis_period: str = Field(default="2y", pattern=r"^\d+(d|mo|y)$")


@router.get("/watchlist")
def get_watchlist(db: Session = Depends(get_db), user: User = Depends(current_user)):
    preferred_market = (user.preferences or {}).get("market", "NSE")
    rows = db.scalars(select(SavedStock).where(SavedStock.user_id == user.user_id).order_by(SavedStock.created_at)).all()
    symbols = [provider_symbol(r.ticker, preferred_market) for r in rows]
    snapshots = {}
    if symbols:
        for s in db.scalars(
            select(MarketSnapshot).where(
                MarketSnapshot.symbol.in_(symbols),
                MarketSnapshot.kind == "prices",
            ).order_by(MarketSnapshot.retrieved_at.desc())
        ).all():
            if s.symbol not in snapshots:
                snapshots[s.symbol] = s

    result = []
    for r in rows:
        symbol = provider_symbol(r.ticker, preferred_market)
        snap = snapshots.get(symbol)
        if not snap and preferred_market != "NSE":
            snap = db.scalar(
                select(MarketSnapshot).where(
                    MarketSnapshot.symbol == provider_symbol(r.ticker, "NSE"),
                    MarketSnapshot.kind == "prices",
                ).order_by(MarketSnapshot.retrieved_at.desc()).limit(1)
            )
        calc = extract_last_completed_price(snap)
        result.append({
            "ticker": r.ticker,
            "name": UNIVERSE.get(r.ticker),
            "added_at": r.created_at,
            "last_close": calc["last_close"],
            "change": calc["change"],
            "change_pct": calc["change_pct"],
            "as_of": calc["as_of"],
        })
    return result


@router.post("/watchlist", status_code=201)
def add_to_watchlist(body: WatchlistAdd, db: Session = Depends(get_db), user: User = Depends(current_user)):
    t = normalize_ticker(body.ticker)
    if t not in UNIVERSE:
        raise HTTPException(
            404,
            f"'{body.ticker}' is not supported. Veritas currently supports 20 liquid NSE companies, for example TCS, INFY, RELIANCE.",
        )
    if db.scalar(select(SavedStock).where(SavedStock.user_id == user.user_id, SavedStock.ticker == t)):
        raise HTTPException(409, "Already in watchlist")
    db.add(SavedStock(user_id=user.user_id, ticker=t))
    db.commit()
    return {"ticker": t, "name": UNIVERSE[t]}


@router.delete("/watchlist/{ticker}", status_code=204)
def remove_from_watchlist(ticker: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    row = db.scalar(select(SavedStock).where(SavedStock.user_id == user.user_id,
                                             SavedStock.ticker == normalize_ticker(ticker)))
    if row is None:
        raise HTTPException(404, "Not in watchlist")
    db.delete(row)
    db.commit()


@router.get("/preferences")
def get_preferences(user: User = Depends(current_user)):
    return {"market": "NSE", "analysis_period": "2y", **(user.preferences or {})}


@router.put("/preferences")
def put_preferences(body: Preferences, db: Session = Depends(get_db), user: User = Depends(current_user)):
    market = body.market.upper()
    if market not in ("NSE", "BSE"):
        raise HTTPException(422, f"Market '{market}' is not supported. Supported exchanges: NSE, BSE.")
    if body.analysis_period not in ALLOWED_PERIODS:
        raise HTTPException(422, f"Analysis period '{body.analysis_period}' is not supported. Supported periods: {', '.join(ALLOWED_PERIODS)}")
    user.preferences = {"market": market, "analysis_period": body.analysis_period}
    db.add(user)
    db.commit()
    return user.preferences
