"""Technical Analysis Agent.

Calculates SMA, EMA, RSI, MACD, volatility, trend classification,
predefined technical condition checks, and chart series from validated
historical OHLCV data, along with the mandatory historical disclaimer.
"""

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd

from app.services.market_service import get_stock_history

HISTORICAL_DISCLAIMER = (
    "Disclaimer: Technical indicators are calculated from historical price data "
    "and are not guaranteed predictions of future price movements."
)


def _round_or_none(value: Any, digits: int = 2) -> Optional[float]:
    """Safely round scalar values, returning None for NaN/inf."""
    if value is None:
        return None
    try:
        num = float(value)
        if np.isnan(num) or np.isinf(num):
            return None
        return round(num, digits)
    except Exception:
        return None


def _compute_rsi(close: pd.Series, window: int = 14) -> pd.Series:
    """Compute Wilder-smoothed Relative Strength Index (RSI)."""
    delta = close.diff()
    gains = delta.clip(lower=0)
    losses = -delta.clip(upper=0)

    avg_gain = gains.ewm(alpha=1 / window, min_periods=window, adjust=False).mean()
    avg_loss = losses.ewm(alpha=1 / window, min_periods=window, adjust=False).mean()

    rs = avg_gain / avg_loss.replace(0, np.nan)
    rsi = 100 - (100 / (1 + rs))
    # Where avg_loss == 0 and avg_gain > 0, RSI is 100
    rsi = rsi.where(avg_loss != 0, 100.0)
    return rsi


