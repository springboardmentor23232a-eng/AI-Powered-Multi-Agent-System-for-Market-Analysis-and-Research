"""Technical Analysis Agent.

Reads daily price history, calculates SMA, EMA, RSI, MACD and historical volatility with validated
Python functions, checks a fixed list of technical conditions, and explains whether the selected
indicators point to an upward trend, a downward trend or mixed signals. No LLM is used, so the same
data always gives the same answer. The result is structured JSON (numbers, conditions and chart series).

Technical indicators describe historical market conditions. They are not predictions.
"""
from __future__ import annotations

import math
from datetime import datetime, timezone
from typing import Optional

import numpy as np
import pandas as pd

from ..services import market_data as md

# ---------- fixed settings (standard textbook values) ----------
SMA_WINDOWS = (20, 50, 200)
EMA_WINDOWS = (12, 26)
RSI_WINDOW = 14
MACD_FAST, MACD_SLOW, MACD_SIGNAL = 12, 26, 9
VOL_SHORT, VOL_LONG = 20, 60
TRADING_DAYS = 252
RSI_OVERBOUGHT, RSI_OVERSOLD = 70.0, 30.0
RSI_BULL, RSI_BEAR = 55.0, 45.0
CROSS_LOOKBACK, MACD_CROSS_LOOKBACK = 20, 5
NEAR_HIGH, NEAR_LOW = 0.03, 0.05
VOL_HIGH_PCT, VOL_LOW_PCT = 0.80, 0.20
MIN_ROWS = 30
WINDOWS = {"6mo": 126, "1y": 252, "5y": None}     # rows shown on the charts (None = everything fetched)
HORIZONS = {"1m": 21, "3m": 63, "6m": 126, "1y": 252}
DISCLAIMER = ("Technical indicators describe historical market conditions and should not be treated "
              "as guaranteed predictions.")


# ---------- 1. indicators (pure functions on a close-price Series) ----------
def sma(close: pd.Series, n: int) -> pd.Series:
    """Simple moving average: the mean of the last n closes."""
    return close.astype(float).rolling(n, min_periods=n).mean()


def ema(s: pd.Series, n: int) -> pd.Series:
    """Exponential moving average. Starts from the SMA of the first n values (usual charting convention).
    Leading NaN values (for example in a MACD line) are skipped."""
    s = s.astype(float)
    out = pd.Series(np.nan, index=s.index)
    valid = s.dropna()
    if len(valid) < n:
        return out
    vals, alpha = valid.to_numpy(), 2.0 / (n + 1)
    res = np.full(len(vals), np.nan)
    res[n - 1] = vals[:n].mean()
    for i in range(n, len(vals)):
        res[i] = alpha * vals[i] + (1 - alpha) * res[i - 1]
    out.loc[valid.index] = res
    return out


def _rsi_value(avg_gain: float, avg_loss: float) -> float:
    if avg_loss == 0:
        return 100.0 if avg_gain > 0 else 50.0
    return 100.0 - 100.0 / (1.0 + avg_gain / avg_loss)


def rsi(close: pd.Series, n: int = RSI_WINDOW) -> pd.Series:
    """Relative Strength Index with Wilder's smoothing, 0 to 100."""
    c = close.astype(float).to_numpy()
    out = np.full(len(c), np.nan)
    if len(c) > n:
        d = np.diff(c)
        gain, loss = np.where(d > 0, d, 0.0), np.where(d < 0, -d, 0.0)
        ag, al = gain[:n].mean(), loss[:n].mean()
        out[n] = _rsi_value(ag, al)
        for i in range(n, len(d)):
            ag, al = (ag * (n - 1) + gain[i]) / n, (al * (n - 1) + loss[i]) / n
            out[i + 1] = _rsi_value(ag, al)
    return pd.Series(out, index=close.index)


def macd(close: pd.Series, fast=MACD_FAST, slow=MACD_SLOW, signal=MACD_SIGNAL):
    """MACD line (EMA fast - EMA slow), signal line (EMA of MACD) and histogram (MACD - signal)."""
    line = ema(close, fast) - ema(close, slow)
    sig = ema(line, signal)
    return line, sig, line - sig


