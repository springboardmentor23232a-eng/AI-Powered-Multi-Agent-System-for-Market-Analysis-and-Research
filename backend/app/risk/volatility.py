"""Feature 1: historical volatility, downside deviation, VaR and beta (all calculated from daily closes)."""

import math
from collections.abc import Sequence

from app.risk.types import BenchmarkStats, RollingVolatility, VolatilityAnalysis, VolatilityLevelCutoff
from app.technicals.indicators import TRADING_DAYS, annualized_volatility, rolling_volatility

# Annualised 1-year volatility cut-offs for the risk level (a stock's own yearly swings).
# Below LOW_VOL_MAX is Low; below MODERATE_VOL_MAX is Moderate; below HIGH_VOL_MAX is High; above that Very high.
LOW_VOL_MAX = 0.20
MODERATE_VOL_MAX = 0.30
HIGH_VOL_MAX = 0.45
LEVEL_CUTOFFS = [
    VolatilityLevelCutoff(level="Low", upper=LOW_VOL_MAX),
    VolatilityLevelCutoff(level="Moderate", upper=MODERATE_VOL_MAX),
    VolatilityLevelCutoff(level="High", upper=HIGH_VOL_MAX),
    VolatilityLevelCutoff(level="Very high", upper=None),
]
VOL_SHORT_WINDOW = 20  # trading days (about one month)
VOL_MEDIUM_WINDOW = 60  # about three months
VOL_LONG_WINDOW = TRADING_DAYS  # about one year
VAR_CONFIDENCE = 0.95  # 1-day historical VaR: the 5th-percentile daily return
VAR_WINDOW = TRADING_DAYS  # one year of daily returns
MIN_RETURNS_FOR_VOL = 20  # fewer daily returns than this and a volatility figure is not reported
MIN_ALIGNED_FOR_BETA = 60  # fewer overlapping days with the index than this and beta is not reported
ROLLING_CHART_POINTS = 504  # about two years of the rolling series is sent for the chart


def simple_returns(closes: Sequence[float]) -> list[float]:
    return [closes[i] / closes[i - 1] - 1 for i in range(1, len(closes)) if closes[i - 1] > 0]


def percentile(values: Sequence[float], q: float) -> float | None:
    """Linear-interpolation percentile (same definition as numpy's default). q in [0, 100]."""
    if not values:
        return None
    xs = sorted(values)
    pos = (len(xs) - 1) * q / 100
    lo, hi = math.floor(pos), math.ceil(pos)
    return xs[lo] + (xs[hi] - xs[lo]) * (pos - lo)


def historical_var(returns: Sequence[float], confidence: float = VAR_CONFIDENCE) -> float | None:
    """One-day historical VaR as a (negative) return: the loss exceeded on only (1 - confidence) of days."""
    if len(returns) < MIN_RETURNS_FOR_VOL:
        return None
    return percentile(returns, (1 - confidence) * 100)


def downside_deviation(returns: Sequence[float], target: float = 0.0, annualise: bool = True) -> float | None:
    """sqrt(mean(min(r - target, 0)^2)), annualised by sqrt(252): only falls count as risk."""
    if len(returns) < MIN_RETURNS_FOR_VOL:
        return None
    dd = math.sqrt(sum(min(r - target, 0.0) ** 2 for r in returns) / len(returns))
    return dd * math.sqrt(TRADING_DAYS) if annualise else dd


def beta_and_correlation(stock: Sequence[float], index: Sequence[float], min_days: int = MIN_ALIGNED_FOR_BETA) -> tuple[float | None, float | None]:
    """Beta = cov(stock, index) / var(index) over matching days; also returns the correlation.
    Fewer than min_days matching days gives (None, None)."""
    n = min(len(stock), len(index))
    if n < min_days:
        return None, None
    s, m = stock[-n:], index[-n:]
    ms, mm = sum(s) / n, sum(m) / n
    cov = sum((a - ms) * (b - mm) for a, b in zip(s, m)) / (n - 1)
    var_m = sum((b - mm) ** 2 for b in m) / (n - 1)
    var_s = sum((a - ms) ** 2 for a in s) / (n - 1)
    if var_m <= 0:
        return None, None
    corr = cov / math.sqrt(var_m * var_s) if var_s > 0 else None
    return cov / var_m, corr


