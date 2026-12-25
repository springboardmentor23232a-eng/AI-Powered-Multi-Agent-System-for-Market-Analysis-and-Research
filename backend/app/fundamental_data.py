"""Module 3 data access: statements, quote info and peer metrics from Yahoo Finance (yfinance)."""
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd
import yfinance as yf

from .market_data import _num  # existing NaN-safe float helper (Module 1)


def _table(df: Optional[pd.DataFrame]) -> Dict[str, Dict[str, Optional[float]]]:
    if df is None or getattr(df, "empty", True):
        return {}
    out: Dict[str, Dict[str, Optional[float]]] = {}
    for item, row in df.iterrows():
        out[str(item)] = {pd.Timestamp(c).strftime("%Y-%m-%d"): _num(v) for c, v in row.items()}
    return out


def fetch_tables(symbol: str) -> Tuple[Dict[str, Dict], Dict[str, Any], Optional[str]]:
    """Returns (tables, info, error). Each statement is fetched independently so one failure keeps the rest."""
    t = yf.Ticker(symbol)
    getters = {
        "income_annual": lambda: t.income_stmt, "balance_annual": lambda: t.balance_sheet,
        "cashflow_annual": lambda: t.cashflow, "income_quarterly": lambda: t.quarterly_income_stmt,
        "balance_quarterly": lambda: t.quarterly_balance_sheet, "cashflow_quarterly": lambda: t.quarterly_cashflow,
    }
    tables, errors = {}, []
    for key, fn in getters.items():
        try:
            tables[key] = _table(fn())
        except Exception as exc:
            tables[key] = {}
            errors.append(f"{key}: {exc}")
    try:
        info = t.info or {}
    except Exception as exc:
        info = {}
        errors.append(f"info: {exc}")
    return tables, info, "; ".join(errors) or None


def fetch_info(symbol: str) -> Dict[str, Any]:
    return yf.Ticker(symbol).info or {}


def _suffix(s: str) -> str:
    return s[s.rfind("."):] if "." in s else ""


def suggest_peers(info: Dict[str, Any], symbol: str, limit: int = 5) -> List[str]:
    """Top companies of the same Yahoo industry, listed on the same exchange family. May return [] if Yahoo has no data."""
    key = info.get("industryKey")
    if not key:
        return []
    try:
        top = yf.Industry(key).top_companies
        syms = [str(s) for s in top.index.tolist()]
    except Exception:
        return []
    return [s for s in syms if s != symbol and _suffix(s) == _suffix(symbol)][:limit]


def peer_metrics(symbol: str, info: Dict[str, Any], is_subject: bool = False) -> Dict[str, Any]:
    """Yahoo-reported metrics, so every company is compared on the same basis."""
    def pct(k):
        v = _num(info.get(k))
        return None if v is None else v * 100
    de = _num(info.get("debtToEquity"))  # Yahoo reports this in percent (150 = 1.5x)
    return {
        "symbol": symbol, "name": info.get("longName") or info.get("shortName"), "sector": info.get("sector"),
        "industry": info.get("industry"), "currency": info.get("currency"), "market_cap": _num(info.get("marketCap")),
        "pe": _num(info.get("trailingPE")), "pb": _num(info.get("priceToBook")), "roe": pct("returnOnEquity"),
        "net_margin": pct("profitMargins"), "operating_margin": pct("operatingMargins"),
        "revenue_growth": pct("revenueGrowth"), "debt_to_equity": None if de is None else de / 100,
        "current_ratio": _num(info.get("currentRatio")), "is_subject": is_subject,
    }


def fetch_peers(symbols: List[str]) -> Tuple[List[Dict], List[Dict]]:
    """Fetch metrics for several peers in parallel. Returns (rows, unavailable)."""
    def one(s):
        try:
            info = fetch_info(s)
            if not (info.get("longName") or info.get("shortName")):
                return s, None, "No company data found on Yahoo Finance."
            return s, peer_metrics(s, info), None
        except Exception as exc:
            return s, None, f"Yahoo Finance request failed: {exc}"
    rows, bad = [], []
    with ThreadPoolExecutor(max_workers=5) as pool:
        for s, row, err in pool.map(one, symbols):
            (rows if row else bad).append(row or {"symbol": s, "reason": err})
    return rows, bad
