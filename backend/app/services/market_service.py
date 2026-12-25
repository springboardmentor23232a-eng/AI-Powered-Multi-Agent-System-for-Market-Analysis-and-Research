"""Market data service powered by yfinance for NSE/BSE and NYSE/Nasdaq stocks."""

from datetime import datetime, timezone
import time
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd
import yfinance as yf

from app.schemas.stock import (
    CompanyProfile,
    DataValidationReport,
    FinancialStatementTable,
    OHLCVPoint,
    StockFinancialsResponse,
    StockHistoryResponse,
    StockQuoteResponse,
    StockSearchItem,
    StockSearchResponse,
)

# Exchange codes commonly returned by Yahoo Finance for supported markets
INDIA_EXCHANGES = {"NSI", "NSE", "BSE", "BOM"}
US_EXCHANGES = {"NMS", "NGM", "NCM", "NAS", "NASDAQ", "NYQ", "NYSE", "ASE", "PCX"}

# Lightweight in-memory TTL cache (seconds) to avoid duplicate Yahoo Finance rate-limit hits
_HISTORY_CACHE: Dict[Tuple[str, str, str], Tuple[float, Any]] = {}
_CACHE_TTL_SECONDS = 120


def _classify_market(symbol: str, exchange: Optional[str]) -> str:
    """Classify a ticker into INDIA (NSE/BSE), US (NYSE/Nasdaq), or OTHER."""
    upper_symbol = symbol.upper()
    upper_exchange = (exchange or "").upper()

    if upper_symbol.endswith(".NS") or upper_symbol.endswith(".BO") or upper_exchange in INDIA_EXCHANGES:
        return "INDIA"
    if upper_exchange in US_EXCHANGES:
        return "US"
    return "OTHER"


def _yahoo_finance_url(symbol: str) -> str:
    """Build a verifiable Yahoo Finance reference URL for source attribution."""
    return f"https://finance.yahoo.com/quote/{symbol}"


def _probe_direct_ticker(symbol: str) -> Optional[StockSearchItem]:
    """Attempt direct lookup for an exact ticker symbol via yf.Ticker."""
    try:
        ticker_obj = yf.Ticker(symbol)
        info = ticker_obj.info or {}
        fast = getattr(ticker_obj, "fast_info", None)

        has_price = fast is not None and getattr(fast, "last_price", None) is not None
        short_name = info.get("shortName") or info.get("longName")
        if not has_price and not short_name:
            return None

        exchange = info.get("exchange") or (getattr(fast, "exchange", None) if fast else None)
        return StockSearchItem(
            symbol=symbol.upper(),
            company_name=short_name or symbol.upper(),
            exchange=exchange,
            market=_classify_market(symbol, exchange),
            quote_type=info.get("quoteType", "EQUITY"),
            sector=info.get("sector"),
            source_url=_yahoo_finance_url(symbol.upper()),
        )
    except Exception:
        return None


def search_stocks(
    query: str,
    market: str = "ALL",
    limit: int = 10,
) -> StockSearchResponse:
    """Search stocks by company name or ticker across NSE/BSE and NYSE/Nasdaq."""
    cleaned_query = query.strip()
    market_filter = market.upper()
    results: List[StockSearchItem] = []
    seen_symbols = set()

    try:
        search = yf.Search(cleaned_query, max_results=max(limit * 2, 15))
        quotes = getattr(search, "quotes", []) or []

        for item in quotes:
            symbol = item.get("symbol")
            quote_type = item.get("quoteType", "")
            if not symbol or quote_type not in ("EQUITY", "ETF", ""):
                continue

            exchange = item.get("exchange")
            classified_market = _classify_market(symbol, exchange)

            if market_filter in ("INDIA", "US") and classified_market != market_filter:
                continue

            if symbol not in seen_symbols:
                seen_symbols.add(symbol)
                results.append(
                    StockSearchItem(
                        symbol=symbol,
                        company_name=item.get("longname") or item.get("shortname") or symbol,
                        exchange=exchange,
                        market=classified_market,
                        quote_type=quote_type or "EQUITY",
                        sector=item.get("sector"),
                        source_url=_yahoo_finance_url(symbol),
                    )
                )

            if len(results) >= limit:
                break
    except Exception:
        pass

    if not results and " " not in cleaned_query:
        candidates = [cleaned_query.upper()]
        if market_filter in ("ALL", "INDIA") and "." not in cleaned_query:
            candidates.extend([f"{cleaned_query.upper()}.NS", f"{cleaned_query.upper()}.BO"])

        for candidate in candidates:
            if candidate in seen_symbols:
                continue
            probed = _probe_direct_ticker(candidate)
            if probed:
                if market_filter in ("INDIA", "US") and probed.market != market_filter:
                    continue
                seen_symbols.add(probed.symbol)
                results.append(probed)
                if len(results) >= limit:
                    break

    return StockSearchResponse(
        query=cleaned_query,
        market_filter=market_filter,
        count=len(results),
        source="yfinance",
        fetched_at=datetime.now(timezone.utc),
        results=results,
    )


