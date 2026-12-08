"""M4 Focused Experiment: Market-Regime, Volatility-Regime, and Trend-State Classification.

All targets are defined strictly on FUTURE window [t+1 .. t+10] using OHLCV only,
while all features are strictly causal [.. t], with a 10-session purge gap between
chronological train (60%), validation (20%), and untouched test (20%) splits, plus
expanding-window walk-forward validation across 3 folds.
"""
from __future__ import annotations

import json
import math
from pathlib import Path
import time
from typing import Any

import numpy as np
import pandas as pd

from app.algorithms.common.evaluation import classification_metrics
from app.algorithms.common.preprocessing import LeakageSafePreprocessor
from app.experiments.m3_fundamental.run_uci_bankruptcy import PureNumpyRandomForest, pr_auc_binary
from app.experiments.m3_fundamental.run_uci_cv_benchmark import PureNumpyGBDT, fit_lr
from app.experiments.m4_technical.run_m4_comparison import load_5y_ohlcv
from app.tools import indicators as ind

HORIZON = 10

CAUSAL_FEATURES = (
    "vol_5d",
    "vol_20d",
    "vol_60d",
    "hl_range_10d",
    "ret_5d",
    "ret_20d",
    "rsi14",
    "macd_hist_norm",
    "vol_ratio",
    "dist_sma50",
)


def prepare_stock_frame(df: pd.DataFrame) -> pd.DataFrame:
    c = df["close"].astype(float)
    h = df["high"].astype(float)
    l = df["low"].astype(float)
    v = df["volume"].astype(float)
    log_r = np.log(c / c.shift(1))
    mac = ind.macd(c)
    sma50 = ind.sma(c, 50)

    # Strictly causal features up to t
    out = pd.DataFrame({
        "date": df["date"],
        "vol_5d": log_r.rolling(5).std() * math.sqrt(252.0),
        "vol_20d": log_r.rolling(20).std() * math.sqrt(252.0),
        "vol_60d": log_r.rolling(60).std() * math.sqrt(252.0),
        "hl_range_10d": ((h - l) / c.replace(0, np.nan)).rolling(10).mean(),
        "ret_5d": c.pct_change(5),
        "ret_20d": c.pct_change(20),
        "rsi14": ind.rsi(c, 14),
        "macd_hist_norm": mac["histogram"] / c.replace(0, np.nan),
        "vol_ratio": v / v.rolling(20).mean().replace(0, np.nan),
        "dist_sma50": (c - sma50) / sma50.replace(0, np.nan),
    })

    # Strictly future [t+1 .. t+HORIZON] realized quantities (computed for target definition only)
    fwd_vols = np.full(len(c), np.nan, dtype=float)
    fwd_rets = np.full(len(c), np.nan, dtype=float)
    c_arr = c.to_numpy()
    lr_arr = log_r.to_numpy()
    for t in range(len(c) - HORIZON):
        seg_lr = lr_arr[t + 1 : t + 1 + HORIZON]
        if np.any(np.isnan(seg_lr)):
            continue
        fwd_vols[t] = float(np.std(seg_lr, ddof=1) * math.sqrt(252.0))
        fwd_rets[t] = float((c_arr[t + HORIZON] / c_arr[t]) - 1.0)

    out["fwd_vol_10d"] = fwd_vols
    out["fwd_ret_10d"] = fwd_rets
    return out.iloc[:-HORIZON].dropna().reset_index(drop=True)


