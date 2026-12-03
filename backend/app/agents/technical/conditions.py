"""Predefined technical conditions.

Each condition is a fixed, documented rule checked on the latest values. The
Technical Analysis Agent counts how many bullish and bearish conditions are
met; it never draws trend lines by eye or uses hidden rules.
"""

import math
from dataclasses import dataclass

import pandas as pd

from app.schemas.agents import TechnicalCondition

RSI_OVERBOUGHT = 70
RSI_OVERSOLD = 30
CROSS_LOOKBACK_DAYS = 10  # how recent a crossover must be to count
NEAR_EXTREME = 0.05  # within 5% of the 52-week high / low
HIGH_VOLATILITY_FACTOR = 1.5  # current 20-day volatility vs its one-year median


@dataclass
class Snapshot:
    """The latest values the rules look at."""

    close: pd.Series
    sma20: pd.Series
    sma50: pd.Series
    sma200: pd.Series
    ema20: pd.Series
    ema50: pd.Series
    rsi14: pd.Series
    macd: pd.Series
    signal: pd.Series
    volatility20: pd.Series


def _last(series: pd.Series) -> float | None:
    value = series.iloc[-1] if len(series) else math.nan
    return None if pd.isna(value) else float(value)


def _crossed(fast: pd.Series, slow: pd.Series, days: int) -> str | None:
    """'up' or 'down' if `fast` crossed `slow` within the last `days` rows, else None."""
    diff = (fast - slow).dropna().tail(days + 1)
    if len(diff) < 2:
        return None
    signs = diff.gt(0)
    for prev, curr in zip(signs.iloc[-2::-1], signs.iloc[::-1], strict=False):
        if prev != curr:
            return "up" if curr else "down"
    return None


def _fmt(value: float | None, digits: int = 2) -> str:
    return "n/a" if value is None else f"{value:,.{digits}f}"


