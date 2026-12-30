"""Unit tests for financial ratio calculations and technical indicators using synthetic datasets."""

import math
import numpy as np
import pandas as pd

from app.tests.conftest import make_synthetic_ohlcv_df
from app.utils.calculations import (
    calculate_debt_to_equity,
    calculate_historical_volatility,
    calculate_max_drawdown,
    calculate_pb_ratio,
    calculate_pe_ratio,
    calculate_profit_margin,
    calculate_roe,
    calculate_yoy_growth,
)
from app.utils.indicators import (
    calculate_ema,
    calculate_macd,
    calculate_rsi,
    calculate_sma,
    compute_technical_indicators,
)


def test_financial_ratio_calculations_and_missing_distinction():
    assert math.isclose(calculate_profit_margin(25_000, 100_000), 0.25)
    assert calculate_profit_margin(None, 100_000) is None
    assert calculate_profit_margin(25_000, 0) is None

    assert math.isclose(calculate_roe(20_000, 100_000), 0.20)
    assert calculate_roe(20_000, -5_000) is None
    assert calculate_roe(0, 100_000) == 0.0  # Zero profit differs from missing

    assert math.isclose(calculate_debt_to_equity(50_000, 100_000), 0.50)
    assert calculate_debt_to_equity(0, 100_000) == 0.0
    assert calculate_debt_to_equity(None, 100_000) is None

    assert math.isclose(calculate_pe_ratio(150.0, 5.0), 30.0)
    assert calculate_pe_ratio(150.0, -2.0) is None
    assert math.isclose(calculate_pb_ratio(150.0, 30.0), 5.0)
    assert math.isclose(calculate_yoy_growth(120.0, 100.0), 0.20)


def test_sma_ema_rsi_macd_calculations():
    closes = pd.Series([float(i) for i in range(1, 61)])
    sma20 = calculate_sma(closes, 20)
    assert pd.isna(sma20.iloc[18])
    assert math.isclose(sma20.iloc[19], 10.5)
    assert math.isclose(sma20.iloc[-1], 50.5)

    ema12 = calculate_ema(closes, 12)
    assert pd.isna(ema12.iloc[10])
    assert pd.notna(ema12.iloc[11])

    rsi = calculate_rsi(closes, 14)
    # Strictly monotonic rising series should have RSI near 100
    assert pd.isna(rsi.iloc[13])
    assert rsi.iloc[-1] > 95.0

    macd_line, sig_line, hist = calculate_macd(closes)
    assert pd.notna(macd_line.iloc[-1])
    assert pd.notna(sig_line.iloc[-1])
    assert math.isclose(hist.iloc[-1], macd_line.iloc[-1] - sig_line.iloc[-1])


def test_volatility_drawdown_and_deduplication():
    prices = pd.Series([100.0, 120.0, 90.0, 108.0])
    mdd = calculate_max_drawdown(prices)
    # Peak 120 -> trough 90 is 25% drawdown
    assert math.isclose(mdd, 25.0, rel_tol=1e-4)

    vol = calculate_historical_volatility(prices)
    assert vol is not None and vol > 0.0

    df = make_synthetic_ohlcv_df(days=220)
    # Add duplicate date and out-of-order row
    dup_df = pd.concat([df.iloc[::-1], df.iloc[[5]]], ignore_index=True)
    res = compute_technical_indicators(dup_df)
    assert res["latest"]["sessions_analyzed"] == 220
    assert res["latest"]["sma_200"] is not None
    assert res["latest"]["rsi_14"] is not None
    assert any("duplicate" in note.lower() for note in res["limitations"])


def test_insufficient_history_marks_unavailable_instead_of_zero():
    short_df = make_synthetic_ohlcv_df(days=14)
    res = compute_technical_indicators(short_df)
    assert res["latest"]["sma_20"] is None
    assert res["latest"]["sma_50"] is None
    assert res["latest"]["sma_200"] is None
    assert res["latest"]["rsi_14"] is None
    assert any("200" in note for note in res["limitations"])

    # With 15 sessions (14 price changes), RSI(14) becomes valid while SMAs remain None
    rsi_ready_df = make_synthetic_ohlcv_df(days=15)
    res_15 = compute_technical_indicators(rsi_ready_df)
    assert res_15["latest"]["rsi_14"] is not None
    assert res_15["latest"]["sma_20"] is None


def test_independent_reference_calculations_match_library_outputs():
    """Validate SMA, EMA, MACD, volatility, and drawdown against pure-Python reference math."""
    raw_prices = [
        100.0, 102.0, 101.0, 104.0, 106.0, 105.0, 108.0, 107.0, 110.0, 112.0,
        111.0, 114.0, 116.0, 115.0, 118.0, 120.0, 119.0, 121.0, 123.0, 122.0,
        125.0, 124.0, 126.0, 128.0, 127.0, 130.0, 132.0, 131.0, 134.0, 136.0,
    ]
    series = pd.Series(raw_prices)

    # Independent pure-Python SMA-20 reference on final window
    ref_sma20 = sum(raw_prices[-20:]) / 20.0
    assert math.isclose(calculate_sma(series, 20).iloc[-1], ref_sma20, rel_tol=1e-9)

    # Independent pure-Python EMA-12 reference (pandas adjust=False recurrence starting from first element)
    alpha12 = 2.0 / (12.0 + 1.0)
    ref_ema12 = raw_prices[0]
    for p in raw_prices[1:]:
        ref_ema12 = alpha12 * p + (1.0 - alpha12) * ref_ema12
    assert math.isclose(calculate_ema(series, 12).iloc[-1], ref_ema12, rel_tol=1e-9)

    # Independent pure-Python EMA-26 -> MACD line reference
    alpha26 = 2.0 / (26.0 + 1.0)
    ref_ema26 = raw_prices[0]
    for p in raw_prices[1:]:
        ref_ema26 = alpha26 * p + (1.0 - alpha26) * ref_ema26
    macd_line, _, _ = calculate_macd(series)
    assert math.isclose(macd_line.iloc[-1], ref_ema12 - ref_ema26, rel_tol=1e-9)

    # Independent pure-Python annualized log-return volatility & max drawdown
    log_rets = [math.log(raw_prices[i] / raw_prices[i - 1]) for i in range(1, len(raw_prices))]
    mean_r = sum(log_rets) / len(log_rets)
    var_r = sum((r - mean_r) ** 2 for r in log_rets) / (len(log_rets) - 1)
    ref_vol_pct = math.sqrt(var_r) * math.sqrt(252.0) * 100.0
    assert math.isclose(calculate_historical_volatility(series), ref_vol_pct, rel_tol=1e-4)

    peak = raw_prices[0]
    ref_mdd = 0.0
    for p in raw_prices:
        if p > peak:
            peak = p
        dd = ((peak - p) / peak) * 100.0
        if dd > ref_mdd:
            ref_mdd = dd
    assert math.isclose(calculate_max_drawdown(series), ref_mdd, rel_tol=1e-4)

