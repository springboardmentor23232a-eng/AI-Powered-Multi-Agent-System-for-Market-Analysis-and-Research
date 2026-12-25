"""Stock search, quote, historical OHLCV, and financials endpoints powered by yfinance."""

from typing import Any, Dict, Literal
from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.api.deps import get_current_user
from app.schemas.stock import (
    StockFinancialsResponse,
    StockHistoryResponse,
    StockQuoteResponse,
    StockSearchResponse,
)
from app.services.market_service import (
    get_company_financials,
    get_stock_history,
    get_stock_quote,
    search_stocks,
)

router = APIRouter(prefix="/api/stocks", tags=["Stocks"])


@router.get("/search", response_model=StockSearchResponse)
def search_stocks_endpoint(
    q: str = Query(..., min_length=1, max_length=80, description="Company name or ticker symbol"),
    market: Literal["ALL", "INDIA", "US"] = Query(
        "ALL",
        description="Filter by market: ALL, INDIA (NSE/BSE), or US (NYSE/Nasdaq)",
    ),
    limit: int = Query(10, ge=1, le=25, description="Maximum number of results"),
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    """Search stocks by name or ticker across NSE, BSE, NYSE, and Nasdaq."""
    return search_stocks(query=q, market=market, limit=limit)


@router.get("/{ticker}/quote", response_model=StockQuoteResponse)
def get_stock_quote_endpoint(
    ticker: str,
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    """Fetch live/latest quote and metadata for a ticker (e.g., RELIANCE.NS, TCS.BO, AAPL)."""
    quote = get_stock_quote(ticker)
    if quote is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Ticker '{ticker.upper()}' not found on Yahoo Finance.",
        )
    return quote


@router.get("/{ticker}/history", response_model=StockHistoryResponse)
def get_stock_history_endpoint(
    ticker: str,
    period: Literal["1mo", "3mo", "6mo", "1y", "3y", "5y"] = Query(
        "1y",
        description="Historical lookback period",
    ),
    interval: Literal["1d", "1wk", "1mo"] = Query(
        "1d",
        description="OHLCV bar interval",
    ),
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    """Fetch validated historical OHLCV prices (checks missing values & duplicate dates)."""
    history = get_stock_history(ticker=ticker, period=period, interval=interval)
    if history is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No historical OHLCV data available for '{ticker.upper()}'.",
        )
    return history


@router.get("/{ticker}/financials", response_model=StockFinancialsResponse)
def get_stock_financials_endpoint(
    ticker: str,
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    """Fetch company profile and financial statements (Income, Balance Sheet, Cash Flow)."""
    financials = get_company_financials(ticker=ticker)
    if financials is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No company profile or financial statements found for '{ticker.upper()}'.",
        )
    return financials