def evaluate_task(
    X_rows: list[dict[str, float]],
    y: np.ndarray,
    tr_end: int,
    va_start: int,
    va_end: int,
    te_start: int,
) -> dict[str, Any]:
    y_tr, y_va, y_te = y[:tr_end], y[va_start:va_end], y[te_start:]
    if len(np.unique(y_tr)) < 2 or len(np.unique(y_te)) < 2:
        return {"status": "skipped_single_class"}

    prep = LeakageSafePreprocessor(CAUSAL_FEATURES)
    X_tr = prep.fit_transform(X_rows[:tr_end])
    X_te = prep.transform(X_rows[te_start:])

    maj_cls = int(np.mean(y_tr) >= 0.5)
    p_maj = np.full(len(y_te), float(maj_cls))
    m_maj = classification_metrics(y_te, np.full(len(y_te), maj_cls, dtype=int), p_maj)

    # Naive persistence baseline: current 20d vol > train threshold or current 5d ret > 0
    w, b = fit_lr(X_tr, y_tr)
    p_lr = 1.0 / (1.0 + np.exp(-np.clip(X_te @ w + b, -20.0, 20.0)))
    m_lr = classification_metrics(y_te, (p_lr >= 0.5).astype(int), p_lr)
    m_lr["pr_auc"] = round(pr_auc_binary(y_te, p_lr), 4)

    rf = PureNumpyRandomForest(n_estimators=30, max_depth=5, random_state=42).fit(X_tr, y_tr)
    p_rf = rf.predict_proba(X_te)
    m_rf = classification_metrics(y_te, (p_rf >= 0.5).astype(int), p_rf)
    m_rf["pr_auc"] = round(pr_auc_binary(y_te, p_rf), 4)

    gb = PureNumpyGBDT(n_estimators=50, learning_rate=0.06, max_depth=3, random_state=42).fit(X_tr, y_tr)
    p_gb = gb.predict_proba(X_te)
    m_gb = classification_metrics(y_te, (p_gb >= 0.5).astype(int), p_gb)
    m_gb["pr_auc"] = round(pr_auc_binary(y_te, p_gb), 4)

    # Expanding-window 3-fold walk-forward validation (strictly before test set)
    wf_rocs = []
    wf_splits = [(int(tr_end * 0.55), int(tr_end * 0.75)), (int(tr_end * 0.75), tr_end), (tr_end, va_end)]
    for wf_tr_end, wf_va_end in wf_splits:
        wf_va_start = wf_tr_end + HORIZON
        if wf_va_end - wf_va_start < 30 or len(np.unique(y[:wf_tr_end])) < 2 or len(np.unique(y[wf_va_start:wf_va_end])) < 2:
            continue
        p_wf = LeakageSafePreprocessor(CAUSAL_FEATURES)
        Xw_tr = p_wf.fit_transform(X_rows[:wf_tr_end])
        Xw_va = p_wf.transform(X_rows[wf_va_start:wf_va_end])
        ww, bw = fit_lr(Xw_tr, y[:wf_tr_end])
        pw = 1.0 / (1.0 + np.exp(-np.clip(Xw_va @ ww + bw, -20.0, 20.0)))
        mw = classification_metrics(y[wf_va_start:wf_va_end], (pw >= 0.5).astype(int), pw)
        if mw["roc_auc"] is not None:
            wf_rocs.append(mw["roc_auc"])

    return {
        "train_pos_rate": round(float(np.mean(y_tr)), 4),
        "test_pos_rate": round(float(np.mean(y_te)), 4),
        "walk_forward_lr_roc_mean": round(float(np.mean(wf_rocs)), 4) if wf_rocs else None,
        "majority_baseline": m_maj,
        "logistic_regression": m_lr,
        "random_forest": m_rf,
        "gradient_boosting": m_gb,
    }


def run_m4_regime_tasks(db_path: Path) -> dict[str, Any]:
    t0 = time.perf_counter()
    datasets = load_5y_ohlcv(db_path, limit_tickers=6)
    per_stock: list[dict[str, Any]] = []

    for sym, df in datasets.items():
        fdf = prepare_stock_frame(df)
        n = len(fdf)
        tr_end = int(n * 0.60) - HORIZON
        va_start = int(n * 0.60)
        va_end = int(n * 0.80) - HORIZON
        te_start = int(n * 0.80)

        rows = fdf[list(CAUSAL_FEATURES)].to_dict("records")

        # Target 1: Forward 10d Volatility Regime (high_vol > train 75th percentile of fwd_vol_10d)
        vol_thresh = float(np.quantile(fdf["fwd_vol_10d"].iloc[:tr_end], 0.75))
        y_vol = (fdf["fwd_vol_10d"].to_numpy() > vol_thresh).astype(int)

        # Target 2: Forward 10d Market Regime (stressed/adverse: fwd_vol > train median AND fwd_ret < 0)
        med_vol = float(np.median(fdf["fwd_vol_10d"].iloc[:tr_end]))
        y_mkt = ((fdf["fwd_vol_10d"].to_numpy() > med_vol) & (fdf["fwd_ret_10d"].to_numpy() < 0.0)).astype(int)

        # Target 3: Forward 10d Trend-State (strong directional move |fwd_ret_10d| > train median |fwd_ret_10d|)
        med_abs_ret = float(np.median(np.abs(fdf["fwd_ret_10d"].iloc[:tr_end])))
        y_trend = (np.abs(fdf["fwd_ret_10d"].to_numpy()) > med_abs_ret).astype(int)

        per_stock.append({
            "ticker": sym,
            "splits": {"train": tr_end, "val": va_end - va_start, "test": n - te_start, "purge_gap": HORIZON},
            "volatility_regime_task": evaluate_task(rows, y_vol, tr_end, va_start, va_end, te_start),
            "market_regime_task": evaluate_task(rows, y_mkt, tr_end, va_start, va_end, te_start),
            "trend_state_task": evaluate_task(rows, y_trend, tr_end, va_start, va_end, te_start),
        })

    return {
        "stocks_evaluated": len(per_stock),
        "horizon_days": HORIZON,
        "runtime_ms": round((time.perf_counter() - t0) * 1000.0, 2),
        "per_stock": per_stock,
    }


if __name__ == "__main__":
    db = Path(__file__).resolve().parents[3] / "veritas_dev.db"
    print(json.dumps(run_m4_regime_tasks(db), indent=2))

