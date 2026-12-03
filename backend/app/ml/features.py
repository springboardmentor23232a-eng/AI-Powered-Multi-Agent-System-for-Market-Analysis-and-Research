"""Feature engineering shared by the training notebooks and the live app.

Keeping this in one module guarantees the models see exactly the same
features in production as they did in training.

Trend model (Module 4)
    Classifies the CURRENT trend of a stock over the last 20 trading days as
    rising / stable / dropping, from technical indicators. It describes the
    recent past; it is not a forecast.

Financial stability model (Module 3)
    Estimates financial-distress risk from six balance-sheet ratios that can be
    computed both from the Kaggle/UCI Taiwanese bankruptcy dataset and from a
    company's real balance sheet.
"""

from collections.abc import Sequence

import numpy as np
import pandas as pd

from app.technicals import indicators as ind

# ---------------------------------------------------------------------------
# Trend model

TREND_WINDOW = 20  # trading days (about one month)
TREND_THRESHOLD = 0.03  # +/-3% over the window separates rising/dropping from stable
TREND_LABELS = ["dropping", "stable", "rising"]
TREND_DISPLAY = {"rising": "Rising", "stable": "Stable", "dropping": "Dropping"}

TREND_FEATURES = [
    "rsi_14",  # Relative Strength Index
    "macd_pct",  # MACD line / close
    "macd_hist_pct",  # MACD histogram / close
    "close_vs_ema12",  # close / EMA12 - 1
    "ema12_vs_ema26",  # EMA12 / EMA26 - 1
    "close_vs_sma20",  # close / SMA20 - 1
    "close_vs_sma50",  # close / SMA50 - 1
    "sma20_vs_sma50",  # SMA20 / SMA50 - 1
    "roc_5",  # 5-day rate of change
    "roc_10",  # 10-day rate of change
    "stoch_k_14",  # stochastic %K: where the close sits in the 14-day high-low range (0-1)
    "volatility_20",  # 20-day annualised volatility
]

# Enough history for every feature (SMA-50 is the longest)
TREND_MIN_BARS = 60


def _ratio(a: Sequence[float | None], b: Sequence[float | None]) -> np.ndarray:
    a_arr = np.array([np.nan if v is None else v for v in a], dtype=float)
    b_arr = np.array([np.nan if v is None else v for v in b], dtype=float)
    with np.errstate(divide="ignore", invalid="ignore"):
        return a_arr / b_arr - 1


def trend_feature_frame(df: pd.DataFrame) -> pd.DataFrame:
    """Indicator features for every row of one stock's daily bars.

    `df` needs columns high, low, close, sorted oldest first. Rows without
    enough history contain NaN.
    """
    close = df["close"].astype(float).tolist()
    high = df["high"].astype(float).to_numpy()
    low = df["low"].astype(float).to_numpy()
    c = np.asarray(close, dtype=float)

    ema12, ema26 = ind.ema(close, 12), ind.ema(close, 26)
    sma20, sma50 = ind.sma(close, 20), ind.sma(close, 50)
    macd_line, _sig, hist = ind.macd(close)
    rsi14 = ind.rsi(close, 14)
    vol20 = ind.rolling_volatility(close, 20)

    hh = pd.Series(high).rolling(14).max().to_numpy()
    ll = pd.Series(low).rolling(14).min().to_numpy()
    with np.errstate(divide="ignore", invalid="ignore"):
        stoch = np.where(hh > ll, (c - ll) / (hh - ll), 0.5)
    stoch[np.isnan(hh)] = np.nan

    f = pd.DataFrame(index=df.index)
    f["rsi_14"] = np.array([np.nan if v is None else v for v in rsi14], dtype=float)
    f["macd_pct"] = np.array([np.nan if v is None else v for v in macd_line], dtype=float) / c
    f["macd_hist_pct"] = np.array([np.nan if v is None else v for v in hist], dtype=float) / c
    f["close_vs_ema12"] = _ratio(close, ema12)
    f["ema12_vs_ema26"] = _ratio(ema12, ema26)
    f["close_vs_sma20"] = _ratio(close, sma20)
    f["close_vs_sma50"] = _ratio(close, sma50)
    f["sma20_vs_sma50"] = _ratio(sma20, sma50)
    f["roc_5"] = pd.Series(c).pct_change(5).to_numpy()
    f["roc_10"] = pd.Series(c).pct_change(10).to_numpy()
    f["stoch_k_14"] = stoch
    f["volatility_20"] = np.array([np.nan if v is None else v for v in vol20], dtype=float)
    return f[TREND_FEATURES]


