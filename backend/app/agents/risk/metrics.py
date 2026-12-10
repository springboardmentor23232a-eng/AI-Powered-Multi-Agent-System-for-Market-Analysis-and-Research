"""Risk measures, written out step by step.

Every function takes a pandas Series of prices or daily returns (oldest first)
and returns plain numbers, so each one can be checked by hand.

Returns here are simple daily returns: today / yesterday - 1.
Losses (VaR, expected shortfall, drawdown) are reported as positive fractions:
0.05 means "a 5% loss".
"""

import math
from dataclasses import dataclass
from datetime import date

import numpy as np
import pandas as pd

TRADING_DAYS_PER_YEAR = 252
Z_95 = 1.6448536269514722  # 95% one-sided point of the normal distribution
# Below this a standard deviation is treated as zero (rounding leaves values like 1e-19).
TINY = 1e-12


def daily_returns(close: pd.Series) -> pd.Series:
    return close.pct_change().dropna()


def annualised_volatility(returns: pd.Series) -> float | None:
    """Standard deviation of daily returns x sqrt(252)."""
    if len(returns) < 2:
        return None
    return float(returns.std() * math.sqrt(TRADING_DAYS_PER_YEAR))


def downside_deviation(returns: pd.Series) -> float | None:
    """Like volatility, but only falls count: sqrt(mean(min(r, 0)^2)) x sqrt(252)."""
    if len(returns) < 2:
        return None
    downside = np.minimum(returns.to_numpy(dtype=float), 0.0)
    return float(math.sqrt((downside**2).mean()) * math.sqrt(TRADING_DAYS_PER_YEAR))


@dataclass
class Drawdown:
    max_drawdown: float  # largest fall from a previous peak, e.g. 0.25 = -25%
    peak_date: date | None
    trough_date: date | None
    recovery_date: date | None  # first day back at the old peak, None if not yet
    days_peak_to_trough: int | None
    current_drawdown: float  # how far below its running peak the price is today


def drawdown_series(close: pd.Series) -> pd.Series:
    """For every day: price / highest price so far - 1 (0 at a new high, negative below it)."""
    return close / close.cummax() - 1


def max_drawdown(close: pd.Series) -> Drawdown:
    if close.empty:
        return Drawdown(0.0, None, None, None, None, 0.0)
    dd = drawdown_series(close)
    trough = dd.idxmin()
    worst = float(-dd.loc[trough])
    if worst == 0:
        return Drawdown(0.0, None, None, None, None, 0.0)
    peak = close.loc[:trough].idxmax()
    after = close.loc[trough:]
    recovered = after[after >= close.loc[peak]]
    recovery = recovered.index[0] if not recovered.empty else None
    return Drawdown(
        max_drawdown=worst,
        peak_date=pd.Timestamp(peak).date(),
        trough_date=pd.Timestamp(trough).date(),
        recovery_date=None if recovery is None else pd.Timestamp(recovery).date(),
        days_peak_to_trough=(pd.Timestamp(trough) - pd.Timestamp(peak)).days,
        current_drawdown=float(-dd.iloc[-1]),
    )


def historical_var(returns: pd.Series, confidence: float = 0.95) -> float | None:
    """One-day Value at Risk from past returns: the loss that was exceeded on only
    (1 - confidence) of days. Uses the 5th percentile of returns for 95%."""
    if len(returns) < 20:
        return None
    return float(-np.percentile(returns.to_numpy(dtype=float), (1 - confidence) * 100))


def parametric_var(returns: pd.Series) -> float | None:
    """95% one-day VaR assuming normally distributed returns: -(mean - 1.645 x std)."""
    if len(returns) < 20:
        return None
    return float(-(returns.mean() - Z_95 * returns.std()))


def expected_shortfall(returns: pd.Series, confidence: float = 0.95) -> float | None:
    """Average loss on the days worse than the VaR (also called CVaR)."""
    var = historical_var(returns, confidence)
    if var is None:
        return None
    tail = returns[returns <= -var]
    return float(-tail.mean()) if not tail.empty else var


def beta_and_correlation(stock: pd.Series, index: pd.Series) -> tuple[float | None, float | None, int]:
    """Beta = cov(stock, index) / var(index), on the days both have a return.

    Beta 1.0 = moves with the market, 1.5 = moves 50% more, 0.5 = half as much.
    """
    joined = pd.concat([stock.rename("s"), index.rename("i")], axis=1, join="inner").dropna()
    if len(joined) < 20 or joined["i"].std() < TINY:
        return None, None, len(joined)
    beta = joined["s"].cov(joined["i"]) / joined["i"].var()
    return float(beta), float(joined["s"].corr(joined["i"])), len(joined)


def sharpe_ratio(returns: pd.Series, risk_free_annual: float) -> float | None:
    """(average daily return - daily risk-free rate) / daily std, scaled to a year."""
    if len(returns) < 20 or returns.std() < TINY:
        return None
    excess = returns.mean() - risk_free_annual / TRADING_DAYS_PER_YEAR
    return float(excess / returns.std() * math.sqrt(TRADING_DAYS_PER_YEAR))


def sortino_ratio(returns: pd.Series, risk_free_annual: float) -> float | None:
    downside = downside_deviation(returns)
    if len(returns) < 20 or downside is None or downside < TINY:
        return None
    excess_annual = returns.mean() * TRADING_DAYS_PER_YEAR - risk_free_annual
    return float(excess_annual / downside)


def scenario_prices(price: float, returns: pd.Series, horizon_days: int) -> dict[str, float] | None:
    """Price after `horizon_days` at the 5th, 50th and 95th percentile, assuming daily log
    returns keep the mean and volatility they had in the period (a lognormal model)."""
    if len(returns) < 20:
        return None
    logs = np.log1p(returns.to_numpy(dtype=float))
    mu, sigma = logs.mean(), logs.std(ddof=1)
    drift, spread = mu * horizon_days, sigma * math.sqrt(horizon_days)
    return {
        "bear": price * math.exp(drift - Z_95 * spread),
        "base": price * math.exp(drift),
        "bull": price * math.exp(drift + Z_95 * spread),
    }


def rolling_window_extremes(close: pd.Series, horizon_days: int) -> tuple[float, float] | None:
    """Worst and best change over any `horizon_days`-long stretch of the history."""
    if len(close) <= horizon_days:
        return None
    changes = close / close.shift(horizon_days) - 1
    changes = changes.dropna()
    return float(changes.min()), float(changes.max())
