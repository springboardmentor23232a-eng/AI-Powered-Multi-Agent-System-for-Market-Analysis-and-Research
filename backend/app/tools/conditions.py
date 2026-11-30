"""Deterministic technical conditions catalog (M4-6). Pure functions, no I/O."""
from app.tools.indicators import ema, macd, rsi, sma

CONDITIONS_CATALOG = [
    ("price_above_sma20", "Price above SMA 20", 20, "upward"),
    ("price_above_sma50", "Price above SMA 50", 50, "upward"),
    ("price_above_sma200", "Price above SMA 200", 200, "upward"),
    ("price_above_ema20", "Price above EMA 20", 20, "upward"),
    ("price_above_ema50", "Price above EMA 50", 50, "upward"),
    ("sma50_above_sma200", "SMA 50 above SMA 200 (golden/death cross)", 200, "upward"),
    ("ema20_above_sma50", "EMA 20 above SMA 50", 50, "upward"),
    ("rsi_overbought", "RSI above 70 (overbought)", 15, "neutral"),
    ("rsi_oversold", "RSI below 30 (oversold)", 15, "neutral"),
    ("macd_above_signal", "MACD line above signal line", 34, "upward"),
    ("macd_histogram_positive", "MACD histogram positive", 34, "upward"),
    ("new_52w_high_5d", "New 52-week high in last 5 sessions", 6, "upward"),
]


def _last_crossover_date(a_series, b_series, dates: list[str] | None) -> str | None:
    if not dates or len(dates) != len(a_series):
        return None
    last_cross = None
    for i in range(1, len(a_series)):
        a0, b0 = a_series.iloc[i - 1], b_series.iloc[i - 1]
        a1, b1 = a_series.iloc[i], b_series.iloc[i]
        if any(v != v for v in (a0, b0, a1, b1)):
            continue
        if (a0 <= b0 and a1 > b1) or (a0 >= b0 and a1 < b1):
            last_cross = dates[i]
    return last_cross


def condition_check(condition_id: str, values: list[float], dates: list[str] | None = None) -> dict:
    """Evaluate a single deterministic technical condition returning status ('true'|'false'|'unavailable')."""
    if not values:
        return {"id": condition_id, "status": "unavailable", "detail": "no price data"}
    close = float(values[-1])

    if condition_id == "price_above_sma20":
        s = sma(values, 20).iloc[-1]
        return {"id": condition_id, "status": "unavailable" if s != s else ("true" if close > float(s) else "false")}
    if condition_id == "price_above_sma50":
        s = sma(values, 50).iloc[-1]
        return {"id": condition_id, "status": "unavailable" if s != s else ("true" if close > float(s) else "false")}
    if condition_id == "price_above_sma200":
        s = sma(values, 200).iloc[-1]
        return {"id": condition_id, "status": "unavailable" if s != s else ("true" if close > float(s) else "false")}
    if condition_id == "price_above_ema20":
        e = ema(values, 20).iloc[-1]
        return {"id": condition_id, "status": "unavailable" if e != e else ("true" if close > float(e) else "false")}
    if condition_id == "price_above_ema50":
        e = ema(values, 50).iloc[-1]
        return {"id": condition_id, "status": "unavailable" if e != e else ("true" if close > float(e) else "false")}
    if condition_id == "sma50_above_sma200":
        s50, s200 = sma(values, 50), sma(values, 200)
        v50, v200 = s50.iloc[-1], s200.iloc[-1]
        if v50 != v50 or v200 != v200:
            return {"id": condition_id, "status": "unavailable"}
        return {
            "id": condition_id,
            "status": "true" if float(v50) > float(v200) else "false",
            "crossover_date": _last_crossover_date(s50, s200, dates),
        }
    if condition_id == "ema20_above_sma50":
        e20, s50 = ema(values, 20).iloc[-1], sma(values, 50).iloc[-1]
        if e20 != e20 or s50 != s50:
            return {"id": condition_id, "status": "unavailable"}
        return {"id": condition_id, "status": "true" if float(e20) > float(s50) else "false"}
    if condition_id == "rsi_overbought":
        r = rsi(values, 14).iloc[-1]
        return {"id": condition_id, "status": "unavailable" if r != r else ("true" if float(r) > 70.0 else "false")}
    if condition_id == "rsi_oversold":
        r = rsi(values, 14).iloc[-1]
        return {"id": condition_id, "status": "unavailable" if r != r else ("true" if float(r) < 30.0 else "false")}
    if condition_id == "macd_above_signal":
        m = macd(values)
        ml, sl = m["macd"].iloc[-1], m["signal"].iloc[-1]
        if ml != ml or sl != sl:
            return {"id": condition_id, "status": "unavailable"}
        return {
            "id": condition_id,
            "status": "true" if float(ml) > float(sl) else "false",
            "crossover_date": _last_crossover_date(m["macd"], m["signal"], dates),
        }
    if condition_id == "macd_histogram_positive":
        h = macd(values)["histogram"].iloc[-1]
        return {"id": condition_id, "status": "unavailable" if h != h else ("true" if float(h) > 0.0 else "false")}
    if condition_id == "new_52w_high_5d":
        if len(values) < 6:
            return {"id": condition_id, "status": "unavailable"}
        window = values[-252:]
        hi = max(window)
        recent_hi = max(window[-5:])
        return {"id": condition_id, "status": "true" if recent_hi >= hi else "false"}
    raise KeyError(f"Unknown condition_id: {condition_id}")