def get_stock_quote(ticker: str) -> Optional[StockQuoteResponse]:
    """Fetch basic live/latest quote and company profile for a single ticker."""
    symbol = ticker.strip().upper()
    ticker_obj = yf.Ticker(symbol)

    info = {}
    try:
        info = ticker_obj.info or {}
    except Exception:
        info = {}

    fast = getattr(ticker_obj, "fast_info", None)

    def _fast_get(attr: str):
        try:
            return getattr(fast, attr, None) if fast is not None else None
        except Exception:
            return None

    current_price = info.get("currentPrice") or info.get("regularMarketPrice") or _fast_get("last_price")
    previous_close = info.get("previousClose") or _fast_get("previous_close")
    day_high = info.get("dayHigh") or _fast_get("day_high")
    day_low = info.get("dayLow") or _fast_get("day_low")
    volume = info.get("volume") or _fast_get("last_volume")
    market_cap = info.get("marketCap") or _fast_get("market_cap")
    company_name = info.get("longName") or info.get("shortName")
    exchange = info.get("exchange") or _fast_get("exchange")
    currency = info.get("currency") or _fast_get("currency")

    if current_price is None and company_name is None:
        return None

    candidate_fields = {
        "company_name": company_name,
        "current_price": current_price,
        "previous_close": previous_close,
        "volume": volume,
        "market_cap": market_cap,
        "sector": info.get("sector"),
    }
    missing_fields = [field for field, value in candidate_fields.items() if value is None]

    return StockQuoteResponse(
        symbol=symbol,
        company_name=company_name,
        exchange=exchange,
        currency=currency,
        current_price=float(current_price) if current_price is not None else None,
        previous_close=float(previous_close) if previous_close is not None else None,
        day_high=float(day_high) if day_high is not None else None,
        day_low=float(day_low) if day_low is not None else None,
        volume=int(volume) if volume is not None else None,
        market_cap=float(market_cap) if market_cap is not None else None,
        sector=info.get("sector"),
        industry=info.get("industry"),
        missing_fields=missing_fields,
        source="yfinance",
        source_url=_yahoo_finance_url(symbol),
        fetched_at=datetime.now(timezone.utc),
    )


def get_stock_history(
    ticker: str,
    period: str = "1y",
    interval: str = "1d",
) -> Optional[StockHistoryResponse]:
    """Fetch historical OHLCV data and validate missing values & duplicate dates."""
    symbol = ticker.strip().upper()
    cache_key = (symbol, period, interval)
    cached = _HISTORY_CACHE.get(cache_key)
    if cached and (time.time() - cached[0]) < _CACHE_TTL_SECONDS:
        return cached[1]

    ticker_obj = yf.Ticker(symbol)

    try:
        df = ticker_obj.history(period=period, interval=interval, auto_adjust=False)
    except Exception:
        df = None

    if df is None or df.empty:
        return None

    raw_rows = len(df)
    warnings: List[str] = []

    # Normalize index to clean YYYY-MM-DD date strings so duplicate dates are caught reliably
    df = df.copy()
    df["DateStr"] = pd.to_datetime(df.index).strftime("%Y-%m-%d")

    # Check and remove duplicate trading dates (keep latest entry)
    before_dedup = len(df)
    df = df.drop_duplicates(subset=["DateStr"], keep="last")
    duplicate_dates_removed = before_dedup - len(df)
    if duplicate_dates_removed > 0:
        warnings.append(f"Removed {duplicate_dates_removed} duplicate date row(s).")

    # Validate required OHLCV columns and remove rows with missing prices
    required_cols = ["Open", "High", "Low", "Close"]
    before_dropna = len(df)
    df = df.dropna(subset=required_cols)
    missing_ohlcv_rows_removed = before_dropna - len(df)
    if missing_ohlcv_rows_removed > 0:
        warnings.append(f"Removed {missing_ohlcv_rows_removed} row(s) with missing OHLC prices.")

    # Fill missing volume with 0 and warn if any occurred
    if "Volume" in df.columns and df["Volume"].isna().any():
        na_vol = int(df["Volume"].isna().sum())
        df["Volume"] = df["Volume"].fillna(0)
        warnings.append(f"Filled {na_vol} missing volume value(s) with 0.")

    df = df.sort_values("DateStr")

    points = [
        OHLCVPoint(
            date=row["DateStr"],
            open=round(float(row["Open"]), 4),
            high=round(float(row["High"]), 4),
            low=round(float(row["Low"]), 4),
            close=round(float(row["Close"]), 4),
            volume=int(row["Volume"]) if pd.notna(row.get("Volume")) else 0,
        )
        for _, row in df.iterrows()
    ]

    currency = None
    try:
        fast = getattr(ticker_obj, "fast_info", None)
        currency = getattr(fast, "currency", None) if fast else None
    except Exception:
        pass

    validation = DataValidationReport(
        raw_rows=raw_rows,
        clean_rows=len(points),
        duplicate_dates_removed=duplicate_dates_removed,
        missing_ohlcv_rows_removed=missing_ohlcv_rows_removed,
        is_valid=len(points) > 0,
        warnings=warnings,
    )

    response = StockHistoryResponse(
        symbol=symbol,
        period=period,
        interval=interval,
        currency=currency,
        validation=validation,
        data=points,
        source="yfinance",
        source_url=f"{_yahoo_finance_url(symbol)}/history",
        fetched_at=datetime.now(timezone.utc),
    )
    _HISTORY_CACHE[cache_key] = (time.time(), response)
    return response


