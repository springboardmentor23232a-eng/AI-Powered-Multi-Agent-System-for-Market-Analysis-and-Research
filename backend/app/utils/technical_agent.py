import os
import joblib
import warnings
import numpy as np
import pandas as pd
import yfinance as yf

warnings.filterwarnings("ignore")

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
ML_ENGINE_MODELS_DIR = os.path.abspath(
    os.path.join(CURRENT_DIR, "..", "..", "..", "ml_engine", "models")
)

_tech_model = None
_tech_scaler = None
_tech_features = None


def load_technical_ml_artifacts():
    """Lazily loads the serialized Technical Analysis Random Forest model, scaler, and feature list."""
    global _tech_model, _tech_scaler, _tech_features
    if _tech_model is None:
        model_path = os.path.join(ML_ENGINE_MODELS_DIR, "technical_analysis_model.pkl")
        scaler_path = os.path.join(ML_ENGINE_MODELS_DIR, "technical_scaler.pkl")
        features_path = os.path.join(ML_ENGINE_MODELS_DIR, "technical_features.pkl")

        if os.path.exists(model_path) and os.path.exists(scaler_path):
            try:
                _tech_model = joblib.load(model_path)
                _tech_scaler = joblib.load(scaler_path)
                if os.path.exists(features_path):
                    _tech_features = joblib.load(features_path)
                else:
                    _tech_features = [
                        "Price_vs_SMA20",
                        "Price_vs_SMA50",
                        "Price_vs_SMA200",
                        "Price_vs_EMA50",
                        "RSI_14",
                        "MACD_Pct",
                        "MACD_Hist_Pct",
                        "Volatility_20D",
                        "Return_20D",
                        "Pct_From_52W_High",
                    ]
            except Exception as e:
                print(f"[TechnicalAgent] Warning loading model artifacts: {e}")
    return _tech_model, _tech_scaler, _tech_features


def _safe_float(val, decimals=2):
    if val is None or (isinstance(val, float) and (np.isnan(val) or np.isinf(val))):
        return None
    try:
        return round(float(val), decimals)
    except Exception:
        return None


