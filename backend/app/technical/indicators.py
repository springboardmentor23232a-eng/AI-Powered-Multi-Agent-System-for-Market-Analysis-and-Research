"""Technical indicators computed from daily OHLCV. Shared by the agent, the charts and model training."""
import numpy as np
import pandas as pd


def sma(s, n): return s.rolling(n, min_periods=n).mean()
def ema(s, n): return s.ewm(span=n, adjust=False, min_periods=n).mean()


def rsi(close, n=14):
    d = close.diff()
    up, dn = d.clip(lower=0).ewm(alpha=1 / n, adjust=False, min_periods=n).mean(), (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False, min_periods=n).mean()
    out = 100 - 100 / (1 + up / dn.replace(0, np.nan))
    out[(dn == 0) & (up > 0)] = 100.0   # only gains in the window
    out[(dn == 0) & (up == 0)] = 50.0   # flat prices
    return out


def macd(close, fast=12, slow=26, sig=9):
    line = ema(close, fast) - ema(close, slow)
    signal = line.ewm(span=sig, adjust=False, min_periods=sig).mean()
    return line, signal, line - signal


def atr(df, n=14):
    pc = df["close"].shift()
    tr = pd.concat([df["high"] - df["low"], (df["high"] - pc).abs(), (df["low"] - pc).abs()], axis=1).max(axis=1)
    return tr.ewm(alpha=1 / n, adjust=False, min_periods=n).mean()


def bollinger(close, n=20, k=2):
    m, sd = sma(close, n), close.rolling(n, min_periods=n).std()
    return m + k * sd, m, m - k * sd


def add_indicators(df: pd.DataFrame) -> pd.DataFrame:
    """df has open, high, low, close, volume sorted by date. Returns a copy with indicator columns."""
    d = df.copy()
    c = d["close"]
    ret = c.pct_change()
    for n in (20, 50, 200):
        d[f"sma{n}"] = sma(c, n)
    d["ema12"], d["ema26"] = ema(c, 12), ema(c, 26)
    d["rsi14"] = rsi(c)
    d["macd"], d["macd_signal"], d["macd_hist"] = macd(c)
    d["bb_up"], d["bb_mid"], d["bb_low"] = bollinger(c)
    d["atr14"] = atr(d)
    for n in (10, 20, 60):
        d[f"vol{n}"] = ret.rolling(n, min_periods=n).std()
    d["vol_ann20"] = d["vol20"] * np.sqrt(252)
    return d


FEATURES = ["ret_1", "ret_5", "ret_10", "ret_20", "ret_60", "dist_sma20", "dist_sma50", "dist_sma200", "sma20_vs_50",
            "ema12_vs_26", "rsi14", "macd_hist_pct", "bb_pos", "atr_pct", "vol10", "vol20", "vol60", "vol_ratio",
            "range_pct", "volume_ratio", "from_high_252", "from_low_252", "vol_vs_year", "max_abs_ret_20", "down_share_20", "gap_abs_5"]
LABELS = {"ret_1": "1-day return", "ret_5": "5-day return", "ret_10": "10-day return", "ret_20": "20-day return",
          "ret_60": "60-day return", "dist_sma20": "Price vs 20-day SMA", "dist_sma50": "Price vs 50-day SMA",
          "dist_sma200": "Price vs 200-day SMA", "sma20_vs_50": "20-day vs 50-day SMA", "ema12_vs_26": "12-day vs 26-day EMA",
          "rsi14": "RSI (14)", "macd_hist_pct": "MACD histogram", "bb_pos": "Position in Bollinger band",
          "atr_pct": "Average true range", "vol10": "10-day volatility", "vol20": "20-day volatility",
          "vol60": "60-day volatility", "vol_ratio": "Short vs long volatility", "range_pct": "Daily range",
          "volume_ratio": "Volume vs 20-day average", "from_high_252": "Distance from 1-year high",
          "from_low_252": "Distance from 1-year low", "vol_vs_year": "Volatility vs own 1-year norm",
          "max_abs_ret_20": "Largest daily move (20 days)", "down_share_20": "Share of down days (20)", "gap_abs_5": "Overnight gaps (5 days)"}


def feature_frame(df: pd.DataFrame, d: pd.DataFrame | None = None) -> pd.DataFrame:
    """The model inputs for every day. Only past data is used for each row (no look-ahead)."""
    d = add_indicators(df) if d is None else d
    c = d["close"]
    f = pd.DataFrame(index=d.index)
    for n in (1, 5, 10, 20, 60):
        f[f"ret_{n}"] = c.pct_change(n)
    f["dist_sma20"], f["dist_sma50"], f["dist_sma200"] = c / d["sma20"] - 1, c / d["sma50"] - 1, c / d["sma200"] - 1
    f["sma20_vs_50"], f["ema12_vs_26"] = d["sma20"] / d["sma50"] - 1, d["ema12"] / d["ema26"] - 1
    f["rsi14"], f["macd_hist_pct"] = d["rsi14"], d["macd_hist"] / c
    f["bb_pos"] = (c - d["bb_low"]) / (d["bb_up"] - d["bb_low"]).replace(0, np.nan)
    f["atr_pct"] = d["atr14"] / c
    f["vol10"], f["vol20"], f["vol60"] = d["vol10"], d["vol20"], d["vol60"]
    f["vol_ratio"] = d["vol10"] / d["vol60"].replace(0, np.nan)
    f["range_pct"] = (d["high"] - d["low"]) / c
    f["volume_ratio"] = d["volume"] / d["volume"].rolling(20, min_periods=20).mean().replace(0, np.nan)
    f["from_high_252"] = c / c.rolling(252, min_periods=120).max() - 1
    f["from_low_252"] = c / c.rolling(252, min_periods=120).min() - 1
    ret = c.pct_change()
    f["vol_vs_year"] = d["vol10"] / d["vol10"].rolling(252, min_periods=120).median().replace(0, np.nan)
    f["max_abs_ret_20"] = ret.abs().rolling(20, min_periods=20).max()
    f["down_share_20"] = (ret < 0).astype(float).rolling(20, min_periods=20).mean()
    f["gap_abs_5"] = (d["open"] / c.shift() - 1).abs().rolling(5, min_periods=5).mean()
    return f.replace([np.inf, -np.inf], np.nan)[FEATURES]


def trend_score(d: pd.DataFrame) -> pd.Series:
    """Same rule the agent uses for its verdict: +1/-1 for price vs SMA50, price vs SMA200, SMA50 vs SMA200, EMA12 vs EMA26, MACD vs signal."""
    sg = lambda a, b: np.sign(a - b).where(a.notna() & b.notna())  # noqa: E731
    return sg(d["close"], d["sma50"]) + sg(d["close"], d["sma200"]) + sg(d["sma50"], d["sma200"]) + sg(d["ema12"], d["ema26"]) + sg(d["macd"], d["macd_signal"])
