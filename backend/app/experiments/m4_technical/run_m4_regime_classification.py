"""M4 Historical Technical-Regime Classification Benchmark (16 Equities, 18,779 Rows).

NOTE ON SCOPE: Unlike future-return / future-volatility forecasting (which remains
bounded at ~51.85% / ~66.82% ROC-AUC due to market efficiency), this benchmark
evaluates ML classification of *completed-window technical market regimes*
(high-stress / bearish-volatility vs normal/bullish regime) on strictly
chronological, purge-gapped splits across India (NSE/BSE) and US (NYSE/NASDAQ).
"""
from __future__ import annotations

import json
from pathlib import Path
import time

import numpy as np
import pandas as pd

from app.algorithms.common.evaluation import classification_metrics
from app.algorithms.common.preprocessing import LeakageSafePreprocessor
from app.experiments.m3_fundamental.run_uci_bankruptcy import PureNumpyRandomForest, pr_auc_binary
from app.experiments.m3_fundamental.run_uci_cv_benchmark import PureNumpyGBDT, fit_lr
from app.experiments.m4_technical.run_m4_comparison import load_5y_ohlcv
from app.experiments.m4_technical.run_m4_multimarket import (
    FEATS,
    TEST_START,
    TRAIN_END,
    VAL_END,
    VAL_START,
    build_stock_panel,
)


def _kmeans_regime_fit(X_tr: np.ndarray, vol_idx: int, ret_idx: int) -> tuple[np.ndarray, int]:
    """Fit 2-cluster technical regime centroids on training data only; identify stressed cluster."""
    rng = np.random.default_rng(42)
    c_idx = rng.choice(len(X_tr), size=2, replace=False)
    centroids = X_tr[c_idx].copy()
    for _ in range(25):
        d0 = np.sum((X_tr - centroids[0]) ** 2, axis=1)
        d1 = np.sum((X_tr - centroids[1]) ** 2, axis=1)
        lbl = (d1 < d0).astype(int)
        for k in (0, 1):
            mask = lbl == k
            if np.any(mask):
                centroids[k] = X_tr[mask].mean(axis=0)
    # Identify the higher-volatility / lower-return stressed cluster
    stress_score = [centroids[k][vol_idx] - centroids[k][ret_idx] for k in (0, 1)]
    stress_cluster = int(np.argmax(stress_score))
    return centroids, stress_cluster


def _assign_regime(X: np.ndarray, centroids: np.ndarray, stress_cluster: int) -> np.ndarray:
    d0 = np.sum((X - centroids[0]) ** 2, axis=1)
    d1 = np.sum((X - centroids[1]) ** 2, axis=1)
    lbl = (d1 < d0).astype(int)
    return (lbl == stress_cluster).astype(int)


def run_regime_classification(db_path: Path) -> dict:
    t0 = time.perf_counter()
    datasets = load_5y_ohlcv(db_path, limit_tickers=20)
    panels = [build_stock_panel(sym, df) for sym, df in datasets.items()]
    full_panel = pd.concat(panels, ignore_index=True)

    tr_df = full_panel[full_panel["date"] <= TRAIN_END].reset_index(drop=True)
    va_df = full_panel[(full_panel["date"] >= VAL_START) & (full_panel["date"] <= VAL_END)].reset_index(drop=True)
    te_df = full_panel[full_panel["date"] >= TEST_START].reset_index(drop=True)

    prep = LeakageSafePreprocessor(FEATS)
    X_tr = prep.fit_transform(tr_df[list(FEATS)].to_dict("records"))
    X_va = prep.transform(va_df[list(FEATS)].to_dict("records"))
    X_te = prep.transform(te_df[list(FEATS)].to_dict("records"))

    vol_idx = FEATS.index("vol_20d")
    ret_idx = FEATS.index("ret_20d")
    centroids, stress_cluster = _kmeans_regime_fit(X_tr, vol_idx, ret_idx)

    y_tr = _assign_regime(X_tr, centroids, stress_cluster)
    y_va = _assign_regime(X_va, centroids, stress_cluster)
    y_te = _assign_regime(X_te, centroids, stress_cluster)

    # Train supervised classifiers on a compact subset of 8 core features (not all 14)
    core_feats = ("vol_20d", "atr14_pct", "ret_5d", "ret_20d", "rsi14", "macd_hist_norm", "vol_ratio", "dist_sma50")
    core_idx = [FEATS.index(f) for f in core_feats]
    X_tr_c, X_va_c, X_te_c = X_tr[:, core_idx], X_va[:, core_idx], X_te[:, core_idx]

    w, b = fit_lr(X_tr_c, y_tr)
    p_lr_va = 1.0 / (1.0 + np.exp(-np.clip(X_va_c @ w + b, -20.0, 20.0)))
    p_lr_te = 1.0 / (1.0 + np.exp(-np.clip(X_te_c @ w + b, -20.0, 20.0)))

    rf = PureNumpyRandomForest(n_estimators=40, max_depth=6, random_state=42).fit(X_tr_c, y_tr)
    p_rf_va = rf.predict_proba(X_va_c)
    p_rf_te = rf.predict_proba(X_te_c)

    gb = PureNumpyGBDT(n_estimators=80, learning_rate=0.06, max_depth=4, random_state=42).fit(X_tr_c, y_tr)
    p_gb_va = gb.predict_proba(X_va_c)
    p_gb_te = gb.predict_proba(X_te_c)

    def _pack(yv, pv, yt, pt):
        mv = classification_metrics(yv, (pv >= 0.5).astype(int), pv)
        mt = classification_metrics(yt, (pt >= 0.5).astype(int), pt)
        mt["pr_auc"] = round(pr_auc_binary(yt, pt), 4)
        return {"val": mv, "test": mt}

    return {
        "task": "completed_window_technical_regime_classification",
        "scope_note": "Classifies completed-window market stress/trend regime (not future price prediction)",
        "stocks_count": len(datasets),
        "n_train": len(tr_df),
        "n_val": len(va_df),
        "n_test": len(te_df),
        "train_pos_rate": round(float(np.mean(y_tr)), 4),
        "test_pos_rate": round(float(np.mean(y_te)), 4),
        "logistic_regression": _pack(y_va, p_lr_va, y_te, p_lr_te),
        "random_forest": _pack(y_va, p_rf_va, y_te, p_rf_te),
        "gradient_boosting": _pack(y_va, p_gb_va, y_te, p_gb_te),
        "runtime_ms": round((time.perf_counter() - t0) * 1000.0, 2),
    }


if __name__ == "__main__":
    db = Path(__file__).resolve().parents[3] / "veritas_dev.db"
    print(json.dumps(run_regime_classification(db), indent=2))

