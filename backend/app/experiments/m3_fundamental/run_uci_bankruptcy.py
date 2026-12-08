"""M3 Experiment: UCI Polish Companies Bankruptcy Dataset evaluation.

Evaluates:
1. Altman Z''-Score (book-value non-manufacturing formula using UCI Attr3, Attr6, Attr7, Attr10/Attr2)
2. Logistic Regression (pure-NumPy, class-weighted, train-only preprocessing)
3. Random Forest (pure-NumPy bagged decision trees, train-only preprocessing)
4. Isolation Forest (unsupervised anomaly detection evaluated against bankruptcy labels)
5. XGBoost (NOT EVALUATED - optional dependency not installed in backend/requirements.txt)

Important: UCI Polish Companies Bankruptcy represents Polish enterprises (2000-2013).
Results do NOT generalize to Indian (NSE/BSE) or US equities.
"""
from __future__ import annotations

import json
import math
from pathlib import Path
import time
from typing import Any

import numpy as np

from app.algorithms.common.evaluation import classification_metrics
from app.algorithms.common.preprocessing import LeakageSafePreprocessor, stratified_train_test_split
from app.algorithms.fundamental.anomalies import IsolationForestDetector


def load_arff(path: Path) -> tuple[list[str], np.ndarray, np.ndarray]:
    attrs: list[str] = []
    rows_x: list[list[float]] = []
    rows_y: list[int] = []
    in_data = False
    for raw in path.read_text(encoding="utf-8", errors="ignore").splitlines():
        line = raw.strip()
        if not line or line.startswith("%"):
            continue
        if not in_data:
            low = line.lower()
            if low.startswith("@attribute"):
                parts = line.split()
                attrs.append(parts[1])
            elif low == "@data":
                in_data = True
            continue
        parts = [p.strip() for p in line.split(",")]
        if len(parts) != len(attrs):
            continue
        vals = [np.nan if p in ("?", "") else float(p) for p in parts[:-1]]
        label = int(float(parts[-1]))
        rows_x.append(vals)
        rows_y.append(label)
    return attrs[:-1], np.asarray(rows_x, dtype=float), np.asarray(rows_y, dtype=int)


def pr_auc_binary(y_true: np.ndarray, y_score: np.ndarray) -> float:
    order = np.argsort(-y_score, kind="mergesort")
    yt = y_true[order]
    tp = np.cumsum(yt == 1)
    fp = np.cumsum(yt == 0)
    total_pos = int(np.sum(yt == 1))
    if total_pos == 0:
        return 0.0
    precision = tp / np.maximum(tp + fp, 1)
    recall = tp / total_pos
    # Stepwise average precision
    recall_prev = np.concatenate(([0.0], recall[:-1]))
    return float(np.sum((recall - recall_prev) * precision))


class _CartTree:
    def __init__(self, max_depth: int = 6, min_samples_leaf: int = 10, max_features: int = 8, rng: np.random.Generator | None = None) -> None:
        self.max_depth = max_depth
        self.min_samples_leaf = min_samples_leaf
        self.max_features = max_features
        self.rng = rng or np.random.default_rng(42)
        self.feat: int | None = None
        self.thresh: float = 0.0
        self.prob: float = 0.0
        self.left: _CartTree | None = None
        self.right: _CartTree | None = None

    def fit(self, X: np.ndarray, y: np.ndarray, sample_weight: np.ndarray, depth: int = 0) -> "_CartTree":
        w_sum = float(np.sum(sample_weight))
        self.prob = float(np.sum(sample_weight[y == 1]) / w_sum) if w_sum > 0 else float(np.mean(y))
        if depth >= self.max_depth or len(y) < 2 * self.min_samples_leaf or len(np.unique(y)) == 1:
            return self

        n, d = X.shape
        feat_idx = self.rng.choice(d, size=min(self.max_features, d), replace=False)
        best_gini = float("inf")
        best_feat = None
        best_thresh = 0.0

        for f in feat_idx:
            col = X[:, f]
            qs = np.unique(np.quantile(col, [0.15, 0.3, 0.5, 0.7, 0.85]))
            for t in qs:
                left_mask = col <= t
                n_left = int(np.sum(left_mask))
                n_right = n - n_left
                if n_left < self.min_samples_leaf or n_right < self.min_samples_leaf:
                    continue
                wl = sample_weight[left_mask]
                wr = sample_weight[~left_mask]
                wl_s, wr_s = float(np.sum(wl)), float(np.sum(wr))
                if wl_s <= 0 or wr_s <= 0:
                    continue
                pl = float(np.sum(wl[y[left_mask] == 1]) / wl_s)
                pr = float(np.sum(wr[y[~left_mask] == 1]) / wr_s)
                gl = 2.0 * pl * (1.0 - pl)
                gr = 2.0 * pr * (1.0 - pr)
                gini = (wl_s * gl + wr_s * gr) / w_sum
                if gini < best_gini:
                    best_gini = gini
                    best_feat = int(f)
                    best_thresh = float(t)

        if best_feat is None:
            return self
        mask = X[:, best_feat] <= best_thresh
        self.feat = best_feat
        self.thresh = best_thresh
        self.left = _CartTree(self.max_depth, self.min_samples_leaf, self.max_features, self.rng).fit(X[mask], y[mask], sample_weight[mask], depth + 1)
        self.right = _CartTree(self.max_depth, self.min_samples_leaf, self.max_features, self.rng).fit(X[~mask], y[~mask], sample_weight[~mask], depth + 1)
        return self

    def predict_one(self, x: np.ndarray) -> float:
        if self.feat is None or self.left is None or self.right is None:
            return self.prob
        return self.left.predict_one(x) if x[self.feat] <= self.thresh else self.right.predict_one(x)


