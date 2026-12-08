"""Technical indicators. Pure functions, no I/O, no LLM.

Conventions (match TA-Lib / TradingView defaults):
- SMA: simple rolling mean; first value at index window-1.
- EMA: alpha = 2/(window+1); seeded with the SMA of the first `window` values.
- RSI: Wilder smoothing; seeded with the simple mean of the first `period` changes.
- MACD: EMA(fast) - EMA(slow); signal = EMA of the MACD line (SMA-seeded); histogram = MACD - signal.
  As in TA-Lib, the fast EMA is seeded from the `fast` bars ending where the slow EMA starts, so both
  lines begin at index slow-1 and agree exactly with TA-Lib.
Series shorter than the warm-up period yield NaN for the missing positions, never guesses.
"""
import numpy as np
import pandas as pd

from app.tools._common import as_series, check_window


def sma(values, window: int) -> pd.Series:
    check_window(window)
    return as_series(values).rolling(window=window, min_periods=window).mean()


def ema(values, window: int) -> pd.Series:
    check_window(window)
    s = as_series(values)
    out = pd.Series(np.nan, index=s.index, dtype=float)
    if len(s) < window:
        return out
    alpha = 2.0 / (window + 1)
    prev = float(s.iloc[:window].mean())
    out.iloc[window - 1] = prev
    for i in range(window, len(s)):
        prev = alpha * float(s.iloc[i]) + (1 - alpha) * prev
        out.iloc[i] = prev
    return out


def _rsi_value(avg_gain: float, avg_loss: float) -> float:
    if avg_loss == 0:
        return 100.0 if avg_gain > 0 else 50.0
    return 100.0 - 100.0 / (1.0 + avg_gain / avg_loss)


def rsi(values, period: int = 14) -> pd.Series:
    check_window(period)
    s = as_series(values)
    out = pd.Series(np.nan, index=s.index, dtype=float)
    if len(s) <= period:
        return out
    delta = s.diff().to_numpy()
    gains = np.where(delta > 0, delta, 0.0)
    losses = np.where(delta < 0, -delta, 0.0)
    avg_gain = gains[1 : period + 1].mean()
    avg_loss = losses[1 : period + 1].mean()
    out.iloc[period] = _rsi_value(avg_gain, avg_loss)
    for i in range(period + 1, len(s)):
        avg_gain = (avg_gain * (period - 1) + gains[i]) / period
        avg_loss = (avg_loss * (period - 1) + losses[i]) / period
        out.iloc[i] = _rsi_value(avg_gain, avg_loss)
    return out


def macd(values, fast: int = 12, slow: int = 26, signal: int = 9) -> pd.DataFrame:
    check_window(fast), check_window(slow), check_window(signal)
    if fast >= slow:
        raise ValueError("fast window must be smaller than slow window")
    s = as_series(values)
    fast_ema = ema(s.iloc[slow - fast :], fast).reindex(s.index)
    line = fast_ema - ema(s, slow)
    sig = ema(line.dropna(), signal).reindex(s.index)
    return pd.DataFrame({"macd": line, "signal": sig, "histogram": line - sig})


def distance_from_extreme(values, mode: str = "high", lookback: int = 252) -> float | None:
    """Fractional distance of latest close from the lookback high or low."""
    s = as_series(values).dropna()
    if len(s) < 2:
        return None
    window = s.iloc[-lookback:]
    ext = float(window.max()) if mode == "high" else float(window.min())
    if ext <= 0:
        return None
    return (float(s.iloc[-1]) - ext) / ext


def volatility_regime(values, window: int = 20, trading_days: int = 252) -> dict | None:
    """Classify recent annualised volatility relative to the trailing baseline."""
    check_window(window)
    s = as_series(values).dropna()
    if len(s) < max(window + 1, 21) or (s <= 0).any():
        return None
    log_ret = np.log(s).diff().dropna()
    recent_vol = float(log_ret.iloc[-window:].std(ddof=1) * np.sqrt(trading_days))
    base_vol = float(log_ret.std(ddof=1) * np.sqrt(trading_days))
    ratio = float(recent_vol / base_vol) if base_vol > 0 else 1.0
    if recent_vol >= 0.40 or ratio >= 1.5:
        regime = "high"
    elif recent_vol >= 0.25 or ratio >= 1.2:
        regime = "elevated"
    elif recent_vol >= 0.12:
        regime = "normal"
    else:
        regime = "low"
    return {
        "regime": regime,
        "recent_volatility": recent_vol,
        "baseline_volatility": base_vol,
        "ratio": ratio,
    }


def volume_price_divergence(closes, volumes, lookback: int = 20) -> dict | None:
    """Compare trailing price return with recent 5-session vs prior volume."""
    check_window(lookback)
    if lookback <= 5:
        raise ValueError("lookback must exceed 5 sessions")
    c = as_series(closes).dropna()
    v = as_series(volumes).dropna()
    if len(c) != len(v) or len(c) < lookback + 1 or (c <= 0).any() or (v < 0).any():
        return None
    start_price = float(c.iloc[-(lookback + 1)])
    end_price = float(c.iloc[-1])
    price_change = (end_price / start_price) - 1.0
    recent_vol = float(v.iloc[-5:].mean())
    prior_vol = float(v.iloc[-lookback:-5].mean())
    if prior_vol <= 0:
        return None
    volume_ratio = recent_vol / prior_vol
    if price_change >= 0.03 and volume_ratio <= 0.80:
        status = "bearish_volume_divergence"
    elif price_change >= 0.03 and volume_ratio >= 1.20:
        status = "bullish_accumulation"
    elif price_change <= -0.03 and volume_ratio >= 1.20:
        status = "distribution"
    else:
        status = "aligned"
    return {
        "status": status,
        "price_change": price_change,
        "volume_ratio": volume_ratio,
    }


def support_resistance_levels(values, lookback: int = 90) -> dict | None:
    """Historical support/resistance bounds over the trailing lookback window."""
    check_window(lookback)
    s = as_series(values).dropna()
    if len(s) < 2 or (s <= 0).any():
        return None
    w = s.iloc[-lookback:]
    support = float(w.min())
    resistance = float(w.max())
    latest = float(s.iloc[-1])
    span = resistance - support
    pos = (latest - support) / span if span > 0 else 0.5
    return {
        "support": support,
        "resistance": resistance,
        "position_in_range": float(pos),
    }
