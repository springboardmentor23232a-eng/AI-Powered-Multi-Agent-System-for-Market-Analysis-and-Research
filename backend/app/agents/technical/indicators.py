"""Technical indicators, written out step by step.

Each function takes a pandas Series of prices (oldest first) and returns a
Series of the same length. The first values are NaN until there is enough data
(a 50-day average has no value for the first 49 days).

Conventions (the same ones most charting sites use):
  * SMA  - plain average of the last n closes.
  * EMA  - starts with the SMA of the first n closes, then
           EMA_today = close * k + EMA_yesterday * (1 - k), with k = 2 / (n + 1).
  * RSI  - Wilder's method: the first average gain/loss is a plain average over
           n days, then avg = (previous avg * (n - 1) + today) / n.
  * MACD - EMA(12) - EMA(26); signal line = EMA(9) of MACD; histogram = MACD - signal.
  * Historical volatility - standard deviation of daily log returns x sqrt(252).
"""

import math

import numpy as np
import pandas as pd

TRADING_DAYS_PER_YEAR = 252


def sma(close: pd.Series, n: int) -> pd.Series:
    return close.rolling(window=n, min_periods=n).mean()


def ema(close: pd.Series, n: int) -> pd.Series:
    values = close.to_numpy(dtype=float)
    out = np.full(len(values), np.nan)
    # Start at the first point where n valid values are available (MACD's own
    # series begins with NaNs, so we cannot assume the data starts at index 0).
    valid = np.flatnonzero(~np.isnan(values))
    if len(valid) < n:
        return pd.Series(out, index=close.index)
    start = valid[0] + n - 1
    out[start] = values[valid[0] : start + 1].mean()
    k = 2 / (n + 1)
    for i in range(start + 1, len(values)):
        out[i] = values[i] * k + out[i - 1] * (1 - k)
    return pd.Series(out, index=close.index)


def rsi(close: pd.Series, n: int = 14) -> pd.Series:
    values = close.to_numpy(dtype=float)
    out = np.full(len(values), np.nan)
    if len(values) <= n:
        return pd.Series(out, index=close.index)
    change = np.diff(values)
    gains = np.where(change > 0, change, 0.0)
    losses = np.where(change < 0, -change, 0.0)

    avg_gain = gains[:n].mean()
    avg_loss = losses[:n].mean()
    out[n] = _rsi_value(avg_gain, avg_loss)
    for i in range(n, len(change)):
        avg_gain = (avg_gain * (n - 1) + gains[i]) / n
        avg_loss = (avg_loss * (n - 1) + losses[i]) / n
        out[i + 1] = _rsi_value(avg_gain, avg_loss)
    return pd.Series(out, index=close.index)


def _rsi_value(avg_gain: float, avg_loss: float) -> float:
    if avg_loss == 0:
        return 100.0 if avg_gain > 0 else 50.0  # no movement at all counts as neutral
    rs = avg_gain / avg_loss
    return 100 - 100 / (1 + rs)


def macd(close: pd.Series, fast: int = 12, slow: int = 26, signal: int = 9) -> pd.DataFrame:
    line = ema(close, fast) - ema(close, slow)
    signal_line = ema(line, signal)
    return pd.DataFrame({"macd": line, "signal": signal_line, "histogram": line - signal_line})


def log_returns(close: pd.Series) -> pd.Series:
    return np.log(close / close.shift(1))


def rolling_volatility(close: pd.Series, n: int = 20) -> pd.Series:
    """Annualised volatility of the last n days."""
    return log_returns(close).rolling(window=n, min_periods=n).std() * math.sqrt(TRADING_DAYS_PER_YEAR)


def annualised_volatility(close: pd.Series) -> float | None:
    """Annualised volatility over the whole series."""
    returns = log_returns(close).dropna()
    if len(returns) < 2:
        return None
    return float(returns.std() * math.sqrt(TRADING_DAYS_PER_YEAR))


def trend_line(close: pd.Series) -> tuple[float | None, float | None]:
    """Straight-line fit through log prices.

    Returns (annualised slope, R squared). A slope of 0.20 means the fitted line
    rises about 20% a year; R squared near 1 means prices followed the line closely.
    """
    prices = close.dropna()
    if len(prices) < 10 or (prices <= 0).any():
        return None, None
    y = np.log(prices.to_numpy(dtype=float))
    x = np.arange(len(y), dtype=float)
    slope, intercept = np.polyfit(x, y, 1)
    fitted = slope * x + intercept
    total = ((y - y.mean()) ** 2).sum()
    r_squared = 1 - ((y - fitted) ** 2).sum() / total if total > 0 else 0.0
    return float(math.exp(slope * TRADING_DAYS_PER_YEAR) - 1), float(r_squared)
