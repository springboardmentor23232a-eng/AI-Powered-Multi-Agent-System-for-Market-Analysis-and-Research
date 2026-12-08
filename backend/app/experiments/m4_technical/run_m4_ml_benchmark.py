"""M4 Technical Analysis Agent: Chronological Multi-Stock ML Benchmark.

Evaluates strictly on chronological train (60%) -> val (20%) -> untouched test (20%)
splits with a 5-session boundary purge to prevent overlapping 5-day return labels.

Compares:
- Baselines: Majority-Class, Random-Direction (50%), Naive Random Walk
- Direction Classification (5d forward positive return):
  Logistic Regression, Random Forest, Gradient Boosting (PureNumpyGBDT),
  XGBoost (NOT EVALUATED - not installed)
- Forecasting (1d ahead): Naive RW, AR(1), Exponential Smoothing
- Regime Discovery (k=3): K-Means, Gaussian Mixture Model (GMM)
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
from app.experiments.m4_technical.run_m4_comparison import (
    fit_gmm_diag,
    fit_kmeans,
    load_5y_ohlcv,
    predict_gmm_diag,
    silhouette_score,
)
from app.tools import indicators as ind

FEATURE_COLS = (
    "ret_1d",
    "ret_5d",
    "ret_10d",
    "ret_20d",
    "rsi14",
    "macd_hist_norm",
    "vol_20d",
    "vol_ratio",
    "dist_sma20",
    "dist_sma50",
)


def build_causal_features(df: pd.DataFrame) -> pd.DataFrame:
    c = df["close"].astype(float)
    v = df["volume"].astype(float)
    mac = ind.macd(c)
    sma20 = ind.sma(c, 20)
    sma50 = ind.sma(c, 50)
    feat = pd.DataFrame({
        "date": df["date"],
        "close": c,
        "ret_1d": c.pct_change(1),
        "ret_5d": c.pct_change(5),
        "ret_10d": c.pct_change(10),
        "ret_20d": c.pct_change(20),
        "rsi14": ind.rsi(c, 14),
        "macd_hist_norm": mac["histogram"] / c.replace(0, np.nan),
        "vol_20d": c.pct_change().rolling(20).std() * math.sqrt(252.0),
        "vol_ratio": v / v.rolling(20).mean().replace(0, np.nan),
        "dist_sma20": (c - sma20) / sma20.replace(0, np.nan),
        "dist_sma50": (c - sma50) / sma50.replace(0, np.nan),
        # Strictly future 5-day target (only used as y, purged across split boundaries)
        "y_5d_up": (c.shift(-5) > c).astype(float),
    })
    feat = feat.iloc[:-5].dropna().reset_index(drop=True)
    return feat


def evaluate_single_stock(sym: str, df: pd.DataFrame) -> dict[str, Any]:
    feat = build_causal_features(df)
    n = len(feat)
    # Chronological 60% train / 20% val / 20% test with 5-bar purge gap at boundaries
    tr_end = int(n * 0.60) - 5
    va_start = int(n * 0.60)
    va_end = int(n * 0.80) - 5
    te_start = int(n * 0.80)

    rows = feat[list(FEATURE_COLS)].to_dict("records")
    y = feat["y_5d_up"].to_numpy(dtype=int)

    prep = LeakageSafePreprocessor(FEATURE_COLS)
    X_tr = prep.fit_transform(rows[:tr_end])
    X_va = prep.transform(rows[va_start:va_end])
    X_te = prep.transform(rows[te_start:])
    y_tr, y_va, y_te = y[:tr_end], y[va_start:va_end], y[te_start:]

    # Baselines on untouched test set
    maj_cls = int(np.mean(y_tr) >= 0.5)
    p_maj = np.full(len(y_te), float(maj_cls))
    m_maj = classification_metrics(y_te, np.full(len(y_te), maj_cls, dtype=int), p_maj)
    m_maj["pr_auc"] = round(pr_auc_binary(y_te, p_maj), 4)

    rng = np.random.default_rng(42)
    p_rand = rng.uniform(0.0, 1.0, size=len(y_te))
    m_rand = classification_metrics(y_te, (p_rand >= 0.5).astype(int), p_rand)
    m_rand["pr_auc"] = round(pr_auc_binary(y_te, p_rand), 4)

    # 1. Logistic Regression (fitted on train, evaluated on val & test)
    w, b = fit_lr(X_tr, y_tr)
    p_lr_te = 1.0 / (1.0 + np.exp(-np.clip(X_te @ w + b, -20.0, 20.0)))
    m_lr = classification_metrics(y_te, (p_lr_te >= 0.5).astype(int), p_lr_te)
    m_lr["pr_auc"] = round(pr_auc_binary(y_te, p_lr_te), 4)

    # 2. Random Forest
    rf = PureNumpyRandomForest(n_estimators=30, max_depth=5, random_state=42).fit(X_tr, y_tr)
    p_rf_te = rf.predict_proba(X_te)
    m_rf = classification_metrics(y_te, (p_rf_te >= 0.5).astype(int), p_rf_te)
    m_rf["pr_auc"] = round(pr_auc_binary(y_te, p_rf_te), 4)

    # 3. Gradient Boosting (PureNumpyGBDT)
    gb = PureNumpyGBDT(n_estimators=50, learning_rate=0.06, max_depth=3, random_state=42).fit(X_tr, y_tr)
    p_gb_te = gb.predict_proba(X_te)
    m_gb = classification_metrics(y_te, (p_gb_te >= 0.5).astype(int), p_gb_te)
    m_gb["pr_auc"] = round(pr_auc_binary(y_te, p_gb_te), 4)

    # 4. 1-day Forecasting (sMAPE + MAE + RMSE + Dir Acc) on chronological 80/20
    closes = df["close"].astype(float).to_numpy()
    rets = np.diff(closes) / closes[:-1]
    fc_split = int(len(rets) * 0.80)
    tr_r, te_r = rets[:fc_split], rets[fc_split:]
    te_prev, te_act = closes[fc_split:-1], closes[fc_split + 1:]

    def _fc_stats(preds: np.ndarray, pred_r: np.ndarray | None = None) -> dict[str, Any]:
        smape = float(np.mean(2.0 * np.abs(te_act - preds) / (np.abs(te_act) + np.abs(preds) + 1e-12)) * 100.0)
        return {
            "mae": round(float(np.mean(np.abs(te_act - preds))), 4),
            "rmse": round(float(np.sqrt(np.mean((te_act - preds) ** 2))), 4),
            "smape_pct": round(smape, 4),
            "dir_acc": round(float(np.mean((pred_r >= 0) == (te_r >= 0))), 4) if pred_r is not None else None,
        }

    X_ar = np.column_stack([np.ones(len(tr_r) - 1), tr_r[:-1]])
    beta, *_ = np.linalg.lstsq(X_ar, tr_r[1:], rcond=None)
    ar_r = beta[0] + beta[1] * np.concatenate(([tr_r[-1]], te_r[:-1]))

    alpha = 0.15
    lvl = float(np.mean(tr_r))
    for r in tr_r:
        lvl = alpha * r + (1.0 - alpha) * lvl
    ses_r = []
    for r in te_r:
        ses_r.append(lvl)
        lvl = alpha * r + (1.0 - alpha) * lvl
    ses_r_arr = np.asarray(ses_r)

    # 5. Regime Clustering (K-Means vs GMM on train-only scaled features)
    reg_cols = ("ret_5d", "ret_20d", "vol_20d", "vol_ratio")
    reg_prep = LeakageSafePreprocessor(reg_cols)
    X_reg_tr = reg_prep.fit_transform(rows[:tr_end])
    X_reg_te = reg_prep.transform(rows[te_start:])
    km_c, _ = fit_kmeans(X_reg_tr, k=3, seed=42)
    km_lbl = np.argmin(np.linalg.norm(X_reg_te[:, None, :] - km_c[None, :, :], axis=2), axis=1)
    gw, gm, gv = fit_gmm_diag(X_reg_tr, k=3, seed=42)
    gmm_lbl = predict_gmm_diag(X_reg_te, gw, gm, gv)

    return {
        "ticker": sym,
        "date_range": {"start": str(feat["date"].iloc[0]), "end": str(feat["date"].iloc[-1])},
        "splits": {"train": len(y_tr), "val": len(y_va), "test": len(y_te), "purge_gap": 5},
        "direction_5d_test": {
            "majority_class": m_maj,
            "random_baseline": m_rand,
            "logistic_regression": m_lr,
            "random_forest": m_rf,
            "gradient_boosting": m_gb,
        },
        "forecasting_1d_test": {
            "naive_rw": _fc_stats(te_prev),
            "ar1": _fc_stats(te_prev * (1.0 + ar_r), ar_r),
            "exp_smoothing": _fc_stats(te_prev * (1.0 + ses_r_arr), ses_r_arr),
        },
        "regime_clustering_test": {
            "kmeans_silhouette": round(silhouette_score(X_reg_te, km_lbl), 4),
            "kmeans_sizes": [int(np.sum(km_lbl == c)) for c in range(3)],
            "gmm_silhouette": round(silhouette_score(X_reg_te, gmm_lbl), 4),
            "gmm_sizes": [int(np.sum(gmm_lbl == c)) for c in range(3)],
        },
    }


def run_benchmark(db_path: Path) -> dict[str, Any]:
    t0 = time.perf_counter()
    datasets = load_5y_ohlcv(db_path, limit_tickers=6)
    per_stock = [evaluate_single_stock(sym, df) for sym, df in datasets.items()]
    return {
        "stocks_evaluated": len(per_stock),
        "runtime_ms": round((time.perf_counter() - t0) * 1000.0, 2),
        "per_stock": per_stock,
        "xgboost": {"status": "NOT EVALUATED", "reason": "xgboost not installed in backend/requirements.txt"},
    }


if __name__ == "__main__":
    db = Path(__file__).resolve().parents[3] / "veritas_dev.db"
    print(json.dumps(run_benchmark(db), indent=2))

