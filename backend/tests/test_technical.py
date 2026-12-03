import json
import math
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from app.agents import technical as ta
from app.services import market_data as md

# Closing prices from the well-known StockCharts RSI worked example (14-day RSI).
CLASSIC = [44.3389, 44.0902, 44.1497, 43.6124, 44.3278, 44.8264, 45.0955, 45.4766, 45.8437, 46.0833, 45.8947,
           46.0328, 45.6140, 46.2820, 46.2820, 46.0028, 46.0328, 46.4116, 46.2222, 45.6439, 46.2122, 46.2521,
           45.7137, 46.4515, 45.7835, 45.3548, 44.0288, 44.1783, 44.2181, 44.5672, 43.4205, 42.6628, 43.1314]
CLASSIC_RSI = [70.53, 66.32, 66.55, 69.41, 66.36, 57.97]
PROFILE = {"company_name": "Test Co", "currency": "USD"}


def frame(closes, start="2021-01-04"):
    idx = pd.bdate_range(start, periods=len(closes))
    c = pd.Series(closes, index=idx, dtype=float)
    return pd.DataFrame({"Open": c, "High": c * 1.01, "Low": c * 0.99, "Close": c, "Volume": 1000.0})


def uptrend(n=300):
    t = np.arange(n)
    return 100 * np.exp(0.002 * t) * (1 + 0.004 * np.sin(t / 3))


def downtrend(n=300):
    t = np.arange(n)
    return 200 * np.exp(-0.002 * t) * (1 + 0.004 * np.sin(t / 3))


# ---------- indicator maths ----------
def test_sma():
    s = ta.sma(pd.Series(range(1, 11)), 3)
    assert s.iloc[:2].isna().all()
    assert list(s.iloc[2:]) == [2, 3, 4, 5, 6, 7, 8, 9]


def test_ema_is_seeded_with_sma_and_follows_the_formula():
    e = ta.ema(pd.Series(range(1, 11)), 3)
    assert e.iloc[:2].isna().all()
    assert list(e.iloc[2:]) == [2, 3, 4, 5, 6, 7, 8, 9]      # seed 2, then 0.5*x + 0.5*previous


def test_ema_converges_to_pandas_ewm():
    c = pd.Series(uptrend(200))
    mine, ref = ta.ema(c, 12), c.ewm(span=12, adjust=False).mean()
    assert abs(mine.iloc[-1] - ref.iloc[-1]) < 1e-6


def test_rsi_matches_published_example():
    r = ta.rsi(pd.Series(CLASSIC)).dropna()
    assert len(r) == len(CLASSIC) - 14
    for got, want in zip(r.iloc[:6], CLASSIC_RSI):
        assert abs(got - want) < 0.05
    assert abs(r.iloc[-1] - 37.77) < 0.05


def test_rsi_extremes():
    assert ta.rsi(pd.Series(np.arange(1, 40.0))).iloc[-1] == 100.0
    assert ta.rsi(pd.Series(np.arange(40.0, 1, -1))).iloc[-1] == 0.0
    assert ta.rsi(pd.Series([10.0] * 40)).iloc[-1] == 50.0
    assert ta.rsi(pd.Series([1.0, 2.0])).isna().all()


def test_macd_parts_are_consistent():
    c = pd.Series(uptrend(120))
    line, sig, hist = ta.macd(c)
    assert line.first_valid_index() == 25 and sig.first_valid_index() == 33
    assert abs(hist.iloc[-1] - (line.iloc[-1] - sig.iloc[-1])) < 1e-12
    assert line.iloc[-1] > 0                                    # rising prices: fast EMA above slow EMA
    assert abs(ta.macd(pd.Series([50.0] * 80))[0].iloc[-1]) < 1e-12


def test_historical_volatility_formula():
    r = np.array([0.01, -0.01] * 10)
    close = pd.Series(100 * np.exp(np.concatenate([[0], np.cumsum(r)])))
    hv = ta.historical_volatility(close, 20).iloc[-1]
    assert abs(hv - 0.01 * math.sqrt(20 / 19) * math.sqrt(252)) < 1e-9
    assert ta.historical_volatility(pd.Series([100.0] * 40), 20).iloc[-1] == 0


def test_last_cross():
    a = pd.Series([1, 1, 1, 3, 3.0])
    b = pd.Series([2, 2, 2, 2, 2.0])
    assert ta.last_cross(a, b, 5) == 1
    assert ta.last_cross(b, a, 5) == -1
    assert ta.last_cross(a, b, 1) == 0                      # the cross was 2 days ago
    assert ta.last_cross(pd.Series([1.0]), pd.Series([2.0]), 5) == 0


# ---------- trend numbers ----------
def test_trend_stats():
    closes = list(np.linspace(100, 200, 300)) + [180.0]
    df = frame(closes)
    t = ta.trend_stats(df, df["Close"], 126)
    assert t["returns"]["1m"] == pytest.approx(180 / closes[-22] - 1, abs=1e-4)
    assert t["max_drawdown"] == pytest.approx(180 / closes[-2] - 1, abs=1e-4)
    assert t["pct_from_high"] < 0 < t["pct_from_low"]
    assert 0 < t["range_position"] < 1