def historical_volatility(close: pd.Series, window: int = VOL_SHORT) -> pd.Series:
    """Annualised volatility: standard deviation of daily log returns over `window` days x sqrt(252)."""
    r = np.log(close.astype(float) / close.astype(float).shift(1))
    return r.rolling(window, min_periods=window).std(ddof=1) * math.sqrt(TRADING_DAYS)


def last_cross(a: pd.Series, b: pd.Series, lookback: int) -> int:
    """+1 if a crossed above b, -1 if it crossed below, 0 if no cross in the last `lookback` days."""
    diff = (a - b).dropna()
    if len(diff) < 2:
        return 0
    sign = np.sign(diff.iloc[-(lookback + 1):].to_numpy())
    for i in range(len(sign) - 1, 0, -1):
        if sign[i] != 0 and sign[i - 1] != 0 and sign[i] != sign[i - 1]:
            return int(sign[i])
    return 0


# ---------- small helpers ----------
def _last(s: pd.Series) -> Optional[float]:
    v = s.iloc[-1] if len(s) else np.nan
    return None if v is None or not math.isfinite(v) else float(v)


def _r(x, d=4):
    return None if x is None or not math.isfinite(x) else round(float(x), d)


def _list(s: pd.Series, d=4) -> list:
    return [None if not math.isfinite(v) else round(float(v), d) for v in s.to_numpy(dtype=float)]


def _pct(x, d=1):
    return "n/a" if x is None else f"{x * 100:+.{d}f}%"


def _num(x, d=2):
    return "n/a" if x is None else f"{x:,.{d}f}"


def _ret(close: pd.Series, k: int) -> Optional[float]:
    return float(close.iloc[-1] / close.iloc[-1 - k] - 1) if len(close) > k else None


# ---------- 2. trend, range and risk numbers ----------
def trend_stats(df: pd.DataFrame, close: pd.Series, window_rows: int) -> dict:
    year = df.tail(TRADING_DAYS)
    hi = float(year["High"].max()) if "High" in year else float(year["Close"].max())
    lo = float(year["Low"].min()) if "Low" in year else float(year["Close"].min())
    price = float(close.iloc[-1])
    shown = close.tail(window_rows)
    drawdown = float((shown / shown.cummax() - 1).min())
    return {
        "returns": {k: _r(_ret(close, n)) for k, n in HORIZONS.items()},
        "high_52w": _r(hi, 2), "low_52w": _r(lo, 2),
        "pct_from_high": _r(price / hi - 1), "pct_from_low": _r(price / lo - 1),
        "range_position": _r((price - lo) / (hi - lo)) if hi > lo else None,
        "max_drawdown": _r(drawdown),
        "window_days": int(len(shown)),
    }


# ---------- 3. votes, verdict and predefined conditions ----------
def _vote(id_, label, bull: Optional[bool], neutral=False, detail=""):
    if bull is None:
        return {"id": id_, "label": label, "signal": "unavailable", "detail": detail or "Not enough history."}
    return {"id": id_, "label": label, "signal": "neutral" if neutral else "bullish" if bull else "bearish", "detail": detail}


def build_votes(ind: dict) -> list[dict]:
    price = ind["price"]
    votes = []
    for n in (50, 200):
        m = ind[f"sma{n}"]
        votes.append(_vote(f"price_vs_sma{n}", f"Price vs SMA{n}", None if m is None else price > m,
                           detail="" if m is None else f"Price {_num(price)} is {'above' if price > m else 'below'} SMA{n} ({_num(m)})."))
    a, b = ind["sma50"], ind["sma200"]
    votes.append(_vote("sma50_vs_sma200", "SMA50 vs SMA200", None if a is None or b is None else a > b,
                       detail="" if a is None or b is None else f"SMA50 is {'above' if a > b else 'below'} SMA200: the medium-term average is {'above' if a > b else 'below'} the long-term one."))
    e1, e2 = ind["ema12"], ind["ema26"]
    votes.append(_vote("ema12_vs_ema26", "EMA12 vs EMA26", None if e1 is None or e2 is None else e1 > e2,
                       detail="" if e1 is None or e2 is None else f"EMA12 is {'above' if e1 > e2 else 'below'} EMA26: short-term momentum is {'rising' if e1 > e2 else 'falling'}."))
    m, s = ind["macd"], ind["macd_signal"]
    votes.append(_vote("macd_vs_signal", "MACD vs signal line", None if m is None or s is None else m > s,
                       detail="" if m is None or s is None else f"MACD ({_num(m, 3)}) is {'above' if m > s else 'below'} its signal line ({_num(s, 3)})."))
    r = ind["rsi"]
    if r is None:
        votes.append(_vote("rsi_momentum", "RSI momentum", None))
    else:
        zone = "above 55 (bullish momentum)" if r > RSI_BULL else "below 45 (bearish momentum)" if r < RSI_BEAR else "between 45 and 55 (no clear momentum)"
        votes.append(_vote("rsi_momentum", "RSI momentum", r > RSI_BULL, neutral=RSI_BEAR <= r <= RSI_BULL,
                           detail=f"RSI is {r:.1f}, {zone}."))
    return votes


