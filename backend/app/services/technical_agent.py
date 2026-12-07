from concurrent.futures import ThreadPoolExecutor
import json
import math
import pathlib
import time
import joblib
from typing import Any
import numpy as np
import pandas as pd

from app.services.market_data import (
    PERIOD_MAP,
    _resolve_symbol_with_fallback,
    utc_iso_now,
    validate_and_clean_ohlcv,
)

_TECH_CACHE: dict[str, tuple[float, dict[str, Any]]] = {}
_CACHE_TTL_SEC = 600
_BASE_DIR = pathlib.Path(__file__).resolve().parents[2]
_TECH_MODEL_BUNDLE: dict[str, Any] | None = None
_TECH_METRICS: dict[str, Any] | None = None


def _predict_technical_models(feature_row: dict[str, float]) -> dict[str, Any]:
    global _TECH_MODEL_BUNDLE, _TECH_METRICS
    pkl_path = _BASE_DIR / "models" / "technical_models.pkl"
    metrics_path = _BASE_DIR / "models" / "technical_metrics.json"
    if not pkl_path.exists():
        return {"status": "untrained", "predictions": {}}
    if _TECH_MODEL_BUNDLE is None:
        try:
            _TECH_MODEL_BUNDLE = joblib.load(pkl_path)
        except Exception:
            return {"status": "error", "predictions": {}}
    if _TECH_METRICS is None:
        try:
            _TECH_METRICS = json.loads(metrics_path.read_text(encoding="utf-8")) if metrics_path.exists() else {}
        except Exception:
            _TECH_METRICS = {}

    bundle = _TECH_MODEL_BUNDLE
    cols = bundle["feature_cols"]
    vals = np.array([[float(feature_row.get(c, 0.0) or 0.0) for c in cols]])
    scaled = bundle["scaler"].transform(vals)
    le = bundle["label_encoder"]
    preds = {}
    for name, clf in bundle["models"].items():
        idx = int(clf.predict(scaled)[0])
        acc = (_TECH_METRICS or {}).get(name, {}).get("accuracy_pct")
        label = str(le.inverse_transform([idx])[0])
        preds[name] = {"prediction": label, "accuracy_pct": acc}
    return {"status": "trained", "predictions": preds}


def _safe_float(val: Any, digits: int = 2) -> float | None:
    if val is None:
        return None
    try:
        f = float(val)
        if math.isnan(f) or math.isinf(f):
            return None
        return round(f, digits)
    except Exception:
        return None



def _compute_feature_frame(df: pd.DataFrame) -> pd.DataFrame:
    g = df.copy()
    close = g["Close"].astype(float)
    g["SMA_20"] = close.rolling(20, min_periods=1).mean()
    g["SMA_50"] = close.rolling(50, min_periods=1).mean()
    g["EMA_12"] = close.ewm(span=12, adjust=False).mean()
    g["EMA_26"] = close.ewm(span=26, adjust=False).mean()
    delta = close.diff()
    gain = delta.clip(lower=0.0).ewm(alpha=1.0 / 14.0, min_periods=14, adjust=False).mean()
    loss = (-delta.clip(upper=0.0)).ewm(alpha=1.0 / 14.0, min_periods=14, adjust=False).mean()
    rs = gain / loss.replace(0.0, np.nan)
    g["RSI_14"] = (100.0 - (100.0 / (1.0 + rs))).fillna(50.0)
    g["MACD"] = g["EMA_12"] - g["EMA_26"]
    g["MACD_Signal"] = g["MACD"].ewm(span=9, adjust=False).mean()
    g["MACD_Hist"] = g["MACD"] - g["MACD_Signal"]
    g["Price_to_SMA20"] = ((close - g["SMA_20"]) / g["SMA_20"].replace(0.0, np.nan)).fillna(0.0) * 100.0
    g["SMA20_to_SMA50"] = ((g["SMA_20"] - g["SMA_50"]) / g["SMA_50"].replace(0.0, np.nan)).fillna(0.0) * 100.0
    g["EMA12_to_EMA26"] = ((g["EMA_12"] - g["EMA_26"]) / g["EMA_26"].replace(0.0, np.nan)).fillna(0.0) * 100.0
    g["Volatility_20"] = close.pct_change().rolling(20, min_periods=5).std().fillna(0.0) * np.sqrt(252) * 100.0
    g["Return_5D"] = close.pct_change(5).fillna(0.0) * 100.0
    return g


