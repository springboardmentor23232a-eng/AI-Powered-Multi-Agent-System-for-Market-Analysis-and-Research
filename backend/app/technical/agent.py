"""Technical analysis agent: reads historical prices, computes indicators, explains them in plain language."""
import numpy as np
import pandas as pd

from .indicators import add_indicators
from . import model

DISCLAIMER = ("Technical indicators describe historical market conditions and should not be treated as guaranteed predictions. "
              "This is not investment advice.")
MIN_BARS = 60
PERIOD_BARS = {"1M": 21, "3M": 63, "6M": 126, "1Y": 252, "5Y": 1260}


def _r(v, n=4):
    return None if v is None or pd.isna(v) else round(float(v), n)


def _recent_cross(a: pd.Series, b: pd.Series, look=10):
    """'up' or 'down' if series a crossed b within the last `look` bars."""
    d = (a - b).dropna().tail(look + 1)
    if len(d) < 2:
        return None
    s = np.sign(d.values)
    for i in range(len(s) - 1, 0, -1):
        if s[i] != s[i - 1] and s[i] != 0:
            return "up" if s[i] > 0 else "down"
    return None


def conditions(d: pd.DataFrame) -> list[dict]:
    """Predefined technical conditions evaluated on the latest bar."""
    x, out = d.iloc[-1], []
    add = lambda name, tone, text: out.append({"name": name, "tone": tone, "text": text})  # noqa: E731
    c = x["close"]
    for n in (50, 200):
        v = x[f"sma{n}"]
        if not pd.isna(v):
            above = c > v
            add(f"Price vs {n}-day SMA", "positive" if above else "caution",
                f"The close ({c:,.2f}) is {abs(c / v - 1) * 100:.1f}% {'above' if above else 'below'} the {n}-day simple moving average ({v:,.2f}).")
    cross = _recent_cross(d["sma50"], d["sma200"], 20)
    if cross:
        add("50/200-day SMA cross", "positive" if cross == "up" else "caution",
            "The 50-day average crossed above the 200-day average in the last 20 sessions (a 'golden cross')." if cross == "up"
            else "The 50-day average crossed below the 200-day average in the last 20 sessions (a 'death cross').")
    elif not pd.isna(x["sma200"]):
        up = x["sma50"] > x["sma200"]
        add("50/200-day SMA position", "positive" if up else "caution", f"The 50-day average is {'above' if up else 'below'} the 200-day average, with no recent crossover.")
    e = _recent_cross(d["ema12"], d["ema26"], 10)
    if e:
        add("EMA crossover", "positive" if e == "up" else "caution", f"The 12-day EMA crossed {'above' if e == 'up' else 'below'} the 26-day EMA in the last 10 sessions.")
    r = x["rsi14"]
    if not pd.isna(r):
        if r >= 70: add("RSI", "caution", f"RSI is {r:.0f}, above 70, which is conventionally read as overbought.")
        elif r <= 30: add("RSI", "caution", f"RSI is {r:.0f}, below 30, which is conventionally read as oversold.")
        else: add("RSI", "neutral", f"RSI is {r:.0f}, inside the neutral 30 to 70 range.")
    m = _recent_cross(d["macd"], d["macd_signal"], 5)
    if not pd.isna(x["macd"]):
        if m: add("MACD", "positive" if m == "up" else "caution", f"The MACD line crossed {'above' if m == 'up' else 'below'} its signal line in the last 5 sessions.")
        else:
            up = x["macd"] > x["macd_signal"]
            add("MACD", "positive" if up else "caution", f"MACD is {'above' if up else 'below'} its signal line (histogram {x['macd_hist']:+.2f}), no fresh crossover.")
    if not pd.isna(x["bb_up"]):
        if c > x["bb_up"]: add("Bollinger bands", "caution", "The close is above the upper Bollinger band, a stretched move that often pauses.")
        elif c < x["bb_low"]: add("Bollinger bands", "caution", "The close is below the lower Bollinger band, a stretched move that often pauses.")
        else: add("Bollinger bands", "neutral", "The close is inside its Bollinger bands.")
    hi, lo = d["close"].tail(252).max(), d["close"].tail(252).min()
    if c >= hi * 0.98: add("52-week range", "positive", "The price is within 2% of its 52-week high.")
    elif c <= lo * 1.02: add("52-week range", "caution", "The price is within 2% of its 52-week low.")
    vr = x["volume"] / d["volume"].tail(20).mean() if d["volume"].tail(20).mean() else None
    if vr and vr >= 1.8: add("Volume", "neutral", f"Volume is {vr:.1f} times its 20-day average, so the latest move carries more weight.")
    return out