def evaluate(s: Snapshot) -> list[TechnicalCondition]:
    price = _last(s.close)
    sma20, sma50, sma200 = _last(s.sma20), _last(s.sma50), _last(s.sma200)
    ema20, ema50 = _last(s.ema20), _last(s.ema50)
    rsi_now = _last(s.rsi14)
    macd_now, signal_now = _last(s.macd), _last(s.signal)
    conditions: list[TechnicalCondition] = []

    def add(key, name, rule, triggered, signal, detail):
        conditions.append(TechnicalCondition(
            key=key, name=name, rule=rule, triggered=triggered,
            signal=signal if triggered else "neutral", detail=detail,
        ))

    # Price against its moving averages
    for key, label, average in (("sma50", "50-day", sma50), ("sma200", "200-day", sma200)):
        if price is None or average is None:
            add(f"price_vs_{key}", f"Price vs {label} average", f"close compared with SMA({key[3:]})",
                False, "neutral", "Not enough history for this average.")
            continue
        above = price > average
        add(f"price_vs_{key}", f"Price {'above' if above else 'below'} {label} average",
            f"close > SMA({key[3:]}) is bullish, close < SMA({key[3:]}) is bearish",
            True, "bullish" if above else "bearish",
            f"Close {_fmt(price)} vs SMA {_fmt(average)} ({(price / average - 1) * 100:+.1f}%).")

    # Long-term regime and golden / death cross
    if sma50 is not None and sma200 is not None:
        above = sma50 > sma200
        add("sma50_vs_sma200", "50-day average above 200-day" if above else "50-day average below 200-day",
            "SMA(50) > SMA(200) is a long-term uptrend, below is a downtrend", True,
            "bullish" if above else "bearish", f"SMA50 {_fmt(sma50)} vs SMA200 {_fmt(sma200)}.")
        cross = _crossed(s.sma50, s.sma200, CROSS_LOOKBACK_DAYS * 2)
        add("golden_death_cross", {"up": "Golden cross", "down": "Death cross"}.get(cross, "No recent golden / death cross"),
            f"SMA(50) crossed SMA(200) within the last {CROSS_LOOKBACK_DAYS * 2} trading days",
            cross is not None, "bullish" if cross == "up" else "bearish",
            "SMA50 crossed above SMA200 recently." if cross == "up" else
            "SMA50 crossed below SMA200 recently." if cross == "down" else "No crossover in the window.")
    else:
        add("sma50_vs_sma200", "50-day vs 200-day average", "SMA(50) compared with SMA(200)", False, "neutral",
            "Not enough history (needs about 200 trading days).")

    # Short-term trend
    if ema20 is not None and ema50 is not None:
        above = ema20 > ema50
        add("ema20_vs_ema50", "Short-term trend up" if above else "Short-term trend down",
            "EMA(20) > EMA(50) is bullish, below is bearish", True, "bullish" if above else "bearish",
            f"EMA20 {_fmt(ema20)} vs EMA50 {_fmt(ema50)}.")

    # Momentum: RSI
    if rsi_now is not None:
        if rsi_now > RSI_OVERBOUGHT:
            add("rsi_level", "RSI overbought", f"RSI(14) > {RSI_OVERBOUGHT}", True, "bearish",
                f"RSI {rsi_now:.1f}: strong recent gains, often followed by a pause or pullback.")
        elif rsi_now < RSI_OVERSOLD:
            add("rsi_level", "RSI oversold", f"RSI(14) < {RSI_OVERSOLD}", True, "bullish",
                f"RSI {rsi_now:.1f}: heavy recent selling, rebounds are common from here.")
        else:
            add("rsi_level", "RSI in normal range", f"{RSI_OVERSOLD} <= RSI(14) <= {RSI_OVERBOUGHT}", False, "neutral",
                f"RSI {rsi_now:.1f}: neither overbought nor oversold.")

    # Momentum: MACD
    if macd_now is not None and signal_now is not None:
        above = macd_now > signal_now
        add("macd_vs_signal", "MACD above signal line" if above else "MACD below signal line",
            "MACD > signal is bullish momentum, below is bearish", True, "bullish" if above else "bearish",
            f"MACD {_fmt(macd_now, 3)} vs signal {_fmt(signal_now, 3)}.")
        cross = _crossed(s.macd, s.signal, CROSS_LOOKBACK_DAYS)
        add("macd_cross", {"up": "MACD bullish crossover", "down": "MACD bearish crossover"}.get(cross, "No recent MACD crossover"),
            f"MACD crossed its signal line within the last {CROSS_LOOKBACK_DAYS} trading days",
            cross is not None, "bullish" if cross == "up" else "bearish",
            "Crossed above the signal line." if cross == "up" else
            "Crossed below the signal line." if cross == "down" else "No crossover in the window.")

    # Position in the 52-week range
    year = s.close.tail(252)
    if price is not None and len(year) >= 60:
        high, low = float(year.max()), float(year.min())
        if price >= high * (1 - NEAR_EXTREME):
            add("range_position", "Near 52-week high", f"close within {NEAR_EXTREME:.0%} of the 52-week high",
                True, "bullish", f"Close {_fmt(price)}, 52-week high {_fmt(high)}.")
        elif price <= low * (1 + NEAR_EXTREME):
            add("range_position", "Near 52-week low", f"close within {NEAR_EXTREME:.0%} of the 52-week low",
                True, "bearish", f"Close {_fmt(price)}, 52-week low {_fmt(low)}.")
        else:
            position = (price - low) / (high - low) if high > low else 0.5
            add("range_position", "Inside 52-week range", "close compared with the 52-week high and low", False,
                "neutral", f"Close is {position:.0%} of the way from the low ({_fmt(low)}) to the high ({_fmt(high)}).")

    # Volatility regime (informational, not counted as bullish or bearish)
    vol_now = _last(s.volatility20)
    vol_median = s.volatility20.tail(252).median()
    if vol_now is not None and not pd.isna(vol_median) and vol_median > 0:
        elevated = vol_now > vol_median * HIGH_VOLATILITY_FACTOR
        add("volatility_regime", "Volatility elevated" if elevated else "Volatility normal",
            f"20-day volatility > {HIGH_VOLATILITY_FACTOR}x its one-year median", elevated, "neutral",
            f"20-day volatility {vol_now:.1%} vs median {vol_median:.1%}.")

    return conditions
