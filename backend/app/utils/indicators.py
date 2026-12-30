"""Validated technical indicator calculations using pandas and NumPy."""

from typing import Any
import numpy as np
import pandas as pd

from app.utils.calculations import (
    calculate_historical_volatility,
    calculate_max_drawdown,
    to_float_or_none,
)


def calculate_sma(series: pd.Series, window: int) -> pd.Series:
    """Simple Moving Average with exact window requirement (no partial-window fabrication)."""
    return series.rolling(window=window, min_periods=window).mean()


def calculate_ema(series: pd.Series, span: int) -> pd.Series:
    """Exponential Moving Average requiring at least `span` observations before emitting values."""
    return series.ewm(span=span, adjust=False, min_periods=span).mean()


def calculate_rsi(series: pd.Series, period: int = 14) -> pd.Series:
    """Wilder-smoothed Relative Strength Index (0-100 scale)."""
    if len(series) < period + 1:
        return pd.Series(np.nan, index=series.index, dtype="float64")

    delta = series.diff()
    gain = delta.clip(lower=0.0)
    loss = -delta.clip(upper=0.0)

    avg_gain = gain.ewm(alpha=1.0 / period, min_periods=period, adjust=False).mean()
    avg_loss = loss.ewm(alpha=1.0 / period, min_periods=period, adjust=False).mean()

    rs = avg_gain / avg_loss.replace(0.0, np.nan)
    rsi = 100.0 - (100.0 / (1.0 + rs))
    # When avg_loss is 0 and avg_gain > 0, RSI is 100; when both are 0, RSI is 50
    both_zero = (avg_gain == 0.0) & (avg_loss == 0.0)
    only_loss_zero = (avg_loss == 0.0) & (avg_gain > 0.0)
    rsi = rsi.mask(only_loss_zero, 100.0)
    rsi = rsi.mask(both_zero, 50.0)
    # First `period` rows cannot form a full window
    rsi.iloc[:period] = np.nan
    return rsi


def calculate_macd(
    series: pd.Series,
    fast_span: int = 12,
    slow_span: int = 26,
    signal_span: int = 9,
) -> tuple[pd.Series, pd.Series, pd.Series]:
    """MACD line, signal line, and histogram."""
    ema_fast = calculate_ema(series, fast_span)
    ema_slow = calculate_ema(series, slow_span)
    macd_line = ema_fast - ema_slow
    signal_line = macd_line.ewm(span=signal_span, adjust=False, min_periods=signal_span).mean()
    histogram = macd_line - signal_line
    return macd_line, signal_line, histogram


def analyze_volume_trend(volumes: pd.Series) -> dict[str, Any]:
    """Compare recent 5-day average volume against 20-day average volume."""
    clean = pd.to_numeric(volumes, errors="coerce").dropna()
    if len(clean) < 20:
        return {
            "status": "insufficient_data",
            "avg_volume_5d": to_float_or_none(clean.tail(5).mean()) if len(clean) >= 5 else None,
            "avg_volume_20d": None,
            "volume_ratio_5d_vs_20d": None,
        }

    avg_5 = float(clean.tail(5).mean())
    avg_20 = float(clean.tail(20).mean())
    ratio = round(avg_5 / avg_20, 4) if avg_20 > 0 else None
    if ratio is None:
        status = "unavailable"
    elif ratio >= 1.25:
        status = "elevated_volume"
    elif ratio <= 0.75:
        status = "subdued_volume"
    else:
        status = "normal_volume"

    return {
        "status": status,
        "avg_volume_5d": round(avg_5, 2),
        "avg_volume_20d": round(avg_20, 2),
        "volume_ratio_5d_vs_20d": ratio,
    }