def _predict_next_month_ml(df: pd.DataFrame, horizon_days: int = 22) -> tuple[list[str], list[float]]:
    """Predict next ~1 month (22 trading days) using ML models (GradientBoostingRegressor + 3-algorithm trend consensus)."""
    clean = df.dropna(subset=["Close"]).copy()
    if clean.empty:
        return [], []

    feat_df = _compute_feature_frame(clean)
    close = feat_df["Close"].astype(float)
    last_val = float(close.iloc[-1])
    last_idx = feat_df.index[-1]
    last_dt = pd.Timestamp(last_idx).tz_localize(None) if hasattr(last_idx, "tzinfo") and last_idx.tzinfo else pd.Timestamp(last_idx)

    # 1. Get 3-algorithm ML trend consensus from technical_models.pkl (RandomForest, GradientBoosting, KNN)
    latest_row = feat_df.iloc[-1]
    ml_res = _predict_technical_models({
        "Price_to_SMA20": float(latest_row["Price_to_SMA20"]),
        "SMA20_to_SMA50": float(latest_row["SMA20_to_SMA50"]),
        "EMA12_to_EMA26": float(latest_row["EMA12_to_EMA26"]),
        "MACD_Hist": float(latest_row["MACD_Hist"]),
        "RSI_14": float(latest_row["RSI_14"]),
        "Volatility_20": float(latest_row["Volatility_20"]),
        "Return_5D": float(latest_row["Return_5D"]),
    })
    preds_map = ml_res.get("predictions") or {}
    up_votes = sum(1 for v in preds_map.values() if v.get("prediction") == "Upward Trend")
    dn_votes = sum(1 for v in preds_map.values() if v.get("prediction") == "Downward Trend")
    ml_bias = (up_votes - dn_votes) * 0.0008  # daily return bias from 3-algorithm ML consensus

    # 2. Train GradientBoostingRegressor on historical OHLCV technical features -> 1-day forward return
    future_dates_idx = pd.bdate_range(start=last_dt + pd.Timedelta(days=1), periods=horizon_days)
    pred_dates = [last_dt.strftime("%Y-%m-%d")] + [d.strftime("%Y-%m-%d") for d in future_dates_idx]
    pred_vals = [round(last_val, 2)]

    feature_cols = [
        "Price_to_SMA20", "SMA20_to_SMA50", "EMA12_to_EMA26",
        "MACD_Hist", "RSI_14", "Volatility_20", "Return_5D",
    ]
    feat_df["Next_Ret"] = close.pct_change().shift(-1)
    train_df = feat_df.dropna(subset=feature_cols + ["Next_Ret"]).tail(200)

    if len(train_df) >= 30:
        try:
            from sklearn.ensemble import GradientBoostingRegressor

            reg = GradientBoostingRegressor(n_estimators=80, max_depth=3, learning_rate=0.06, random_state=42)
            reg.fit(train_df[feature_cols].values, train_df["Next_Ret"].values)

            sim_closes = close.tail(60).tolist()
            for step in range(1, horizon_days + 1):
                s = pd.Series(sim_closes, dtype=float)
                sma20 = float(s.rolling(20, min_periods=1).mean().iloc[-1])
                sma50 = float(s.rolling(50, min_periods=1).mean().iloc[-1])
                ema12 = float(s.ewm(span=12, adjust=False).mean().iloc[-1])
                ema26 = float(s.ewm(span=26, adjust=False).mean().iloc[-1])
                d = s.diff()
                g_m = float(d.clip(lower=0.0).ewm(alpha=1.0 / 14.0, min_periods=1, adjust=False).mean().iloc[-1])
                l_m = float((-d.clip(upper=0.0)).ewm(alpha=1.0 / 14.0, min_periods=1, adjust=False).mean().iloc[-1])
                rsi = 100.0 - (100.0 / (1.0 + (g_m / l_m))) if l_m > 0 else 50.0
                macd_s = s.ewm(span=12, adjust=False).mean() - s.ewm(span=26, adjust=False).mean()
                macd_hist = float((macd_s - macd_s.ewm(span=9, adjust=False).mean()).iloc[-1])
                vol20 = float(s.pct_change().rolling(20, min_periods=5).std().fillna(0.0).iloc[-1] * np.sqrt(252) * 100.0)
                ret5 = float(s.pct_change(5).fillna(0.0).iloc[-1] * 100.0)
                x_step = np.array([[
                    ((sim_closes[-1] - sma20) / sma20 * 100.0) if sma20 else 0.0,
                    ((sma20 - sma50) / sma50 * 100.0) if sma50 else 0.0,
                    ((ema12 - ema26) / ema26 * 100.0) if ema26 else 0.0,
                    macd_hist,
                    rsi,
                    vol20,
                    ret5,
                ]])
                pred_ret = float(reg.predict(x_step)[0])
                # Clamp extreme daily jumps & blend with 3-algorithm ML consensus
                blended_ret = float(np.clip(pred_ret * 0.7 + ml_bias * 0.3, -0.025, 0.025)) * (0.97 ** step)
                next_p = max(0.01, sim_closes[-1] * (1.0 + blended_ret))
                sim_closes.append(next_p)
                pred_vals.append(round(next_p, 2))
            return pred_dates, pred_vals
        except Exception:
            pass

    # Fallback if insufficient rows
    cur = last_val
    for step in range(1, horizon_days + 1):
        cur = max(0.01, cur * (1.0 + ml_bias * (0.97 ** step)))
        pred_vals.append(round(cur, 2))
    return pred_dates, pred_vals


