"""Technical indicators. Pure pandas, validated against loop references in tests."""
import numpy as np
import pandas as pd


def sma(s: pd.Series, n: int) -> pd.Series:
    return s.rolling(n).mean()


def ema(s: pd.Series, n: int) -> pd.Series:
    return s.ewm(span=n, adjust=False).mean()


def rsi(s: pd.Series, n: int = 14) -> pd.Series:
    """Wilder's RSI: first average is a simple mean, then Wilder smoothing."""
    out = pd.Series(np.nan, index=s.index)
    if len(s) <= n:
        return out
    d = s.diff()
    gain, loss = d.clip(lower=0).to_numpy(), (-d).clip(lower=0).to_numpy()
    g, l = gain[1:n + 1].mean(), loss[1:n + 1].mean()
    for i in range(n, len(s)):
        if i > n:
            g, l = (g * (n - 1) + gain[i]) / n, (l * (n - 1) + loss[i]) / n
        out.iloc[i] = 50.0 if g == l == 0 else 100.0 if l == 0 else 100 - 100 / (1 + g / l)
    return out


def macd(s: pd.Series, fast=12, slow=26, signal=9):
    line = ema(s, fast) - ema(s, slow)
    sig = ema(line, signal)
    return line, sig, line - sig


def annual_volatility(close: pd.Series) -> float:
    return float(np.log(close / close.shift()).dropna().std(ddof=1) * np.sqrt(252))


def max_drawdown(close: pd.Series) -> float:
    return float((close / close.cummax() - 1).min())
