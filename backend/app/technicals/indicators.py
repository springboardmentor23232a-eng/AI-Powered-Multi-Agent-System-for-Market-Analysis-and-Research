"""Technical indicators (Module 4).

Pure functions on lists of floats, oldest value first. Each returns a list of
the same length as its input, with None where the indicator isn't defined yet
(the "warm-up" period). Conventions follow the standard textbook definitions:

- SMA(n):   mean of the last n closes.
- EMA(n):   alpha = 2 / (n + 1), seeded with the SMA of the first n values.
- RSI(n):   Wilder's smoothing (alpha = 1 / n), seeded with the simple average
            of the first n gains/losses. RSI = 100 when there are no losses.
- MACD:     EMA(12) - EMA(26); signal = EMA(9) of MACD; histogram = MACD - signal.
- Volatility: sample standard deviation of daily log returns, annualised with
            sqrt(252) trading days.

These are validated in tests against independent pandas/numpy calculations.
"""

import math
from collections.abc import Sequence

TRADING_DAYS = 252

Series = list[float | None]


def _check_window(n: int) -> None:
    if n < 1:
        raise ValueError("window must be >= 1")


def sma(values: Sequence[float], n: int) -> Series:
    _check_window(n)
    out: Series = [None] * len(values)
    running = 0.0
    for i, v in enumerate(values):
        running += v
        if i >= n:
            running -= values[i - n]
        if i >= n - 1:
            out[i] = running / n
    return out


def ema(values: Sequence[float | None], n: int) -> Series:
    """EMA over the defined (non-None) tail of `values`, seeded with an SMA."""
    _check_window(n)
    out: Series = [None] * len(values)
    start = next((i for i, v in enumerate(values) if v is not None), None)
    if start is None or len(values) - start < n:
        return out
    alpha = 2 / (n + 1)
    seed_end = start + n - 1
    prev = sum(values[start : seed_end + 1]) / n  # type: ignore[arg-type]
    out[seed_end] = prev
    for i in range(seed_end + 1, len(values)):
        prev = alpha * values[i] + (1 - alpha) * prev  # type: ignore[operator]
        out[i] = prev
    return out


def rsi(closes: Sequence[float], n: int = 14) -> Series:
    _check_window(n)
    out: Series = [None] * len(closes)
    if len(closes) <= n:
        return out
    gains = [max(closes[i] - closes[i - 1], 0.0) for i in range(1, len(closes))]
    losses = [max(closes[i - 1] - closes[i], 0.0) for i in range(1, len(closes))]
    avg_gain = sum(gains[:n]) / n
    avg_loss = sum(losses[:n]) / n

    def value(g: float, l: float) -> float:
        if l == 0:
            return 100.0 if g > 0 else 50.0
        return 100 - 100 / (1 + g / l)

    out[n] = value(avg_gain, avg_loss)
    for i in range(n, len(gains)):
        avg_gain = (avg_gain * (n - 1) + gains[i]) / n
        avg_loss = (avg_loss * (n - 1) + losses[i]) / n
        out[i + 1] = value(avg_gain, avg_loss)
    return out


def macd(closes: Sequence[float], fast: int = 12, slow: int = 26, signal: int = 9) -> tuple[Series, Series, Series]:
    if fast >= slow:
        raise ValueError("fast period must be shorter than slow period")
    ema_fast, ema_slow = ema(closes, fast), ema(closes, slow)
    line: Series = [f - s if f is not None and s is not None else None for f, s in zip(ema_fast, ema_slow)]
    sig = ema(line, signal)
    hist: Series = [m - s if m is not None and s is not None else None for m, s in zip(line, sig)]
    return line, sig, hist


def log_returns(closes: Sequence[float]) -> Series:
    out: Series = [None]
    for i in range(1, len(closes)):
        prev, cur = closes[i - 1], closes[i]
        out.append(math.log(cur / prev) if prev > 0 and cur > 0 else None)
    return out


def _sample_std(xs: Sequence[float]) -> float | None:
    if len(xs) < 2:
        return None
    mean = sum(xs) / len(xs)
    return math.sqrt(sum((x - mean) ** 2 for x in xs) / (len(xs) - 1))


def annualized_volatility(closes: Sequence[float]) -> float | None:
    rets = [r for r in log_returns(closes) if r is not None]
    std = _sample_std(rets)
    return None if std is None else std * math.sqrt(TRADING_DAYS)


def rolling_volatility(closes: Sequence[float], n: int = 20) -> Series:
    """Annualised volatility of the last n daily log returns."""
    _check_window(n)
    rets = log_returns(closes)
    out: Series = [None] * len(closes)
    for i in range(n, len(closes)):
        window = rets[i - n + 1 : i + 1]
        if all(r is not None for r in window):
            std = _sample_std(window)  # type: ignore[arg-type]
            out[i] = None if std is None else std * math.sqrt(TRADING_DAYS)
    return out


def linear_trend(values: Sequence[float]) -> tuple[float | None, float | None]:
    """Least-squares fit of log(price) against trading-day index.

    Returns (annualised growth rate implied by the slope, R squared). R squared
    says how steadily the price followed that line (1 = perfectly).
    """
    pts = [(i, math.log(v)) for i, v in enumerate(values) if v and v > 0]
    if len(pts) < 3:
        return None, None
    n = len(pts)
    mx = sum(x for x, _ in pts) / n
    my = sum(y for _, y in pts) / n
    sxx = sum((x - mx) ** 2 for x, _ in pts)
    sxy = sum((x - mx) * (y - my) for x, y in pts)
    syy = sum((y - my) ** 2 for _, y in pts)
    if sxx == 0:
        return None, None
    slope = sxy / sxx
    r2 = (sxy * sxy) / (sxx * syy) if syy > 0 else 1.0
    return math.exp(slope * TRADING_DAYS) - 1, r2


def max_drawdown(closes: Sequence[float]) -> float | None:
    """Largest peak-to-trough fall, as a negative fraction (e.g. -0.25)."""
    if not closes:
        return None
    peak, worst = closes[0], 0.0
    for c in closes:
        peak = max(peak, c)
        if peak > 0:
            worst = min(worst, c / peak - 1)
    return worst


def last_cross(fast: Series, slow: Series, lookback: int) -> tuple[str | None, int | None]:
    """Most recent crossing of `fast` over/under `slow` within the last `lookback` points.

    Returns ("above" | "below", sessions_ago) or (None, None).
    """
    n = len(fast)
    for i in range(n - 1, max(n - 1 - lookback, 0), -1):
        a0, b0, a1, b1 = fast[i - 1], slow[i - 1], fast[i], slow[i]
        if None in (a0, b0, a1, b1):
            break
        if a0 <= b0 and a1 > b1:  # type: ignore[operator]
            return "above", n - 1 - i
        if a0 >= b0 and a1 < b1:  # type: ignore[operator]
            return "below", n - 1 - i
    return None, None
