"""Stock market data endpoints: search, quote, history, and financials."""

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.models.user import User
from app.schemas.stock import (
    StockFinancialsResponse,
    StockHistoryResponse,
    StockQuoteResponse,
    StockSearchResponse,
)
from app.services.financial_service import get_stock_financials
from app.services.stock_service import (
    MarketDataError,
    TickerNotFoundError,
    get_stock_history,
    get_stock_quote,
    search_stocks,
)
from app.utils.security import get_current_user, redact_sensitive_text

router = APIRouter(prefix="/api/stocks", tags=["Stocks"])


@router.get("/search", response_model=StockSearchResponse)
def search_stock_symbols(
    q: str = Query(..., min_length=1, max_length=64, description="Company name or ticker symbol"),
    market: str = Query(default="ALL", description="ALL, US, NYSE, NASDAQ, NSE, or BSE"),
    limit: int = Query(default=10, ge=1, le=25),
    _current_user: User = Depends(get_current_user),
):
    """Search for publicly traded tickers by name or symbol."""
    return search_stocks(query=q, market=market, limit=limit)


@router.get("/{ticker}/quote", response_model=StockQuoteResponse)
def fetch_quote(
    ticker: str,
    market: str | None = Query(default=None, description="Optional market hint (US, NYSE, NASDAQ, NSE, BSE)"),
    _current_user: User = Depends(get_current_user),
):
    """Retrieve the latest available quote and company profile."""
    try:
        return get_stock_quote(ticker=ticker, market=market)
    except TickerNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=redact_sensitive_text(str(exc))) from exc
    except MarketDataError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=redact_sensitive_text(str(exc))) from exc


@router.get("/{ticker}/history", response_model=StockHistoryResponse)
def fetch_history(
    ticker: str,
    period: str = Query(default="1y", pattern="^(1mo|3mo|6mo|1y|2y|5y)$"),
    interval: str = Query(default="1d", pattern="^(1d|1wk)$"),
    market: str | None = Query(default=None),
    _current_user: User = Depends(get_current_user),
):
    """Retrieve historical OHLCV bars and technical indicator series."""
    try:
        history_resp, _ = get_stock_history(
            ticker=ticker, period=period, interval=interval, market=market
        )
        return history_resp
    except TickerNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=redact_sensitive_text(str(exc))) from exc
    except MarketDataError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=redact_sensitive_text(str(exc))) from exc


@router.get("/{ticker}/financials", response_model=StockFinancialsResponse)
def fetch_financials(
    ticker: str,
    market: str | None = Query(default=None),
    include_peers: bool = Query(default=True),
    _current_user: User = Depends(get_current_user),
):
    """Retrieve financial statements and validated valuation/profitability ratios."""
    try:
        return get_stock_financials(ticker=ticker, market=market, include_peers=include_peers)
    except TickerNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=redact_sensitive_text(str(exc))) from exc
    except MarketDataError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=redact_sensitive_text(str(exc))) from exc
