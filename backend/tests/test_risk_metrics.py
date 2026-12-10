"""Risk measures: hand-worked examples and independent re-calculations."""

import math

import numpy as np
import pandas as pd
import pytest

from app.agents.risk import metrics as rm

approx = pytest.approx


def prices(values, start="2026-01-01"):
    return pd.Series(values, index=pd.bdate_range(start, periods=len(values)), dtype=float)


@pytest.fixture(scope="module")
def random_returns():
    rng = np.random.default_rng(11)
    return pd.Series(rng.normal(0.0005, 0.02, 500))


# ---------- drawdown ----------


def test_max_drawdown_by_hand():
    # peak 120 -> trough 90 is -25%; back above 120 at 130
    close = prices([100, 120, 90, 95, 130, 125])
    dd = rm.max_drawdown(close)
    assert dd.max_drawdown == approx(0.25)
    assert dd.peak_date == close.index[1].date()
    assert dd.trough_date == close.index[2].date()
    assert dd.recovery_date == close.index[4].date()
    assert dd.current_drawdown == approx(1 - 125 / 130)


def test_drawdown_not_recovered():
    dd = rm.max_drawdown(prices([100, 80, 60, 70]))
    assert dd.max_drawdown == approx(0.4)
    assert dd.recovery_date is None
    assert dd.current_drawdown == approx(0.3)


def test_no_drawdown_when_price_only_rises():
    dd = rm.max_drawdown(prices([1, 2, 3, 4]))
    assert dd.max_drawdown == 0 and dd.peak_date is None and dd.current_drawdown == 0


def test_drawdown_series():
    assert rm.drawdown_series(prices([100, 120, 90])).tolist() == approx([0.0, 0.0, -0.25])


# ---------- volatility ----------


def test_volatility_and_downside_by_hand():
    returns = pd.Series([0.01, -0.01] * 50)
    assert rm.annualised_volatility(returns) == approx(returns.std() * math.sqrt(252))
    # only the -1% days count: sqrt(mean of [0, 0.0001, 0, 0.0001, ...]) = sqrt(0.00005)
    assert rm.downside_deviation(returns) == approx(math.sqrt(0.00005) * math.sqrt(252))
    assert rm.annualised_volatility(pd.Series([0.01])) is None


# ---------- value at risk ----------


def manual_percentile(values, q):
    """Linear interpolation between the two nearest ranks (numpy's default), written out."""
    ordered = sorted(values)
    position = (len(ordered) - 1) * q / 100
    low, high = math.floor(position), math.ceil(position)
    return ordered[low] + (ordered[high] - ordered[low]) * (position - low)


def test_historical_var_matches_manual_percentile(random_returns):
    expected = -manual_percentile(random_returns.tolist(), 5)
    assert rm.historical_var(random_returns) == approx(expected)


def test_var_on_a_small_known_set():
    # 1..100 basis-point losses and gains: the 5th percentile of -0.50..0.49 step 0.01
    returns = pd.Series([i / 100 for i in range(-50, 50)])
    assert rm.historical_var(returns) == approx(-manual_percentile(returns.tolist(), 5))
    assert rm.historical_var(returns.head(10)) is None  # too few days


def test_expected_shortfall_is_the_tail_average(random_returns):
    var = rm.historical_var(random_returns)
    tail = [r for r in random_returns if r <= -var]
    assert rm.expected_shortfall(random_returns) == approx(-sum(tail) / len(tail))
    assert rm.expected_shortfall(random_returns) >= var


def test_parametric_var_formula(random_returns):
    expected = -(random_returns.mean() - 1.6448536269514722 * random_returns.std())
    assert rm.parametric_var(random_returns) == approx(expected)


# ---------- beta, Sharpe, Sortino ----------


def test_beta_of_a_stock_that_moves_twice_the_index(random_returns):
    index = random_returns
    beta, corr, days = rm.beta_and_correlation(index * 2, index)
    assert beta == approx(2.0) and corr == approx(1.0) and days == 500
    beta, corr, _ = rm.beta_and_correlation(-index, index)
    assert beta == approx(-1.0) and corr == approx(-1.0)


def test_beta_uses_only_common_days():
    a = pd.Series(np.linspace(-0.01, 0.01, 40), index=pd.bdate_range("2026-01-01", periods=40))
    b = a.iloc[5:] * 0.5
    beta, _corr, days = rm.beta_and_correlation(a, b)
    assert days == 35 and beta == approx(2.0)
    assert rm.beta_and_correlation(a.head(10), b.head(10))[0] is None


def test_beta_matches_numpy_covariance(random_returns):
    rng = np.random.default_rng(3)
    stock = random_returns * 1.3 + pd.Series(rng.normal(0, 0.01, 500))
    cov = np.cov(stock, random_returns, ddof=1)
    assert rm.beta_and_correlation(stock, random_returns)[0] == approx(cov[0, 1] / cov[1, 1])


def test_sharpe_and_sortino_by_hand():
    returns = pd.Series([0.002, -0.001] * 50)  # mean 0.0005
    rf = 0.0252  # 0.0001 a day
    expected_sharpe = (0.0005 - 0.0001) / returns.std() * math.sqrt(252)
    assert rm.sharpe_ratio(returns, rf) == approx(expected_sharpe)
    downside = math.sqrt(0.0000005) * math.sqrt(252)  # half the days lose 0.1%
    assert rm.sortino_ratio(returns, rf) == approx((0.0005 * 252 - rf) / downside)
    assert rm.sharpe_ratio(pd.Series([0.001] * 30), rf) is None  # no variation


# ---------- scenarios ----------


def test_scenarios_without_volatility_collapse_to_one_price():
    returns = pd.Series([0.001] * 100)
    result = rm.scenario_prices(100.0, returns, 63)
    expected = 100 * math.exp(63 * math.log(1.001))
    assert result["bear"] == approx(expected) and result["base"] == approx(expected) and result["bull"] == approx(expected)


def test_scenarios_spread_with_volatility(random_returns):
    result = rm.scenario_prices(100.0, random_returns, 63)
    assert result["bear"] < result["base"] < result["bull"]
    logs = np.log1p(random_returns)
    assert result["bull"] / result["base"] == approx(math.exp(1.6448536269514722 * logs.std(ddof=1) * math.sqrt(63)))


def test_rolling_window_extremes_by_hand():
    close = prices([100, 110, 90, 99, 120])
    worst, best = rm.rolling_window_extremes(close, 2)
    assert worst == approx(90 / 100 - 1)  # 100 -> 90
    assert best == approx(120 / 90 - 1)  # 90 -> 120
    assert rm.rolling_window_extremes(close, 10) is None