def _fetch_series_for_symbol(sym: str, mkt: str, yf_period: str) -> dict[str, Any] | None:
    try:
        resolved, raw_h, m_info = _resolve_symbol_with_fallback(sym, mkt, yf_period)
        if raw_h is None or raw_h.empty:
            return None
        cleaned, _ = validate_and_clean_ohlcv(raw_h)
        if cleaned.empty or len(cleaned) < 5:
            return None
        tail_df = cleaned.tail(180)
        hist_dates = [idx.strftime("%Y-%m-%d") if hasattr(idx, "strftime") else str(idx)[:10] for idx in tail_df.index]
        hist_close = [_safe_float(v, 2) for v in tail_df["Close"].tolist()]
        pred_dates, pred_close = _predict_next_month_ml(cleaned, horizon_days=22)
        return {
            "ticker": sym.upper(),
            "yf_symbol": resolved,
            "company_name": m_info.get("longName") or m_info.get("shortName") or resolved,
            "historical_dates": hist_dates,
            "historical_close": hist_close,
            "predicted_dates": pred_dates,
            "predicted_close": pred_close,
        }
    except Exception:
        return None

def _compute_rsi(series: pd.Series, period: int = 14) -> pd.Series:
    delta = series.diff()
    gain = delta.clip(lower=0.0)
    loss = -delta.clip(upper=0.0)
    avg_gain = gain.ewm(alpha=1.0 / period, min_periods=period, adjust=False).mean()
    avg_loss = loss.ewm(alpha=1.0 / period, min_periods=period, adjust=False).mean()
    rs = avg_gain / avg_loss.replace(0.0, np.nan)
    rsi = 100.0 - (100.0 / (1.0 + rs))
    return rsi.fillna(50.0)


