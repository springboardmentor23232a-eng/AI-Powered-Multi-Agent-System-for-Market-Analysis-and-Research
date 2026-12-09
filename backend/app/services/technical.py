from datetime import date, datetime, time, timedelta
from functools import lru_cache
from time import monotonic
from zoneinfo import ZoneInfo

import joblib
import numpy as np
import pandas as pd

from .fundamentals import DATA_DIR, number
from .prices import price_history
from .yahoo_finance import yahoo_finance_service

VOLATILITY_THRESHOLD = 25.0
ASSUMPTION = "Later scores assume every intervening weekday closes flat with no intraday range. Exchange holidays are not adjusted."


@lru_cache(maxsize=1)
def load_technical_model():
    return joblib.load(DATA_DIR / "module4_best_model.joblib")


def indicators(frame):
    close = frame.close
    sma20, sma50 = close.rolling(20).mean(), close.rolling(50).mean()
    ema12 = close.ewm(span=12, adjust=False, min_periods=12).mean()
    ema26 = close.ewm(span=26, adjust=False, min_periods=26).mean()
    macd = ema12 - ema26
    signal = macd.ewm(span=9, adjust=False, min_periods=9).mean()
    delta = close.diff()
    gain = delta.clip(lower=0).ewm(alpha=1/14, adjust=False, min_periods=14).mean()
    loss = (-delta.clip(upper=0)).ewm(alpha=1/14, adjust=False, min_periods=14).mean()
    rsi = (100 * gain / (gain + loss)).mask((gain + loss).eq(0), 50)
    returns = close.pct_change()
    return frame.assign(
        sma20=sma20, sma50=sma50, sma200=close.rolling(200).mean(),
        ema12=ema12, ema26=ema26, macd_value=macd, macd_signal=signal,
        sma20_gap=close/sma20-1, sma50_gap=close/sma50-1,
        ema26_gap=close/ema26-1, rsi14=rsi, macd=macd/close,
        macd_hist=(macd-signal)/close, volatility20=returns.rolling(20).std()*np.sqrt(252),
        return_1d=returns, return_5d=close.pct_change(5),
        daily_range=(frame.high-frame.low)/close,
    )


def summarize_signals(latest):
    close = latest.get("close")
    sma20 = latest.get("sma20")
    sma50 = latest.get("sma50")
    rsi14 = latest.get("rsi14")
    macd_val = latest.get("macd_value")
    macd_sig = latest.get("macd_signal")

    conditions = []
    bullish = []
    bearish = []

    if close is not None and sma50 is not None:
        if close > sma50:
            conditions.append(f"Last close ({close:,.2f}) is above SMA50 ({sma50:,.2f})")
            bullish.append("price above SMA50")
        else:
            conditions.append(f"Last close ({close:,.2f}) is at or below SMA50 ({sma50:,.2f})")
            bearish.append("price at or below SMA50")

    if close is not None and sma20 is not None:
        if close > sma20:
            conditions.append(f"Last close ({close:,.2f}) is above SMA20 ({sma20:,.2f})")
            bullish.append("price above SMA20")
        else:
            conditions.append(f"Last close ({close:,.2f}) is at or below SMA20 ({sma20:,.2f})")
            bearish.append("price at or below SMA20")

    rsi_extreme = None
    if rsi14 is not None:
        if rsi14 >= 70:
            conditions.append(f"RSI14 is overbought at {rsi14:,.2f} (70+)")
            rsi_extreme = "overbought"
        elif rsi14 <= 30:
            conditions.append(f"RSI14 is oversold at {rsi14:,.2f} (30 or below)")
            rsi_extreme = "oversold"
        else:
            conditions.append(f"RSI14 is neutral at {rsi14:,.2f} (between 30 and 70)")

    if macd_val is not None and macd_sig is not None:
        if macd_val > macd_sig:
            conditions.append(f"MACD ({macd_val:,.2f}) is above its signal line ({macd_sig:,.2f})")
            bullish.append("MACD above signal")
        else:
            conditions.append(f"MACD ({macd_val:,.2f}) is at or below its signal line ({macd_sig:,.2f})")
            bearish.append("MACD at or below signal")

    if not bullish and not bearish:
        summary = {
            "direction": "unavailable",
            "label": "Insufficient indicator history",
            "explanation": "More completed sessions are needed before moving-average and MACD trend signals can be summarized.",
        }
    elif bullish and not bearish and rsi_extreme != "overbought":
        summary = {
            "direction": "upward",
            "label": "Upward trend signals",
            "explanation": (
                f"Observed indicators point upward ({', '.join(bullish)}), "
                + (f"with RSI14 neutral at {rsi14:,.2f}." if rsi14 is not None else "with no overbought warning.")
                + " Technical indicators describe historical market conditions and are not guaranteed predictions."
            ),
        }
    elif bearish and not bullish and rsi_extreme != "oversold":
        summary = {
            "direction": "downward",
            "label": "Downward trend signals",
            "explanation": (
                f"Observed indicators point downward ({', '.join(bearish)}), "
                + (f"with RSI14 neutral at {rsi14:,.2f}." if rsi14 is not None else "with no oversold warning.")
                + " Technical indicators describe historical market conditions and are not guaranteed predictions."
            ),
        }
    else:
        parts = []
        if bullish:
            parts.append(f"upward cues ({', '.join(bullish)})")
        if bearish:
            parts.append(f"downward cues ({', '.join(bearish)})")
        if rsi_extreme == "overbought":
            parts.append(f"an overbought RSI14 reading ({rsi14:,.2f})")
        elif rsi_extreme == "oversold":
            parts.append(f"an oversold RSI14 reading ({rsi14:,.2f})")
        summary = {
            "direction": "mixed",
            "label": "Mixed signals",
            "explanation": (
                f"Observed indicators show mixed signals combining {' and '.join(parts)}. "
                "Technical indicators describe historical market conditions and are not guaranteed predictions."
            ),
        }
    return conditions, summary