def _validate_ohlcv_cross_fields(work: pd.DataFrame) -> tuple[pd.DataFrame, list[str]]:
    """Drop OHLCV rows that violate price/volume integrity, reporting each reason explicitly.

    Checks: high must not be below low; open and close must lie inside the
    high-low range (with a rounding tolerance); prices and volume must not be
    negative. Rows that merely lack optional fields are kept and reported so
    legitimate sparse provider data is never discarded.
    """
    notes: list[str] = []
    if work.empty:
        return work, notes

    required_price_cols = ("open", "high", "low", "close")
    missing_cols = [c for c in ("high", "low", "open", "volume") if c not in work.columns]
    if "high" not in work.columns or "low" not in work.columns:
        notes.append(
            "OHLCV cross-field validation skipped: provider data lacked high/low columns."
        )
        return work, notes
    if missing_cols:
        notes.append(
            f"OHLCV cross-field validation partially skipped: missing columns {missing_cols}."
        )

    high = work["high"]
    low = work["low"]
    tolerance = 1e-6 * pd.concat([high.abs(), low.abs()], axis=1).max(axis=1).clip(lower=1.0)

    violation_masks: dict[str, pd.Series] = {}
    violation_masks["high below low"] = high < (low - tolerance)

    if "open" in work.columns:
        open_col = work["open"]
        violation_masks["open outside the high-low range"] = (
            (open_col < (low - tolerance)) | (open_col > (high + tolerance))
        )
    close_col = work["close"]
    violation_masks["close outside the high-low range"] = (
        (close_col < (low - tolerance)) | (close_col > (high + tolerance))
    )

    negative_parts: list[pd.Series] = []
    for col in required_price_cols:
        if col in work.columns:
            negative_parts.append(work[col] < 0)
    if "volume" in work.columns:
        negative_parts.append(work["volume"] < 0)
    if negative_parts:
        negative_any = negative_parts[0]
        for part in negative_parts[1:]:
            negative_any = negative_any | part
        violation_masks["negative price or volume"] = negative_any

    invalid = None
    for mask in violation_masks.values():
        invalid = mask if invalid is None else (invalid | mask)

    removed_count = 0
    reason_summary: list[str] = []
    if invalid is not None and bool(invalid.any()):
        removed_count = int(invalid.sum())
        for reason, mask in violation_masks.items():
            hits = int((mask & invalid).sum())
            if hits:
                reason_summary.append(f"{reason}: {hits}")
        work = work[~invalid]

    if removed_count:
        notes.append(
            f"Removed {removed_count} OHLCV record(s) failing cross-field validation "
            f"({'; '.join(reason_summary)}; condition counts overlap when a record breaks "
            "several rules)."
        )

    sparse_high_low = int((high.isna() | low.isna()).sum())
    if sparse_high_low:
        notes.append(
            f"{sparse_high_low} record(s) missing high/low values could not be cross-validated "
            "and were retained."
        )
    if "open" in work.columns:
        missing_open = int(work["open"].isna().sum())
        if missing_open:
            notes.append(
                f"{missing_open} record(s) missing an open price could not be range-checked "
                "and were retained."
            )
    return work.reset_index(drop=True), notes


def normalize_ohlcv_dataframe(df: pd.DataFrame) -> tuple[pd.DataFrame, list[str]]:
    """Sort chronologically, deduplicate dates, and validate OHLCV integrity."""
    notes: list[str] = []
    if df is None or df.empty:
        return pd.DataFrame(), ["No historical price records available."]

    work = df.copy()
    if "date" not in work.columns:
        work = work.reset_index()
        date_col = "Date" if "Date" in work.columns else work.columns[0]
        work = work.rename(columns={date_col: "date"})

    work.columns = [str(c).strip().lower() for c in work.columns]
    work["date"] = pd.to_datetime(work["date"], errors="coerce", utc=True)
    invalid_dates = int(work["date"].isna().sum())
    if invalid_dates > 0:
        notes.append(f"Dropped {invalid_dates} record(s) with invalid timestamps.")
        work = work.dropna(subset=["date"])

    work = work.sort_values("date")
    dups = int(work.duplicated(subset=["date"], keep="last").sum())
    if dups > 0:
        notes.append(f"Removed {dups} duplicate date record(s), keeping latest.")
        work = work.drop_duplicates(subset=["date"], keep="last")

    for col in ("open", "high", "low", "close", "volume"):
        if col in work.columns:
            work[col] = pd.to_numeric(work[col], errors="coerce")

    work = work.dropna(subset=["close"]).reset_index(drop=True)
    work, cross_notes = _validate_ohlcv_cross_fields(work)
    notes.extend(cross_notes)
    return work, notes


