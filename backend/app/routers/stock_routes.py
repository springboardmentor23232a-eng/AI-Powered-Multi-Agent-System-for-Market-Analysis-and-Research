from datetime import datetime
import yfinance as yf
from fastapi import APIRouter, Query, HTTPException, status
from typing import List, Optional
import pandas as pd
from app.schemas import (
    HistoricalDataResponse,
    CompanyProfileResponse,
    FinancialStatementsResponse,
    OHLCVRecord,
    ExecutiveOfficer
)
from app.utils.time_series_analysis import compute_time_series_analysis
from app.services.market_data import resolve_symbol, validate_and_clean_ohlcv, search_stocks_live

router = APIRouter(prefix="/stocks", tags=["Stock Data & Analytics Hub (Module 2)"])


def _resolve_ticker_dynamically(ticker: str, market: Optional[str] = None) -> str:
    """
    Dynamically resolves a ticker symbol without any static ticker lists.
    - If market is provided, uses resolve_symbol(ticker, market).
    - If ticker already contains an exchange suffix (e.g. .NS, .BO), uses it directly.
    - Otherwise checks live Yahoo Finance quote for raw symbol vs .NS.
    """
    raw_sym = ticker.strip().upper()
    if market:
        return resolve_symbol(raw_sym, market)
    if "." in raw_sym:
        return raw_sym
    # Try .NS first if it's an Indian equity, else raw US/global symbol
    try:
        ns_sym = f"{raw_sym}.NS"
        fi_ns = yf.Ticker(ns_sym).fast_info
        if getattr(fi_ns, "last_price", None):
            return ns_sym
    except Exception:
        pass
    return raw_sym


@router.get("/search")
def search_stocks_endpoint(
    q: str = Query(..., min_length=1, description="Company name or ticker symbol"),
    market: Optional[str] = Query(None, description="Optional market filter"),
    limit: int = Query(10, ge=1, le=25)
):
    """
    Module 2: Search for companies using their name or ticker symbol via live Yahoo Finance.
    """
    return search_stocks_live(query=q, market=market, limit=limit)


def resolve_market_and_currency(ticker_symbol: str, raw_exchange: str = ""):
    sym = ticker_symbol.upper().strip()
    ex = raw_exchange.upper().strip()

    if sym.endswith(".NS") or "NSI" in ex or "NSE" in ex:
        return "NSE", "NSE (India)", "INR", "₹", False
    elif sym.endswith(".BO") or "BSE" in ex:
        return "BSE", "BSE (India)", "INR", "₹", False
    elif "NYQ" in ex or "NYSE" in ex:
        return "NYSE", "NYSE (US)", "USD", "$", True
    elif "NMS" in ex or "NGM" in ex or "NCM" in ex or "NASDAQ" in ex:
        return "NASDAQ", "NASDAQ (US)", "USD", "$", True
    else:
        if "." not in sym:
            return "NASDAQ", "US Exchange", "USD", "$", True
        return "NSE", "NSE (India)", "INR", "₹", False


