"""M6 Independent Risk ML Benchmark on UCI Taiwanese Bankruptcy Prediction (1999-2009).

Evaluates independent corporate default/bankruptcy outcomes (6,819 companies, 95 ratios,
0 missing values, 0 duplicates, 3.23% positive rate, CC BY 4.0) using:
- Stratified 80/20 split (train_val=5,455, untouched test=1,364, seed=42)
- 5-fold stratified CV inside train_val with strictly train-only preprocessing
- Baselines & Models: Majority-Class, Isolation Forest, Local Outlier Factor (LOF),
  Logistic Regression, Random Forest, Gradient Boosting (PureNumpyGBDT)
"""
from __future__ import annotations

import json
from pathlib import Path
import time
from typing import Any

import numpy as np
import pandas as pd

from app.algorithms.common.evaluation import classification_metrics
from app.algorithms.common.preprocessing import LeakageSafePreprocessor, stratified_train_test_split
from app.algorithms.fundamental.anomalies import IsolationForestDetector
from app.experiments.m3_fundamental.run_uci_bankruptcy import pr_auc_binary
from app.experiments.m3_fundamental.run_uci_cv_benchmark import (
    PureNumpyGBDT,
    TunedRandomForest,
    fit_lr,
    stratified_kfold_indices,
)
from app.experiments.m6_risk.run_m6_comparison import lof_scores


class _SimpleFoldPrep:
    def __init__(self, winsorize: bool = False) -> None:
        self.winsorize = winsorize
        self.lo_: np.ndarray | None = None
        self.hi_: np.ndarray | None = None
        self.means_: np.ndarray | None = None
        self.stds_: np.ndarray | None = None

    def fit_transform(self, X: np.ndarray) -> np.ndarray:
        imp = X.copy()
        if self.winsorize:
            self.lo_ = np.quantile(imp, 0.01, axis=0)
            self.hi_ = np.quantile(imp, 0.99, axis=0)
            imp = np.clip(imp, self.lo_, self.hi_)
        self.means_ = np.mean(imp, axis=0)
        stds = np.std(imp, axis=0)
        self.stds_ = np.where(stds < 1e-12, 1.0, stds)
        return (imp - self.means_) / self.stds_

    def transform(self, X: np.ndarray) -> np.ndarray:
        imp = X.copy()
        if self.winsorize and self.lo_ is not None and self.hi_ is not None:
            imp = np.clip(imp, self.lo_, self.hi_)
        return (imp - self.means_) / self.stds_