def _format_statement(df: Optional[pd.DataFrame], max_rows: int = 15) -> FinancialStatementTable:
    """Convert a yfinance financial DataFrame into a clean JSON-friendly table."""
    if df is None or df.empty:
        return FinancialStatementTable(dates=[], rows=[])

    # Columns in yfinance financial DataFrames are reporting timestamps
    limited = df.iloc[:max_rows, :4]
    date_cols = [
        col.strftime("%Y-%m-%d") if hasattr(col, "strftime") else str(col)
        for col in limited.columns
    ]

    rows: List[Dict[str, Any]] = []
    for metric_name, series in limited.iterrows():
        row_entry: Dict[str, Any] = {"metric": str(metric_name)}
        for col_label, val in zip(date_cols, series.values):
            row_entry[col_label] = None if pd.isna(val) else float(val)
        rows.append(row_entry)

    return FinancialStatementTable(dates=date_cols, rows=rows)


def get_company_financials(ticker: str) -> Optional[StockFinancialsResponse]:
    """Fetch company profile plus annual Income Statement, Balance Sheet, and Cash Flow."""
    symbol = ticker.strip().upper()
    ticker_obj = yf.Ticker(symbol)

    try:
        info = ticker_obj.info or {}
    except Exception:
        info = {}

    if not info and getattr(ticker_obj, "fast_info", None) is None:
        return None

    profile = CompanyProfile(
        symbol=symbol,
        company_name=info.get("longName") or info.get("shortName"),
        exchange=info.get("exchange"),
        currency=info.get("currency"),
        sector=info.get("sector"),
        industry=info.get("industry"),
        website=info.get("website"),
        country=info.get("country"),
        full_time_employees=info.get("fullTimeEmployees"),
        business_summary=info.get("longBusinessSummary"),
    )

    income_df = getattr(ticker_obj, "financials", None)
    balance_df = getattr(ticker_obj, "balance_sheet", None)
    cashflow_df = getattr(ticker_obj, "cashflow", None)

    income_table = _format_statement(income_df)
    balance_table = _format_statement(balance_df)
    cashflow_table = _format_statement(cashflow_df)

    missing_sections: List[str] = []
    if not profile.business_summary:
        missing_sections.append("business_summary")
    if not income_table.rows:
        missing_sections.append("income_statement")
    if not balance_table.rows:
        missing_sections.append("balance_sheet")
    if not cashflow_table.rows:
        missing_sections.append("cash_flow")

    if profile.company_name is None and len(missing_sections) == 4:
        return None

    return StockFinancialsResponse(
        symbol=symbol,
        profile=profile,
        income_statement=income_table,
        balance_sheet=balance_table,
        cash_flow=cashflow_table,
        missing_sections=missing_sections,
        source="yfinance",
        source_url=f"{_yahoo_finance_url(symbol)}/financials",
        fetched_at=datetime.now(timezone.utc),
    )
