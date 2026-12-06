import numpy as np
import pandas as pd
import pytest

from app.technical.agent import analyze
from app.technical.indicators import add_indicators, feature_frame, rsi


def prices(n=400, drift=0.001, seed=1):
    r = np.random.default_rng(seed).normal(drift, 0.01, n)
    c = 100 * np.exp(np.cumsum(r))
    return pd.DataFrame({"date": pd.bdate_range("2015-01-01", periods=n), "open": c, "high": c * 1.01, "low": c * 0.99, "close": c, "volume": 1e6})


def test_rsi_bounds_and_uptrend():
    c = pd.Series(np.arange(1.0, 100.0))
    assert rsi(c).dropna().iloc[-1] == pytest.approx(100)


def test_indicators_have_no_lookahead():
    p = prices()
    full, cut = feature_frame(p), feature_frame(p.iloc[:300])
    assert np.allclose(full.iloc[299].fillna(0), cut.iloc[299].fillna(0))


def test_agent_output_shape():
    r = analyze(prices(drift=0.003), None, "TST", "NYSE", "6M")
    assert r["verdict"] in ("Upward trend", "Downward trend", "Mixed signals")
    assert len(r["chart"]["dates"]) == 126 and r["conditions"]


def test_too_little_history():
    with pytest.raises(ValueError):
        analyze(prices(30), None, "TST", "NYSE", "1M")
