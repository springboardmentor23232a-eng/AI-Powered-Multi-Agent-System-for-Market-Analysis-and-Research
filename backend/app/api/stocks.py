from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import current_user
from app.core.config import settings
from app.core.database import get_db
from app.data.markets import get_market, get_market_sectors, get_market_universe, search_market_universe, supported_market_codes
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


def get_provider():
    if settings.data_provider.lower() == "synthetic":
        from app.evaluation.synthetic import SyntheticMarket
        return SyntheticMarket()
    return YahooProvider()


def _check(ticker: str, market: str = "NSE", provider=None) -> tuple[str, str]:
    mkt_code = market.upper()
    mkt = get_market(mkt_code)
    if not mkt or mkt["status"] != "supported":
        supported = ", ".join(supported_market_codes())
        raise HTTPException(422, f"Market '{market}' is not supported. Supported markets: {supported}.")
    t = market_data.normalize_ticker(ticker)
    univ = get_market_universe(mkt_code)
    if t in univ:
        return t, mkt_code
    if provider is not None and hasattr(provider, "verify_symbol"):
        sym = market_data.provider_symbol(t, mkt_code)
        if provider.verify_symbol(sym):
            return t, mkt_code
    raise HTTPException(
        404,
        f"'{ticker}' was not found on {mkt_code}.",
    )


@router.get("/search")
def search(q: str = Query(min_length=1), market: str = Query(default="NSE"),
           provider=Depends(get_provider), _: User = Depends(current_user)):
    mkt_code = market.upper()
    if mkt_code == "ALL":
        results = []
        seen: set[tuple[str, str]] = set()
        for code in supported_market_codes():
            for hit in search_market_universe(q, market=code):
                key = (hit["ticker"], hit["market"])
                if key not in seen:
                    results.append(hit)
                    seen.add(key)
        if not results and hasattr(provider, "search"):
            results = provider.search(q, market="ALL", limit=10)
    else:
        results = search_market_universe(q, market=mkt_code)
        if not results and hasattr(provider, "search"):
            results = provider.search(q, market=mkt_code, limit=10)
    out: dict = {"results": results[:10]}
    if not results:
        out["message"] = f"No matches for '{q}' on {mkt_code}."
    return out


@router.get("/universe")
def universe(market: str = Query(default="NSE"), _: User = Depends(current_user)):
    mkt_code = market.upper()
    mkt = get_market(mkt_code)
    if not mkt or mkt["status"] != "supported":
        supported = ", ".join(supported_market_codes())
        raise HTTPException(422, f"Market '{market}' is not supported. Supported markets: {supported}.")
    univ = get_market_universe(mkt_code)
    sectors = get_market_sectors(mkt_code)
    return {
        "market": mkt_code,
        "items": [
            {"ticker": t, "name": n, "sector": sectors.get(t, "Equities"), "market": mkt_code}
            for t, n in univ.items()
        ],
    }


@router.get("/{ticker}/overview", response_model=StockOverview)
def stock_overview(ticker: str, market: str = Query(default="NSE"), db: Session = Depends(get_db),
                   provider=Depends(get_provider), _: User = Depends(current_user)):
    """Cached stock overview with last completed session close, change, sector and industry."""
    t, mkt_code = _check(ticker, market, provider)
    symbol = market_data.provider_symbol(t, mkt_code)
    price_snap = db.scalar(
        select(MarketSnapshot).where(
            MarketSnapshot.symbol == symbol,
            MarketSnapshot.kind == "prices",
        ).order_by(MarketSnapshot.retrieved_at.desc()).limit(1)
    )
    if not price_snap:
        raise HTTPException(404, f"No cached market snapshot available for {t}")

    calc = extract_last_completed_price(price_snap, market=mkt_code)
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
    univ = get_market_universe(mkt_code)
    name = univ.get(t) or (fin_snap.payload.get("profile", {}).get("longName") if fin_snap and isinstance(fin_snap.payload, dict) else None) or t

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
def prices(ticker: str, period: str = "2y", market: str = "NSE", as_of: date | None = None, db: Session = Depends(get_db),
           provider=Depends(get_provider), _: User = Depends(current_user)):
    t, mkt_code = _check(ticker, market, provider)
    try:
        return market_data.get_prices(db, provider, t, mkt_code, period, as_of)
    except ProviderError as exc:
        raise HTTPException(502, f"Market data unavailable: {exc}")


@router.get("/{ticker}/financials")
def financials(ticker: str, market: str = "NSE", db: Session = Depends(get_db), provider=Depends(get_provider),
               _: User = Depends(current_user)):
    t, mkt_code = _check(ticker, market, provider)
    try:
        return market_data.get_financials(db, provider, t, mkt_code)
    except ProviderError as exc:
        raise HTTPException(502, f"Financial data unavailable: {exc}")