def window_trend_change(close: Sequence[float], window: int = TREND_WINDOW) -> np.ndarray:
    """Change implied by a least-squares line through log(close) over the last `window` days.

    Value at row t uses closes t-window+1 .. t (NaN until enough data). Using a fitted
    line instead of just first/last price makes the label robust to one noisy day.
    """
    y = np.log(np.asarray(close, dtype=float))
    x = np.arange(window, dtype=float)
    xc = x - x.mean()
    weights = xc / (xc**2).sum()
    slope = np.convolve(y, weights[::-1], mode="full")[window - 1 : len(y)]
    out = np.full(len(y), np.nan)
    out[window - 1 :] = np.exp(slope * (window - 1)) - 1
    return out


def label_from_change(change: np.ndarray, threshold: float = TREND_THRESHOLD) -> np.ndarray:
    labels = np.where(change > threshold, "rising", np.where(change < -threshold, "dropping", "stable"))
    return np.where(np.isnan(change), None, labels)


def current_trend_labels(close: Sequence[float]) -> np.ndarray:
    """Label for the trend of the last TREND_WINDOW days (what the model learns to recognise)."""
    return label_from_change(window_trend_change(close))


def future_trend_labels(close: Sequence[float]) -> np.ndarray:
    """Label for the NEXT TREND_WINDOW days - used only as a forecasting baseline in notebook 3."""
    change = window_trend_change(close)
    shifted = np.full(len(change), np.nan)
    shifted[: -TREND_WINDOW] = change[TREND_WINDOW:]
    return label_from_change(shifted)


# ---------------------------------------------------------------------------
# Financial stability model

# The six features, all plain balance-sheet ratios. Notebook 2 builds them from the
# Taiwanese bankruptcy dataset (Kaggle / UCI id 572), undoing the publisher's rescaling where
# needed, so that the same ratios can be computed from a real company's balance sheet here:
#   debt_ratio                    = total liabilities / total assets  (dataset: "Debt ratio %" x scale)
#   current_assets_to_assets      = current assets / total assets      ("Current Assets/Total Assets")
#   quick_assets_to_assets        = (current assets - inventory) / total assets ("Quick Assets/Total Assets")
#   cash_to_assets                = cash / total assets                ("Cash/Total Assets")
#   current_liabilities_to_assets = current liabilities / total assets ("Current Liabilities/Liability" x debt_ratio)
#   fixed_assets_to_assets        = net fixed assets / total assets    ("Fixed Assets to Assets")
STABILITY_FEATURES = [
    "debt_ratio",
    "current_assets_to_assets",
    "quick_assets_to_assets",
    "cash_to_assets",
    "current_liabilities_to_assets",
    "fixed_assets_to_assets",
]
STABILITY_LABELS = {0: "stable", 1: "distress_risk"}


def stability_features_from_balance_sheet(v: dict[str, float | None]) -> dict[str, float | None]:
    """Compute the six ratios from standardised balance-sheet values (see fundamentals.statements)."""
    ta = v.get("total_assets")
    if not ta or ta <= 0:
        return {k: None for k in STABILITY_FEATURES}

    def r(x: float | None, cap: float = 1.0) -> float | None:
        return None if x is None else min(max(x / ta, 0.0), cap)

    ca = v.get("current_assets")
    inventory = v.get("inventory") or 0.0
    return {
        # liabilities can exceed assets (negative equity), so the debt ratio may go above 1
        "debt_ratio": r(v.get("total_liabilities"), cap=3.0),
        "current_assets_to_assets": r(ca),
        "quick_assets_to_assets": r(None if ca is None else ca - inventory),
        "cash_to_assets": r(v.get("cash")),
        "current_liabilities_to_assets": r(v.get("current_liabilities"), cap=3.0),
        "fixed_assets_to_assets": r(v.get("net_ppe")),
    }
