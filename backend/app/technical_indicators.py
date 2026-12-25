"""Module 4 (Technical Analysis) calculation engine: pandas/numpy only, no network, no database.

Input : DataFrame with columns date, open, high, low, close, volume (validated Module 1 price data, oldest first).
Output: indicator columns, predefined technical conditions, a trend verdict, and rule-based explanations.

Everything is computed from the supplied prices. Indicators describe HISTORICAL conditions; they are not predictions.
"""
from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd

TRADING_DAYS = 252
PERIOD_DAYS = {"1mo": 31, "3mo": 92, "6mo": 183, "1y": 366, "5y": 1830}
DISCLAIMER = ("Technical indicators describe historical market conditions. They are not guaranteed predictions "
              "and are not investment advice.")


# ------------------------------------------------------------------ indicators
def sma(s: pd.Series, n: int) -> pd.Series:
    return s.rolling(n, min_periods=n).mean()


def ema(s: pd.Series, n: int) -> pd.Series:
    return s.ewm(span=n, adjust=False, min_periods=n).mean()


def rsi(close: pd.Series, n: int = 14) -> pd.Series:
    """Relative Strength Index with Wilder smoothing (exponential average, alpha = 1/n)."""
    delta = close.diff()
    gain = delta.clip(lower=0)
    loss = -delta.clip(upper=0)
    avg_gain = gain.ewm(alpha=1 / n, adjust=False, min_periods=n).mean()
    avg_loss = loss.ewm(alpha=1 / n, adjust=False, min_periods=n).mean()
    rs = avg_gain / avg_loss.replace(0, np.nan)
    out = 100 - 100 / (1 + rs)
    out[(avg_loss == 0) & (avg_gain > 0)] = 100.0   # only gains in the window
    out[(avg_loss == 0) & (avg_gain == 0)] = 50.0   # completely flat
    return out.where(avg_gain.notna())


def macd(close: pd.Series, fast: int = 12, slow: int = 26, signal: int = 9) -> pd.DataFrame:
    line = ema(close, fast) - ema(close, slow)
    sig = line.ewm(span=signal, adjust=False, min_periods=signal).mean()
    return pd.DataFrame({"macd": line, "macd_signal": sig, "macd_hist": line - sig})


def historical_volatility(close: pd.Series, n: int = 20) -> pd.Series:
    """Annualised standard deviation of daily log returns, in percent."""
    logret = np.log(close / close.shift(1))
    return logret.rolling(n, min_periods=n).std(ddof=1) * np.sqrt(TRADING_DAYS) * 100


def compute_indicators(prices: pd.DataFrame) -> pd.DataFrame:
    df = prices.copy()
    df["date"] = pd.to_datetime(df["date"])
    df = df.sort_values("date").reset_index(drop=True)
    c = df["close"].astype(float)
    for n in (20, 50, 200):
        df[f"sma{n}"] = sma(c, n)
    for n in (12, 26):
        df[f"ema{n}"] = ema(c, n)
    df["rsi"] = rsi(c, 14)
    df = pd.concat([df, macd(c)], axis=1)
    df["hv20"] = historical_volatility(c, 20)
    return df


# ------------------------------------------------------------------ helpers
def _f(v) -> Optional[float]:
    try:
        if v is None or pd.isna(v):
            return None
        return float(v)
    except (TypeError, ValueError):
        return None


def _recent_cross(a: pd.Series, b: pd.Series, dates: pd.Series, lookback: int):
    """Most recent crossover of a over/under b within the last `lookback` sessions: ("up"|"down", date) or None."""
    valid = a.notna() & b.notna()
    above = (a > b).where(valid)
    prev = above.shift(1)
    tail = range(max(1, len(a) - lookback), len(a))
    for i in reversed(tail):
        if pd.notna(above.iloc[i]) and pd.notna(prev.iloc[i]) and above.iloc[i] != prev.iloc[i]:
            return ("up" if above.iloc[i] else "down"), dates.iloc[i].strftime("%Y-%m-%d")
    return None


def _cond(cid, name, category, signal, value, detail, counts=False):
    return {"id": cid, "name": name, "category": category, "signal": signal, "value": _f(value),
            "detail": detail, "counts_toward_verdict": counts}


def _unavailable(cid, name, category, reason, counts=False):
    return _cond(cid, name, category, "unavailable", None, reason, counts)


