import csv
from datetime import date, datetime, timezone
from math import sqrt

import numpy as np
import pandas as pd
from sklearn.linear_model import LinearRegression

from .fundamentals import DATA_DIR, number

PRICE_SOURCE = "prices.csv"
PRICE_FIELDS = ("open", "high", "low", "close", "volume")
WINDOWS = {"1 Month": 21, "3 Months": 63, "6 Months": 126, "1 Year": 252, "5 Years": 1260}


def price_history(ticker, through=None, period="1 Year"):
    path = DATA_DIR / PRICE_SOURCE
    data = {"status": "missing", "bars": [], "discarded": 0, "source": PRICE_SOURCE}
    if not path.is_file():
        return data
    bars = {}
    with path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if not {"ticker", "date", *PRICE_FIELDS}.issubset(reader.fieldnames or []):
            return {**data, "status": "invalid"}
        for row in reader:
            if (row.get("ticker") or "").strip().upper() != ticker:
                continue
            try:
                day = date.fromisoformat(row.get("date") or "")
            except ValueError:
                data["discarded"] += 1
                continue
            if through and day > through:
                continue
            values = {key: number(row.get(key)) for key in PRICE_FIELDS}
            o, h, l, c, v = values.values()
            if (any(value is None or value <= 0 for value in (o, h, l, c)) or v is None or v < 0
                    or h < max(o, l, c) or l > min(o, c) or day in bars):
                data["discarded"] += 1
                continue
            bars[day] = {"date": day.isoformat(), **values}
    data["bars"] = [bars[day] for day in sorted(bars)[-WINDOWS[period]:]]
    data["status"] = "ready" if bars else "empty"
    data["retrieved_at"] = datetime.now(timezone.utc).isoformat()
    return data


def technical_metrics(bars):
    if not bars:
        return {}
    close = pd.Series([bar["close"] for bar in bars])
    gains = close.diff().dropna().clip(lower=0)
    losses = -close.diff().dropna().clip(upper=0)
    rsi = None
    if len(gains) >= 14:
        avg_gain, avg_loss = gains.iloc[:14].mean(), losses.iloc[:14].mean()
        for gain, loss in zip(gains.iloc[14:], losses.iloc[14:]):
            avg_gain = (13 * avg_gain + gain) / 14
            avg_loss = (13 * avg_loss + loss) / 14
        rsi = 100 - 100 / (1 + avg_gain / avg_loss) if avg_loss else (100 if avg_gain else 50)

    metrics = {
        "latest_close": float(close.iloc[-1]),
        "return_pct": (float(close.iloc[-1] / close.iloc[0]) - 1) * 100 if len(close) > 1 else None,
        "sma20": number(close.tail(20).mean()) if len(close) >= 20 else None,
        "sma50": number(close.tail(50).mean()) if len(close) >= 50 else None,
        "rsi14": number(rsi),
        "volatility_pct": number(close.pct_change().std() * sqrt(252) * 100) if len(close) > 2 else None,
        "max_drawdown_pct": number((close / close.cummax() - 1).min() * 100) if len(close) > 1 else None,
        "target_5d": None, "trend_r2": None,
    }
    if len(close) >= 5:
        sessions = np.arange(len(close)).reshape(-1, 1)
        model = LinearRegression().fit(sessions, close)
        metrics["target_5d"] = number(model.predict([[len(close) + 4]])[0])
        metrics["trend_r2"] = number(model.score(sessions, close))
    return metrics
