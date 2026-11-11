from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import current_user
from app.core.database import get_db
from app.data.universe import UNIVERSE, search_universe
from app.models import MarketSnapshot, User
from app.services import market_data
from app.services.market_data import ProviderError, YahooProvider, extract_last_completed_price

router = APIRouter(prefix="/stocks", tags=["stocks"])


class StockOverview(BaseModel):
    ticker: str
    name: str
    sector: str | None = None
    industry: str | None = None
    last_close: float | None = None
    prev_close: float | None = None
    change: float | None = None
    change_pct: float | None = None
    as_of: str | None = None
    retrieval_time: str | None = None


class MarketIndexSummary(BaseModel):
    symbol: str
    label: str
    last_close: float
    change: float | None = None
    change_pct: float | None = None
    as_of: str | None = None


def get_provider():
    if settings.data_provider.lower() == "synthetic":
        from app.evaluation.synthetic import SyntheticMarket
        return SyntheticMarket()
    return YahooProvider()


def _check(ticker: str) -> str:
    t = market_data.normalize_ticker(ticker)
    if t not in UNIVERSE:
        raise HTTPException(404, f"{t} is not in the supported NSE research universe")
    return t


@router.get("/search")
def search(q: str = Query(min_length=1), _: User = Depends(current_user)):
    return {"results": search_universe(q)}


@router.get("/indices", response_model=list[MarketIndexSummary])
def market_indices(db: Session = Depends(get_db), _: User = Depends(current_user)):
    """Return cached snapshot data for benchmark indices (NIFTY 50, SENSEX, BANK NIFTY). Never triggers live fetch."""
    INDEX_MAP = {
        "^NSEI": "NIFTY 50",
        "^BSESN": "SENSEX",
        "^NSEBANK": "BANK NIFTY",
    }
    results = []
    for symbol, label in INDEX_MAP.items():
        snap = db.scalar(
            select(MarketSnapshot).where(
                MarketSnapshot.symbol == symbol,
                MarketSnapshot.kind == "prices",
            ).order_by(MarketSnapshot.retrieved_at.desc()).limit(1)
        )
        if snap:
            calc = extract_last_completed_price(snap)
            if calc["last_close"] is not None:
                results.append(MarketIndexSummary(
                    symbol=symbol,
                    label=label,
                    last_close=calc["last_close"],
                    change=calc["change"],
                    change_pct=calc["change_pct"],
                    as_of=calc["as_of"],
                ))
    return results


@router.get("/{ticker}/overview", response_model=StockOverview)
def stock_overview(ticker: str, db: Session = Depends(get_db), _: User = Depends(current_user)):
    """Cached stock overview with last completed session close, change, sector and industry."""
    t = _check(ticker)
    symbol = market_data.provider_symbol(t, "NSE")
    price_snap = db.scalar(
        select(MarketSnapshot).where(
            MarketSnapshot.symbol == symbol,
            MarketSnapshot.kind == "prices",
        ).order_by(MarketSnapshot.retrieved_at.desc()).limit(1)
    )
    if not price_snap:
        raise HTTPException(404, f"No cached market snapshot available for {t}")

    calc = extract_last_completed_price(price_snap)
    fin_snap = db.scalar(
        select(MarketSnapshot).where(
            MarketSnapshot.symbol == symbol,
            MarketSnapshot.kind == "financials",
        ).order_by(MarketSnapshot.retrieved_at.desc()).limit(1)
    )
    sector = None
    industry = None
    if fin_snap and isinstance(fin_snap.payload, dict):
        profile = fin_snap.payload.get("profile", {})
        sector = profile.get("sector")
        industry = profile.get("industry")
    name = UNIVERSE.get(t) or (fin_snap.payload.get("profile", {}).get("longName") if fin_snap and isinstance(fin_snap.payload, dict) else None) or t

    retrieval_iso = (
        price_snap.retrieved_at.isoformat()
        if hasattr(price_snap.retrieved_at, "isoformat")
        else str(price_snap.retrieved_at)
    )

    return StockOverview(
        ticker=t,
        name=name,
        sector=sector,
        industry=industry,
        last_close=calc["last_close"],
        prev_close=calc["prev_close"],
        change=calc["change"],
        change_pct=calc["change_pct"],
        as_of=calc["as_of"],
        retrieval_time=retrieval_iso,
    )


@router.get("/{ticker}/prices")
def prices(ticker: str, period: str = "2y", as_of: date | None = None, db: Session = Depends(get_db),
           provider=Depends(get_provider), _: User = Depends(current_user)):
    try:
        return market_data.get_prices(db, provider, _check(ticker), "NSE", period, as_of)
    except ProviderError as exc:
        raise HTTPException(502, f"Market data unavailable: {exc}")


@router.get("/{ticker}/financials")
def financials(ticker: str, db: Session = Depends(get_db), provider=Depends(get_provider),
               _: User = Depends(current_user)):
    try:
        return market_data.get_financials(db, provider, _check(ticker), "NSE")
    except ProviderError as exc:
        raise HTTPException(502, f"Financial data unavailable: {exc}")