@router.get("/{ticker}/historical", response_model=HistoricalDataResponse)
def get_stock_historical_and_tsa(
    ticker: str,
    market: Optional[str] = Query(None, description="Optional market exchange e.g. NSE, BSE, NASDAQ, NYSE"),
    period: str = Query("1y", description="Timeframe horizon: 1mo, 3mo, 6mo, 1y, 5y")
):
    """
    Module 2 Core Feature:
    - Ingests real-time OHLCV historical candle data from yfinance.
    - Validates missing values, duplicate dates, and inconsistent data.
    - Executes Time Series Analysis (SMA 20, SMA 50, SMA 200, Annualized Volatility, Trend Direction).
    - Generates 10-bin return frequency distribution histogram.
    - Records provenance: Data source 'yfinance API' and timestamp.
    """
    raw_sym = ticker.strip().upper()
    retrieval_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    # Map human periods to yfinance period parameter
    period_map = {
        "1 month": "1mo", "1m": "1mo", "1mo": "1mo",
        "3 months": "3mo", "3m": "3mo", "3mo": "3mo",
        "6 months": "6mo", "6m": "6mo", "6mo": "6mo",
        "1 year": "1y", "1y": "1y",
        "5 years": "5y", "5y": "5y"
    }
    yf_period = period_map.get(period.lower().strip(), "1y")

    resolved = _resolve_ticker_dynamically(raw_sym, market)

    try:
        t_obj = yf.Ticker(resolved)
        hist_raw = t_obj.history(period=yf_period)

        # Fallback if .NS failed
        if (hist_raw is None or hist_raw.empty) and resolved.endswith(".NS") and not market:
            resolved = raw_sym
            t_obj = yf.Ticker(resolved)
            hist_raw = t_obj.history(period=yf_period)

        if hist_raw is None or hist_raw.empty:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"No historical market data found for ticker '{ticker}'."
            )

        info = {}
        try:
            info = t_obj.info or {}
        except Exception:
            pass

        name = info.get("shortName") or info.get("longName") or raw_sym
        exchange_raw = info.get("exchange", "")
        resolved_market, exchange, currency, curr_sym, is_us = resolve_market_and_currency(resolved, exchange_raw)

        # Validate missing values, duplicate dates, and inconsistent data
        hist, validation_summary = validate_and_clean_ohlcv(hist_raw)
        if hist.empty:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"No valid OHLCV records remained after data validation for '{ticker}'."
            )

        ohlcv_records: List[OHLCVRecord] = []
        prev_c = None
        for idx, row in hist.iterrows():
            d_str = idx.strftime("%Y-%m-%d") if hasattr(idx, "strftime") else str(idx)[:10]
            c = round(float(row["Close"]), 2)
            o = round(float(row["Open"]), 2)
            h = round(float(row["High"]), 2)
            l = round(float(row["Low"]), 2)
            v = int(row["Volume"])

            chg_pct = None
            if prev_c and prev_c > 0:
                chg_pct = round(((c - prev_c) / prev_c) * 100.0, 2)
            prev_c = c

            ohlcv_records.append(
                OHLCVRecord(
                    date=d_str,
                    open=o,
                    high=h,
                    low=l,
                    close=c,
                    volume=v,
                    change_percent=chg_pct
                )
            )

        tsa_results = compute_time_series_analysis(hist)

        return HistoricalDataResponse(
            ticker=resolved,
            company_name=name,
            market=resolved_market,
            exchange=exchange,
            currency=currency,
            currency_symbol=curr_sym,
            is_us_market=is_us,
            period=yf_period,
            record_count=len(ohlcv_records),
            ohlcv=ohlcv_records,
            time_series_analysis=tsa_results,
            data_validation=validation_summary,
            data_source="yfinance API",
            retrieved_at=f"{retrieval_time} IST"
        )

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Historical data retrieval error: {str(e)}"
        )


@router.get("/{ticker}/profile", response_model=CompanyProfileResponse)
def get_company_profile(
    ticker: str,
    market: Optional[str] = Query(None, description="Optional market exchange e.g. NSE, BSE, NASDAQ, NYSE")
):
    """
    Module 2 Core Feature:
    - Retrieves rich company profile, business description, and key corporate officers.
    - Records provenance: Data Source 'yfinance API' and timestamp.
    """
    raw_sym = ticker.strip().upper()
    retrieval_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    resolved = _resolve_ticker_dynamically(raw_sym, market)

    t_obj = yf.Ticker(resolved)
    info = {}
    try:
        info = t_obj.info or {}
    except Exception:
        pass

    if not info and resolved.endswith(".NS"):
        resolved = raw_sym
        t_obj = yf.Ticker(resolved)
        try:
            info = t_obj.info or {}
        except Exception:
            pass

    raw_name = info.get("shortName") or info.get("longName") or raw_sym
    raw_ex = info.get("exchange", "")
    _, exchange, currency, curr_sym, is_us = resolve_market_and_currency(resolved, raw_ex)

    # Format market cap
    m_cap = float(info.get("marketCap", 0) or 0)
    if is_us:
        formatted_m_cap = f"${m_cap / 1e9:.2f}B" if m_cap >= 1e9 else (f"${m_cap / 1e6:.2f}M" if m_cap >= 1e6 else f"${m_cap:,.0f}")
    else:
        formatted_m_cap = f"₹{m_cap / 1e7:,.2f} Cr" if m_cap >= 1e7 else (f"₹{m_cap / 1e5:,.2f} Lakh" if m_cap >= 1e5 else f"₹{m_cap:,.0f}")

    # Parse corporate officers
    raw_officers = info.get("companyOfficers", []) or []
    executives: List[ExecutiveOfficer] = []
    for off in raw_officers[:6]:
        if off.get("name"):
            executives.append(
                ExecutiveOfficer(
                    name=off.get("name", "Executive"),
                    title=off.get("title", "Corporate Officer"),
                    age=off.get("age")
                )
            )

    div_yield = None
    if info.get("dividendYield"):
        div_yield = round(float(info["dividendYield"]) * 100, 2)

    return CompanyProfileResponse(
        ticker=resolved,
        company_name=raw_name,
        exchange=exchange,
        currency=currency,
        currency_symbol=curr_sym,
        is_us_market=is_us,
        sector=info.get("sector") or "Diversified",
        industry=info.get("industry") or "Financial & Commercial Markets",
        country=info.get("country") or ("India" if not is_us else "United States"),
        website=info.get("website"),
        summary=info.get("longBusinessSummary") or info.get("description") or f"{raw_name} is an active publicly traded enterprise on the {exchange}.",
        market_cap=m_cap,
        market_cap_formatted=formatted_m_cap,
        trailing_pe=round(float(info["trailingPE"]), 2) if info.get("trailingPE") else None,
        forward_pe=round(float(info["forwardPE"]), 2) if info.get("forwardPE") else None,
        beta=round(float(info["beta"]), 2) if info.get("beta") else None,
        fifty_two_week_high=round(float(info["fiftyTwoWeekHigh"]), 2) if info.get("fiftyTwoWeekHigh") else None,
        fifty_two_week_low=round(float(info["fiftyTwoWeekLow"]), 2) if info.get("fiftyTwoWeekLow") else None,
        dividend_yield=div_yield,
        executives=executives,
        data_source="yfinance API",
        retrieved_at=f"{retrieval_time} IST"
    )


