"""Stock search and market data endpoints (Module 2)."""

from typing import Annotated

from fastapi import APIRouter, HTTPException, Path, Query, status

from app.api.deps import CurrentUser, MarketData, market_data_errors
from app.models.enums import AnalysisPeriod, Market
from app.schemas import TICKER_PATTERN
from app.schemas.market import CompanyProfile, FinancialStatements, PriceHistory, StockSearchResult
from app.services.market_data import MarketDataError

router = APIRouter(prefix="/stocks", tags=["stocks"])

TickerPath = Annotated[str, Path(min_length=1, max_length=20, description="e.g. RELIANCE or AAPL")]


def clean_ticker(ticker: str) -> str:
    cleaned = ticker.strip().upper()
    if not TICKER_PATTERN.fullmatch(cleaned):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Ticker may contain only letters, digits, '.', '-' or '&' (max 20 characters)",
        )
    return cleaned


@router.get("/search", response_model=list[StockSearchResult])
def search_stocks(
    _user: CurrentUser,
    market_data: MarketData,
    q: Annotated[str, Query(min_length=1, max_length=60, description="Company name or ticker")],
    market: Market | None = None,
):
    """Find companies by name or ticker on NSE, BSE, NYSE or Nasdaq."""
    try:
        return market_data.search(q, market)
    except MarketDataError as exc:
        raise market_data_errors(exc) from None


@router.get("/{market}/{ticker}/history", response_model=PriceHistory)
def price_history(
    market: Market,
    ticker: TickerPath,
    _user: CurrentUser,
    market_data: MarketData,
    period: AnalysisPeriod = AnalysisPeriod.ONE_YEAR,
):
    """Daily OHLCV prices after validation, with a data quality report and the source."""
    try:
        return market_data.get_price_history(clean_ticker(ticker), market, period)
    except MarketDataError as exc:
        raise market_data_errors(exc) from None


@router.get("/{market}/{ticker}/profile", response_model=CompanyProfile)
def company_profile(market: Market, ticker: TickerPath, _user: CurrentUser, market_data: MarketData):
    try:
        return market_data.get_profile(clean_ticker(ticker), market)
    except MarketDataError as exc:
        raise market_data_errors(exc) from None


@router.get("/{market}/{ticker}/financials", response_model=FinancialStatements)
def financial_statements(market: Market, ticker: TickerPath, _user: CurrentUser, market_data: MarketData):
    """Annual income statement, balance sheet and cash flow (up to 5 years)."""
    try:
        return market_data.get_financials(clean_ticker(ticker), market)
    except MarketDataError as exc:
        raise market_data_errors(exc) from None
