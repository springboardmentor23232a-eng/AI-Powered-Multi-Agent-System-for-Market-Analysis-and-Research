"""Stock search and market data endpoints (Module 2)."""

from fastapi import APIRouter, Depends, HTTPException, Query

from app.deps import get_current_user, get_provider
from app.market_data.base import MarketDataProvider, ProviderError, TickerNotFoundError
from app.market_data.markets import AnalysisPeriod, InvalidTickerError, Market, normalize_ticker
from app.market_data.validation import summarize_prices, validate_price_history
from app.models import User

router = APIRouter(prefix="/api/market", tags=["market data"])


def _handle(exc: Exception) -> HTTPException:
    if isinstance(exc, InvalidTickerError):
        return HTTPException(status_code=422, detail=str(exc))
    if isinstance(exc, TickerNotFoundError):
        return HTTPException(status_code=404, detail=str(exc))
    return HTTPException(status_code=502, detail=f"Market data provider error: {exc}")


@router.get("/search")
def search(
    q: str = Query(min_length=1, max_length=64),
    market: Market | None = None,
    _: User = Depends(get_current_user),
    provider: MarketDataProvider = Depends(get_provider),
):
    try:
        results = provider.search(q, market=market)
    except ProviderError as exc:
        raise _handle(exc) from exc
    return {"query": q, "market": market, "results": [r.model_dump() for r in results]}


@router.get("/{ticker}/prices")
def prices(
    ticker: str,
    market: Market,
    period: AnalysisPeriod = AnalysisPeriod.ONE_YEAR,
    _: User = Depends(get_current_user),
    provider: MarketDataProvider = Depends(get_provider),
):
    try:
        history = provider.get_price_history(normalize_ticker(ticker, market), market, period)
    except (InvalidTickerError, ProviderError) as exc:
        raise _handle(exc) from exc
    cleaned, report = validate_price_history(history)
    return {
        "ticker": cleaned.ticker,
        "market": market,
        "period": period,
        "currency": cleaned.currency,
        "bars": [b.model_dump() for b in cleaned.bars],
        "summary": summarize_prices(cleaned),
        "validation": report.model_dump(),
        "source": cleaned.source.model_dump(mode="json"),
    }


@router.get("/{ticker}/profile")
def profile(
    ticker: str,
    market: Market,
    _: User = Depends(get_current_user),
    provider: MarketDataProvider = Depends(get_provider),
):
    try:
        return provider.get_profile(normalize_ticker(ticker, market), market).model_dump(mode="json")
    except (InvalidTickerError, ProviderError) as exc:
        raise _handle(exc) from exc


@router.get("/{ticker}/financials")
def financials(
    ticker: str,
    market: Market,
    _: User = Depends(get_current_user),
    provider: MarketDataProvider = Depends(get_provider),
):
    try:
        return provider.get_financials(normalize_ticker(ticker, market), market).model_dump(mode="json")
    except (InvalidTickerError, ProviderError) as exc:
        raise _handle(exc) from exc