def trend(conds: list[dict]) -> tuple[str, int]:
    tone = {"positive": 1, "caution": -1, "neutral": 0}
    keys = ("Price vs 50-day SMA", "Price vs 200-day SMA", "50/200-day SMA cross", "50/200-day SMA position", "EMA crossover", "MACD")
    score = sum(tone[c["tone"]] for c in conds if c["name"] in keys)
    return ("Upward trend" if score >= 3 else "Downward trend" if score <= -3 else "Mixed signals"), score


def chart_data(d: pd.DataFrame, bars: int) -> dict:
    t = d.tail(bars)
    cols = ["close", "sma20", "sma50", "sma200", "ema12", "ema26", "bb_up", "bb_low", "rsi14", "macd", "macd_signal", "macd_hist", "volume", "vol_ann20"]
    out = {"dates": [str(x)[:10] for x in t["date"]]}
    for c in cols:
        out[c] = [_r(v, 4) if c != "volume" else (None if pd.isna(v) else int(v)) for v in t[c]]
    return out


def analyze(prices: pd.DataFrame, profile: dict | None, ticker: str, market: str, period: str) -> dict:
    """prices: date, open, high, low, close, volume, oldest first (cleaned)."""
    p = prices.sort_values("date").reset_index(drop=True)
    if len(p) < MIN_BARS:
        raise ValueError(f"Only {len(p)} days of prices are available; technical analysis needs at least {MIN_BARS}.")
    d = add_indicators(p)
    d["date"] = pd.to_datetime(p["date"])
    x, conds = d.iloc[-1], conditions(d)
    verdict, score = trend(conds)
    ret = lambda n: None if len(d) <= n else float(d["close"].iloc[-1] / d["close"].iloc[-1 - n] - 1)  # noqa: E731
    bars = min(PERIOD_BARS.get(period, 252), len(d))
    first = d["close"].iloc[-bars]
    latest = {"close": _r(x["close"], 2), "sma20": _r(x["sma20"], 2), "sma50": _r(x["sma50"], 2), "sma200": _r(x["sma200"], 2),
              "ema12": _r(x["ema12"], 2), "ema26": _r(x["ema26"], 2), "rsi14": _r(x["rsi14"], 1), "macd": _r(x["macd"], 3),
              "macd_signal": _r(x["macd_signal"], 3), "macd_hist": _r(x["macd_hist"], 3), "atr14": _r(x["atr14"], 2),
              "vol_ann20": _r(x["vol_ann20"], 4), "ret_1m": _r(ret(21)), "ret_3m": _r(ret(63)), "ret_1y": _r(ret(252)),
              "high_52w": _r(d["close"].tail(252).max(), 2), "low_52w": _r(d["close"].tail(252).min(), 2)}
    vol = x["vol_ann20"]
    sections = {
        "Trend": [f"{verdict}: {sum(c['tone'] == 'positive' for c in conds)} indicators lean positive and {sum(c['tone'] == 'caution' for c in conds)} lean cautious. "
                  f"Over the selected period the price moved {(x['close'] / first - 1) * 100:+.1f}%, from {first:,.2f} to {x['close']:,.2f}."]
                 + [c["text"] for c in conds if c["name"].startswith(("Price vs", "50/200", "EMA"))],
        "Momentum": [c["text"] for c in conds if c["name"] in ("RSI", "MACD", "Bollinger bands", "52-week range")],
        "Volatility": [f"Annualised volatility over the last 20 sessions is {vol * 100:.0f}%, and the average true range is {x['atr14']:,.2f} per day ({x['atr14'] / x['close'] * 100:.1f}% of the price)."
                       if not pd.isna(vol) else "Not enough history to measure volatility."],
    }
    return {"ticker": ticker, "market": market, "company": (profile or {}).get("name") or ticker, "currency": (profile or {}).get("currency", "USD"),
            "sector": (profile or {}).get("sector"), "as_of": str(d["date"].iloc[-1].date()), "bars_total": int(len(d)), "period": period,
            "verdict": verdict, "score": score, "latest": latest, "conditions": conds, "sections": sections,
            "chart": chart_data(d, bars), "disclaimer": DISCLAIMER}


def with_model(result: dict, prices: pd.DataFrame) -> dict:
    try:
        result["ml"] = model.predict(prices.sort_values("date").reset_index(drop=True))
    except Exception as e:  # analysis must still work without the models
        result["ml"] = {"available": False, "reason": f"The models could not be applied: {e}"}
    return result