# ------------------------------------------------------------------ conditions
def evaluate_conditions(ind: pd.DataFrame) -> List[Dict[str, Any]]:
    """Predefined, rule-based conditions evaluated on the latest session."""
    last = ind.iloc[-1]
    close = _f(last["close"])
    dates = ind["date"]
    out: List[Dict[str, Any]] = []

    # trend position: price vs moving averages
    for n, cid in ((50, "price_vs_sma50"), (200, "price_vs_sma200")):
        v = _f(last[f"sma{n}"])
        name = f"Price vs SMA {n}"
        if v is None:
            out.append(_unavailable(cid, name, "trend", f"Needs at least {n} trading days of history.", counts=True))
        else:
            diff = (close - v) / v * 100
            out.append(_cond(cid, name, "trend", "bullish" if close > v else "bearish", diff,
                             f"Close {close:.2f} is {abs(diff):.1f}% {'above' if close > v else 'below'} the {n}-day SMA ({v:.2f}).", True))

    # golden / death cross state and recent event
    s50, s200 = ind["sma50"], ind["sma200"]
    if pd.isna(last["sma50"]) or pd.isna(last["sma200"]):
        out.append(_unavailable("sma_cross", "SMA 50 vs SMA 200", "trend", "Needs at least 200 trading days of history.", counts=True))
    else:
        bull = last["sma50"] > last["sma200"]
        ev = _recent_cross(s50, s200, dates, 20)
        extra = ""
        if ev:
            extra = f" A {'golden' if ev[0] == 'up' else 'death'} cross occurred on {ev[1]} (within the last 20 sessions)."
        out.append(_cond("sma_cross", "SMA 50 vs SMA 200", "trend", "bullish" if bull else "bearish",
                         (last["sma50"] - last["sma200"]) / last["sma200"] * 100,
                         f"The 50-day SMA is {'above' if bull else 'below'} the 200-day SMA.{extra}", True))

    # EMA 12 vs EMA 26
    if pd.isna(last["ema12"]) or pd.isna(last["ema26"]):
        out.append(_unavailable("ema_cross", "EMA 12 vs EMA 26", "trend", "Needs at least 26 trading days of history.", counts=True))
    else:
        bull = last["ema12"] > last["ema26"]
        ev = _recent_cross(ind["ema12"], ind["ema26"], dates, 10)
        extra = f" Crossed {'up' if ev[0] == 'up' else 'down'} on {ev[1]}." if ev else ""
        out.append(_cond("ema_cross", "EMA 12 vs EMA 26", "trend", "bullish" if bull else "bearish",
                         (last["ema12"] - last["ema26"]) / last["ema26"] * 100,
                         f"The 12-day EMA is {'above' if bull else 'below'} the 26-day EMA.{extra}", True))

    # MACD vs signal line and zero line
    if pd.isna(last["macd"]) or pd.isna(last["macd_signal"]):
        out.append(_unavailable("macd_signal", "MACD vs signal line", "momentum", "Needs at least 34 trading days of history.", counts=True))
        out.append(_unavailable("macd_zero", "MACD vs zero line", "momentum", "Needs at least 26 trading days of history.", counts=True))
    else:
        bull = last["macd"] > last["macd_signal"]
        ev = _recent_cross(ind["macd"], ind["macd_signal"], dates, 5)
        extra = f" Crossed {'up' if ev[0] == 'up' else 'down'} on {ev[1]} (within the last 5 sessions)." if ev else ""
        out.append(_cond("macd_signal", "MACD vs signal line", "momentum", "bullish" if bull else "bearish", last["macd_hist"],
                         f"MACD ({last['macd']:.3f}) is {'above' if bull else 'below'} its signal line ({last['macd_signal']:.3f}).{extra}", True))
        above0 = last["macd"] > 0
        out.append(_cond("macd_zero", "MACD vs zero line", "momentum", "bullish" if above0 else "bearish", last["macd"],
                         f"MACD is {'above' if above0 else 'below'} zero, meaning the 12-day EMA is {'above' if above0 else 'below'} the 26-day EMA.", True))

    # RSI zones (momentum extremes; informational, not counted in the trend verdict)
    r = _f(last["rsi"])
    if r is None:
        out.append(_unavailable("rsi_zone", "RSI (14)", "momentum", "Needs at least 15 trading days of history."))
    elif r >= 70:
        out.append(_cond("rsi_zone", "RSI (14)", "momentum", "neutral", r, f"RSI is {r:.1f} (70 or above): historically overbought territory, after a strong run-up."))
    elif r <= 30:
        out.append(_cond("rsi_zone", "RSI (14)", "momentum", "neutral", r, f"RSI is {r:.1f} (30 or below): historically oversold territory, after a strong decline."))
    else:
        out.append(_cond("rsi_zone", "RSI (14)", "momentum", "neutral", r, f"RSI is {r:.1f}, inside the neutral 30-70 zone."))

    # volatility regime: current 20-day HV against the last year of its own history
    hv = ind["hv20"].dropna()
    if len(hv) < 30:
        out.append(_unavailable("volatility", "Volatility (20-day)", "volatility", "Needs at least 50 trading days of history."))
    else:
        cur = float(hv.iloc[-1])
        ref = hv.iloc[-252:]
        pct = float((ref < cur).mean() * 100)
        regime = "high" if pct >= 80 else "low" if pct <= 20 else "normal"
        out.append(_cond("volatility", "Volatility (20-day)", "volatility", "neutral", cur,
                         f"Annualised 20-day volatility is {cur:.1f}%, {regime} compared with this stock's last {len(ref)} sessions (percentile {pct:.0f})."))

    # position in the 52-week range
    win = ind.iloc[-252:]
    hi, lo = float(win["close"].max()), float(win["close"].min())
    if len(win) < 60:
        out.append(_unavailable("range_52w", "52-week range", "range", "Needs at least 60 trading days of history."))
    else:
        from_hi, from_lo = (close - hi) / hi * 100, (close - lo) / lo * 100
        if from_hi >= -5:
            sig, txt = "bullish", f"Close is within 5% of its {len(win)}-session high ({hi:.2f})."
        elif from_lo <= 5:
            sig, txt = "bearish", f"Close is within 5% of its {len(win)}-session low ({lo:.2f})."
        else:
            sig, txt = "neutral", f"Close is {abs(from_hi):.1f}% below the {len(win)}-session high ({hi:.2f}) and {from_lo:.1f}% above the low ({lo:.2f})."
        out.append(_cond("range_52w", "52-week range", "range", sig, from_hi, txt))
    return out


