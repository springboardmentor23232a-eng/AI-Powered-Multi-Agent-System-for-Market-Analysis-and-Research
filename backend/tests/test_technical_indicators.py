"""Technical indicators.

1. Small examples worked out by hand.
2. A second, independent implementation written here with plain Python loops.
3. The open-source `ta` library as an outside reference. `ta` starts its EMA and
   RSI slightly differently (no SMA seed), so values are compared after a
   warm-up of 150 days, when the effect of the starting value has faded away.
"""

import math

import numpy as np
import pandas as pd
import pytest

from app.agents.technical import indicators as ind

approx = pytest.approx


def series(values):
    return pd.Series(values, dtype=float)


@pytest.fixture(scope="module")
def prices():
    """600 days of a random walk with a fixed seed (same numbers every run)."""
    rng = np.random.default_rng(42)
    return series(100 * np.exp(np.cumsum(rng.normal(0.0003, 0.015, 600))))


# ---------- hand-worked examples ----------


def test_sma_by_hand():
    result = ind.sma(series([1, 2, 3, 4, 5, 6]), 3)
    assert result.isna().tolist()[:2] == [True, True]
    assert result.tolist()[2:] == [2.0, 3.0, 4.0, 5.0]


def test_ema_by_hand():
    # n = 3 -> k = 0.5. Seed = average(10, 11, 12) = 11, then 13*0.5 + 11*0.5 = 12, 14*0.5 + 12*0.5 = 13
    result = ind.ema(series([10, 11, 12, 13, 14]), 3)
    assert result.isna().tolist()[:2] == [True, True]
    assert result.tolist()[2:] == approx([11.0, 12.0, 13.0])


def test_ema_skips_leading_gaps():
    result = ind.ema(series([math.nan, math.nan, 10, 11, 12, 13]), 3)
    assert result.tolist()[4:] == approx([11.0, 12.0])


def test_rsi_by_hand():
    # closes 1,2,1,2,3 with n = 2: changes +1,-1,+1,+1
    # first averages: gain (1+0)/2 = 0.5, loss (0+1)/2 = 0.5 -> RSI 50
    # next: gain (0.5+1)/2 = 0.75, loss 0.25 -> RS 3 -> RSI 75
    # next: gain 0.875, loss 0.125 -> RS 7 -> RSI 87.5
    result = ind.rsi(series([1, 2, 1, 2, 3]), 2)
    assert result.isna().tolist()[:2] == [True, True]
    assert result.tolist()[2:] == approx([50.0, 75.0, 87.5])


def test_rsi_extremes():
    assert ind.rsi(series(range(1, 40)), 14).iloc[-1] == 100.0  # only gains
    assert ind.rsi(series(range(40, 1, -1)), 14).iloc[-1] == approx(0.0)  # only losses
    assert ind.rsi(series([5.0] * 30), 14).iloc[-1] == 50.0  # no movement
    assert ind.rsi(series([1, 2, 3]), 14).isna().all()  # not enough data


def test_macd_parts_fit_together(prices):
    result = ind.macd(prices)
    expected_line = ind.ema(prices, 12) - ind.ema(prices, 26)
    pd.testing.assert_series_equal(result["macd"], expected_line, check_names=False)
    valid = result.dropna()
    assert (valid["histogram"] - (valid["macd"] - valid["signal"])).abs().max() < 1e-12
    # the line needs 26 days, the signal 9 more
    assert result["macd"].first_valid_index() == 25
    assert result["signal"].first_valid_index() == 33


def test_volatility_by_hand():
    # log returns alternate +0.01 / -0.01 -> sample std = 0.01 * sqrt(n / (n - 1))
    log_prices = np.cumsum([0.0] + [0.01, -0.01] * 50)
    close = series(100 * np.exp(log_prices))
    n = 100
    expected = 0.01 * math.sqrt(n / (n - 1)) * math.sqrt(252)
    assert ind.annualised_volatility(close) == approx(expected)
    assert ind.annualised_volatility(series([100.0] * 30)) == approx(0.0)
    assert ind.annualised_volatility(series([100.0])) is None