def verdict_from_votes(votes: list[dict]) -> dict:
    avail = [v for v in votes if v["signal"] != "unavailable"]
    bull = sum(v["signal"] == "bullish" for v in avail)
    bear = sum(v["signal"] == "bearish" for v in avail)
    neu = len(avail) - bull - bear
    if len(avail) < 4:
        key = "insufficient"
    else:
        net = (bull - bear) / len(avail)
        key = "upward" if net >= 0.5 else "downward" if net <= -0.5 else "mixed"
    label = {"upward": "Upward trend", "downward": "Downward trend", "mixed": "Mixed signals",
             "insufficient": "Not enough data"}[key]
    return {"verdict": key, "label": label, "bullish": bull, "bearish": bear, "neutral": neu,
            "available": len(avail), "total": len(votes), "score": bull - bear}


def build_conditions(ind: dict, series: dict, trend: dict) -> list[dict]:
    """A fixed list of technical conditions. Each one is either active or not."""
    c = []

    def add(id_, label, signal, active, detail):
        c.append({"id": id_, "label": label, "signal": signal, "active": bool(active), "detail": detail})

    price, s20, s50, s200 = ind["price"], ind["sma20"], ind["sma50"], ind["sma200"]
    have_stack = None not in (s20, s50, s200)
    add("bullish_alignment", "Bullish alignment: price > SMA20 > SMA50 > SMA200", "bullish",
        have_stack and price > s20 > s50 > s200, "All three averages are stacked below the price in rising order.")
    add("bearish_alignment", "Bearish alignment: price < SMA20 < SMA50 < SMA200", "bearish",
        have_stack and price < s20 < s50 < s200, "All three averages are stacked above the price in falling order.")
    gx = last_cross(series["sma50"], series["sma200"], CROSS_LOOKBACK)
    add("golden_cross", f"Golden cross: SMA50 crossed above SMA200 in the last {CROSS_LOOKBACK} days", "bullish", gx == 1,
        "A medium-term average moving above the long-term one is often read as a trend turning up.")
    add("death_cross", f"Death cross: SMA50 crossed below SMA200 in the last {CROSS_LOOKBACK} days", "bearish", gx == -1,
        "A medium-term average moving below the long-term one is often read as a trend turning down.")
    mx = last_cross(series["macd"], series["macd_signal"], MACD_CROSS_LOOKBACK)
    add("macd_bullish_cross", f"MACD crossed above its signal line in the last {MACD_CROSS_LOOKBACK} days", "bullish", mx == 1,
        "Momentum has turned up recently.")
    add("macd_bearish_cross", f"MACD crossed below its signal line in the last {MACD_CROSS_LOOKBACK} days", "bearish", mx == -1,
        "Momentum has turned down recently.")
    r = ind["rsi"]
    add("rsi_overbought", f"RSI overbought (at or above {RSI_OVERBOUGHT:.0f})", "caution", r is not None and r >= RSI_OVERBOUGHT,
        "The recent rise has been strong and fast. Pullbacks are common, but a trend can stay overbought for a long time.")
    add("rsi_oversold", f"RSI oversold (at or below {RSI_OVERSOLD:.0f})", "caution", r is not None and r <= RSI_OVERSOLD,
        "The recent fall has been strong and fast. Rebounds are common, but a trend can stay oversold for a long time.")
    pct = ind.get("vol_percentile")
    add("volatility_elevated", "Volatility is high compared with the past year", "caution",
        pct is not None and pct >= VOL_HIGH_PCT, "Prices are moving more than usual for this stock, so risk is higher.")
    add("volatility_low", "Volatility is low compared with the past year", "neutral",
        pct is not None and pct <= VOL_LOW_PCT, "Prices are calmer than usual for this stock.")
    ph, pl = trend["pct_from_high"], trend["pct_from_low"]
    add("near_52w_high", f"Price within {NEAR_HIGH * 100:.0f}% of the 52-week high", "bullish", ph is not None and ph >= -NEAR_HIGH,
        "The stock is trading near its highest level of the past year.")
    add("near_52w_low", f"Price within {NEAR_LOW * 100:.0f}% of the 52-week low", "bearish", pl is not None and pl <= NEAR_LOW,
        "The stock is trading near its lowest level of the past year.")
    return c


