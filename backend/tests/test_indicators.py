"""Technical indicators validated against hand calculations and independent pandas/numpy versions."""

import math
import random

import numpy as np
import pandas as pd
import pytest

from app.technicals import indicators as ind


def _prices(n=300, seed=7):
    rng = random.Random(seed)
    p, out = 100.0, []
    for _ in range(n):
        p *= math.exp(rng.gauss(0.0004, 0.015))
        out.append(round(p, 4))
    return out


def _approx_series(ours, ref, start):
    assert all(v is None for v in ours[:start])
    np.testing.assert_allclose([v for v in ours[start:]], ref, rtol=1e-9, atol=1e-9)


# ---------------- hand-checked small cases ----------------


def test_sma_by_hand():
    assert ind.sma([1, 2, 3, 4, 5], 3) == [None, None, 2.0, 3.0, 4.0]


def test_ema_by_hand():
    # alpha = 0.5, seed = mean(2, 4, 6) = 4 -> 0.5*8 + 0.5*4 = 6 -> 0.5*10 + 0.5*6 = 8
    assert ind.ema([2, 4, 6, 8, 10], 3) == [None, None, 4.0, 6.0, 8.0]


def test_rsi_extremes():
    assert ind.rsi(list(range(1, 30)), 14)[-1] == 100.0  # only gains
    assert ind.rsi(list(range(30, 1, -1)), 14)[-1] == pytest.approx(0.0)  # only losses
    assert ind.rsi([5.0] * 20, 14)[-1] == 50.0  # no movement
    assert ind.rsi([1, 2, 3], 14) == [None, None, None]


def test_rsi_textbook_seed():
    # First RSI uses simple averages: gains 1,0,2 / losses 0,1,0 over n=3
    closes = [10, 11, 10, 12]
    avg_gain, avg_loss = 3 / 3, 1 / 3
    assert ind.rsi(closes, 3)[3] == pytest.approx(100 - 100 / (1 + avg_gain / avg_loss))


def test_volatility_by_hand():
    closes = [100, 110, 99]
    r = [math.log(1.1), math.log(0.9)]
    mean = sum(r) / 2
    std = math.sqrt(sum((x - mean) ** 2 for x in r) / 1)
    assert ind.annualized_volatility(closes) == pytest.approx(std * math.sqrt(252))


def test_max_drawdown_and_trend():
    assert ind.max_drawdown([100, 120, 90, 130, 117]) == pytest.approx(90 / 120 - 1)
    growth, r2 = ind.linear_trend([100 * 1.001**i for i in range(100)])
    assert growth == pytest.approx(1.001**252 - 1)
    assert r2 == pytest.approx(1.0)


def test_last_cross():
    fast = [1, 2, 3, 4, 5]
    slow = [3, 3, 3, 3, 3]
    assert ind.last_cross(fast, slow, 10) == ("above", 1)  # crossed between index 2 (equal) and 3
    assert ind.last_cross(fast, slow, 1) == (None, None)
    assert ind.last_cross([5, 4, 3, 2], [3, 3, 3, 3], 5) == ("below", 0)


def test_bad_windows():
    with pytest.raises(ValueError):
        ind.sma([1, 2], 0)
    with pytest.raises(ValueError):
        ind.macd([1, 2, 3], fast=26, slow=12)


# ---------------- independent pandas / numpy implementations ----------------


@pytest.mark.parametrize("n", [5, 20, 50, 200])
def test_sma_matches_pandas(n):
    p = _prices()
    ref = pd.Series(p).rolling(n).mean().dropna().tolist()
    _approx_series(ind.sma(p, n), ref, n - 1)


@pytest.mark.parametrize("n", [12, 26])
def test_ema_matches_pandas(n):
    p = _prices()
    # pandas EMA (adjust=False) seeded with the same SMA starting value
    seeded = [sum(p[:n]) / n] + p[n:]
    ref = pd.Series(seeded).ewm(span=n, adjust=False).mean().tolist()
    _approx_series(ind.ema(p, n), ref, n - 1)


def test_rsi_matches_pandas_wilder():
    p, n = _prices(), 14
    d = pd.Series(p).diff().iloc[1:]
    gains, losses = d.clip(lower=0).tolist(), (-d).clip(lower=0).tolist()
    g = pd.Series([sum(gains[:n]) / n] + gains[n:]).ewm(alpha=1 / n, adjust=False).mean()
    l = pd.Series([sum(losses[:n]) / n] + losses[n:]).ewm(alpha=1 / n, adjust=False).mean()
    ref = (100 - 100 / (1 + g / l)).tolist()
    _approx_series(ind.rsi(p, n), ref, n)


def test_macd_matches_pandas():
    p = _prices()
    line, sig, hist = ind.macd(p)
    s = pd.Series(p)
    e12 = pd.Series([s[:12].mean()] + p[12:]).ewm(span=12, adjust=False).mean()
    e26 = pd.Series([s[:26].mean()] + p[26:]).ewm(span=26, adjust=False).mean()
    ref_line = (e12.iloc[14:].reset_index(drop=True) - e26).tolist()  # align both to index 25
    _approx_series(line, ref_line, 25)
    ref_sig = pd.Series([sum(ref_line[:9]) / 9] + ref_line[9:]).ewm(span=9, adjust=False).mean().tolist()
    _approx_series(sig, ref_sig, 33)
    _approx_series(hist, (np.array(ref_line[8:]) - np.array(ref_sig)).tolist(), 33)


def test_rolling_volatility_matches_pandas():
    p = _prices()
    logret = np.log(pd.Series(p)).diff()
    ref = (logret.rolling(20).std(ddof=1) * math.sqrt(252)).dropna().tolist()
    _approx_series(ind.rolling_volatility(p, 20), ref, 20)
    assert ind.annualized_volatility(p) == pytest.approx(logret.dropna().std(ddof=1) * math.sqrt(252))