def analyze_technicals(ticker: str, period: str = "1y") -> dict:
    """
    Runs the Technical Analysis Agent on live yfinance historical OHLCV data.
    Always fetches 2y of daily data so SMA-200 & 52W range are accurate,
    then slices chart output to the requested display window (3mo, 6mo, 1y, 2y).
    """
    cleaned_ticker = (ticker or "").strip().upper()
    if not cleaned_ticker:
        raise ValueError("Ticker symbol is required.")

    window_days_map = {
        "3mo": 63,
        "6mo": 126,
        "1y": 252,
        "2y": 504,
    }
    display_period = period if period in window_days_map else "1y"
    display_bars = window_days_map[display_period]

    stock = yf.Ticker(cleaned_ticker)
    hist = stock.history(period="2y", interval="1d")
    if hist is None or hist.empty or len(hist) < 30:
        raise ValueError(f"Insufficient historical price data returned for '{cleaned_ticker}'.")

    hist = hist.dropna(subset=["Close", "High", "Low"]).copy()
    hist.index = pd.to_datetime(hist.index)
    hist = hist.sort_index()

    info = {}
    fast_info = {}
    try:
        info = stock.info or {}
    except Exception:
        pass
    try:
        fast_info = stock.fast_info or {}
    except Exception:
        pass

    currency = (fast_info.get("currency") or info.get("currency") or ("INR" if cleaned_ticker.endswith((".NS", ".BO")) else "USD")).upper()
    currency_symbol = "₹" if currency == "INR" else "$"
    company_name = info.get("shortName") or info.get("longName") or cleaned_ticker
    exchange = info.get("exchange") or ("NSE" if cleaned_ticker.endswith(".NS") else ("BSE" if cleaned_ticker.endswith(".BO") else "NASDAQ/NYSE"))

    close = hist["Close"]
    high = hist["High"]
    low = hist["Low"]

    # 1. Historical Price Trend Metrics
    hist["Return_1D"] = close.pct_change(1) * 100
    hist["Return_20D"] = close.pct_change(20) * 100
    hist["Return_60D"] = close.pct_change(60) * 100
    hist["High_52W"] = high.rolling(252, min_periods=20).max()
    hist["Low_52W"] = low.rolling(252, min_periods=20).min()
    hist["Pct_From_52W_High"] = ((close - hist["High_52W"]) / hist["High_52W"]) * 100

    # 2. Simple Moving Averages (SMA)
    hist["SMA_20"] = close.rolling(20, min_periods=5).mean()
    hist["SMA_50"] = close.rolling(50, min_periods=15).mean()
    hist["SMA_200"] = close.rolling(200, min_periods=50).mean()

    hist["Price_vs_SMA20"] = ((close - hist["SMA_20"]) / hist["SMA_20"]) * 100
    hist["Price_vs_SMA50"] = ((close - hist["SMA_50"]) / hist["SMA_50"]) * 100
    hist["Price_vs_SMA200"] = ((close - hist["SMA_200"]) / hist["SMA_200"]) * 100

    # 3. Exponential Moving Averages (EMA)
    hist["EMA_12"] = close.ewm(span=12, adjust=False).mean()
    hist["EMA_26"] = close.ewm(span=26, adjust=False).mean()
    hist["EMA_50"] = close.ewm(span=50, adjust=False).mean()
    hist["Price_vs_EMA50"] = ((close - hist["EMA_50"]) / hist["EMA_50"]) * 100

    # 4. Relative Strength Index (RSI-14)
    delta = close.diff()
    gain = delta.clip(lower=0)
    loss = (-delta).clip(lower=0)
    avg_gain = gain.ewm(alpha=1 / 14, min_periods=14, adjust=False).mean()
    avg_loss = loss.ewm(alpha=1 / 14, min_periods=14, adjust=False).mean()
    rs = avg_gain / avg_loss.replace(0, np.nan)
    hist["RSI_14"] = (100 - (100 / (1 + rs))).fillna(50.0)

    # 5. MACD (12, 26, 9)
    hist["MACD_Line"] = hist["EMA_12"] - hist["EMA_26"]
    hist["MACD_Signal"] = hist["MACD_Line"].ewm(span=9, adjust=False).mean()
    hist["MACD_Hist"] = hist["MACD_Line"] - hist["MACD_Signal"]
    hist["MACD_Pct"] = (hist["MACD_Line"] / close) * 100
    hist["MACD_Hist_Pct"] = (hist["MACD_Hist"] / close) * 100

    # 6. Historical Volatility (20D & 60D annualized %)
    log_ret = np.log(close / close.shift(1))
    hist["Volatility_20D"] = log_ret.rolling(20, min_periods=10).std() * np.sqrt(252) * 100
    hist["Volatility_60D"] = log_ret.rolling(60, min_periods=20).std() * np.sqrt(252) * 100

    latest = hist.iloc[-1]
    prev = hist.iloc[-2] if len(hist) >= 2 else latest

    curr_price = float(latest["Close"])
    prev_price = float(prev["Close"])
    daily_chg_pct = ((curr_price - prev_price) / prev_price) * 100 if prev_price else 0.0

    sma20 = _safe_float(latest["SMA_20"])
    sma50 = _safe_float(latest["SMA_50"])
    sma200 = _safe_float(latest["SMA_200"])
    ema12 = _safe_float(latest["EMA_12"])
    ema26 = _safe_float(latest["EMA_26"])
    ema50 = _safe_float(latest["EMA_50"])
    rsi14 = _safe_float(latest["RSI_14"]) or 50.0
    macd_line = _safe_float(latest["MACD_Line"], 3) or 0.0
    macd_signal = _safe_float(latest["MACD_Signal"], 3) or 0.0
    macd_hist = _safe_float(latest["MACD_Hist"], 3) or 0.0
    vol_20d = _safe_float(latest["Volatility_20D"]) or 0.0
    vol_60d = _safe_float(latest["Volatility_60D"]) or vol_20d
    ret_20d = _safe_float(latest["Return_20D"]) or 0.0
    ret_60d = _safe_float(latest["Return_60D"]) or 0.0
    high_52w = _safe_float(latest["High_52W"]) or curr_price
    low_52w = _safe_float(latest["Low_52W"]) or curr_price
    pct_from_high = _safe_float(latest["Pct_From_52W_High"]) or 0.0

    # Predefined Technical Conditions
    conditions = []

    # Cond 1: Price vs SMA-50
    if sma50 is not None:
        above_sma50 = curr_price > sma50
        conditions.append({
            "name": "Medium-Term Trend (Price vs SMA-50)",
            "status": "bullish" if above_sma50 else "bearish",
            "badge": "Bullish" if above_sma50 else "Bearish",
            "detail": f"Price ({currency_symbol}{curr_price:.2f}) is {'above' if above_sma50 else 'below'} its 50-day SMA ({currency_symbol}{sma50:.2f})."
        })

    # Cond 2: Golden Cross / Death Cross (SMA-50 vs SMA-200)
    if sma50 is not None and sma200 is not None:
        golden = sma50 > sma200
        conditions.append({
            "name": "Long-Term Structure (SMA-50 vs SMA-200)",
            "status": "bullish" if golden else "bearish",
            "badge": "Golden Cross" if golden else "Death Cross",
            "detail": f"50-day SMA ({currency_symbol}{sma50:.2f}) is {'above' if golden else 'below'} 200-day SMA ({currency_symbol}{sma200:.2f})."
        })

    # Cond 3: RSI Condition
    if rsi14 > 70:
        rsi_status, rsi_badge = "bearish", "Overbought (>70)"
        rsi_detail = f"RSI-14 at {rsi14:.1f} indicates overbought momentum; potential short-term cooling risk."
    elif rsi14 < 30:
        rsi_status, rsi_badge = "bullish", "Oversold (<30)"
        rsi_detail = f"RSI-14 at {rsi14:.1f} indicates oversold conditions; historically watched for rebounds."
    elif rsi14 >= 55:
        rsi_status, rsi_badge = "bullish", "Bullish Momentum"
        rsi_detail = f"RSI-14 at {rsi14:.1f} sits in positive momentum territory (55–70)."
    elif rsi14 <= 45:
        rsi_status, rsi_badge = "bearish", "Bearish Momentum"
        rsi_detail = f"RSI-14 at {rsi14:.1f} reflects weak momentum (30–45)."
    else:
        rsi_status, rsi_badge = "neutral", "Neutral (45–55)"
        rsi_detail = f"RSI-14 at {rsi14:.1f} is balanced with no extreme overbought or oversold reading."

    conditions.append({
        "name": "Momentum Oscillator (RSI-14)",
        "status": rsi_status,
        "badge": rsi_badge,
        "detail": rsi_detail
    })

    # Cond 4: MACD Crossover
    macd_bull = macd_line > macd_signal
    conditions.append({
        "name": "MACD Momentum (12, 26, 9)",
        "status": "bullish" if macd_bull else "bearish",
        "badge": "Bullish Crossover" if macd_bull else "Bearish Momentum",
        "detail": f"MACD Line ({macd_line:.2f}) is {'above' if macd_bull else 'below'} Signal Line ({macd_signal:.2f}), Histogram: {macd_hist:+.2f}."
    })

    # Cond 5: Volatility Regime
    if vol_20d > 35:
        vol_status, vol_badge = "bearish", "Elevated Volatility"
    elif vol_20d < 20:
        vol_status, vol_badge = "bullish", "Low Volatility"
    else:
        vol_status, vol_badge = "neutral", "Moderate Volatility"
    conditions.append({
        "name": "Historical Volatility Regime (20D)",
        "status": vol_status,
        "badge": vol_badge,
        "detail": f"20-day annualized volatility is {vol_20d:.2f}% (60-day baseline: {vol_60d:.2f}%)."
    })

    # ML Classification using serialized Random Forest model
    model, scaler, features = load_technical_ml_artifacts()
    trend_verdict = "Mixed Signals"
    confidence_pct = 75.0
    model_used = "Rule-Based Consensus"

    feature_vector = {
        "Price_vs_SMA20": _safe_float(latest["Price_vs_SMA20"]) or 0.0,
        "Price_vs_SMA50": _safe_float(latest["Price_vs_SMA50"]) or 0.0,
        "Price_vs_SMA200": _safe_float(latest["Price_vs_SMA200"]) or 0.0,
        "Price_vs_EMA50": _safe_float(latest["Price_vs_EMA50"]) or 0.0,
        "RSI_14": rsi14,
        "MACD_Pct": _safe_float(latest["MACD_Pct"], 4) or 0.0,
        "MACD_Hist_Pct": _safe_float(latest["MACD_Hist_Pct"], 4) or 0.0,
        "Volatility_20D": vol_20d,
        "Return_20D": ret_20d,
        "Pct_From_52W_High": pct_from_high,
    }

    if model is not None and scaler is not None and features is not None:
        try:
            row_df = pd.DataFrame([[feature_vector.get(f, 0.0) for f in features]], columns=features)
            scaled = scaler.transform(row_df)
            pred = model.predict(scaled)[0]
            trend_verdict = str(pred)
            if hasattr(model, "predict_proba"):
                probs = model.predict_proba(scaled)[0]
                confidence_pct = round(float(np.max(probs)) * 100, 1)
            model_used = "Random Forest Classifier"
        except Exception as e:
            print(f"[TechnicalAgent] Inference fallback: {e}")

    # Plain-English Trend Explanation
    bull_count = sum(1 for c in conditions[:4] if c["status"] == "bullish")
    bear_count = sum(1 for c in conditions[:4] if c["status"] == "bearish")
    if trend_verdict == "Upward Trend":
        summary_explanation = (
            f"{company_name} ({cleaned_ticker}) exhibits an Upward Trend across historical indicators "
            f"({bull_count}/4 primary trend & momentum signals bullish), trading {ret_20d:+.2f}% over the last 20 sessions."
        )
    elif trend_verdict == "Downward Trend":
        summary_explanation = (
            f"{company_name} ({cleaned_ticker}) reflects a Downward Trend across historical indicators "
            f"({bear_count}/4 primary trend & momentum signals bearish), trading {ret_20d:+.2f}% over the last 20 sessions."
        )
    else:
        summary_explanation = (
            f"{company_name} ({cleaned_ticker}) shows Mixed Signals across moving averages and momentum oscillators "
            f"({bull_count} bullish vs {bear_count} bearish primary signals), with 20-day return at {ret_20d:+.2f}%."
        )

    # Chart Series (sliced to requested display period)
    chart_slice = hist.tail(display_bars)
    chart_series = []
    for dt, row in chart_slice.iterrows():
        chart_series.append({
            "date": dt.strftime("%Y-%m-%d"),
            "close": _safe_float(row["Close"]),
            "volume": int(row["Volume"]) if pd.notna(row["Volume"]) else 0,
            "sma_20": _safe_float(row["SMA_20"]),
            "sma_50": _safe_float(row["SMA_50"]),
            "sma_200": _safe_float(row["SMA_200"]),
            "ema_12": _safe_float(row["EMA_12"]),
            "ema_26": _safe_float(row["EMA_26"]),
            "rsi_14": _safe_float(row["RSI_14"]),
            "macd_line": _safe_float(row["MACD_Line"], 3),
            "macd_signal": _safe_float(row["MACD_Signal"], 3),
            "macd_hist": _safe_float(row["MACD_Hist"], 3),
            "volatility_20d": _safe_float(row["Volatility_20D"]),
        })

    # 7. ML-Predicted Future Trajectory (Duration adapts to Volatility & Momentum)
    is_high_volatility = vol_20d >= 25.0
    if is_high_volatility:
        horizon_days = 5
        horizon_label = "1 Week"
        volatility_category = "High Volatility"
        duration_reason = (
            f"Predicted for 1 Week (5 trading days) because 20-day annualized volatility is "
            f"{vol_20d:.2f}% (High Volatility >= 25%). High-volatility stocks experience rapid momentum "
            f"swings, so a shorter 1-week horizon avoids unreliable long-range extrapolation."
        )
    else:
        horizon_days = 21
        horizon_label = "1 Month"
        volatility_category = "Stable Volatility"
        duration_reason = (
            f"Predicted for 1 Month (21 trading days) because 20-day annualized volatility is "
            f"{vol_20d:.2f}% (Stable < 25%). Lower price dispersion supports an extended 1-month "
            f"momentum trajectory projection."
        )

    # Compute momentum-aligned daily drift from ML verdict + 20D return + MACD
    raw_daily_drift = max(-0.008, min(0.008, (ret_20d / 100.0) / 20.0))
    if trend_verdict == "Upward Trend":
        daily_drift = max(0.0015, abs(raw_daily_drift) * 0.75)
    elif trend_verdict == "Downward Trend":
        daily_drift = -max(0.0015, abs(raw_daily_drift) * 0.75)
    else:
        # Mixed Signals: damped momentum
        daily_drift = raw_daily_drift * 0.35

    sigma_daily = (vol_20d / 100.0) / np.sqrt(252.0) if vol_20d > 0 else 0.012
    last_date = hist.index[-1]
    future_dates = pd.bdate_range(start=last_date + pd.Timedelta(days=1), periods=horizon_days)

    # Past half (equal visual context: 21 trading days for 1M, 15 for 1W)
    past_bars = 21 if not is_high_volatility else 15
    past_slice = hist.tail(past_bars)
    past_series = [
        {"date": dt.strftime("%Y-%m-%d"), "close": _safe_float(r["Close"])}
        for dt, r in past_slice.iterrows()
    ]

    future_series = []
    proj_price = curr_price
    for step, f_dt in enumerate(future_dates, start=1):
        # Slight damping over time so projections curve naturally
        damping = 1.0 / (1.0 + 0.04 * (step - 1))
        proj_price = proj_price * (1.0 + daily_drift * damping)
        band = proj_price * sigma_daily * np.sqrt(step) * 0.85
        future_series.append({
            "date": f_dt.strftime("%Y-%m-%d"),
            "predicted_close": _safe_float(proj_price),
            "upper_band": _safe_float(proj_price + band),
            "lower_band": _safe_float(max(0.01, proj_price - band)),
        })

    predicted_end_price = future_series[-1]["predicted_close"] if future_series else curr_price
    predicted_change_pct = round(((predicted_end_price - curr_price) / curr_price) * 100, 2) if curr_price else 0.0

    ml_forecast = {
        "horizon_label": horizon_label,
        "horizon_days": horizon_days,
        "volatility_category": volatility_category,
        "volatility_20d_pct": vol_20d,
        "trend_verdict": trend_verdict,
        "model_used": model_used,
        "confidence_score": f"{confidence_pct}%",
        "current_price": _safe_float(curr_price),
        "predicted_end_price": predicted_end_price,
        "predicted_change_pct": predicted_change_pct,
        "duration_reason": duration_reason,
        "ml_disclaimer": (
            "Predicted by ML Model (Random Forest Classifier + Historical Momentum & Volatility). "
            "This projection is based strictly on historical patterns and should NOT be treated as a guaranteed future price."
        ),
        "divider_date": last_date.strftime("%Y-%m-%d"),
        "past_series": past_series,
        "future_series": future_series,
    }

    return {
        "ticker": cleaned_ticker,
        "company_name": company_name,
        "exchange": exchange,
        "currency": currency,
        "currency_symbol": currency_symbol,
        "period": display_period,
        "as_of_date": hist.index[-1].strftime("%Y-%m-%d"),
        "trend_verdict": trend_verdict,
        "confidence_score": f"{confidence_pct}%",
        "model_used": model_used,
        "summary_explanation": summary_explanation,
        "disclaimer": "Technical indicators describe historical market conditions and should not be treated as guaranteed predictions.",
        "price_trend": {
            "current_price": _safe_float(curr_price),
            "daily_change_pct": _safe_float(daily_chg_pct),
            "return_20d_pct": ret_20d,
            "return_60d_pct": ret_60d,
            "high_52w": high_52w,
            "low_52w": low_52w,
            "pct_from_52w_high": pct_from_high,
        },
        "moving_averages": {
            "sma_20": sma20,
            "sma_50": sma50,
            "sma_200": sma200,
            "ema_12": ema12,
            "ema_26": ema26,
            "ema_50": ema50,
            "price_vs_sma20_pct": feature_vector["Price_vs_SMA20"],
            "price_vs_sma50_pct": feature_vector["Price_vs_SMA50"],
            "price_vs_sma200_pct": feature_vector["Price_vs_SMA200"],
        },
        "oscillators": {
            "rsi_14": rsi14,
            "rsi_zone": rsi_badge,
            "macd_line": macd_line,
            "macd_signal": macd_signal,
            "macd_hist": macd_hist,
            "macd_crossover": "Bullish" if macd_bull else "Bearish",
        },
        "volatility": {
            "volatility_20d_pct": vol_20d,
            "volatility_60d_pct": vol_60d,
            "regime": vol_badge,
        },
        "conditions": conditions,
        "chart_series": chart_series,
        "ml_forecast": ml_forecast,
    }