def compute_technical_indicators(df: pd.DataFrame) -> dict[str, Any]:
    """Compute technical indicator series, latest snapshot, and rule-based signals."""
    clean_df, validation_notes = normalize_ohlcv_dataframe(df)
    limitations = list(validation_notes)

    if clean_df.empty:
        return {
            "series": [],
            "latest": {},
            "trend_interpretation": "unavailable",
            "detected_conditions": [],
            "bullish_signals": [],
            "bearish_signals": [],
            "historical_observations": [],
            "limitations": limitations or ["Insufficient historical data."],
        }

    closes = clean_df["close"].astype(float)
    volumes = clean_df["volume"] if "volume" in clean_df.columns else pd.Series(np.nan, index=clean_df.index)

    clean_df["sma_20"] = calculate_sma(closes, 20)
    clean_df["sma_50"] = calculate_sma(closes, 50)
    clean_df["sma_200"] = calculate_sma(closes, 200)
    clean_df["ema_12"] = calculate_ema(closes, 12)
    clean_df["ema_26"] = calculate_ema(closes, 26)
    clean_df["rsi_14"] = calculate_rsi(closes, 14)
    macd_line, macd_signal, macd_hist = calculate_macd(closes)
    clean_df["macd"] = macd_line
    clean_df["macd_signal"] = macd_signal
    clean_df["macd_histogram"] = macd_hist

    # Bollinger Bands (20-period SMA +/- 2 sample standard deviations over the window)
    rolling_std_20 = closes.rolling(window=20, min_periods=20).std(ddof=1)
    bb_middle = to_float_or_none(clean_df["sma_20"].iloc[-1])
    bb_std_val = to_float_or_none(rolling_std_20.iloc[-1])
    bb_upper = round(bb_middle + 2.0 * bb_std_val, 4) if bb_middle is not None and bb_std_val is not None else None
    bb_lower = round(bb_middle - 2.0 * bb_std_val, 4) if bb_middle is not None and bb_std_val is not None else None

    # Support & resistance from rolling session lows/highs when sufficient bars exist
    lows = clean_df["low"].dropna() if "low" in clean_df.columns else closes
    highs = clean_df["high"].dropna() if "high" in clean_df.columns else closes
    support_20d = round(float(lows.tail(20).min()), 4) if len(lows) >= 20 else None
    resistance_20d = round(float(highs.tail(20).max()), 4) if len(highs) >= 20 else None
    support_50d = round(float(lows.tail(50).min()), 4) if len(lows) >= 50 else None
    resistance_50d = round(float(highs.tail(50).max()), 4) if len(highs) >= 50 else None

    count = len(clean_df)
    if count < 200:
        limitations.append(
            f"SMA 200 unavailable: only {count} trading sessions retrieved (200 required)."
        )
    if count < 50:
        limitations.append(
            f"SMA 50 unavailable: only {count} trading sessions retrieved (50 required)."
        )
    if count < 35:
        limitations.append(
            f"MACD signal requires at least 35 sessions for full smoothing ({count} available)."
        )

    latest_row = clean_df.iloc[-1]
    latest_close = to_float_or_none(latest_row["close"])
    sma_20 = to_float_or_none(latest_row["sma_20"])
    sma_50 = to_float_or_none(latest_row["sma_50"])
    sma_200 = to_float_or_none(latest_row["sma_200"])
    ema_12 = to_float_or_none(latest_row["ema_12"])
    ema_26 = to_float_or_none(latest_row["ema_26"])
    rsi_14 = to_float_or_none(latest_row["rsi_14"])
    macd_val = to_float_or_none(latest_row["macd"])
    macd_sig = to_float_or_none(latest_row["macd_signal"])
    macd_h = to_float_or_none(latest_row["macd_histogram"])

    volatility_pct = calculate_historical_volatility(closes)
    max_drawdown_pct = calculate_max_drawdown(closes)
    volume_trend = analyze_volume_trend(volumes)

    bullish_signals: list[str] = []
    bearish_signals: list[str] = []
    detected_conditions: list[str] = []
    observations: list[str] = []

    # Trend classification
    trend = "sideways"
    if latest_close is not None and sma_20 is not None and sma_50 is not None:
        if latest_close > sma_20 > sma_50:
            trend = "bullish"
            detected_conditions.append("bullish_trend")
            bullish_signals.append(
                f"Price ({latest_close:.2f}) trades above SMA 20 ({sma_20:.2f}) and SMA 50 ({sma_50:.2f})."
            )
        elif latest_close < sma_20 < sma_50:
            trend = "bearish"
            detected_conditions.append("bearish_trend")
            bearish_signals.append(
                f"Price ({latest_close:.2f}) trades below SMA 20 ({sma_20:.2f}) and SMA 50 ({sma_50:.2f})."
            )
        else:
            trend = "sideways"
            detected_conditions.append("sideways_trend")
            observations.append(
                "Price and short/medium moving averages are mixed, consistent with a sideways or transitional regime."
            )
    elif latest_close is not None and sma_20 is not None:
        if latest_close > sma_20:
            trend = "bullish"
            detected_conditions.append("bullish_trend")
            bullish_signals.append(f"Price ({latest_close:.2f}) is above SMA 20 ({sma_20:.2f}).")
        elif latest_close < sma_20:
            trend = "bearish"
            detected_conditions.append("bearish_trend")
            bearish_signals.append(f"Price ({latest_close:.2f}) is below SMA 20 ({sma_20:.2f}).")
    else:
        detected_conditions.append("insufficient_trend_history")

    # SMA 200 context
    if latest_close is not None and sma_200 is not None:
        if latest_close > sma_200:
            bullish_signals.append(
                f"Long-term trend support: price ({latest_close:.2f}) is above SMA 200 ({sma_200:.2f})."
            )
        else:
            bearish_signals.append(
                f"Long-term trend headwind: price ({latest_close:.2f}) is below SMA 200 ({sma_200:.2f})."
            )

    # Moving average crossover detection over last 5 sessions
    if count >= 2 and sma_20 is not None and sma_50 is not None:
        recent_diff = (clean_df["sma_20"] - clean_df["sma_50"]).dropna()
        if len(recent_diff) >= 2:
            lookback = recent_diff.tail(min(6, len(recent_diff)))
            for idx in range(1, len(lookback)):
                prev_d = float(lookback.iloc[idx - 1])
                curr_d = float(lookback.iloc[idx])
                if prev_d <= 0 and curr_d > 0:
                    detected_conditions.append("sma_20_50_bullish_crossover")
                    bullish_signals.append("SMA 20 recently crossed above SMA 50 (bullish MA crossover).")
                    break
                if prev_d >= 0 and curr_d < 0:
                    detected_conditions.append("sma_20_50_bearish_crossover")
                    bearish_signals.append("SMA 20 recently crossed below SMA 50 (bearish MA crossover).")
                    break

    if count >= 2 and sma_50 is not None and sma_200 is not None:
        long_diff = (clean_df["sma_50"] - clean_df["sma_200"]).dropna()
        if len(long_diff) >= 2:
            lookback = long_diff.tail(min(10, len(long_diff)))
            for idx in range(1, len(lookback)):
                prev_d = float(lookback.iloc[idx - 1])
                curr_d = float(lookback.iloc[idx])
                if prev_d <= 0 and curr_d > 0:
                    detected_conditions.append("golden_cross")
                    bullish_signals.append("Golden Cross: SMA 50 crossed above SMA 200.")
                    break
                if prev_d >= 0 and curr_d < 0:
                    detected_conditions.append("death_cross")
                    bearish_signals.append("Death Cross: SMA 50 crossed below SMA 200.")
                    break

    # RSI 14 conditions
    if rsi_14 is not None:
        if rsi_14 >= 70.0:
            detected_conditions.append("overbought")
            bearish_signals.append(f"RSI(14) at {rsi_14:.2f} indicates overbought conditions (>= 70).")
        elif rsi_14 <= 30.0:
            detected_conditions.append("oversold")
            bullish_signals.append(f"RSI(14) at {rsi_14:.2f} indicates oversold conditions (<= 30).")
        else:
            observations.append(f"RSI(14) is neutral at {rsi_14:.2f} (between 30 and 70).")

    # MACD signals
    if macd_val is not None and macd_sig is not None:
        if macd_val > macd_sig:
            bullish_signals.append(
                f"MACD ({macd_val:.3f}) is above its signal line ({macd_sig:.3f}), indicating positive momentum."
            )
        elif macd_val < macd_sig:
            bearish_signals.append(
                f"MACD ({macd_val:.3f}) is below its signal line ({macd_sig:.3f}), indicating negative momentum."
            )

    # Period return & range observations
    first_close = to_float_or_none(clean_df.iloc[0]["close"])
    if first_close and latest_close:
        period_return_pct = ((latest_close - first_close) / first_close) * 100.0
        observations.append(
            f"Over the {count} analyzed trading sessions, price moved {period_return_pct:+.2f}% "
            f"(from {first_close:.2f} to {latest_close:.2f})."
        )
    if volatility_pct is not None:
        observations.append(f"Annualized historical volatility is {volatility_pct:.2f}%.")
    if max_drawdown_pct is not None:
        observations.append(f"Maximum observed drawdown in the period is {max_drawdown_pct:.2f}%.")
    if volume_trend["status"] != "insufficient_data":
        observations.append(
            f"Recent 5-day average volume vs 20-day average ratio: {volume_trend['volume_ratio_5d_vs_20d']} ({volume_trend['status']})."
        )

    # Build JSON-safe series
    series: list[dict[str, Any]] = []
    for _, row in clean_df.iterrows():
        series.append(
            {
                "date": row["date"].strftime("%Y-%m-%d"),
                "close": round(float(row["close"]), 4),
                "sma_20": round(float(row["sma_20"]), 4) if pd.notna(row["sma_20"]) else None,
                "sma_50": round(float(row["sma_50"]), 4) if pd.notna(row["sma_50"]) else None,
                "sma_200": round(float(row["sma_200"]), 4) if pd.notna(row["sma_200"]) else None,
                "ema_12": round(float(row["ema_12"]), 4) if pd.notna(row["ema_12"]) else None,
                "ema_26": round(float(row["ema_26"]), 4) if pd.notna(row["ema_26"]) else None,
                "rsi_14": round(float(row["rsi_14"]), 4) if pd.notna(row["rsi_14"]) else None,
                "macd": round(float(row["macd"]), 4) if pd.notna(row["macd"]) else None,
                "macd_signal": round(float(row["macd_signal"]), 4) if pd.notna(row["macd_signal"]) else None,
                "macd_histogram": round(float(row["macd_histogram"]), 4) if pd.notna(row["macd_histogram"]) else None,
                "volume": int(row["volume"]) if "volume" in row and pd.notna(row["volume"]) else None,
            }
        )

    latest = {
        "as_of_date": clean_df.iloc[-1]["date"].strftime("%Y-%m-%d"),
        "latest_close": round(latest_close, 4) if latest_close is not None else None,
        "sma_20": round(sma_20, 4) if sma_20 is not None else None,
        "sma_50": round(sma_50, 4) if sma_50 is not None else None,
        "sma_200": round(sma_200, 4) if sma_200 is not None else None,
        "ema_12": round(ema_12, 4) if ema_12 is not None else None,
        "ema_26": round(ema_26, 4) if ema_26 is not None else None,
        "rsi_14": round(rsi_14, 4) if rsi_14 is not None else None,
        "macd": round(macd_val, 4) if macd_val is not None else None,
        "macd_signal": round(macd_sig, 4) if macd_sig is not None else None,
        "macd_histogram": round(macd_h, 4) if macd_h is not None else None,
        "bb_upper": bb_upper,
        "bb_middle": round(bb_middle, 4) if bb_middle is not None else None,
        "bb_lower": bb_lower,
        "support_20d": support_20d,
        "resistance_20d": resistance_20d,
        "support_50d": support_50d,
        "resistance_50d": resistance_50d,
        "historical_volatility_pct": volatility_pct,
        "max_drawdown_pct": max_drawdown_pct,
        "volume_trend": volume_trend,
        "sessions_analyzed": count,
    }

    return {
        "series": series,
        "latest": latest,
        "trend_interpretation": trend,
        "detected_conditions": detected_conditions,
        "bullish_signals": bullish_signals,
        "bearish_signals": bearish_signals,
        "historical_observations": observations,
        "limitations": limitations,
    }