def test_rolling_volatility_window():
    close = series(100 * np.exp(np.cumsum([0.0] + [0.01, -0.01] * 20)))
    result = ind.rolling_volatility(close, 20)
    assert result.first_valid_index() == 20
    assert result.iloc[-1] == approx(0.01 * math.sqrt(20 / 19) * math.sqrt(252))


def test_trend_line_on_exact_growth():
    # +0.1% every day -> fitted line rises e^(0.001*252) - 1 a year, perfect fit
    close = series(100 * np.exp(0.001 * np.arange(300)))
    slope, r2 = ind.trend_line(close)
    assert slope == approx(math.exp(0.252) - 1)
    assert r2 == approx(1.0)
    assert ind.trend_line(series([1, 2, 3])) == (None, None)


# ---------- independent implementation with plain loops ----------


def loop_sma(values, n):
    return [None if i < n - 1 else sum(values[i - n + 1 : i + 1]) / n for i in range(len(values))]


def loop_ema(values, n):
    out, k = [None] * len(values), 2 / (n + 1)
    out[n - 1] = sum(values[:n]) / n
    for i in range(n, len(values)):
        out[i] = values[i] * k + out[i - 1] * (1 - k)
    return out


def loop_rsi(values, n):
    out = [None] * len(values)
    gains = [max(values[i] - values[i - 1], 0) for i in range(1, len(values))]
    losses = [max(values[i - 1] - values[i], 0) for i in range(1, len(values))]
    avg_g, avg_l = sum(gains[:n]) / n, sum(losses[:n]) / n
    out[n] = 100 - 100 / (1 + avg_g / avg_l)
    for i in range(n, len(gains)):
        avg_g = (avg_g * (n - 1) + gains[i]) / n
        avg_l = (avg_l * (n - 1) + losses[i]) / n
        out[i + 1] = 100 - 100 / (1 + avg_g / avg_l)
    return out


def assert_same(ours: pd.Series, reference: list):
    for i, (a, b) in enumerate(zip(ours.tolist(), reference, strict=True)):
        if b is None:
            assert math.isnan(a), i
        else:
            assert a == approx(b, rel=1e-10), i


def test_sma_matches_loop(prices):
    assert_same(ind.sma(prices, 50), loop_sma(prices.tolist(), 50))


def test_ema_matches_loop(prices):
    assert_same(ind.ema(prices, 20), loop_ema(prices.tolist(), 20))


def test_rsi_matches_loop(prices):
    assert_same(ind.rsi(prices, 14), loop_rsi(prices.tolist(), 14))


# ---------- outside reference: the `ta` library ----------

WARMUP = 150


def compare_after_warmup(ours: pd.Series, theirs: pd.Series, tolerance: float):
    diff = (ours.iloc[WARMUP:] - theirs.iloc[WARMUP:]).abs().max()
    assert diff < tolerance, diff


def test_against_ta_library(prices):
    ta_trend = pytest.importorskip("ta.trend")
    ta_momentum = pytest.importorskip("ta.momentum")

    compare_after_warmup(ind.sma(prices, 50), ta_trend.SMAIndicator(prices, 50).sma_indicator(), 1e-9)
    compare_after_warmup(ind.ema(prices, 20), ta_trend.EMAIndicator(prices, 20).ema_indicator(), 1e-6)
    compare_after_warmup(ind.rsi(prices, 14), ta_momentum.RSIIndicator(prices, 14).rsi(), 1e-3)
    ours, theirs = ind.macd(prices), ta_trend.MACD(prices)
    compare_after_warmup(ours["macd"], theirs.macd(), 1e-4)
    compare_after_warmup(ours["signal"], theirs.macd_signal(), 1e-4)
    compare_after_warmup(ours["histogram"], theirs.macd_diff(), 1e-4)
