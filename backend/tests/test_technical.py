"""Tests for Module 4 (technical indicators + ML). Synthetic prices are used ONLY here, to verify the maths."""
import numpy as np
import pandas as pd
import pytest

from app.technical_indicators import (analyse_technical, compute_indicators, ema, evaluate_conditions,
                                      historical_volatility, macd, rsi, sma, verdict)
from app.technical_ml import HORIZON, run_models


def prices(close, start="2020-01-01"):
    close = np.asarray(close, dtype=float)
    n = len(close)
    return pd.DataFrame({"date": pd.bdate_range(start, periods=n).strftime("%Y-%m-%d"), "open": close,
                         "high": close * 1.01, "low": close * 0.99, "close": close,
                         "volume": np.full(n, 1_000_000.0)})


def test_sma_and_ema_match_manual_calculation():
    s = pd.Series([1.0, 2, 3, 4, 5, 6])
    assert sma(s, 3).tolist()[2:] == [2.0, 3.0, 4.0, 5.0] and np.isnan(sma(s, 3).iloc[1])
    e = ema(s, 3)                       # alpha = 2/(3+1) = 0.5, seeded with the first value
    exp = [1.0]
    for v in s.iloc[1:]:
        exp.append(0.5 * v + 0.5 * exp[-1])
    assert np.allclose(e.iloc[2:], exp[2:]) and np.isnan(e.iloc[1])


def test_rsi_matches_wilder_reference_and_bounds():
    rng = np.random.default_rng(3)
    c = pd.Series(100 + np.cumsum(rng.normal(0, 1, 400)))
    ours = rsi(c, 14)
    d = c.diff()
    gain, loss = d.clip(lower=0).values, (-d.clip(upper=0)).values
    ag, al = gain[1:15].mean(), loss[1:15].mean()     # Wilder: first average is a simple mean
    ref = {14: 100 - 100 / (1 + ag / al)}
    for i in range(15, len(c)):
        ag, al = (ag * 13 + gain[i]) / 14, (al * 13 + loss[i]) / 14
        ref[i] = 100 - 100 / (1 + ag / al)
    assert abs(ours.iloc[-1] - ref[len(c) - 1]) < 0.01            # converges to the textbook value
    assert ours.dropna().between(0, 100).all()
    assert rsi(pd.Series(np.arange(1.0, 60))).iloc[-1] == 100.0   # only gains
    assert rsi(pd.Series(np.full(40, 5.0))).iloc[-1] == 50.0      # flat


def test_macd_and_volatility():
    c = pd.Series(100 + np.cumsum(np.random.default_rng(5).normal(0.1, 1, 200)))
    m = macd(c)
    assert np.allclose(m["macd"], ema(c, 12) - ema(c, 26), equal_nan=True)
    assert np.allclose(m["macd_hist"], m["macd"] - m["macd_signal"], equal_nan=True)
    hv = historical_volatility(c, 20)
    lr = np.log(c / c.shift(1))
    assert abs(hv.iloc[-1] - lr.iloc[-20:].std(ddof=1) * np.sqrt(252) * 100) < 1e-9
    flat = historical_volatility(pd.Series(np.full(50, 10.0)), 20)
    assert flat.iloc[-1] == 0.0


def test_clear_uptrend_and_downtrend_verdicts():
    up = analyse_technical(prices(100 * 1.002 ** np.arange(400)), "1y")
    down = analyse_technical(prices(100 * 0.998 ** np.arange(400)), "1y")
    assert up["verdict"]["label"] == "Upward trend" and up["trend"]["direction"] == "upward" and up["trend"]["strength"] == "strong"
    assert down["verdict"]["label"] == "Downward trend" and down["trend"]["max_drawdown_pct"] < -30
    assert {c["id"]: c["signal"] for c in up["conditions"]}["price_vs_sma200"] == "bullish"


def test_mixed_signals_when_indicators_disagree():
    close = np.concatenate([100 * 1.003 ** np.arange(300), 100 * 1.003 ** 299 * 0.99 ** np.arange(1, 16)])
    r = analyse_technical(prices(close), "6mo")
    assert r["verdict"]["bullish"] > 0 and r["verdict"]["bearish"] > 0
    assert r["verdict"]["label"] in ("Mixed signals", "Upward trend")   # sharp pullback: some bearish signals appear
    assert any(c["signal"] == "bearish" for c in r["conditions"])


def test_short_history_marks_conditions_unavailable_not_guessed():
    r = analyse_technical(prices(100 + np.arange(40.0)), "1y")
    by = {c["id"]: c for c in r["conditions"]}
    assert by["price_vs_sma200"]["signal"] == "unavailable" and by["sma_cross"]["value"] is None
    assert any("200-day SMA" in w for w in r["warnings"])


def test_golden_cross_event_is_detected():
    close = np.concatenate([np.linspace(200, 100, 250), np.linspace(100, 220, 60)])
    ind = compute_indicators(prices(close))
    cond = {c["id"]: c for c in evaluate_conditions(ind)}["sma_cross"]
    assert cond["signal"] == "bullish" and "golden cross" in cond["detail"]


def test_verdict_needs_three_evaluated_conditions():
    conds = [{"counts_toward_verdict": True, "signal": "bullish"}, {"counts_toward_verdict": True, "signal": "unavailable"}]
    assert verdict(conds)["label"] == "Insufficient data"


def test_series_window_follows_selected_period():
    p = prices(100 + np.cumsum(np.random.default_rng(2).normal(0, 1, 600)))
    assert len(analyse_technical(p, "1mo")["series"]) < len(analyse_technical(p, "1y")["series"]) < len(analyse_technical(p, "5y")["series"])


# ------------------------------------------------------------------ ML
def test_ml_rarely_claims_an_edge_on_pure_noise():
    """Random walks contain nothing to learn. Across several of them the 'edge' flag must stay rare (it is a ~2.5% test)."""
    flagged = runs = 0
    for seed in range(8):
        rng = np.random.default_rng(seed)
        out = run_models(compute_indicators(prices(100 * np.exp(np.cumsum(rng.normal(0, 0.01, 1300))))))
        assert out["status"] == "ok" and out["horizon_days"] == HORIZON and len(out["models"]) == 2
        for m in out["models"]:
            assert 0 <= m["probability_up"] <= 1 and m["folds"] >= 3
            runs += 1
            flagged += m["demonstrated_edge"]
    assert flagged <= 1, f"{flagged}/{runs} model runs claimed an edge on random data"
    assert "not a guarantee" in out["disclaimer"]


def test_ml_detects_a_real_pattern_when_one_exists():
    rng = np.random.default_rng(7)
    rets, drift = [], 0.004
    for i in range(1500):                                   # persistent up/down regimes: momentum is genuinely predictive
        if i % 60 == 0:
            drift = rng.choice([-0.004, 0.004])
        rets.append(drift + rng.normal(0, 0.004))
    out = run_models(compute_indicators(prices(100 * np.exp(np.cumsum(rets)))))
    assert out["status"] == "ok" and out["any_edge"] is True
    best = max(out["models"], key=lambda m: m["accuracy"])
    assert best["accuracy"] > best["baseline_accuracy"] + 0.02


def test_ml_unavailable_with_short_history():
    out = run_models(compute_indicators(prices(100 + np.cumsum(np.random.default_rng(1).normal(0, 1, 150)))))
    assert out["status"] == "unavailable" and "250" in out["reason"] and out["models"] == []