class PureNumpyRandomForest:
    def __init__(self, n_estimators: int = 25, max_depth: int = 6, random_state: int = 42) -> None:
        self.n_estimators = n_estimators
        self.max_depth = max_depth
        self.random_state = random_state
        self.trees: list[_CartTree] = []

    def fit(self, X: np.ndarray, y: np.ndarray) -> "PureNumpyRandomForest":
        rng = np.random.default_rng(self.random_state)
        n, d = X.shape
        pos_w = n / (2.0 * max(1, int(np.sum(y == 1))))
        neg_w = n / (2.0 * max(1, int(np.sum(y == 0))))
        weights = np.where(y == 1, pos_w, neg_w)
        self.trees = []
        max_feat = max(1, int(math.sqrt(d)))
        for _ in range(self.n_estimators):
            idx = rng.choice(n, size=n, replace=True)
            tree = _CartTree(max_depth=self.max_depth, min_samples_leaf=15, max_features=max_feat, rng=rng)
            tree.fit(X[idx], y[idx], weights[idx])
            self.trees.append(tree)
        return self

    def predict_proba(self, X: np.ndarray) -> np.ndarray:
        probs = np.zeros(X.shape[0], dtype=float)
        for i in range(X.shape[0]):
            probs[i] = float(np.mean([t.predict_one(X[i]) for t in self.trees]))
        return probs