def run_technical_analysis(
    ticker: str,
    market: str = "NSE",
    analysis_period: str = "1Y",
    watchlist_items: list[tuple[str, str]] | None = None,
) -> dict[str, Any]:
    """Technical Analysis Agent: Historical trend, SMA, EMA, RSI, MACD, Volatility, Watchlist + 1M Forecast Charts, and Predefined Technical Conditions."""
    clean_ticker = ticker.strip().upper()
    mkt = (market or "NSE").upper()
    period_key = (analysis_period or "1Y").upper()
    wl_clean = sorted({(t.strip().upper(), (m or mkt).upper()) for t, m in (watchlist_items or []) if t and t.strip()})
    wl_key = ",".join(f"{t}:{m}" for t, m in wl_clean)
    cache_key = f"{clean_ticker}:{mkt}:{period_key}:{wl_key}"

    now = time.time()
    if cache_key in _TECH_CACHE:
        ts, cached = _TECH_CACHE[cache_key]
        if now - ts < _CACHE_TTL_SEC:
            return cached

    yf_period = PERIOD_MAP.get(period_key, "1y")
    yf_symbol, raw_hist, meta = _resolve_symbol_with_fallback(clean_ticker, mkt, yf_period)
    if raw_hist is None or raw_hist.empty:
        raise ValueError(f"No historical price data found for {yf_symbol} ({yf_period}).")

    df, data_quality = validate_and_clean_ohlcv(raw_hist)
    if df.empty or len(df) < 5:
        raise ValueError(f"Insufficient OHLCV history for {yf_symbol} to compute technical indicators.")

    company_name = meta.get("longName") or meta.get("shortName") or yf_symbol
    currency = meta.get("currency") or ("INR" if yf_symbol.endswith((".NS", ".BO")) else "USD")

    close = df["Close"].astype(float)

    # Simple Moving Averages (SMA)
    df["SMA_20"] = close.rolling(window=20, min_periods=1).mean()
    df["SMA_50"] = close.rolling(window=50, min_periods=1).mean()
    df["SMA_200"] = close.rolling(window=200, min_periods=20).mean()

    # Exponential Moving Averages (EMA)
    df["EMA_12"] = close.ewm(span=12, adjust=False).mean()
    df["EMA_20"] = close.ewm(span=20, adjust=False).mean()
    df["EMA_26"] = close.ewm(span=26, adjust=False).mean()
    df["EMA_50"] = close.ewm(span=50, adjust=False).mean()

    # Relative Strength Index (RSI-14)
    df["RSI_14"] = _compute_rsi(close, period=14)

    # Moving Average Convergence Divergence (MACD 12, 26, 9)
    df["MACD"] = df["EMA_12"] - df["EMA_26"]
    df["MACD_Signal"] = df["MACD"].ewm(span=9, adjust=False).mean()
    df["MACD_Hist"] = df["MACD"] - df["MACD_Signal"]

    # Historical Volatility
    daily_returns = close.pct_change().dropna()
    daily_vol_pct = _safe_float(daily_returns.std() * 100.0, 2) if not daily_returns.empty else None
    annual_vol_pct = _safe_float(daily_returns.std() * np.sqrt(252) * 100.0, 2) if not daily_returns.empty else None

    latest = df.iloc[-1]
    first = df.iloc[0]
    latest_close = _safe_float(latest["Close"], 2) or 0.0
    start_close = _safe_float(first["Close"], 2) or latest_close
    period_return_pct = round(((latest_close - start_close) / start_close) * 100.0, 2) if start_close else 0.0

    period_high = _safe_float(df["High"].max(), 2)
    period_low = _safe_float(df["Low"].min(), 2)
    recent_20 = df.tail(20)
    support_20d = _safe_float(recent_20["Low"].min(), 2)
    resistance_20d = _safe_float(recent_20["High"].max(), 2)

    sma20 = _safe_float(latest["SMA_20"], 2)
    sma50 = _safe_float(latest["SMA_50"], 2)
    sma200 = _safe_float(latest["SMA_200"], 2)
    ema12 = _safe_float(latest["EMA_12"], 2)
    ema20 = _safe_float(latest["EMA_20"], 2)
    ema26 = _safe_float(latest["EMA_26"], 2)
    ema50 = _safe_float(latest["EMA_50"], 2)
    rsi14 = _safe_float(latest["RSI_14"], 2) or 50.0
    macd_val = _safe_float(latest["MACD"], 4) or 0.0
    macd_sig = _safe_float(latest["MACD_Signal"], 4) or 0.0
    macd_hist = _safe_float(latest["MACD_Hist"], 4) or 0.0

    # Predefined Technical Conditions
    conditions: list[dict[str, str]] = []
    bullish_score = 0
    bearish_score = 0

    if sma20 is not None and sma50 is not None:
        if latest_close > sma20 and sma20 > sma50:
            bullish_score += 1
            conditions.append({
                "condition": "Simple Moving Average (SMA) Alignment",
                "status": "Upward",
                "detail": f"Close ({latest_close:,.2f}) is above SMA-20 ({sma20:,.2f}), which is above SMA-50 ({sma50:,.2f}).",
            })
        elif latest_close < sma20 and sma20 < sma50:
            bearish_score += 1
            conditions.append({
                "condition": "Simple Moving Average (SMA) Alignment",
                "status": "Downward",
                "detail": f"Close ({latest_close:,.2f}) is below SMA-20 ({sma20:,.2f}), which is below SMA-50 ({sma50:,.2f}).",
            })
        else:
            conditions.append({
                "condition": "Simple Moving Average (SMA) Alignment",
                "status": "Mixed",
                "detail": f"Close ({latest_close:,.2f}) vs SMA-20 ({sma20:,.2f}) and SMA-50 ({sma50:,.2f}) shows mixed positioning.",
            })

    if ema12 is not None and ema26 is not None:
        if ema12 > ema26:
            bullish_score += 1
            conditions.append({
                "condition": "Exponential Moving Average (EMA-12 vs EMA-26)",
                "status": "Upward",
                "detail": f"Short-term EMA-12 ({ema12:,.2f}) is above EMA-26 ({ema26:,.2f}), indicating positive short-term momentum.",
            })
        elif ema12 < ema26:
            bearish_score += 1
            conditions.append({
                "condition": "Exponential Moving Average (EMA-12 vs EMA-26)",
                "status": "Downward",
                "detail": f"Short-term EMA-12 ({ema12:,.2f}) is below EMA-26 ({ema26:,.2f}), indicating downward short-term pressure.",
            })
        else:
            conditions.append({
                "condition": "Exponential Moving Average (EMA-12 vs EMA-26)",
                "status": "Neutral",
                "detail": f"EMA-12 ({ema12:,.2f}) equals EMA-26 ({ema26:,.2f}).",
            })

    if rsi14 >= 70:
        rsi_zone = "Overbought"
        conditions.append({
            "condition": "Relative Strength Index (RSI-14)",
            "status": "Overbought",
            "detail": f"RSI-14 is {rsi14:.2f} (>= 70), indicating potentially overbought historical conditions.",
        })
    elif rsi14 <= 30:
        rsi_zone = "Oversold"
        conditions.append({
            "condition": "Relative Strength Index (RSI-14)",
            "status": "Oversold",
            "detail": f"RSI-14 is {rsi14:.2f} (<= 30), indicating potentially oversold historical conditions.",
        })
    else:
        rsi_zone = "Neutral"
        if rsi14 > 55:
            bullish_score += 1
        elif rsi14 < 45:
            bearish_score += 1
        conditions.append({
            "condition": "Relative Strength Index (RSI-14)",
            "status": "Neutral",
            "detail": f"RSI-14 is {rsi14:.2f} (within the 30–70 neutral band).",
        })

    if macd_val > macd_sig:
        bullish_score += 1
        macd_state = "Above Signal Line (Positive)"
        conditions.append({
            "condition": "Moving Average Convergence Divergence (MACD)",
            "status": "Upward",
            "detail": f"MACD ({macd_val:.4f}) is above Signal Line ({macd_sig:.4f}) with histogram {macd_hist:+.4f}.",
        })
    elif macd_val < macd_sig:
        bearish_score += 1
        macd_state = "Below Signal Line (Negative)"
        conditions.append({
            "condition": "Moving Average Convergence Divergence (MACD)",
            "status": "Downward",
            "detail": f"MACD ({macd_val:.4f}) is below Signal Line ({macd_sig:.4f}) with histogram {macd_hist:+.4f}.",
        })
    else:
        macd_state = "Neutral"
        conditions.append({
            "condition": "Moving Average Convergence Divergence (MACD)",
            "status": "Neutral",
            "detail": f"MACD ({macd_val:.4f}) matches Signal Line ({macd_sig:.4f}).",
        })

    if annual_vol_pct is not None:
        if annual_vol_pct >= 35:
            vol_regime = "High Volatility"
        elif annual_vol_pct >= 20:
            vol_regime = "Moderate Volatility"
        else:
            vol_regime = "Low Volatility"
        conditions.append({
            "condition": "Historical Volatility Regime",
            "status": vol_regime,
            "detail": f"Annualized historical volatility is {annual_vol_pct:.2f}% (daily std dev: {daily_vol_pct:.2f}%).",
        })
    else:
        vol_regime = "Unavailable"

    if bullish_score >= 3 and bearish_score == 0:
        overall_trend = "Upward Trend"
    elif bearish_score >= 3 and bullish_score == 0:
        overall_trend = "Downward Trend"
    else:
        overall_trend = "Mixed Signals"

    summary_text = (
        f"{company_name} ({yf_symbol}) shows {overall_trend} over the {period_key} window "
        f"({period_return_pct:+.2f}% period return, latest close {latest_close:,.2f} {currency}). "
        f"SMA-20 is {sma20:,.2f} vs SMA-50 {sma50:,.2f}, EMA-12 is {ema12:,.2f} vs EMA-26 {ema26:,.2f}, "
        f"RSI-14 stands at {rsi14:.2f} ({rsi_zone}), MACD is {macd_val:.4f} (Signal: {macd_sig:.4f}), "
        f"and annualized historical volatility is {annual_vol_pct if annual_vol_pct is not None else 'N/A'}% ({vol_regime}). "
        f"Technical indicators describe historical market conditions and should not be treated as guaranteed predictions."
    )

    chart_df = df.tail(180)
    hist_dates = [idx.strftime("%Y-%m-%d") if hasattr(idx, "strftime") else str(idx)[:10] for idx in chart_df.index]
    hist_close = [_safe_float(v, 2) for v in chart_df["Close"].tolist()]
    pred_dates, pred_close = _predict_next_month_ml(df, horizon_days=22)
    split_date = hist_dates[-1] if hist_dates else ""

    primary_series = {
        "ticker": clean_ticker,
        "yf_symbol": yf_symbol,
        "company_name": company_name,
        "is_primary": True,
        "historical_dates": hist_dates,
        "historical_close": hist_close,
        "predicted_dates": pred_dates,
        "predicted_close": pred_close,
    }
    watchlist_series = [primary_series]
    seen_syms = {yf_symbol.upper(), clean_ticker}
    wl_targets = [(wt, wm) for wt, wm in wl_clean if wt not in seen_syms and f"{wt}.NS" not in seen_syms and f"{wt}.BO" not in seen_syms]
    if wl_targets:
        with ThreadPoolExecutor(max_workers=4) as pool:
            fetched = list(pool.map(lambda item: _fetch_series_for_symbol(item[0], item[1], yf_period), wl_targets))
        for s_obj in fetched:
            if s_obj and s_obj["yf_symbol"].upper() not in seen_syms:
                seen_syms.add(s_obj["yf_symbol"].upper())
                s_obj["is_primary"] = False
                watchlist_series.append(s_obj)

    charts = {
        "dates": hist_dates,
        "close": hist_close,
        "predicted_dates": pred_dates,
        "predicted_close": pred_close,
        "split_date": split_date,
        "watchlist_series": watchlist_series,
        "sma_20": [_safe_float(v, 2) for v in chart_df["SMA_20"].tolist()],
        "sma_50": [_safe_float(v, 2) for v in chart_df["SMA_50"].tolist()],
        "ema_20": [_safe_float(v, 2) for v in chart_df["EMA_20"].tolist()],
        "rsi_14": [_safe_float(v, 2) for v in chart_df["RSI_14"].tolist()],
        "macd": [_safe_float(v, 4) for v in chart_df["MACD"].tolist()],
        "macd_signal": [_safe_float(v, 4) for v in chart_df["MACD_Signal"].tolist()],
        "macd_hist": [_safe_float(v, 4) for v in chart_df["MACD_Hist"].tolist()],
        "volume": [int(v) if pd.notna(v) else 0 for v in chart_df["Volume"].tolist()],
    }

    ret_5d = _safe_float(close.pct_change(5).iloc[-1] * 100.0, 2) if len(close) >= 6 else 0.0
    p_to_sma20 = round(((latest_close - (sma20 or latest_close)) / (sma20 or latest_close)) * 100.0, 2) if sma20 else 0.0
    sma20_to_sma50 = round((((sma20 or latest_close) - (sma50 or latest_close)) / (sma50 or latest_close)) * 100.0, 4) if sma50 else 0.0
    ema12_to_ema26 = round((((ema12 or latest_close) - (ema26 or latest_close)) / (ema26 or latest_close)) * 100.0, 4) if ema26 else 0.0
    ml_output = _predict_technical_models({
        "Price_to_SMA20": p_to_sma20,
        "SMA20_to_SMA50": sma20_to_sma50,
        "EMA12_to_EMA26": ema12_to_ema26,
        "MACD_Hist": macd_hist,
        "RSI_14": rsi14,
        "Volatility_20": annual_vol_pct or 0.0,
        "Return_5D": ret_5d or 0.0,
        "SMA_20": sma20 or latest_close,
        "SMA_50": sma50 or latest_close,
        "EMA_12": ema12 or latest_close,
        "EMA_26": ema26 or latest_close,
        "MACD": macd_val,
        "MACD_Signal": macd_sig,
    })

    result = {
        "agent": "Technical Analysis Agent",
        "ticker": clean_ticker,
        "yf_symbol": yf_symbol,
        "company_name": company_name,
        "currency": currency,
        "analysis_period": period_key,
        "overall_trend": overall_trend,
        "trend_analysis": {
            "latest_close": latest_close,
            "period_start_close": start_close,
            "period_return_pct": period_return_pct,
            "period_high": period_high,
            "period_low": period_low,
            "support_20d": support_20d,
            "resistance_20d": resistance_20d,
            "trading_days": int(len(df)),
        },
        "moving_averages": {
            "sma_20": sma20,
            "sma_50": sma50,
            "sma_200": sma200,
            "ema_12": ema12,
            "ema_20": ema20,
            "ema_26": ema26,
            "ema_50": ema50,
        },
        "momentum_indicators": {
            "rsi_14": rsi14,
            "rsi_zone": rsi_zone,
            "macd_line": macd_val,
            "macd_signal": macd_sig,
            "macd_histogram": macd_hist,
            "macd_state": macd_state,
        },
        "volatility": {
            "daily_volatility_pct": daily_vol_pct,
            "annualized_volatility_pct": annual_vol_pct,
            "volatility_regime": vol_regime,
        },
        "predefined_conditions": conditions,
        "three_algorithm_models": ml_output,
        "charts": charts,
        "summary_text": summary_text,
        "disclaimer": "Technical indicators describe historical market conditions and should not be treated as guaranteed predictions.",
        "data_quality": data_quality,
        "data_source": "Yahoo Finance (OHLCV Historical Data)",
        "source_url": f"https://finance.yahoo.com/quote/{yf_symbol}",
        "retrieved_at": utc_iso_now(),
    }
    _TECH_CACHE[cache_key] = (time.time(), result)
    return result    