def run_technical_agent(input_data: Dict[str, Any]) -> Dict[str, Any]:
    """Execute the Technical Analysis Agent with explicit Input -> Processing -> Output JSON."""
    symbol = input_data["ticker"].strip().upper()
    period = input_data.get("period", "1y")
    interval = input_data.get("interval", "1d")

    processing_steps: List[str] = []

    # Step 1: Fetch validated OHLCV data
    history = get_stock_history(ticker=symbol, period=period, interval=interval)
    if history is None or not history.data:
        raise ValueError(f"No historical OHLCV data available for '{symbol}'.")

    df = pd.DataFrame([pt.model_dump() for pt in history.data])
    processing_steps.append(
        f"Loaded {len(df)} validated OHLCV bars for {symbol} (period={period}, interval={interval})."
    )

    close = df["close"].astype(float)

    # Step 2: Calculate Moving Averages (SMA & EMA) & Bollinger Bands (20, 2)
    df["sma_20"] = close.rolling(window=20).mean()
    df["sma_50"] = close.rolling(window=50).mean()
    df["sma_200"] = close.rolling(window=200).mean()
    df["ema_12"] = close.ewm(span=12, adjust=False).mean()
    df["ema_26"] = close.ewm(span=26, adjust=False).mean()
    bb_std = close.rolling(window=20).std()
    df["bb_middle"] = df["sma_20"]
    df["bb_upper"] = df["bb_middle"] + (2.0 * bb_std)
    df["bb_lower"] = df["bb_middle"] - (2.0 * bb_std)
    processing_steps.append("Calculated SMA (20, 50, 200), EMA (12, 26), and Bollinger Bands (20, 2).")

    # Step 3: Calculate RSI (14) and MACD (12, 26, 9)
    df["rsi_14"] = _compute_rsi(close, window=14)
    df["macd"] = df["ema_12"] - df["ema_26"]
    df["macd_signal"] = df["macd"].ewm(span=9, adjust=False).mean()
    df["macd_hist"] = df["macd"] - df["macd_signal"]
    processing_steps.append("Calculated RSI (14) and MACD (12, 26, 9).")

    # Step 4: Calculate Historical Volatility
    daily_returns = close.pct_change().dropna()
    periods_per_year = 252 if interval == "1d" else 52
    annualized_vol_pct = (
        float(daily_returns.std() * np.sqrt(periods_per_year) * 100)
        if len(daily_returns) > 1
        else None
    )
    rolling_20d_vol_pct = (
        float(daily_returns.tail(20).std() * np.sqrt(periods_per_year) * 100)
        if len(daily_returns) >= 20
        else None
    )
    processing_steps.append("Computed annualized and 20-bar rolling volatility.")

    latest = df.iloc[-1]
    latest_close = _round_or_none(latest["close"])
    sma_20 = _round_or_none(latest["sma_20"])
    sma_50 = _round_or_none(latest["sma_50"])
    sma_200 = _round_or_none(latest["sma_200"])
    ema_12 = _round_or_none(latest["ema_12"])
    ema_26 = _round_or_none(latest["ema_26"])
    bb_upper = _round_or_none(latest["bb_upper"])
    bb_middle = _round_or_none(latest["bb_middle"])
    bb_lower = _round_or_none(latest["bb_lower"])
    rsi_14 = _round_or_none(latest["rsi_14"])
    macd_val = _round_or_none(latest["macd"], 4)
    macd_sig = _round_or_none(latest["macd_signal"], 4)
    macd_hist = _round_or_none(latest["macd_hist"], 4)

    # Step 5: Evaluate Predefined Technical Conditions
    conditions: List[Dict[str, Any]] = []
    bullish_points = 0
    bearish_points = 0

    if latest_close is not None and sma_20 is not None:
        above_20 = latest_close > sma_20
        bullish_points += 1 if above_20 else 0
        bearish_points += 0 if above_20 else 1
        conditions.append(
            {
                "rule": "Price vs SMA 20",
                "signal": "Bullish" if above_20 else "Bearish",
                "detail": f"Close ({latest_close}) is {'above' if above_20 else 'below'} SMA 20 ({sma_20}).",
            }
        )

    if latest_close is not None and sma_50 is not None:
        above_50 = latest_close > sma_50
        bullish_points += 1 if above_50 else 0
        bearish_points += 0 if above_50 else 1
        conditions.append(
            {
                "rule": "Price vs SMA 50",
                "signal": "Bullish" if above_50 else "Bearish",
                "detail": f"Close ({latest_close}) is {'above' if above_50 else 'below'} SMA 50 ({sma_50}).",
            }
        )

    if sma_20 is not None and sma_50 is not None:
        ma_cross = sma_20 > sma_50
        bullish_points += 1 if ma_cross else 0
        bearish_points += 0 if ma_cross else 1
        conditions.append(
            {
                "rule": "SMA 20 vs SMA 50 Alignment",
                "signal": "Bullish" if ma_cross else "Bearish",
                "detail": f"SMA 20 ({sma_20}) is {'above' if ma_cross else 'below'} SMA 50 ({sma_50}).",
            }
        )

    if rsi_14 is not None:
        if rsi_14 >= 70:
            rsi_signal = "Overbought"
            bearish_points += 1
        elif rsi_14 <= 30:
            rsi_signal = "Oversold"
            bullish_points += 1
        else:
            rsi_signal = "Neutral"
        conditions.append(
            {
                "rule": "RSI (14) Threshold (30 / 70)",
                "signal": rsi_signal,
                "detail": f"RSI (14) is {rsi_14} ({rsi_signal} zone).",
            }
        )

    if macd_val is not None and macd_sig is not None:
        macd_bull = macd_val > macd_sig
        bullish_points += 1 if macd_bull else 0
        bearish_points += 0 if macd_bull else 1
        conditions.append(
            {
                "rule": "MACD vs Signal Line",
                "signal": "Bullish" if macd_bull else "Bearish",
                "detail": f"MACD ({macd_val}) is {'above' if macd_bull else 'below'} Signal ({macd_sig}).",
            }
        )

    if latest_close is not None and bb_upper is not None and bb_lower is not None:
        if latest_close >= bb_upper:
            bb_signal = "Overbought"
            bb_detail = f"Close ({latest_close}) is near/above Upper Bollinger Band ({bb_upper})."
        elif latest_close <= bb_lower:
            bb_signal = "Oversold"
            bb_detail = f"Close ({latest_close}) is near/below Lower Bollinger Band ({bb_lower})."
        else:
            bb_signal = "Neutral"
            bb_detail = f"Close ({latest_close}) is inside Bollinger Bands ({bb_lower} – {bb_upper})."
        conditions.append(
            {
                "rule": "Bollinger Bands (20, 2)",
                "signal": bb_signal,
                "detail": bb_detail,
            }
        )

    # Step 6: Overall Trend Classification
    if bullish_points >= bearish_points + 2:
        trend = "Bullish"
    elif bearish_points >= bullish_points + 2:
        trend = "Bearish"
    else:
        trend = "Sideways / Neutral"

    processing_steps.append(
        f"Evaluated {len(conditions)} predefined technical rules; classified trend as '{trend}'."
    )

    # Step 7: Prepare Recharts-friendly chart series (last 120 bars for crisp rendering)
    chart_df = df.tail(120)
    chart_series = [
        {
            "date": row["date"],
            "close": _round_or_none(row["close"]),
            "volume": int(row["volume"]) if pd.notna(row.get("volume")) else 0,
            "sma_20": _round_or_none(row["sma_20"]),
            "sma_50": _round_or_none(row["sma_50"]),
            "ema_12": _round_or_none(row["ema_12"]),
            "ema_26": _round_or_none(row["ema_26"]),
            "bb_upper": _round_or_none(row["bb_upper"]),
            "bb_middle": _round_or_none(row["bb_middle"]),
            "bb_lower": _round_or_none(row["bb_lower"]),
            "rsi_14": _round_or_none(row["rsi_14"]),
            "macd": _round_or_none(row["macd"], 4),
            "macd_signal": _round_or_none(row["macd_signal"], 4),
            "macd_hist": _round_or_none(row["macd_hist"], 4),
        }
        for _, row in chart_df.iterrows()
    ]

    output_payload = {
        "ticker": symbol,
        "currency": history.currency,
        "period": period,
        "interval": interval,
        "latest_date": str(latest["date"]),
        "latest_price": latest_close,
        "latest_volume": int(latest["volume"]) if pd.notna(latest.get("volume")) else 0,
        "trend": trend,
        "indicators": {
            "sma_20": sma_20,
            "sma_50": sma_50,
            "sma_200": sma_200,
            "ema_12": ema_12,
            "ema_26": ema_26,
            "bb_upper": bb_upper,
            "bb_middle": bb_middle,
            "bb_lower": bb_lower,
            "rsi_14": rsi_14,
            "macd": macd_val,
            "macd_signal": macd_sig,
            "macd_hist": macd_hist,
        },
        "volatility": {
            "annualized_volatility_pct": _round_or_none(annualized_vol_pct),
            "rolling_20bar_volatility_pct": _round_or_none(rolling_20d_vol_pct),
        },
        "predefined_conditions": conditions,
        "chart_series": chart_series,
        "disclaimer": HISTORICAL_DISCLAIMER,
    }

    sources = [
        {"label": f"Yahoo Finance Historical OHLCV ({symbol})", "url": history.source_url},
    ]

    return {
        "agent_name": "technical_agent",
        "input": {"ticker": symbol, "period": period, "interval": interval},
        "processing_steps": processing_steps,
        "output": output_payload,
        "sources": sources,
        "timestamp": datetime.now(timezone.utc),
    }