@router.get("/{ticker}/financials", response_model=FinancialStatementsResponse)
def get_company_financial_statements(
    ticker: str,
    market: Optional[str] = Query(None, description="Optional market exchange e.g. NSE, BSE, NASDAQ, NYSE")
):
    """
    Module 2 Core Feature:
    - Retrieves available financial statements: Income Statement, Balance Sheet, and Cash Flow.
    - Records provenance: Data Source 'yfinance API' and timestamp.
    """
    raw_sym = ticker.strip().upper()
    retrieval_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    resolved = _resolve_ticker_dynamically(raw_sym, market)

    t_obj = yf.Ticker(resolved)
    info = {}
    try:
        info = t_obj.info or {}
    except Exception:
        pass

    if not info and resolved.endswith(".NS"):
        resolved = raw_sym
        t_obj = yf.Ticker(resolved)
        try:
            info = t_obj.info or {}
        except Exception:
            pass

    raw_name = info.get("shortName") or info.get("longName") or raw_sym
    raw_ex = info.get("exchange", "")
    _, _, currency, curr_sym, _ = resolve_market_and_currency(resolved, raw_ex)

    def dataframe_to_records(df):
        records = []
        if df is not None and not df.empty:
            for metric_name, row in df.iterrows():
                row_data = {"metric": str(metric_name)}
                for col_date, val in row.items():
                    date_key = col_date.strftime("%Y-%m-%d") if hasattr(col_date, "strftime") else str(col_date)[:10]
                    try:
                        row_data[date_key] = float(val) if val is not None and not (isinstance(val, float) and (val != val)) else None
                    except Exception:
                        row_data[date_key] = None
                records.append(row_data)
        return records

    # 1. Income Statement
    income_records = []
    try:
        income_records = dataframe_to_records(t_obj.financials)
    except Exception:
        pass

    # 2. Balance Sheet
    balance_records = []
    try:
        balance_records = dataframe_to_records(t_obj.balance_sheet)
    except Exception:
        pass

    # 3. Cash Flow
    cash_records = []
    try:
        cash_records = dataframe_to_records(t_obj.cashflow)
    except Exception:
        pass

    # Robust fallback from valuation metrics if tables are sparse
    if not income_records:
        income_records = [
            {"metric": "Total Revenue", "Latest": info.get("totalRevenue")},
            {"metric": "Gross Profit", "Latest": info.get("grossProfits")},
            {"metric": "Operating Income", "Latest": info.get("operatingIncome")},
            {"metric": "Net Income to Common", "Latest": info.get("netIncomeToCommon")},
            {"metric": "EBITDA", "Latest": info.get("ebitda")},
        ]

    if not balance_records:
        balance_records = [
            {"metric": "Total Cash & Equivalents", "Latest": info.get("totalCash")},
            {"metric": "Total Debt", "Latest": info.get("totalDebt")},
            {"metric": "Current Ratio", "Latest": info.get("currentRatio")},
            {"metric": "Debt to Equity Ratio", "Latest": info.get("debtToEquity")},
            {"metric": "Book Value", "Latest": info.get("bookValue")},
        ]

    if not cash_records:
        cash_records = [
            {"metric": "Operating Cash Flow", "Latest": info.get("operatingCashflow")},
            {"metric": "Free Cash Flow", "Latest": info.get("freeCashflow")},
        ]

    return FinancialStatementsResponse(
        ticker=resolved,
        company_name=raw_name,
        currency=currency,
        currency_symbol=curr_sym,
        income_statement=income_records[:10],
        balance_sheet=balance_records[:10],
        cash_flow=cash_records[:10],
        data_source="yfinance API",
        retrieved_at=f"{retrieval_time} IST"
    )
