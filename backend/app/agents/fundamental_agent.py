"""Fundamental Analysis Agent.

Evaluates a stock's revenue & earnings, profitability, debt & stability,
valuation ratios (P/E, P/B, ROE), multi-year historical comparison, and
sector peer comparison, while explicitly flagging missing data.
"""

from datetime import datetime, timezone
import time
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd
import yfinance as yf

# Cache fundamental results briefly (120s) to prevent duplicate yfinance rate limits
_FUNDAMENTAL_CACHE: Dict[Tuple[str, Tuple[str, ...]], Tuple[float, Dict[str, Any]]] = {}
_CACHE_TTL_SECONDS = 120

# Curated peer groups by market & sector so peer comparison works reliably
INDIA_SECTOR_PEERS: Dict[str, List[str]] = {
    "Technology": ["TCS.NS", "INFY.NS", "WIPRO.NS", "HCLTECH.NS"],
    "Energy": ["RELIANCE.NS", "ONGC.NS", "BPCL.NS", "IOC.NS"],
    "Financial Services": ["HDFCBANK.NS", "ICICIBANK.NS", "SBIN.NS", "KOTAKBANK.NS"],
    "Consumer Cyclical": ["TITAN.NS", "MARUTI.NS", "TATAMOTORS.NS", "M&M.NS"],
    "Consumer Defensive": ["HINDUNILVR.NS", "ITC.NS", "NESTLEIND.NS", "BRITANNIA.NS"],
    "Healthcare": ["SUNPHARMA.NS", "DRREDDY.NS", "CIPLA.NS", "DIVISLAB.NS"],
    "Basic Materials": ["TATASTEEL.NS", "JSWSTEEL.NS", "HINDALCO.NS", "ULTRACEMCO.NS"],
    "Industrials": ["LT.NS", "SIEMENS.NS", "ABB.NS", "HAL.NS"],
    "Communication Services": ["BHARTIARTL.NS", "INDUSTOWER.NS", "TATACOMM.NS"],
}

US_SECTOR_PEERS: Dict[str, List[str]] = {
    "Technology": ["AAPL", "MSFT", "NVDA", "GOOGL"],
    "Energy": ["XOM", "CVX", "COP", "SLB"],
    "Financial Services": ["JPM", "BAC", "GS", "MS"],
    "Consumer Cyclical": ["AMZN", "TSLA", "HD", "NKE"],
    "Consumer Defensive": ["WMT", "PG", "KO", "COST"],
    "Healthcare": ["JNJ", "UNH", "PFE", "LLY"],
    "Communication Services": ["META", "GOOGL", "NFLX", "DIS"],
    "Industrials": ["CAT", "HON", "GE", "UPS"],
}


def _safe_float(value: Any, digits: int = 4) -> Optional[float]:
    """Convert numeric values safely to rounded float, returning None if missing."""
    if value is None:
        return None
    try:
        if pd.isna(value):
            return None
        return round(float(value), digits)
    except Exception:
        return None


def _to_percent(value: Any) -> Optional[float]:
    """Convert decimal ratio (e.g. 0.245) to percentage (24.5)."""
    num = _safe_float(value, digits=6)
    return round(num * 100, 2) if num is not None else None


def _select_default_peers(symbol: str, sector: Optional[str]) -> List[str]:
    """Pick up to 3 peers in the same market and sector, excluding the target stock."""
    is_india = symbol.endswith(".NS") or symbol.endswith(".BO")
    peer_map = INDIA_SECTOR_PEERS if is_india else US_SECTOR_PEERS

    candidates = peer_map.get(sector or "", [])
    if not candidates:
        candidates = ["TCS.NS", "INFY.NS", "HDFCBANK.NS", "RELIANCE.NS"] if is_india else ["AAPL", "MSFT", "GOOGL", "AMZN"]

    return [p for p in candidates if p.upper() != symbol.upper()][:3]


def _extract_historical_comparison(financials_df: Optional[pd.DataFrame]) -> List[Dict[str, Any]]:
    """Extract multi-year Total Revenue and Net Income trend from annual financials."""
    if financials_df is None or financials_df.empty:
        return []

    # Sort columns chronologically (oldest -> newest) for clear year-over-year comparison
    cols = sorted(financials_df.columns)
    history: List[Dict[str, Any]] = []
    prev_rev: Optional[float] = None
    prev_ni: Optional[float] = None

    for col in cols[-4:]:
        year_label = col.strftime("%Y-%m-%d") if hasattr(col, "strftime") else str(col)
        rev = None
        for rev_key in ("Total Revenue", "Operating Revenue"):
            if rev_key in financials_df.index:
                rev = _safe_float(financials_df.loc[rev_key, col], digits=2)
                if rev is not None:
                    break

        ni = None
        for ni_key in ("Net Income", "Net Income Common Stockholders"):
            if ni_key in financials_df.index:
                ni = _safe_float(financials_df.loc[ni_key, col], digits=2)
                if ni is not None:
                    break

        rev_yoy = (
            round(((rev - prev_rev) / abs(prev_rev)) * 100, 2)
            if rev is not None and prev_rev not in (None, 0)
            else None
        )
        ni_yoy = (
            round(((ni - prev_ni) / abs(prev_ni)) * 100, 2)
            if ni is not None and prev_ni not in (None, 0)
            else None
        )

        history.append(
            {
                "period": year_label,
                "total_revenue": rev,
                "net_income": ni,
                "revenue_yoy_pct": rev_yoy,
                "net_income_yoy_pct": ni_yoy,
            }
        )
        prev_rev = rev
        prev_ni = ni

    return history