def verdict(conditions: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Upward / Downward / Mixed from the conditions that count toward the verdict.
    score = (bullish - bearish) / evaluated.  >= +0.5 -> Upward, <= -0.5 -> Downward, otherwise Mixed."""
    used = [c for c in conditions if c["counts_toward_verdict"] and c["signal"] != "unavailable"]
    bull = sum(c["signal"] == "bullish" for c in used)
    bear = sum(c["signal"] == "bearish" for c in used)
    n = len(used)
    if n < 3:
        return {"label": "Insufficient data", "score": None, "bullish": bull, "bearish": bear, "neutral": n - bull - bear, "evaluated": n}
    score = (bull - bear) / n
    label = "Upward trend" if score >= 0.5 else "Downward trend" if score <= -0.5 else "Mixed signals"
    return {"label": label, "score": round(score, 3), "bullish": bull, "bearish": bear, "neutral": n - bull - bear, "evaluated": n}


# ------------------------------------------------------------------ trend and volatility statistics
def trend_stats(win: pd.DataFrame) -> Dict[str, Any]:
    c = win["close"].astype(float)
    if len(c) < 5:
        return {"available": False, "reason": "Fewer than 5 sessions in the selected period."}
    first, last = float(c.iloc[0]), float(c.iloc[-1])
    x = np.arange(len(c), dtype=float)
    y = np.log(c.values)
    slope, intercept = np.polyfit(x, y, 1)
    fit = slope * x + intercept
    ss_res, ss_tot = float(((y - fit) ** 2).sum()), float(((y - y.mean()) ** 2).sum())
    r2 = 1 - ss_res / ss_tot if ss_tot > 0 else 0.0
    peak = c.cummax()
    dd = ((c - peak) / peak * 100)
    ann = (np.exp(slope * TRADING_DAYS) - 1) * 100
    strength = "strong" if r2 >= 0.7 else "moderate" if r2 >= 0.4 else "weak"
    direction = "upward" if slope > 0 else "downward" if slope < 0 else "flat"
    return {
        "available": True, "start_date": win["date"].iloc[0].strftime("%Y-%m-%d"), "end_date": win["date"].iloc[-1].strftime("%Y-%m-%d"),
        "start_close": first, "end_close": last, "period_return_pct": (last / first - 1) * 100,
        "annualised_trend_pct": float(ann), "r_squared": float(r2), "direction": direction, "strength": strength,
        "high": float(c.max()), "high_date": win["date"].iloc[int(c.values.argmax())].strftime("%Y-%m-%d"),
        "low": float(c.min()), "low_date": win["date"].iloc[int(c.values.argmin())].strftime("%Y-%m-%d"),
        "max_drawdown_pct": float(dd.min()),
        "volatility_pct": _f(np.log(c / c.shift(1)).std(ddof=1) * np.sqrt(TRADING_DAYS) * 100),
        "sessions": int(len(c)),
    }


SERIES_COLUMNS = ["close", "volume", "sma20", "sma50", "sma200", "ema12", "ema26", "rsi", "macd", "macd_signal", "macd_hist", "hv20"]


def series_records(win: pd.DataFrame) -> List[Dict[str, Any]]:
    out = []
    for _, r in win.iterrows():
        row = {"date": r["date"].strftime("%Y-%m-%d")}
        for c in SERIES_COLUMNS:
            v = _f(r[c])
            row[c] = None if v is None else round(v, 4)
        out.append(row)
    return out


# ------------------------------------------------------------------ explanation text
def explain(conds, verd, trend, period_label: str) -> List[Dict[str, str]]:
    notes: List[Dict[str, str]] = []
    add = lambda cat, tone, txt: notes.append({"category": cat, "tone": tone, "text": txt})
    tone = {"Upward trend": "positive", "Downward trend": "caution"}.get(verd["label"], "neutral")
    if verd["score"] is None:
        add("Overall", "neutral", "There is not enough price history to evaluate enough indicators for a trend verdict.")
    else:
        add("Overall", tone, f"{verd['label']}: of {verd['evaluated']} trend and momentum conditions, {verd['bullish']} are bullish, "
                             f"{verd['bearish']} bearish and {verd['neutral']} neutral. "
                             + ("The indicators mostly agree." if abs(verd["score"]) >= 0.5 else "The indicators disagree, so no clear direction is shown."))
    if trend.get("available"):
        add("Price trend", "positive" if trend["direction"] == "upward" else "caution" if trend["direction"] == "downward" else "neutral",
            f"Over {period_label} ({trend['start_date']} to {trend['end_date']}) the close moved {trend['period_return_pct']:+.1f}%. "
            f"A straight-line fit shows a {trend['strength']} {trend['direction']} trend (R-squared {trend['r_squared']:.2f}). "
            f"The largest fall from a previous high was {trend['max_drawdown_pct']:.1f}%.")
    by_id = {c["id"]: c for c in conds}
    for cid, cat in (("sma_cross", "Moving averages"), ("macd_signal", "MACD"), ("rsi_zone", "RSI"), ("volatility", "Volatility"), ("range_52w", "Range")):
        c = by_id.get(cid)
        if c and c["signal"] != "unavailable":
            add(cat, {"bullish": "positive", "bearish": "caution"}.get(c["signal"], "neutral"), c["detail"])
    return notes


# ------------------------------------------------------------------ entry point
def analyse_technical(prices: pd.DataFrame, period: str = "1y") -> Dict[str, Any]:
    ind = compute_indicators(prices)
    if len(ind) < 2:
        raise ValueError("Not enough price history to analyse.")
    cutoff = ind["date"].iloc[-1] - pd.Timedelta(days=PERIOD_DAYS.get(period, 366))
    win = ind[ind["date"] >= cutoff].reset_index(drop=True)
    conds = evaluate_conditions(ind)
    verd = verdict(conds)
    trend = trend_stats(win)
    warnings = []
    if len(ind) < 200:
        warnings.append(f"Only {len(ind)} trading days of history: the 200-day SMA and some conditions are unavailable.")
    if len(win) < 20:
        warnings.append(f"Only {len(win)} sessions fall inside the selected period.")
    return {
        "as_of": ind["date"].iloc[-1].strftime("%Y-%m-%d"), "history_days": int(len(ind)),
        "latest_close": float(ind["close"].iloc[-1]), "verdict": verd, "trend": trend, "conditions": conds,
        "explanations": explain(conds, verd, trend, {"1mo": "1 month", "3mo": "3 months", "6mo": "6 months", "1y": "1 year", "5y": "5 years"}.get(period, period)),
        "series": series_records(win), "warnings": warnings, "disclaimer": DISCLAIMER,
    }
