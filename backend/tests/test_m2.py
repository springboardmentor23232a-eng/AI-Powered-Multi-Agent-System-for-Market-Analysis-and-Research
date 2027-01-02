"""Each calculation is checked against a separate plain-Python implementation."""
import math
import statistics

import numpy as np
import pandas as pd
import pytest

from app.agents import fundamental, news, risk, technical
from app.agents.schemas import Request
from app.analysis import indicators as ind
from app.analysis.ratios import valuation

X = list(100 * np.exp(np.cumsum(np.random.default_rng(7).normal(0, 0.02, 120))))
S = pd.Series(X)


def ref_ema(v, n):
    out = [v[0]]
    for x in v[1:]:
        out.append(out[-1] + 2 / (n + 1) * (x - out[-1]))
    return out


def test_sma_ema_macd():
    assert ind.sma(S, 20).iloc[-1] == pytest.approx(sum(X[-20:]) / 20)
    assert ind.ema(S, 20).iloc[-1] == pytest.approx(ref_ema(X, 20)[-1])
    line = [a - b for a, b in zip(ref_ema(X, 12), ref_ema(X, 26))]
    got_line, got_sig, _ = ind.macd(S)
    assert got_line.iloc[-1] == pytest.approx(line[-1])
    assert got_sig.iloc[-1] == pytest.approx(ref_ema(line, 9)[-1])


def test_rsi():
    d = [b - a for a, b in zip(X, X[1:])]
    g = sum(max(x, 0) for x in d[:14]) / 14
    l = sum(max(-x, 0) for x in d[:14]) / 14
    for x in d[14:]:
        g, l = (g * 13 + max(x, 0)) / 14, (l * 13 + max(-x, 0)) / 14
    assert ind.rsi(S).iloc[-1] == pytest.approx(100 - 100 / (1 + g / l))
    assert ind.rsi(pd.Series(range(30), dtype=float)).iloc[-1] == 100


def test_volatility_drawdown():
    r = [math.log(b / a) for a, b in zip(X, X[1:])]
    assert ind.annual_volatility(S) == pytest.approx(statistics.stdev(r) * math.sqrt(252))
    worst = min(X[j] / X[i] - 1 for i in range(len(X)) for j in range(i, len(X)))
    assert ind.max_drawdown(S) == pytest.approx(worst)


def test_ratios_and_agents():
    req = Request(ticker="DEMO", peers=["PEER"])
    f, t, n = fundamental.run(req), technical.run(req), news.run(req)
    y = f.data["years"][0]
    assert y["revenue_growth"] == pytest.approx(10000 / 8800 - 1)
    assert y["roe"] == pytest.approx(0.2) and y["debt_to_equity"] == pytest.approx(0.25)
    assert f.data["valuation"] == {"pe": pytest.approx(20), "pb": pytest.approx(4)}
    assert t.status == "completed" and n.data["items"][0]["url"] and n.data["items"][0]["published_at"]
    r = risk.run(req, {"fundamental": f, "technical": t, "news": n})
    assert any("Net income declined" in x for x in r.data["risks"])
    assert risk.run(req, {"technical": t}).data == risk.run(req, {"technical": t}).data  # reproducible


def test_currency_mismatch_skips_valuation():
    val, notes = valuation({"currency": "INR", "financial_currency": "USD", "periods": ["2025"]})
    assert val["pe"] is None and notes


def test_analysis_route(client, auth):
    assert client.get("/api/analysis/technical/DEMO", headers=auth).json()["signal"]