# ---------- verdicts ----------
def test_uptrend_is_upward():
    r = ta.build_report("UP", "NASDAQ", frame(uptrend()), PROFILE)
    a = r["assessment"]
    assert a["verdict"] == "upward" and a["label"] == "Upward trend"
    assert a["bullish"] >= 5 and a["bearish"] <= 1
    assert any(c["id"] == "bullish_alignment" and c["active"] for c in r["conditions"])


def test_downtrend_is_downward():
    r = ta.build_report("DN", "NASDAQ", frame(downtrend()), PROFILE)
    assert r["assessment"]["verdict"] == "downward" and r["assessment"]["bullish"] == 0
    assert any(c["id"] == "bearish_alignment" and c["active"] for c in r["conditions"])


def test_pullback_inside_an_uptrend_is_mixed():
    closes = list(uptrend(260)) + list(uptrend(260)[-1] * np.linspace(1, 0.90, 25))
    r = ta.build_report("PB", "NASDAQ", frame(closes), PROFILE)
    a = r["assessment"]
    assert a["verdict"] == "mixed" and a["bullish"] >= 1 and a["bearish"] >= 1
    assert "disagree" in a["summary"]


def test_short_history_is_insufficient_not_an_error():
    r = ta.build_report("NEW", "NASDAQ", frame(uptrend(40)), PROFILE)
    assert r["assessment"]["verdict"] == "insufficient"
    assert r["indicators"]["sma200"] is None and r["data_notes"]
    with pytest.raises(md.DataUnavailable):
        ta.build_report("NEW", "NASDAQ", frame(uptrend(20)), PROFILE)


# ---------- conditions ----------
def test_rsi_overbought_after_a_steep_rally():
    closes = list(np.linspace(100, 100, 250)) + list(np.linspace(100, 140, 20))
    r = ta.build_report("R", "NASDAQ", frame(closes), PROFILE)
    on = {c["id"] for c in r["conditions"] if c["active"]}
    assert r["indicators"]["rsi"] >= 70 and "rsi_overbought" in on and "near_52w_high" in on


def test_golden_cross_is_detected():
    closes = list(np.linspace(200, 100, 260)) + list(np.linspace(100, 230, 70))
    df = frame(closes)
    for k in range(0, 70):                                   # find a day when the cross just happened
        r = ta.build_report("G", "NASDAQ", df.iloc[: len(df) - k], PROFILE)
        if any(c["id"] == "golden_cross" and c["active"] for c in r["conditions"]):
            break
    else:
        raise AssertionError("no golden cross found in the test series")
    assert r["indicators"]["sma50"] > r["indicators"]["sma200"]


# ---------- report shape ----------
def test_report_is_json_and_aligned():
    r = ta.build_report("UP", "NASDAQ", frame(uptrend(400)), PROFILE, "6mo")
    json.dumps(r)
    s = r["series"]
    assert len(s["dates"]) == 126 and all(len(v) == 126 for v in s.values())
    assert s["sma200"][0] is not None                        # warm-up uses history before the shown window
    assert r["disclaimer"] in r["limitations"][0] and "predictions" in r["assessment"]["summary"]
    assert len(ta.build_report("UP", "NASDAQ", frame(uptrend(400)), PROFILE, "5y")["series"]["dates"]) == 400
    with pytest.raises(md.DataUnavailable):
        ta.build_report("UP", "NASDAQ", frame(uptrend(400)), PROFILE, "10y")


def test_analyze_falls_back_when_5y_fails(monkeypatch):
    calls = []

    def fake_history(ticker, period):
        calls.append(period)
        if period == "5y":
            raise md.DataUnavailable("too few valid rows")
        return SimpleNamespace(df=frame(uptrend(260)), meta={"source_url": "https://example.test"})

    monkeypatch.setattr(md, "get_history", fake_history)
    monkeypatch.setattr(md, "get_profile", lambda t: {"profile": PROFILE})
    r = ta.analyze("NEW", "NASDAQ", "1y")
    assert calls == ["5y", "1y"] and r["meta"]["source_url"] == "https://example.test"
    monkeypatch.setattr(md, "get_history", lambda t, p: (_ for _ in ()).throw(md.DataUnavailable("none")))
    with pytest.raises(md.DataUnavailable):
        ta.analyze("BAD", "NASDAQ")


# ---------- the verdict must not hide a conflicting one-year picture ----------
def test_recovery_after_a_fall_mentions_the_negative_year():
    closes = list(np.linspace(200, 110, 170)) + list(np.linspace(110, 190, 90))
    r = ta.build_report("REC", "NASDAQ", frame(closes), PROFILE)
    assert r["assessment"]["verdict"] == "upward" and r["trend"]["returns"]["1y"] < 0
    assert "lower than a year ago" in r["assessment"]["summary"]


def test_decline_after_a_rally_mentions_the_positive_year():
    closes = list(np.linspace(100, 200, 170)) + list(np.linspace(200, 115, 90))
    r = ta.build_report("DEC", "NASDAQ", frame(closes), PROFILE)
    assert r["assessment"]["verdict"] == "downward" and r["trend"]["returns"]["1y"] > 0
    assert "higher than a year ago" in r["assessment"]["summary"]


def test_no_note_when_trend_and_year_agree():
    r = ta.build_report("UP", "NASDAQ", frame(list(np.linspace(100, 200, 260))), PROFILE)
    assert "Note:" not in r["assessment"]["summary"]
