"""Financial statement retrieval and validated ratio calculation service."""

import logging
from typing import Any
import pandas as pd
import yfinance as yf

from app.config import get_settings
from app.schemas.stock import FinancialPeriodRecord, StockFinancialsResponse
from app.services.stock_service import (
    MarketDataError,
    TickerNotFoundError,
    _extract_safe_info,
    _retry_call,
    normalize_ticker,
    utc_now_iso,
    yahoo_quote_url,
)
from app.utils.calculations import (
    calculate_debt_to_equity,
    calculate_pb_ratio,
    calculate_pe_ratio,
    calculate_profit_margin,
    calculate_roe,
    calculate_yoy_growth,
    safe_divide,
    to_float_or_none,
)

logger = logging.getLogger(__name__)

SECTOR_PEERS: dict[str, list[str]] = {
    "Technology": ["AAPL", "MSFT", "GOOGL", "NVDA", "TCS.NS", "INFY.NS"],
    "Financial Services": ["JPM", "V", "HDFCBANK.NS", "ICICIBANK.NS"],
    "Energy": ["XOM", "CVX", "RELIANCE.NS"],
    "Consumer Cyclical": ["AMZN", "TSLA"],
    "Healthcare": ["JNJ", "PFE", "UNH"],
}


def _first_present(*candidates: Any) -> float | None:
    """Return the first candidate that converts to a finite float.

    Unlike ``or``-chains, a legitimate 0.0 from a provider is preserved and only
    truly missing/invalid values fall through to later candidates.
    """
    for candidate in candidates:
        value = to_float_or_none(candidate)
        if value is not None:
            return value
    return None


def _find_row_value(df: pd.DataFrame, candidates: list[str], col: Any) -> float | None:
    if df is None or df.empty or col not in df.columns:
        return None
    index_map = {str(idx).strip().lower(): idx for idx in df.index}
    for name in candidates:
        matched = index_map.get(name.lower())
        if matched is not None:
            val = to_float_or_none(df.loc[matched, col])
            if val is not None:
                return val
    return None


def _get_peer_comparison(symbol: str, sector: str | None) -> list[dict[str, Any]]:
    if not sector or sector not in SECTOR_PEERS:
        return []
    is_indian = symbol.endswith(".NS") or symbol.endswith(".BO")
    candidates = [
        p
        for p in SECTOR_PEERS[sector]
        if p != symbol and ((p.endswith(".NS") or p.endswith(".BO")) == is_indian)
    ][:3]

    peers: list[dict[str, Any]] = []
    for peer_sym in candidates:
        try:
            p_info = _extract_safe_info(yf.Ticker(peer_sym))
            if not p_info:
                continue
            peers.append(
                {
                    "ticker": peer_sym,
                    "company_name": p_info.get("shortName") or peer_sym,
                    "market_cap": to_float_or_none(p_info.get("marketCap")),
                    "pe_ratio": to_float_or_none(p_info.get("trailingPE")),
                    "pb_ratio": to_float_or_none(p_info.get("priceToBook")),
                    "roe": to_float_or_none(p_info.get("returnOnEquity")),
                    "profit_margin": to_float_or_none(p_info.get("profitMargins")),
                }
            )
        except Exception as exc:
            logger.debug("Peer lookup skipped for %s: %s", peer_sym, exc)
    return peers