def volatility_level(vol_1y: float | None) -> str:
    if vol_1y is None:
        return "Unavailable"
    for c in LEVEL_CUTOFFS:
        if c.upper is None or vol_1y < c.upper:
            return c.level
    return "Very high"


def align(dates_a: Sequence[str], closes_a: Sequence[float], dates_b: Sequence[str], closes_b: Sequence[float]):
    """Closes of both series on the dates they share (oldest first)."""
    b = dict(zip(dates_b, closes_b))
    common = [(d, c, b[d]) for d, c in zip(dates_a, closes_a) if d in b]
    return [x[0] for x in common], [x[1] for x in common], [x[2] for x in common]


def _benchmark_stats(dates, closes, bench) -> BenchmarkStats:
    """bench = (name, symbol, note, dates, closes) or a string with the reason it is unavailable."""
    if bench is None or isinstance(bench, str):
        return BenchmarkStats(status="unavailable", reason=bench or "No benchmark index data was retrieved")
    name, symbol, note, bdates, bcloses = bench
    adates, a, b = align(dates, closes, bdates, bcloses)
    stats = BenchmarkStats(status="available", name=name, symbol=symbol, note=note, aligned_days=len(adates),
                           aligned_start=adates[0] if adates else None, aligned_end=adates[-1] if adates else None)
    ra, rb = simple_returns(a), simple_returns(b)
    stats.beta, stats.correlation = beta_and_correlation(ra, rb)
    vol_b = annualized_volatility(b[-(VOL_LONG_WINDOW + 1):])
    vol_s = annualized_volatility(a[-(VOL_LONG_WINDOW + 1):])
    stats.benchmark_vol_1y = vol_b
    if vol_b and vol_s is not None:
        stats.vol_ratio = vol_s / vol_b
    if stats.beta is None:
        stats.status, stats.reason = "unavailable", f"Only {len(adates)} trading days overlap with {name}; beta needs at least {MIN_ALIGNED_FOR_BETA}"
    return stats


def analyze_volatility(dates: Sequence[str], closes: Sequence[float], bench=None) -> VolatilityAnalysis:
    n = len(closes)
    last = lambda w: list(closes[-(w + 1):]) if n > w else None  # noqa: E731  (w returns need w+1 closes)
    vol_20 = annualized_volatility(last(VOL_SHORT_WINDOW)) if last(VOL_SHORT_WINDOW) else None
    vol_60 = annualized_volatility(last(VOL_MEDIUM_WINDOW)) if last(VOL_MEDIUM_WINDOW) else None
    vol_1y = annualized_volatility(last(VOL_LONG_WINDOW)) if last(VOL_LONG_WINDOW) else None
    year = list(closes[-(VAR_WINDOW + 1):])
    rets = simple_returns(year)

    stock_roll = rolling_volatility(list(closes), VOL_SHORT_WINDOW)
    bench_roll: list[float | None] = [None] * n
    bstats = _benchmark_stats(dates, closes, bench)
    if bstats.status == "available" or (bench is not None and not isinstance(bench, str)):
        bmap = dict(zip(bench[3], rolling_volatility(list(bench[4]), VOL_SHORT_WINDOW)))
        bench_roll = [bmap.get(d) for d in dates]
    k = ROLLING_CHART_POINTS
    rolling = RollingVolatility(
        dates=list(dates[-k:]),
        stock=[None if v is None else round(v, 4) for v in stock_roll[-k:]],
        benchmark=[None if v is None else round(v, 4) for v in bench_roll[-k:]],
        window_days=VOL_SHORT_WINDOW,
    )
    return VolatilityAnalysis(
        period_used=f"{n} trading days of daily closes, {dates[0]} to {dates[-1]}" if n else "no price history",
        trading_days=n, start=dates[0] if n else "", end=dates[-1] if n else "",
        vol_20d=vol_20, vol_60d=vol_60, vol_1y=vol_1y,
        level=volatility_level(vol_1y),
        level_basis="annualised 1-year volatility",
        cutoffs=LEVEL_CUTOFFS,
        downside_deviation_1y=downside_deviation(rets),
        var_95_1d=historical_var(rets),
        var_window_days=len(rets),
        var_returns=[round(x, 6) for x in rets],
        var_dates=list(dates[-len(rets):]) if rets else [],
        benchmark=bstats,
        rolling=rolling,
    )
