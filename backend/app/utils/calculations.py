"""Validated financial ratio, volatility, drawdown, and hashing calculations."""

import hashlib
import json
import math
from typing import Any
import numpy as np
import pandas as pd


def is_valid_number(value: Any) -> bool:
    """Return True if value is a finite real number."""
    if value is None or isinstance(value, bool):
        return False
    try:
        num = float(value)
        return math.isfinite(num)
    except (TypeError, ValueError):
        return False


def to_float_or_none(value: Any) -> float | None:
    """Convert numeric input to float, preserving None for unavailable/NaN."""
    if not is_valid_number(value):
        return None
    return float(value)


def safe_divide(numerator: Any, denominator: Any) -> float | None:
    """Divide numerator by denominator safely; return None when invalid or zero denominator."""
    num = to_float_or_none(numerator)
    den = to_float_or_none(denominator)
    if num is None or den is None or den == 0.0:
        return None
    return num / den


def calculate_profit_margin(net_income: Any, revenue: Any) -> float | None:
    """Return net profit margin as a ratio (e.g. 0.25 for 25%)."""
    return safe_divide(net_income, revenue)


def calculate_roe(net_income: Any, total_equity: Any) -> float | None:
    """Return Return on Equity (net_income / total_equity) when equity > 0."""
    eq = to_float_or_none(total_equity)
    if eq is None or eq <= 0.0:
        return None
    return safe_divide(net_income, eq)


def calculate_debt_to_equity(total_debt: Any, total_equity: Any) -> float | None:
    """Return Debt-to-Equity ratio when equity > 0."""
    eq = to_float_or_none(total_equity)
    debt = to_float_or_none(total_debt)
    if debt is None or eq is None or eq <= 0.0:
        return None
    return debt / eq


def calculate_pe_ratio(price: Any, eps: Any) -> float | None:
    """Return P/E ratio when EPS > 0."""
    p = to_float_or_none(price)
    e = to_float_or_none(eps)
    if p is None or e is None or e <= 0.0:
        return None
    return p / e


def calculate_pb_ratio(price: Any, book_value_per_share: Any) -> float | None:
    """Return P/B ratio when book value per share > 0."""
    p = to_float_or_none(price)
    bvps = to_float_or_none(book_value_per_share)
    if p is None or bvps is None or bvps <= 0.0:
        return None
    return p / bvps


def calculate_yoy_growth(current: Any, previous: Any) -> float | None:
    """Return YoY fractional growth ((current - previous) / abs(previous))."""
    curr = to_float_or_none(current)
    prev = to_float_or_none(previous)
    if curr is None or prev is None or prev == 0.0:
        return None
    return (curr - prev) / abs(prev)


def calculate_historical_volatility(
    closes: pd.Series, trading_days: int = 252
) -> float | None:
    """Return annualized log-return volatility as a percentage (e.g., 24.5 for 24.5%)."""
    if closes is None or len(closes) < 2:
        return None
    clean = pd.to_numeric(closes, errors="coerce").dropna()
    clean = clean[clean > 0]
    if len(clean) < 2:
        return None
    log_returns = np.log(clean / clean.shift(1)).dropna()
    if len(log_returns) < 2:
        return None
    daily_std = float(log_returns.std(ddof=1))
    if not math.isfinite(daily_std):
        return None
    return round(daily_std * math.sqrt(trading_days) * 100.0, 4)


def calculate_max_drawdown(closes: pd.Series) -> float | None:
    """Return maximum peak-to-trough drawdown as a positive percentage (0 to 100)."""
    if closes is None or len(closes) < 2:
        return None
    clean = pd.to_numeric(closes, errors="coerce").dropna()
    clean = clean[clean > 0]
    if len(clean) < 2:
        return None
    running_max = clean.cummax()
    drawdowns = (clean - running_max) / running_max
    min_dd = float(drawdowns.min())
    if not math.isfinite(min_dd):
        return None
    return round(abs(min_dd) * 100.0, 4)


def compute_content_hash(payload: Any) -> str:
    """Compute deterministic SHA-256 hash for source document provenance."""
    serialized = json.dumps(payload, sort_keys=True, default=str)
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()
