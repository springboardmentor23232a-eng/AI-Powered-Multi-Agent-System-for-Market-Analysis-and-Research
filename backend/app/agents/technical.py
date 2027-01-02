import pandas as pd

from ..analysis import indicators as ind
from ..services import market_data as md
from .schemas import AgentResult, Finding, Request, make_source, num, pct


def _list(s: pd.Series):
    return [None if pd.isna(v) else round(float(v), 4) for v in s]


def run(req: Request) -> AgentResult:
    symbol = md.to_symbol(req.ticker, req.market)
    df, issues, meta = md.price_history(symbol, req.period)
    if len(df) < 35:
        return AgentResult(agent="technical", status="unavailable",
                           limitations=issues + [f"Only {len(df)} rows; at least 35 are needed"])
    c = df["Close"]
    line, sig, hist = ind.macd(c)
    series = {"sma20": ind.sma(c, 20), "sma50": ind.sma(c, 50), "sma200": ind.sma(c, 200), "ema20": ind.ema(c, 20),
              "rsi": ind.rsi(c), "macd": line, "macd_signal": sig, "macd_hist": hist}
    last = {k: (None if pd.isna(v.iloc[-1]) else float(v.iloc[-1])) for k, v in series.items()}
    price = float(c.iloc[-1])
    conditions, score, total = [], 0, 0

    def check(ok, yes, no):
        nonlocal score, total
        total += 1
        score += 1 if ok else -1
        conditions.append(yes if ok else no)

    if last["sma50"] is not None:
        check(price > last["sma50"], "Close is above SMA50", "Close is below SMA50")
    if last["sma200"] is not None:
        check(last["sma50"] > last["sma200"], "SMA50 is above SMA200", "SMA50 is below SMA200")
    check(last["macd"] > last["macd_signal"], "MACD is above its signal line", "MACD is below its signal line")
    if last["rsi"] is not None and last["rsi"] > 70:
        conditions.append("RSI above 70 (overbought zone)")
    elif last["rsi"] is not None and last["rsi"] < 30:
        conditions.append("RSI below 30 (oversold zone)")
    signal = "positive" if score == total else "negative" if score == -total else "mixed"
    trend = {"positive": "upward", "negative": "downward", "mixed": "mixed"}[signal]
    vol, change = ind.annual_volatility(c), price / float(c.iloc[0]) - 1
    asof = df.index[-1].strftime("%Y-%m-%d")
    findings = [Finding(claim=t, kind=k, source_ids=["P1"]) for t, k in [
        (f"Close on {asof} was {num(price)}.", "fact"),
        (f"Price change over {req.period}: {pct(change)}.", "calculated"),
        (f"SMA50 {num(last['sma50'])}, SMA200 {num(last['sma200'])}, EMA20 {num(last['ema20'])}.", "calculated"),
        (f"RSI(14) {num(last['rsi'])}, MACD {num(last['macd'])}, signal {num(last['macd_signal'])}.", "calculated"),
        (f"Annualised historical volatility {pct(vol)}.", "calculated"),
        (f"Indicators show a {trend} picture: {'; '.join(conditions)}.", "interpretation"),
    ]]
    data = {"as_of": asof, "price": price, "volatility": vol, "max_drawdown": ind.max_drawdown(c), "latest": last,
            "conditions": conditions, "trend": trend,
            "series": {"date": [d.strftime("%Y-%m-%d") for d in df.index],
                       "open": _list(df["Open"]), "high": _list(df["High"]), "low": _list(df["Low"]),
                       "close": _list(c), **{k: _list(v) for k, v in series.items()}}}
    src = make_source("P1", "price_history", f"{symbol} price history ({meta['source']})", meta["url"],
                      meta["retrieved_at"], asof)
    return AgentResult(agent="technical", status="completed", signal=signal, data=data, findings=findings, sources=[src],
                       limitations=issues + ["Technical indicators describe past prices; they do not predict future prices"])