def calculate_technical(bars):
    if not bars:
        return {"status": "unavailable", "reason": "No complete daily price bars were available."}
    frame = pd.DataFrame(bars).drop_duplicates("date", keep=False).sort_values("date").reset_index(drop=True)
    if frame.empty:
        return {"status": "unavailable", "reason": "No unique daily observations were available."}
    data = indicators(frame)
    fields = ("close", "sma20", "sma50", "sma200", "ema12", "ema26", "rsi14",
              "macd_value", "macd_signal", "volatility20")
    history = [{"date": row.date, **{key: number(row[key]) for key in fields}}
               for _, row in data.tail(126).iterrows()]
    latest = history[-1]
    conditions, signal_summary = summarize_signals(latest)
    volatility = latest["volatility20"]
    result = {
        "status": "ready", "as_of": latest["date"], "history": history,
        "latest": latest, "conditions": conditions, "signal_summary": signal_summary,
        "forecast": None,
    }
    try:
        bundle = load_technical_model()
        columns = bundle["feature_columns"]
    except Exception as exc:
        result["reason"] = f"The Module 4 decision tree model could not be loaded: {exc}"
        return result

    if volatility is None or data[columns].tail(1).isna().any(axis=None):
        result["reason"] = "At least 50 usable completed daily closes are required for model inference."
        return result

    volatility_pct = volatility * 100
    horizon = 7 if volatility_pct >= VOLATILITY_THRESHOLD else 30
    as_of = date.fromisoformat(latest["date"])
    # One scenario row stands for the information available after each hypothetical close.
    dates = [as_of + timedelta(days=step) for step in range(1, horizon + 1)
             if (as_of + timedelta(days=step)).weekday() < 5]
    if not dates:
        result["reason"] = "No upcoming weekday sessions fell within the scenario horizon."
        return result
    close = latest["close"]
    flat = pd.DataFrame({"date": [day.isoformat() for day in dates], "close": close, "high": close, "low": close})
    extended = indicators(pd.concat([frame, flat], ignore_index=True))
    inputs = extended.iloc[len(frame)-1:len(frame)+len(dates)-1][columns]
    estimator = bundle["estimator"]
    probabilities = estimator.predict_proba(inputs)[:, list(estimator.classes_).index(1)]
    classes = estimator.predict(inputs)
    path = [{"date": day.isoformat(), "above_sma50": bool(label), "score_above": float(score)}
            for day, label, score in zip(dates, classes, probabilities)]
    result["forecast"] = {
        "model": bundle["model_name"], "test_accuracy": bundle["test_accuracy"],
        "next_session": path[0], "horizon_days": horizon, "volatility_pct": volatility_pct,
        "volatility_threshold_pct": VOLATILITY_THRESHOLD, "scenario": path, "assumption": ASSUMPTION,
    }
    return result


@lru_cache(maxsize=64)
def recent_prices(ticker, market, cache_window):
    return yahoo_finance_service.get_historical_ohlcv(ticker, market, "1y", "1d")


def technical_analysis(ticker, market):
    market = market if market and market != "DATASET" else "ALL"
    try:
        response = recent_prices(ticker, market, int(monotonic() // 900))
    except Exception:
        local = price_history(ticker)
        calculated = calculate_technical(local["bars"])
        if calculated.get("status") == "unavailable":
            calculated["reason"] = (
                f"Live daily prices could not be retrieved for {ticker}, "
                f"and no local daily bars were available in {local['source']}."
            )
        return {**calculated, "ticker": ticker, "market": market, "source": local["source"],
                "currency": "USD", "fallback": True}

    india = market in {"NSE", "BSE"} or ticker.endswith((".NS", ".BO"))
    clock = datetime.now(ZoneInfo("Asia/Kolkata" if india else "America/New_York"))
    cutoff = clock.date()
    if clock.time() < (time(15, 45) if india else time(16, 15)):
        cutoff -= timedelta(days=1)
    bars = [bar for bar in response["ohlcv"] if bar["date"] <= cutoff.isoformat()]
    calculated = calculate_technical(bars)
    if calculated.get("status") == "unavailable" and not calculated.get("reason"):
        calculated["reason"] = "No completed daily OHLCV bars were available through the latest closed session."
    return {
        **calculated,
        "ticker": response.get("ticker", ticker),
        "company_name": response.get("company_name"),
        "market": response.get("market", market),
        "currency": response["currency"],
        "source": response["data_source"],
        "source_url": response.get("source_url"),
        "retrieved_at": response.get("retrieval_timestamp"),
    }
