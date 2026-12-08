"""M4 Multi-Market Chronological Benchmark across all 16 unique 5-year equities.

Calendar-aligned strict chronological splits across India (NSE/BSE, n=9) and US (NYSE/NASDAQ, n=7):
- Train: date <= 2024-11-30
- Purge gap: 2024-12-01 .. 2024-12-15
- Validation: 2024-12-16 .. 2025-10-31
- Purge gap: 2025-11-01 .. 2025-11-15
- Untouched Test: date >= 2025-11-16 (full 1-year out-of-sample window)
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
from app.experiments.m4_technical.run_m4_comparison import atr, load_5y_ohlcv
from app.tools import indicators as ind

TRAIN_END = "2024-11-30"
VAL_START = "2024-12-16"
VAL_END = "2025-10-31"
TEST_START = "2025-11-16"

FEATS = (
    "vol_5d",
    "vol_20d",
    "vol_60d",
    "vol_rel_train",
    "atr14_pct",
    "parkinson_10d",
    "vol_ratio_5_60",
    "hl_range_10d",
    "ret_5d",
    "ret_20d",
    "rsi14",
    "macd_hist_norm",
    "vol_ratio",
    "dist_sma50",
)


def build_stock_panel(sym: str, df: pd.DataFrame) -> pd.DataFrame:
    c = df["close"].astype(float)
    h = df["high"].astype(float)
    l = df["low"].astype(float)
    v = df["volume"].astype(float)
    log_r = np.log(c / c.shift(1))
    mac = ind.macd(c)
    sma50 = ind.sma(c, 50)
    atr14 = atr(df, 14) / c.replace(0, np.nan)
    park = np.sqrt((1.0 / (4.0 * math.log(2.0))) * (np.log(h / l.replace(0, np.nan)) ** 2).rolling(10).mean()) * math.sqrt(252.0)

    vol_5 = log_r.rolling(5).std() * math.sqrt(252.0)
    vol_20 = log_r.rolling(20).std() * math.sqrt(252.0)
    vol_60 = log_r.rolling(60).std() * math.sqrt(252.0)

    # Strictly forward targets: 10d vol & 5d direction
    c_arr = c.to_numpy()
    lr_arr = log_r.to_numpy()
    fwd_vol_10 = np.full(len(c), np.nan, dtype=float)
    fwd_ret_5 = np.full(len(c), np.nan, dtype=float)
    for t in range(len(c) - 10):
        seg = lr_arr[t + 1 : t + 11]
        if not np.any(np.isnan(seg)):
            fwd_vol_10[t] = float(np.std(seg, ddof=1) * math.sqrt(252.0))
    for t in range(len(c) - 5):
        if c_arr[t] > 0:
            fwd_ret_5[t] = float((c_arr[t + 5] / c_arr[t]) - 1.0)

    out = pd.DataFrame({
        "ticker": sym,
        "market": "India" if sym.endswith((".NS", ".BO")) else "US",
        "date": df["date"].astype(str),
        "vol_5d": vol_5,
        "vol_20d": vol_20,
        "vol_60d": vol_60,
        "atr14_pct": atr14,
        "parkinson_10d": park,
        "vol_ratio_5_60": vol_5 / vol_60.replace(0, np.nan),
        "hl_range_10d": ((h - l) / c.replace(0, np.nan)).rolling(10).mean(),
        "ret_5d": c.pct_change(5),
        "ret_20d": c.pct_change(20),
        "rsi14": ind.rsi(c, 14),
        "macd_hist_norm": mac["histogram"] / c.replace(0, np.nan),
        "vol_ratio": v / v.rolling(20).mean().replace(0, np.nan),
        "dist_sma50": (c - sma50) / sma50.replace(0, np.nan),
        "fwd_vol_10d": fwd_vol_10,
        "fwd_ret_5d": fwd_ret_5,
    }).dropna().reset_index(drop=True)

    # Stock-level training-only volatility threshold & baseline (no look-ahead)
    tr_mask = out["date"] <= TRAIN_END
    tr_med_vol = float(out.loc[tr_mask, "vol_20d"].median())
    tr_q75_fwd = float(out.loc[tr_mask, "fwd_vol_10d"].quantile(0.75))
    out["vol_rel_train"] = out["vol_20d"] / max(tr_med_vol, 1e-6)
    out["y_vol10"] = (out["fwd_vol_10d"] > tr_q75_fwd).astype(int)
    out["y_dir5"] = (out["fwd_ret_5d"] > 0.0).astype(int)
    return out


def eval_task(panel: pd.DataFrame, target_col: str) -> dict[str, Any]:
    tr_df = panel[panel["date"] <= TRAIN_END].reset_index(drop=True)
    va_df = panel[(panel["date"] >= VAL_START) & (panel["date"] <= VAL_END)].reset_index(drop=True)
    te_df = panel[panel["date"] >= TEST_START].reset_index(drop=True)

    prep = LeakageSafePreprocessor(FEATS)
    X_tr = prep.fit_transform(tr_df[list(FEATS)].to_dict("records"))
    X_va = prep.transform(va_df[list(FEATS)].to_dict("records"))
    X_te = prep.transform(te_df[list(FEATS)].to_dict("records"))
    y_tr = tr_df[target_col].to_numpy(dtype=int)
    y_va = va_df[target_col].to_numpy(dtype=int)
    y_te = te_df[target_col].to_numpy(dtype=int)

    w, b = fit_lr(X_tr, y_tr)
    p_lr_te = 1.0 / (1.0 + np.exp(-np.clip(X_te @ w + b, -20.0, 20.0)))

    rf = PureNumpyRandomForest(n_estimators=40, max_depth=6, random_state=42).fit(X_tr, y_tr)
    p_rf_te = rf.predict_proba(X_te)

    gb = PureNumpyGBDT(n_estimators=80, learning_rate=0.06, max_depth=4, random_state=42).fit(X_tr, y_tr)
    p_gb_te = gb.predict_proba(X_te)

    def _pack(probs: np.ndarray) -> dict[str, Any]:
        m = classification_metrics(y_te, (probs >= 0.5).astype(int), probs)
        m["pr_auc"] = round(pr_auc_binary(y_te, probs), 4)
        # Per-market breakdown
        by_mkt = {}
        for mkt in ("India", "US"):
            mask = (te_df["market"] == mkt).to_numpy()
            if len(np.unique(y_te[mask])) == 2:
                mm = classification_metrics(y_te[mask], (probs[mask] >= 0.5).astype(int), probs[mask])
                by_mkt[mkt] = {"n": int(np.sum(mask)), "roc_auc": mm["roc_auc"], "macro_f1": mm["macro_f1"], "accuracy": mm["accuracy"]}
        # Per-stock ROC-AUC distribution
        per_stock_roc = {}
        for sym in sorted(te_df["ticker"].unique()):
            sm = (te_df["ticker"] == sym).to_numpy()
            if len(np.unique(y_te[sm])) == 2:
                ms = classification_metrics(y_te[sm], (probs[sm] >= 0.5).astype(int), probs[sm])
                per_stock_roc[sym] = ms["roc_auc"]
        rocs = list(per_stock_roc.values())
        return {
            "pooled_test": m,
            "by_market": by_mkt,
            "per_stock_roc_summary": {
                "n_stocks": len(rocs),
                "min": min(rocs) if rocs else None,
                "median": round(float(np.median(rocs)), 4) if rocs else None,
                "max": max(rocs) if rocs else None,
            },
            "per_stock_roc": per_stock_roc,
        }

    return {
        "n_train": len(tr_df),
        "n_val": len(va_df),
        "n_test": len(te_df),
        "train_pos_rate": round(float(np.mean(y_tr)), 4),
        "test_pos_rate": round(float(np.mean(y_te)), 4),
        "logistic_regression": _pack(p_lr_te),
        "random_forest": _pack(p_rf_te),
        "gradient_boosting": _pack(p_gb_te),
    }


def run_multimarket(db_path: Path) -> dict[str, Any]:
    t0 = time.perf_counter()
    datasets = load_5y_ohlcv(db_path, limit_tickers=20)
    panels = [build_stock_panel(sym, df) for sym, df in datasets.items()]
    full_panel = pd.concat(panels, ignore_index=True)

    return {
        "stocks_count": len(datasets),
        "total_rows": len(full_panel),
        "runtime_ms": round((time.perf_counter() - t0) * 1000.0, 2),
        "task_vol10": eval_task(full_panel, "y_vol10"),
        "task_dir5": eval_task(full_panel, "y_dir5"),
    }


if __name__ == "__main__":
    db = Path(__file__).resolve().parents[3] / "veritas_dev.db"
    print(json.dumps(run_multimarket(db), indent=2))