# ---------- 4. written explanation ----------
def build_text(ticker, ind, trend, votes, verdict, conditions, cur) -> dict:
    v = verdict
    if v["verdict"] == "insufficient":
        return {"summary": f"There is not enough price history to judge the trend of {ticker}. "
                           f"Only {v['available']} of {v['total']} indicators could be calculated.",
                "points": []}
    lead = {"upward": "most of the selected indicators point up",
            "downward": "most of the selected indicators point down",
            "mixed": "the selected indicators disagree with each other"}[v["verdict"]]
    context = ""
    y1 = trend["returns"]["1y"]
    if v["verdict"] == "upward" and y1 is not None and y1 < 0:
        context = (f" Note: the price is still {abs(y1) * 100:.1f}% lower than a year ago, so this reading "
                   "reflects the recent recovery, not the full year.")
    elif v["verdict"] == "downward" and y1 is not None and y1 > 0:
        context = (f" Note: the price is still {y1 * 100:.1f}% higher than a year ago, so this reading "
                   "reflects the recent decline, not the full year.")
    summary = (f"{ticker} shows {v['label'].lower()}: {lead} ({v['bullish']} bullish, {v['bearish']} bearish, "
               f"{v['neutral']} neutral out of {v['available']}).{context} {DISCLAIMER}")
    pts = []
    r = trend["returns"]
    parts = [f"{k.upper()} {_pct(r[k])}" for k in ("1m", "3m", "6m", "1y") if r[k] is not None]
    if parts:
        pts.append("Price change: " + ", ".join(parts) + ".")
    if trend["pct_from_high"] is not None:
        pts.append(f"The price is {_pct(trend['pct_from_high'])} from its 52-week high and {_pct(trend['pct_from_low'])} "
                   f"from its 52-week low (range {_num(trend['low_52w'])} to {_num(trend['high_52w'])} {cur or ''}).".replace("  ", " "))
    if trend["max_drawdown"] is not None:
        pts.append(f"The largest fall from a peak in the period shown was {_pct(trend['max_drawdown'])}.")
    if ind["hv20"] is not None:
        extra = ""
        if ind.get("vol_percentile") is not None:
            extra = f", higher than {ind['vol_percentile'] * 100:.0f}% of days in the past year"
        pts.append(f"Volatility (20-day, annualised) is {ind['hv20'] * 100:.1f}%"
                   + (f" and 60-day is {ind['hv60'] * 100:.1f}%" if ind["hv60"] is not None else "") + extra + ".")
    pts += [x["detail"] for x in votes if x["signal"] != "unavailable" and x["detail"]]
    active = [c for c in conditions if c["active"]]
    if active:
        pts.append("Conditions detected: " + "; ".join(c["label"] for c in active) + ".")
    return {"summary": summary, "points": pts}