def run_m6_risk_benchmark(csv_path: Path) -> dict[str, Any]:
    df = pd.read_csv(csv_path)
    y = df.iloc[:, 0].to_numpy(dtype=int)
    feat_names = tuple(c.strip() for c in df.columns[1:])
    X = df.iloc[:, 1:].to_numpy(dtype=float)

    tv_idx, te_idx = stratified_train_test_split(y, test_size=0.20, random_state=42)
    X_tv, y_tv = X[tv_idx], y[tv_idx]
    X_te, y_te = X[te_idx], y[te_idx]

    folds = stratified_kfold_indices(y_tv, n_splits=5, seed=42)
    cv_scores: dict[str, list[dict[str, float]]] = {"logistic_regression": [], "random_forest": [], "gradient_boosting": []}

    for tr_f, va_f in folds:
        p_lin = _SimpleFoldPrep(winsorize=True)
        X_tr_l, X_va_l = p_lin.fit_transform(X_tv[tr_f]), p_lin.transform(X_tv[va_f])
        w, b = fit_lr(X_tr_l, y_tv[tr_f])
        pr_lr = 1.0 / (1.0 + np.exp(-np.clip(X_va_l @ w + b, -20.0, 20.0)))
        m_lr = classification_metrics(y_tv[va_f], (pr_lr >= 0.5).astype(int), pr_lr)
        cv_scores["logistic_regression"].append({"roc_auc": m_lr["roc_auc"], "pr_auc": pr_auc_binary(y_tv[va_f], pr_lr), "macro_f1": m_lr["macro_f1"]})

        p_tr = _SimpleFoldPrep(winsorize=False)
        X_tr_t, X_va_t = p_tr.fit_transform(X_tv[tr_f]), p_tr.transform(X_tv[va_f])
        rf = TunedRandomForest(n_estimators=50, max_depth=8, random_state=42).fit(X_tr_t, y_tv[tr_f])
        pr_rf = rf.predict_proba(X_va_t)
        m_rf = classification_metrics(y_tv[va_f], (pr_rf >= 0.5).astype(int), pr_rf)
        cv_scores["random_forest"].append({"roc_auc": m_rf["roc_auc"], "pr_auc": pr_auc_binary(y_tv[va_f], pr_rf), "macro_f1": m_rf["macro_f1"]})

        gb = PureNumpyGBDT(n_estimators=100, learning_rate=0.06, max_depth=4, random_state=42).fit(X_tr_t, y_tv[tr_f])
        pr_gb = gb.predict_proba(X_va_t)
        m_gb = classification_metrics(y_tv[va_f], (pr_gb >= 0.20).astype(int), pr_gb)
        cv_scores["gradient_boosting"].append({"roc_auc": m_gb["roc_auc"], "pr_auc": pr_auc_binary(y_tv[va_f], pr_gb), "macro_f1": m_gb["macro_f1"]})

    cv_agg = {
        k: {m: {"mean": round(float(np.mean([v[m] for v in vals])), 4), "std": round(float(np.std([v[m] for v in vals])), 4)} for m in ("roc_auc", "pr_auc", "macro_f1")}
        for k, vals in cv_scores.items()
    }

    # Final untouched test evaluation
    test_out: dict[str, Any] = {}

    p_lin_f = _SimpleFoldPrep(winsorize=True)
    X_tv_l, X_te_l = p_lin_f.fit_transform(X_tv), p_lin_f.transform(X_te)
    t0 = time.perf_counter()
    w, b = fit_lr(X_tv_l, y_tv)
    pr_lr_te = 1.0 / (1.0 + np.exp(-np.clip(X_te_l @ w + b, -20.0, 20.0)))
    m_lr_te = classification_metrics(y_te, (pr_lr_te >= 0.5).astype(int), pr_lr_te)
    m_lr_te["pr_auc"] = round(pr_auc_binary(y_te, pr_lr_te), 4)
    test_out["logistic_regression"] = {"metrics": m_lr_te, "runtime_ms": round((time.perf_counter() - t0) * 1000.0, 2)}

    p_tr_f = _SimpleFoldPrep(winsorize=False)
    X_tv_t, X_te_t = p_tr_f.fit_transform(X_tv), p_tr_f.transform(X_te)

    t1 = time.perf_counter()
    rf_f = TunedRandomForest(n_estimators=50, max_depth=8, random_state=42).fit(X_tv_t, y_tv)
    pr_rf_te = rf_f.predict_proba(X_te_t)
    m_rf_te = classification_metrics(y_te, (pr_rf_te >= 0.5).astype(int), pr_rf_te)
    m_rf_te["pr_auc"] = round(pr_auc_binary(y_te, pr_rf_te), 4)
    test_out["random_forest"] = {"metrics": m_rf_te, "runtime_ms": round((time.perf_counter() - t1) * 1000.0, 2)}

    t2 = time.perf_counter()
    gb_f = PureNumpyGBDT(n_estimators=100, learning_rate=0.06, max_depth=4, random_state=42).fit(X_tv_t, y_tv)
    pr_gb_te = gb_f.predict_proba(X_te_t)
    m_gb_te = classification_metrics(y_te, (pr_gb_te >= 0.20).astype(int), pr_gb_te)
    m_gb_te["pr_auc"] = round(pr_auc_binary(y_te, pr_gb_te), 4)
    test_out["gradient_boosting"] = {"metrics": m_gb_te, "runtime_ms": round((time.perf_counter() - t2) * 1000.0, 2)}

    # Unsupervised Isolation Forest & LOF on train_val -> untouched test
    t3 = time.perf_counter()
    tv_dicts = [{feat_names[j]: float(X_tv[i, j]) for j in range(len(feat_names))} for i in range(len(y_tv))]
    te_dicts = [{feat_names[j]: float(X_te[i, j]) for j in range(len(feat_names))} for i in range(len(y_te))]
    iforest = IsolationForestDetector(n_estimators=100, contamination=0.05, random_state=42, feature_names=feat_names).fit(tv_dicts)
    pr_if_te = iforest.score_samples(te_dicts)
    m_if_te = classification_metrics(y_te, (pr_if_te >= iforest.threshold_).astype(int), pr_if_te)
    m_if_te["pr_auc"] = round(pr_auc_binary(y_te, pr_if_te), 4)
    test_out["isolation_forest"] = {"metrics": m_if_te, "runtime_ms": round((time.perf_counter() - t3) * 1000.0, 2)}

    t4 = time.perf_counter()
    rng = np.random.default_rng(42)
    sub_idx = rng.choice(len(X_tv_t), size=1000, replace=False)
    lof_tr = lof_scores(X_tv_t[sub_idx], X_tv_t[sub_idx], k=15)
    lof_thresh = float(np.quantile(lof_tr, 0.95))
    lof_te = lof_scores(X_tv_t[sub_idx], X_te_t, k=15)
    m_lof_te = classification_metrics(y_te, (lof_te >= lof_thresh).astype(int), lof_te)
    m_lof_te["pr_auc"] = round(pr_auc_binary(y_te, lof_te), 4)
    test_out["local_outlier_factor"] = {"metrics": m_lof_te, "runtime_ms": round((time.perf_counter() - t4) * 1000.0, 2)}

    return {
        "dataset": "UCI Taiwanese Bankruptcy Prediction (1999-2009)",
        "licence": "CC BY 4.0",
        "n_rows": int(len(y)),
        "n_features": int(len(feat_names)),
        "pos_rate": round(float(np.mean(y)), 4),
        "splits": {"train_val": int(len(y_tv)), "test": int(len(y_te)), "seed": 42},
        "cv_5fold": cv_agg,
        "untouched_test": test_out,
    }


if __name__ == "__main__":
    p = Path(__file__).resolve().parents[3] / "datasets/m6_risk/raw/taiwanese_bankruptcy/data.csv"
    print(json.dumps(run_m6_risk_benchmark(p), indent=2))