def get_stock_financials(
    ticker: str, market: str | None = None, include_peers: bool = True
) -> StockFinancialsResponse:
    """Retrieve and compute company financial fundamentals without fabricating missing data."""
    settings = get_settings()
    symbol = normalize_ticker(ticker, market)
    retrieved_at = utc_now_iso()

    def _fetch():
        t = yf.Ticker(symbol)
        info = _extract_safe_info(t)
        income_stmt = pd.DataFrame()
        balance_sheet = pd.DataFrame()
        cash_flow = pd.DataFrame()
        try:
            income_stmt = t.financials if t.financials is not None else pd.DataFrame()
        except Exception as exc:
            logger.warning("Income statement unavailable for %s: %s", symbol, exc)
        try:
            balance_sheet = t.balance_sheet if t.balance_sheet is not None else pd.DataFrame()
        except Exception as exc:
            logger.warning("Balance sheet unavailable for %s: %s", symbol, exc)
        try:
            cash_flow = t.cashflow if t.cashflow is not None else pd.DataFrame()
        except Exception as exc:
            logger.warning("Cash flow statement unavailable for %s: %s", symbol, exc)
        return info, income_stmt, balance_sheet, cash_flow

    try:
        info, income_stmt, balance_sheet, cash_flow = _retry_call(_fetch)
    except MarketDataError as exc:
        raise MarketDataError(f"Unable to retrieve financial statements for {symbol}: {exc}") from exc

    if not info and income_stmt.empty and balance_sheet.empty:
        raise TickerNotFoundError(f"No financial information found for '{symbol}'.")

    # Build multi-period financial history ordered newest-first
    period_cols: list[Any] = []
    if not income_stmt.empty:
        period_cols = sorted(list(income_stmt.columns), reverse=True)
    elif not balance_sheet.empty:
        period_cols = sorted(list(balance_sheet.columns), reverse=True)

    historical_periods: list[FinancialPeriodRecord] = []
    for col in period_cols[:4]:
        period_label = col.strftime("%Y-%m-%d") if hasattr(col, "strftime") else str(col)
        bs_col = col if (not balance_sheet.empty and col in balance_sheet.columns) else None
        historical_periods.append(
            FinancialPeriodRecord(
                period_end=period_label,
                revenue=_find_row_value(income_stmt, ["Total Revenue", "Operating Revenue", "Revenue"], col),
                net_income=_find_row_value(income_stmt, ["Net Income", "Net Income Common Stockholders"], col),
                operating_income=_find_row_value(income_stmt, ["Operating Income", "EBIT"], col),
                total_assets=_find_row_value(balance_sheet, ["Total Assets"], bs_col) if bs_col is not None else None,
                total_debt=_find_row_value(balance_sheet, ["Total Debt", "Long Term Debt"], bs_col) if bs_col is not None else None,
                total_equity=_find_row_value(
                    balance_sheet,
                    ["Stockholders Equity", "Total Equity Gross Minority Interest", "Common Stock Equity"],
                    bs_col,
                )
                if bs_col is not None
                else None,
            )
        )

    latest_period = historical_periods[0] if historical_periods else None
    prev_period = historical_periods[1] if len(historical_periods) >= 2 else None

    revenue = _first_present(info.get("totalRevenue"), latest_period.revenue if latest_period else None)
    net_income = _first_present(info.get("netIncomeToCommon"), latest_period.net_income if latest_period else None)
    total_debt = _first_present(info.get("totalDebt"), latest_period.total_debt if latest_period else None)
    total_assets = latest_period.total_assets if latest_period else None
    total_equity = latest_period.total_equity if latest_period else None

    current_price = _first_present(info.get("currentPrice"), info.get("regularMarketPrice"))
    eps = to_float_or_none(info.get("trailingEps"))
    bvps = to_float_or_none(info.get("bookValue"))

    pe_ratio = _first_present(info.get("trailingPE"), calculate_pe_ratio(current_price, eps))
    pb_ratio = _first_present(info.get("priceToBook"), calculate_pb_ratio(current_price, bvps))
    roe = _first_present(info.get("returnOnEquity"), calculate_roe(net_income, total_equity))
    roa = _first_present(
        info.get("returnOnAssets"),
        safe_divide(net_income, total_assets) if total_assets and total_assets > 0 else None,
    )
    profit_margin = _first_present(
        info.get("profitMargins"),
        calculate_profit_margin(net_income, revenue),
    )

    cf_col = sorted(list(cash_flow.columns), reverse=True)[0] if not cash_flow.empty else None
    operating_cash_flow = _first_present(
        info.get("operatingCashflow"),
        (
            _find_row_value(
                cash_flow,
                ["Operating Cash Flow", "Cash Flow From Continuing Operating Activities"],
                cf_col,
            )
            if cf_col is not None
            else None
        ),
    )
    free_cash_flow = _first_present(
        info.get("freeCashflow"),
        (_find_row_value(cash_flow, ["Free Cash Flow"], cf_col) if cf_col is not None else None),
    )
    current_ratio = to_float_or_none(info.get("currentRatio"))
    if current_ratio is None and not balance_sheet.empty and period_cols:
        bs_latest = period_cols[0] if period_cols[0] in balance_sheet.columns else None
        if bs_latest is not None:
            curr_assets = _find_row_value(balance_sheet, ["Current Assets"], bs_latest)
            curr_liab = _find_row_value(balance_sheet, ["Current Liabilities"], bs_latest)
            if curr_assets is not None and curr_liab and curr_liab > 0:
                current_ratio = safe_divide(curr_assets, curr_liab)

    # yfinance info.debtToEquity is expressed in percentage (e.g. 145.0 means 1.45x); normalize to ratio
    raw_info_dte = to_float_or_none(info.get("debtToEquity"))
    if total_debt is not None and total_equity is not None and total_equity > 0:
        debt_to_equity = calculate_debt_to_equity(total_debt, total_equity)
    elif raw_info_dte is not None:
        debt_to_equity = raw_info_dte / 100.0
    else:
        debt_to_equity = None

    revenue_growth_yoy = to_float_or_none(info.get("revenueGrowth"))
    if revenue_growth_yoy is None and latest_period and prev_period:
        revenue_growth_yoy = calculate_yoy_growth(latest_period.revenue, prev_period.revenue)

    net_income_growth_yoy = to_float_or_none(info.get("earningsGrowth"))
    if net_income_growth_yoy is None and latest_period and prev_period:
        net_income_growth_yoy = calculate_yoy_growth(latest_period.net_income, prev_period.net_income)

    market_cap = to_float_or_none(info.get("marketCap"))

    missing_data: list[str] = []
    check_fields = {
        "market_cap": market_cap,
        "pe_ratio": pe_ratio,
        "pb_ratio": pb_ratio,
        "roe": roe,
        "roa": roa,
        "profit_margin": profit_margin,
        "debt_to_equity": debt_to_equity,
        "current_ratio": current_ratio,
        "revenue": revenue,
        "net_income": net_income,
        "operating_cash_flow": operating_cash_flow,
        "free_cash_flow": free_cash_flow,
        "total_debt": total_debt,
        "total_assets": total_assets,
        "revenue_growth_yoy": revenue_growth_yoy,
        "earnings_per_share": eps,
    }
    for key, value in check_fields.items():
        if value is None:
            missing_data.append(key)

    peers = _get_peer_comparison(symbol, info.get("sector")) if include_peers else []

    return StockFinancialsResponse(
        ticker=symbol,
        company_name=info.get("longName") or info.get("shortName"),
        currency=info.get("financialCurrency") or info.get("currency"),
        market_cap=market_cap,
        pe_ratio=round(pe_ratio, 4) if pe_ratio is not None else None,
        pb_ratio=round(pb_ratio, 4) if pb_ratio is not None else None,
        roe=round(roe, 4) if roe is not None else None,
        roa=round(roa, 4) if roa is not None else None,
        profit_margin=round(profit_margin, 4) if profit_margin is not None else None,
        debt_to_equity=round(debt_to_equity, 4) if debt_to_equity is not None else None,
        current_ratio=round(current_ratio, 4) if current_ratio is not None else None,
        revenue=revenue,
        net_income=net_income,
        operating_cash_flow=operating_cash_flow,
        free_cash_flow=free_cash_flow,
        total_debt=total_debt,
        total_assets=total_assets,
        total_equity=total_equity,
        revenue_growth_yoy=round(revenue_growth_yoy, 4) if revenue_growth_yoy is not None else None,
        net_income_growth_yoy=round(net_income_growth_yoy, 4) if net_income_growth_yoy is not None else None,
        earnings_per_share=round(eps, 4) if eps is not None else None,
        historical_periods=historical_periods,
        peer_comparison=peers,
        missing_data=missing_data,
        provider=settings.market_data_provider,
        retrieved_at=retrieved_at,
        source_url=yahoo_quote_url(symbol),
    )