# ---------- 5. the report (pure, no network) ----------
def build_report(ticker, market, df: pd.DataFrame, profile: dict, period: str = "1y") -> dict:
    if period not in WINDOWS:
        raise md.DataUnavailable(f"Unsupported period '{period}'. Use one of: {', '.join(WINDOWS)}.")
    df = df.dropna(subset=["Close"]).copy()
    if len(df) < MIN_ROWS:
        raise md.DataUnavailable(f"Only {len(df)} days of price history for '{ticker}'. At least {MIN_ROWS} are needed.")
    close = df["Close"].astype(float)

    series = {f"sma{n}": sma(close, n) for n in SMA_WINDOWS}
    series.update({f"ema{n}": ema(close, n) for n in EMA_WINDOWS})
    series["rsi"] = rsi(close)
    series["macd"], series["macd_signal"], series["macd_hist"] = macd(close)
    series["hv20"] = historical_volatility(close, VOL_SHORT)
    series["hv60"] = historical_volatility(close, VOL_LONG)

    hv_year = series["hv20"].dropna().tail(TRADING_DAYS)
    hv_now = _last(series["hv20"])
    ind = {"price": float(close.iloc[-1]), **{k: _last(series[k]) for k in
           ("sma20", "sma50", "sma200", "ema12", "ema26", "rsi", "macd", "macd_signal", "macd_hist", "hv20", "hv60")},
           "vol_percentile": _r(float((hv_year <= hv_now).mean())) if hv_now is not None and len(hv_year) >= 60 else None}

    window = WINDOWS[period] or len(df)
    trend = trend_stats(df, close, window)
    votes = build_votes(ind)
    verdict = verdict_from_votes(votes)
    conditions = build_conditions(ind, series, trend)
    cur = profile.get("currency")
    text = build_text(ticker, ind, trend, votes, verdict, conditions, cur)

    show = slice(-window, None)
    dates = [d.strftime("%Y-%m-%d") for d in df.index[show]]
    chart = {"dates": dates, "close": _list(close.iloc[show], 4),
             **{k: _list(v.iloc[show], 4 if not k.startswith("hv") else 5) for k, v in series.items()}}
    chart["hv20"] = [None if x is None else round(x * 100, 2) for x in chart["hv20"]]
    chart["hv60"] = [None if x is None else round(x * 100, 2) for x in chart["hv60"]]

    notes = []
    if len(close) < 200:
        notes.append(f"Only {len(close)} trading days are available, so SMA200 and the SMA50/SMA200 cross could not be calculated.")
    elif len(close) < 250:
        notes.append("Less than a year of history is available, so the 52-week range uses what exists.")
    warmup = {"SMA50": 50, "MACD": MACD_SLOW + MACD_SIGNAL - 1, "RSI": RSI_WINDOW + 1}
    notes += [f"{k} needs {n} days of history and could not be calculated." for k, n in warmup.items() if len(close) < n]

    return {
        "agent": "technical", "ticker": ticker, "market": market,
        "company_name": profile.get("company_name"), "currency": cur, "period": period,
        "as_of": dates[-1], "price": _r(ind["price"], 4), "rows_used": int(len(df)),
        "assessment": {**verdict, **text, "votes": votes},
        "trend": trend,
        "indicators": {k: (_r(v, 6) if v is not None else None) for k, v in ind.items() if k != "price"},
        "conditions": conditions,
        "series": chart,
        "settings": {"sma": list(SMA_WINDOWS), "ema": list(EMA_WINDOWS), "rsi": RSI_WINDOW,
                     "macd": [MACD_FAST, MACD_SLOW, MACD_SIGNAL], "volatility_days": [VOL_SHORT, VOL_LONG],
                     "trading_days_per_year": TRADING_DAYS},
        "data_notes": notes,
        "limitations": [
            DISCLAIMER,
            "Indicators use daily closing prices. Prices are split-adjusted but not adjusted for dividends.",
            "Settings are the common textbook values (SMA 20/50/200, EMA 12/26, RSI 14, MACD 12/26/9). Other settings can give different signals.",
            "The trend verdict counts six indicators equally. It is a simple summary, not a forecast.",
        ],
        "disclaimer": DISCLAIMER,
        "meta": {"provider": md.PROVIDER, "retrieved_at": datetime.now(timezone.utc).isoformat(),
                 "first_date": df.index[0].strftime("%Y-%m-%d"),
                 "content_hash": md.sha256_of({"dates": dates[-60:], "close": chart["close"][-60:]})},
    }


# ---------- 6. entry point (uses the market data service) ----------
def analyze(ticker: str, market: str, period: str = "1y") -> dict:
    """Fetches up to 5 years of daily prices so that long averages are valid, then shows the chosen period."""
    last_error: Optional[Exception] = None
    history = None
    for fetch_period in ("5y", "1y", "6mo"):         # new listings may not pass the 5-year validation
        try:
            history = md.get_history(ticker, fetch_period)
            break
        except md.DataUnavailable as e:
            last_error = e
    if history is None:
        raise last_error  # type: ignore[misc]
    try:
        profile = md.get_profile(ticker)["profile"]
    except md.MarketDataError:
        profile = {}
    report = build_report(ticker, market, history.df, profile, period)
    report["meta"]["source_url"] = history.meta.get("source_url")
    return report