def _fetch_peer_snapshot(peer_symbol: str) -> Dict[str, Any]:
    """Fetch key valuation and profitability ratios for a single peer ticker."""
    try:
        info = yf.Ticker(peer_symbol).info or {}
        return {
            "ticker": peer_symbol,
            "company_name": info.get("shortName") or info.get("longName") or peer_symbol,
            "pe_ratio": _safe_float(info.get("trailingPE"), 2),
            "pb_ratio": _safe_float(info.get("priceToBook"), 2),
            "roe_pct": _to_percent(info.get("returnOnEquity")),
            "profit_margin_pct": _to_percent(info.get("profitMargins")),
            "market_cap": _safe_float(info.get("marketCap"), 0),
        }
    except Exception:
        return {
            "ticker": peer_symbol,
            "company_name": peer_symbol,
            "pe_ratio": None,
            "pb_ratio": None,
            "roe_pct": None,
            "profit_margin_pct": None,
            "market_cap": None,
        }


def run_fundamental_agent(input_data: Dict[str, Any]) -> Dict[str, Any]:
    """Execute the Fundamental Analysis Agent with explicit Input -> Processing -> Output JSON."""
    symbol = input_data["ticker"].strip().upper()
    custom_peers = [p.strip().upper() for p in input_data.get("peers", []) if p.strip()]
    cache_key = (symbol, tuple(custom_peers))
    cached = _FUNDAMENTAL_CACHE.get(cache_key)
    if cached and (time.time() - cached[0]) < _CACHE_TTL_SECONDS:
        return cached[1]

    processing_steps: List[str] = []
    ticker_obj = yf.Ticker(symbol)

    # Step 1: Fetch company info & statements
    processing_steps.append(f"Fetched Yahoo Finance company fundamentals and financial statements for {symbol}.")
    try:
        info = ticker_obj.info or {}
    except Exception:
        info = {}

    has_fast = False
    try:
        fast = getattr(ticker_obj, "fast_info", None)
        has_fast = fast is not None and getattr(fast, "last_price", None) is not None
    except Exception:
        has_fast = False

    if not info and not has_fast:
        raise ValueError(f"No fundamental data available right now for ticker '{symbol}'.")

    # Step 2: Extract Revenue, Earnings, Profitability, Debt & Ratios
    revenue_earnings = {
        "total_revenue": _safe_float(info.get("totalRevenue"), 0),
        "net_income": _safe_float(info.get("netIncomeToCommon"), 0),
        "revenue_growth_pct": _to_percent(info.get("revenueGrowth")),
        "earnings_growth_pct": _to_percent(info.get("earningsGrowth")),
        "eps_trailing": _safe_float(info.get("trailingEps"), 2),
    }
    profitability = {
        "gross_margin_pct": _to_percent(info.get("grossMargins")),
        "operating_margin_pct": _to_percent(info.get("operatingMargins")),
        "profit_margin_pct": _to_percent(info.get("profitMargins")),
    }
    debt_stability = {
        "debt_to_equity": _safe_float(info.get("debtToEquity"), 2),
        "current_ratio": _safe_float(info.get("currentRatio"), 2),
        "total_debt": _safe_float(info.get("totalDebt"), 0),
        "total_cash": _safe_float(info.get("totalCash"), 0),
    }
    valuation_ratios = {
        "pe_ratio": _safe_float(info.get("trailingPE"), 2),
        "forward_pe": _safe_float(info.get("forwardPE"), 2),
        "pb_ratio": _safe_float(info.get("priceToBook"), 2),
        "roe_pct": _to_percent(info.get("returnOnEquity")),
        "roa_pct": _to_percent(info.get("returnOnAssets")),
        "market_cap": _safe_float(info.get("marketCap"), 0),
    }
    processing_steps.append("Computed valuation ratios (P/E, P/B, ROE, ROA), profitability margins, and debt stability metrics.")

    # Step 3: Historical multi-year and quarterly comparison
    try:
        financials_df = getattr(ticker_obj, "financials", None)
    except Exception:
        financials_df = None
    historical_comparison = _extract_historical_comparison(financials_df)

    try:
        quarterly_df = getattr(ticker_obj, "quarterly_financials", None)
    except Exception:
        quarterly_df = None
    quarterly_comparison = _extract_historical_comparison(quarterly_df)
    processing_steps.append(
        f"Built multi-year ({len(historical_comparison)} annual) and quarterly ({len(quarterly_comparison)} quarter) revenue/income comparisons."
    )

    # Step 4: Peer comparison
    sector = info.get("sector")
    peer_tickers = custom_peers[:3] if custom_peers else _select_default_peers(symbol, sector)
    peer_comparison = [_fetch_peer_snapshot(p) for p in peer_tickers]
    processing_steps.append(
        f"Compared fundamentals against {len(peer_comparison)} sector peer(s): {', '.join(peer_tickers)}."
    )

    # Step 5: Flag all missing metrics transparently
    missing_fields: List[str] = []
    for group_name, group_dict in [
        ("revenue_earnings", revenue_earnings),
        ("profitability", profitability),
        ("debt_stability", debt_stability),
        ("valuation_ratios", valuation_ratios),
    ]:
        for key, val in group_dict.items():
            if val is None:
                missing_fields.append(f"{group_name}.{key}")

    if not historical_comparison:
        missing_fields.append("historical_comparison")
    processing_steps.append(f"Flagged {len(missing_fields)} missing fundamental field(s).")

    # Step 6: Rule-based Viva-friendly assessment
    highlights: List[str] = []
    concerns: List[str] = []

    roe = valuation_ratios["roe_pct"]
    if roe is not None:
        if roe >= 15:
            highlights.append(f"Strong Return on Equity (ROE: {roe}%).")
        elif roe < 8:
            concerns.append(f"Low Return on Equity (ROE: {roe}%).")

    pm = profitability["profit_margin_pct"]
    if pm is not None:
        if pm >= 15:
            highlights.append(f"Healthy net profit margin ({pm}%).")
        elif pm < 5:
            concerns.append(f"Thin profit margin ({pm}%).")

    dte = debt_stability["debt_to_equity"]
    if dte is not None:
        if dte <= 80:
            highlights.append(f"Manageable leverage (Debt/Equity: {dte}).")
        elif dte > 150:
            concerns.append(f"Elevated debt load (Debt/Equity: {dte}).")

    pe = valuation_ratios["pe_ratio"]
    if pe is not None:
        if pe > 40:
            concerns.append(f"Rich valuation multiple (P/E: {pe}).")
        elif pe > 0:
            highlights.append(f"Moderate valuation multiple (P/E: {pe}).")

    if len(highlights) >= 2 and len(concerns) == 0:
        health_rating = "Strong"
    elif len(concerns) > len(highlights):
        health_rating = "Weak"
    else:
        health_rating = "Moderate"

    latest_period = (
        historical_comparison[-1]["period"]
        if historical_comparison
        else (quarterly_comparison[-1]["period"] if quarterly_comparison else None)
    )

    output_payload = {
        "ticker": symbol,
        "company_name": info.get("longName") or info.get("shortName") or symbol,
        "exchange": info.get("exchange"),
        "currency": info.get("currency"),
        "current_price": _safe_float(info.get("currentPrice") or info.get("regularMarketPrice"), 2),
        "sector": sector,
        "industry": info.get("industry"),
        "country": info.get("country"),
        "website": info.get("website"),
        "description": info.get("longBusinessSummary"),
        "reporting_period": latest_period,
        "revenue_earnings": revenue_earnings,
        "profitability": profitability,
        "debt_stability": debt_stability,
        "valuation_ratios": valuation_ratios,
        "historical_comparison": historical_comparison,
        "quarterly_comparison": quarterly_comparison,
        "peer_comparison": peer_comparison,
        "missing_fields": missing_fields,
        "assessment": {
            "health_rating": health_rating,
            "highlights": highlights,
            "concerns": concerns,
        },
    }

    sources = [
        {"label": f"Yahoo Finance Quote ({symbol})", "url": f"https://finance.yahoo.com/quote/{symbol}"},
        {"label": f"Yahoo Finance Financials ({symbol})", "url": f"https://finance.yahoo.com/quote/{symbol}/financials"},
    ]

    result = {
        "agent_name": "fundamental_agent",
        "input": {"ticker": symbol, "peers": peer_tickers},
        "processing_steps": processing_steps,
        "output": output_payload,
        "sources": sources,
        "timestamp": datetime.now(timezone.utc),
    }
    _FUNDAMENTAL_CACHE[cache_key] = (time.time(), result)
    return result