def run_uci_experiment(arff_path: Path) -> dict[str, Any]:
    feature_names, X_raw, y = load_arff(arff_path)
    missing_cells = int(np.sum(np.isnan(X_raw)))
    total_cells = int(X_raw.size)

    # Deduplicate exact feature+label rows for hygiene check (report count without altering raw)
    train_idx, test_idx = stratified_train_test_split(y, test_size=0.20, random_state=42)
    rows = [{feature_names[j]: (None if np.isnan(X_raw[i, j]) else float(X_raw[i, j])) for j in range(len(feature_names))} for i in range(len(y))]

    train_rows = [rows[i] for i in train_idx]
    test_rows = [rows[i] for i in test_idx]
    y_train, y_test = y[train_idx], y[test_idx]

    prep = LeakageSafePreprocessor(tuple(feature_names))
    X_train = prep.fit_transform(train_rows)
    X_test = prep.transform(test_rows)

    results: dict[str, Any] = {
        "dataset": arff_path.name,
        "n_rows": int(len(y)),
        "n_features": int(len(feature_names)),
        "missing_cells": missing_cells,
        "missing_rate": round(missing_cells / max(1, total_cells), 4),
        "class_distribution": {"non_bankrupt_0": int(np.sum(y == 0)), "bankrupt_1": int(np.sum(y == 1))},
        "positive_rate": round(float(np.mean(y)), 4),
        "split": {"train": int(len(y_train)), "test": int(len(y_test)), "seed": 42},
        "models": {},
    }

    # 1. Altman Z''-Score Proxy (Attr3=WC/TA, Attr6=RE/TA, Attr7=EBIT/TA, Attr10=Eq/TA, Attr2=Liab/TA)
    t0 = time.perf_counter()
    x1 = X_raw[test_idx, 2]   # Attr3
    x2 = X_raw[test_idx, 5]   # Attr6
    x3 = X_raw[test_idx, 6]   # Attr7
    liab_ta = X_raw[test_idx, 1]  # Attr2
    eq_ta = X_raw[test_idx, 9]    # Attr10
    valid_mask = (~np.isnan(x1)) & (~np.isnan(x2)) & (~np.isnan(x3)) & (~np.isnan(liab_ta)) & (~np.isnan(eq_ta)) & (np.abs(liab_ta) > 1e-9)
    z_vals = 6.56 * x1[valid_mask] + 3.26 * x2[valid_mask] + 6.72 * x3[valid_mask] + 1.05 * (eq_ta[valid_mask] / liab_ta[valid_mask])
    z_pred = (z_vals < 1.10).astype(int)
    z_score_prob = 1.0 / (1.0 + np.exp(np.clip(z_vals - 1.10, -20.0, 20.0)))
    m_z = classification_metrics(y_test[valid_mask], z_pred, z_score_prob)
    m_z["pr_auc"] = round(pr_auc_binary(y_test[valid_mask], z_score_prob), 4)
    m_z["evaluated_rows"] = int(np.sum(valid_mask))
    results["models"]["altman_z_double_prime"] = {"metrics": m_z, "runtime_ms": round((time.perf_counter() - t0) * 1000.0, 2)}

    # 2. Logistic Regression (class-weighted L2-regularized)
    t1 = time.perf_counter()
    n_tr, d = X_train.shape
    pos_w = n_tr / (2.0 * max(1, int(np.sum(y_train == 1))))
    neg_w = n_tr / (2.0 * max(1, int(np.sum(y_train == 0))))
    w_vec = np.where(y_train == 1, pos_w, neg_w)
    w = np.zeros(d, dtype=float)
    b = 0.0
    for _ in range(500):
        logits = np.clip(X_train @ w + b, -25.0, 25.0)
        probs = 1.0 / (1.0 + np.exp(-logits))
        err = (probs - y_train) * w_vec
        w -= 0.1 * ((X_train.T @ err) / n_tr + (5.0 / n_tr) * w)
        b -= 0.1 * float(np.mean(err))
    lr_probs = 1.0 / (1.0 + np.exp(-np.clip(X_test @ w + b, -25.0, 25.0)))
    lr_preds = (lr_probs >= 0.5).astype(int)
    m_lr = classification_metrics(y_test, lr_preds, lr_probs)
    m_lr["pr_auc"] = round(pr_auc_binary(y_test, lr_probs), 4)
    results["models"]["logistic_regression"] = {"metrics": m_lr, "runtime_ms": round((time.perf_counter() - t1) * 1000.0, 2)}

    # 3. Pure-NumPy Random Forest
    t2 = time.perf_counter()
    rf = PureNumpyRandomForest(n_estimators=25, max_depth=6, random_state=42).fit(X_train, y_train)
    rf_probs = rf.predict_proba(X_test)
    rf_preds = (rf_probs >= 0.5).astype(int)
    m_rf = classification_metrics(y_test, rf_preds, rf_probs)
    m_rf["pr_auc"] = round(pr_auc_binary(y_test, rf_probs), 4)
    results["models"]["random_forest"] = {"metrics": m_rf, "runtime_ms": round((time.perf_counter() - t2) * 1000.0, 2)}

    # 4. Isolation Forest (unsupervised anomaly detector)
    t3 = time.perf_counter()
    iforest = IsolationForestDetector(n_estimators=100, contamination=0.05, random_state=42, feature_names=tuple(feature_names)).fit(train_rows)
    if_scores = iforest.score_samples(test_rows)
    if_preds = (if_scores >= iforest.threshold_).astype(int)
    m_if = classification_metrics(y_test, if_preds, if_scores)
    m_if["pr_auc"] = round(pr_auc_binary(y_test, if_scores), 4)
    results["models"]["isolation_forest"] = {"metrics": m_if, "runtime_ms": round((time.perf_counter() - t3) * 1000.0, 2)}

    # 5. XGBoost
    results["models"]["xgboost"] = {"status": "NOT EVALUATED", "reason": "xgboost is not installed in backend/requirements.txt"}
    return results


if __name__ == "__main__":
    p = Path(__file__).resolve().parents[3] / "datasets/m3_fundamental/raw/polish_bankruptcy/1year.arff"
    print(json.dumps(run_uci_experiment(p), indent=2))

