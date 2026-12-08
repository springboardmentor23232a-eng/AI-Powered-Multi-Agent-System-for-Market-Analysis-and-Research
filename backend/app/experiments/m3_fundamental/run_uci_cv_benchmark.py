"""M3 Leakage-Free 5-Fold CV & Untouched Test-Set Benchmark on UCI Polish Bankruptcy.

Improvements over initial baseline:
1. Exact duplicate-row deduplication (7,027 -> 6,945 unique rows) BEFORE splitting.
2. Stratified 80/20 train_val/test split (test=1,389 untouched during model selection).
3. 5-fold stratified CV inside train_val (5,556 rows) with train-only imputation,
   winsorization (for linear LR), missingness-count feature, and standardization.
4. Compares Logistic Regression, Tuned Random Forest, Pure-NumPy Gradient Boosting (GBDT),
   Isolation Forest, and documents XGBoost as NOT EVALUATED (not installed).
"""
from __future__ import annotations

import json
import math
from pathlib import Path
import time
from typing import Any

import numpy as np

from app.algorithms.common.evaluation import classification_metrics
from app.algorithms.common.preprocessing import stratified_train_test_split
from app.algorithms.fundamental.anomalies import IsolationForestDetector
from app.experiments.m3_fundamental.run_uci_bankruptcy import load_arff, pr_auc_binary


def deduplicate_arff(X: np.ndarray, y: np.ndarray) -> tuple[np.ndarray, np.ndarray, int]:
    seen: set[tuple] = set()
    keep_idx: list[int] = []
    for i in range(len(y)):
        key = tuple(None if np.isnan(v) else round(float(v), 8) for v in X[i]) + (int(y[i]),)
        if key not in seen:
            seen.add(key)
            keep_idx.append(i)
    idx = np.asarray(keep_idx, dtype=int)
    return X[idx], y[idx], len(y) - len(idx)


def stratified_kfold_indices(y: np.ndarray, n_splits: int = 5, seed: int = 42) -> list[tuple[np.ndarray, np.ndarray]]:
    rng = np.random.default_rng(seed)
    folds: list[list[int]] = [[] for _ in range(n_splits)]
    for cls in np.unique(y):
        idx = np.where(y == cls)[0].copy()
        rng.shuffle(idx)
        for i, val in enumerate(idx):
            folds[i % n_splits].append(int(val))
    out = []
    all_idx = np.arange(len(y))
    for k in range(n_splits):
        val_idx = np.asarray(sorted(folds[k]), dtype=int)
        tr_mask = np.ones(len(y), dtype=bool)
        tr_mask[val_idx] = False
        out.append((all_idx[tr_mask], val_idx))
    return out


class TabularFoldPreprocessor:
    """Train-only median imputation, missingness summary, optional winsorization, and z-score."""

    def __init__(self, winsorize: bool = False) -> None:
        self.winsorize = winsorize
        self.medians_: np.ndarray | None = None
        self.lo_: np.ndarray | None = None
        self.hi_: np.ndarray | None = None
        self.means_: np.ndarray | None = None
        self.stds_: np.ndarray | None = None

    def _augment(self, X: np.ndarray) -> np.ndarray:
        miss_count = np.sum(np.isnan(X), axis=1, keepdims=True).astype(float)
        miss_37 = np.isnan(X[:, 36:37]).astype(float)
        miss_21 = np.isnan(X[:, 20:21]).astype(float)
        return np.hstack([X, miss_count, miss_37, miss_21])

    def fit_transform(self, X: np.ndarray) -> np.ndarray:
        Xa = self._augment(X)
        d = Xa.shape[1]
        med = np.zeros(d, dtype=float)
        for j in range(d):
            col = Xa[:, j]
            valid = col[~np.isnan(col)]
            med[j] = float(np.median(valid)) if len(valid) else 0.0
        imp = np.where(np.isnan(Xa), med, Xa)
        if self.winsorize:
            lo = np.quantile(imp, 0.01, axis=0)
            hi = np.quantile(imp, 0.99, axis=0)
            imp = np.clip(imp, lo, hi)
            self.lo_, self.hi_ = lo, hi
        means = np.mean(imp, axis=0)
        stds = np.where(np.std(imp, axis=0) < 1e-12, 1.0, np.std(imp, axis=0))
        self.medians_, self.means_, self.stds_ = med, means, stds
        return (imp - means) / stds

    def transform(self, X: np.ndarray) -> np.ndarray:
        Xa = self._augment(X)
        imp = np.where(np.isnan(Xa), self.medians_, Xa)
        if self.winsorize and self.lo_ is not None and self.hi_ is not None:
            imp = np.clip(imp, self.lo_, self.hi_)
        return (imp - self.means_) / self.stds_


class _RegTree:
    """Fast MSE regression tree for Gradient Boosting using quantile candidate thresholds."""

    def __init__(self, max_depth: int = 3, min_samples_leaf: int = 15, max_features: int = 24, rng: np.random.Generator | None = None) -> None:
        self.max_depth = max_depth
        self.min_samples_leaf = min_samples_leaf
        self.max_features = max_features
        self.rng = rng or np.random.default_rng(42)
        self.feat: int | None = None
        self.thresh: float = 0.0
        self.val: float = 0.0
        self.left: _RegTree | None = None
        self.right: _RegTree | None = None

    def fit(self, X: np.ndarray, target: np.ndarray, hess: np.ndarray, depth: int = 0) -> "_RegTree":
        # Newton leaf value for weighted logistic regression: sum(grad) / sum(hess)
        h_sum = float(np.sum(hess))
        self.val = float(np.sum(target) / max(h_sum + 1.0, 1e-12))
        if depth >= self.max_depth or len(target) < 2 * self.min_samples_leaf:
            return self

        n, d = X.shape
        feat_idx = self.rng.choice(d, size=min(self.max_features, d), replace=False)
        best_gain = 0.0
        best_feat = None
        best_thresh = 0.0
        total_g = float(np.sum(target))
        parent_score = (total_g * total_g) / max(h_sum + 1.0, 1e-12)
        qs = np.linspace(0.1, 0.9, 9)

        for f in feat_idx:
            col = X[:, f]
            for t in np.unique(np.quantile(col, qs)):
                lm = col <= t
                nl = int(np.sum(lm))
                if nl < self.min_samples_leaf or (n - nl) < self.min_samples_leaf:
                    continue
                gl = float(np.sum(target[lm]))
                hl = float(np.sum(hess[lm]))
                gr = total_g - gl
                hr = h_sum - hl
                gain = (gl * gl) / max(hl + 1.0, 1e-12) + (gr * gr) / max(hr + 1.0, 1e-12) - parent_score
                if gain > best_gain:
                    best_gain = gain
                    best_feat = int(f)
                    best_thresh = float(t)

        if best_feat is None:
            return self
        mask = X[:, best_feat] <= best_thresh
        self.feat = best_feat
        self.thresh = best_thresh
        self.left = _RegTree(self.max_depth, self.min_samples_leaf, self.max_features, self.rng).fit(X[mask], target[mask], hess[mask], depth + 1)
        self.right = _RegTree(self.max_depth, self.min_samples_leaf, self.max_features, self.rng).fit(X[~mask], target[~mask], hess[~mask], depth + 1)
        return self

    def predict(self, X: np.ndarray) -> np.ndarray:
        if self.feat is None or self.left is None or self.right is None:
            return np.full(X.shape[0], self.val, dtype=float)
        out = np.empty(X.shape[0], dtype=float)
        m = X[:, self.feat] <= self.thresh
        if np.any(m):
            out[m] = self.left.predict(X[m])
        if np.any(~m):
            out[~m] = self.right.predict(X[~m])
        return out


class PureNumpyGBDT:
    """Pure-NumPy Newton Gradient Boosted Decision Trees for binary classification."""

    def __init__(self, n_estimators: int = 80, learning_rate: float = 0.08, max_depth: int = 3, subsample: float = 0.8, random_state: int = 42) -> None:
        self.n_estimators = n_estimators
        self.learning_rate = learning_rate
        self.max_depth = max_depth
        self.subsample = subsample
        self.random_state = random_state
        self.base_score_: float = 0.0
        self.trees_: list[_RegTree] = []

    def fit(self, X: np.ndarray, y: np.ndarray) -> "PureNumpyGBDT":
        rng = np.random.default_rng(self.random_state)
        p0 = float(np.clip(np.mean(y), 1e-4, 1.0 - 1e-4))
        self.base_score_ = math.log(p0 / (1.0 - p0))
        F = np.full(len(y), self.base_score_, dtype=float)
        self.trees_ = []
        n, d = X.shape
        m_sub = max(10, int(n * self.subsample))
        max_feat = max(8, int(d * 0.4))

        for _ in range(self.n_estimators):
            probs = 1.0 / (1.0 + np.exp(-np.clip(F, -20.0, 20.0)))
            grad = y - probs
            hess = np.maximum(probs * (1.0 - probs), 1e-6)
            sub_idx = rng.choice(n, size=m_sub, replace=False)
            tree = _RegTree(max_depth=self.max_depth, min_samples_leaf=15, max_features=max_feat, rng=rng)
            tree.fit(X[sub_idx], grad[sub_idx], hess[sub_idx])
            F += self.learning_rate * tree.predict(X)
            self.trees_.append(tree)
        return self

    def predict_proba(self, X: np.ndarray) -> np.ndarray:
        F = np.full(X.shape[0], self.base_score_, dtype=float)
        for tree in self.trees_:
            F += self.learning_rate * tree.predict(X)
        return 1.0 / (1.0 + np.exp(-np.clip(F, -20.0, 20.0)))


class TunedRandomForest:
    def __init__(self, n_estimators: int = 50, max_depth: int = 8, random_state: int = 42) -> None:
        self.n_estimators = n_estimators
        self.max_depth = max_depth
        self.random_state = random_state
        self.trees: list[Any] = []

    def fit(self, X: np.ndarray, y: np.ndarray) -> "TunedRandomForest":
        from app.experiments.m3_fundamental.run_uci_bankruptcy import _CartTree

        rng = np.random.default_rng(self.random_state)
        n, d = X.shape
        pos_w = n / (2.0 * max(1, int(np.sum(y == 1))))
        neg_w = n / (2.0 * max(1, int(np.sum(y == 0))))
        weights = np.where(y == 1, pos_w, neg_w)
        self.trees = []
        max_feat = max(1, int(math.sqrt(d)) + 2)
        for _ in range(self.n_estimators):
            idx = rng.choice(n, size=n, replace=True)
            tree = _CartTree(max_depth=self.max_depth, min_samples_leaf=10, max_features=max_feat, rng=rng)
            tree.fit(X[idx], y[idx], weights[idx])
            self.trees.append(tree)
        return self

    def predict_proba(self, X: np.ndarray) -> np.ndarray:
        probs = np.zeros(X.shape[0], dtype=float)
        for i in range(X.shape[0]):
            probs[i] = float(np.mean([t.predict_one(X[i]) for t in self.trees]))
        return probs


def fit_lr(X: np.ndarray, y: np.ndarray) -> tuple[np.ndarray, float]:
    n, d = X.shape
    pos_w = n / (2.0 * max(1, int(np.sum(y == 1))))
    neg_w = n / (2.0 * max(1, int(np.sum(y == 0))))
    w_vec = np.where(y == 1, pos_w, neg_w)
    w = np.zeros(d, dtype=float)
    b = 0.0
    for _ in range(600):
        probs = 1.0 / (1.0 + np.exp(-np.clip(X @ w + b, -20.0, 20.0)))
        err = (probs - y) * w_vec
        w -= 0.08 * ((X.T @ err) / n + (10.0 / n) * w)
        b -= 0.08 * float(np.mean(err))
    return w, b


def run_cv_and_test(arff_path: Path) -> dict[str, Any]:
    names, X_raw, y_raw = load_arff(arff_path)
    X_dedup, y_dedup, n_dups = deduplicate_arff(X_raw, y_raw)

    # Stratified 80/20 split; test set untouched until final evaluation
    tv_idx, te_idx = stratified_train_test_split(y_dedup, test_size=0.20, random_state=42)
    X_tv, y_tv = X_dedup[tv_idx], y_dedup[tv_idx]
    X_te, y_te = X_dedup[te_idx], y_dedup[te_idx]

    folds = stratified_kfold_indices(y_tv, n_splits=5, seed=42)
    cv_summary: dict[str, list[dict[str, float]]] = {"logistic_regression": [], "random_forest": [], "gradient_boosting": []}

    for tr_f, va_f in folds:
        prep_lin = TabularFoldPreprocessor(winsorize=True)
        X_tr_lin = prep_lin.fit_transform(X_tv[tr_f])
        X_va_lin = prep_lin.transform(X_tv[va_f])
        w, b = fit_lr(X_tr_lin, y_tv[tr_f])
        p_lr = 1.0 / (1.0 + np.exp(-np.clip(X_va_lin @ w + b, -20.0, 20.0)))
        m_lr = classification_metrics(y_tv[va_f], (p_lr >= 0.5).astype(int), p_lr)
        cv_summary["logistic_regression"].append({"roc_auc": m_lr["roc_auc"], "pr_auc": pr_auc_binary(y_tv[va_f], p_lr), "macro_f1": m_lr["macro_f1"]})

        prep_tree = TabularFoldPreprocessor(winsorize=False)
        X_tr_t = prep_tree.fit_transform(X_tv[tr_f])
        X_va_t = prep_tree.transform(X_tv[va_f])

        rf = TunedRandomForest(n_estimators=50, max_depth=8, random_state=42).fit(X_tr_t, y_tv[tr_f])
        p_rf = rf.predict_proba(X_va_t)
        m_rf = classification_metrics(y_tv[va_f], (p_rf >= 0.5).astype(int), p_rf)
        cv_summary["random_forest"].append({"roc_auc": m_rf["roc_auc"], "pr_auc": pr_auc_binary(y_tv[va_f], p_rf), "macro_f1": m_rf["macro_f1"]})

        gb = PureNumpyGBDT(n_estimators=80, learning_rate=0.08, max_depth=3, random_state=42).fit(X_tr_t, y_tv[tr_f])
        p_gb = gb.predict_proba(X_va_t)
        m_gb = classification_metrics(y_tv[va_f], (p_gb >= 0.20).astype(int), p_gb)
        cv_summary["gradient_boosting"].append({"roc_auc": m_gb["roc_auc"], "pr_auc": pr_auc_binary(y_tv[va_f], p_gb), "macro_f1": m_gb["macro_f1"]})

    cv_agg = {}
    for k, vals in cv_summary.items():
        cv_agg[k] = {
            metric: {"mean": round(float(np.mean([v[metric] for v in vals])), 4), "std": round(float(np.std([v[metric] for v in vals])), 4)}
            for metric in ("roc_auc", "pr_auc", "macro_f1")
        }

    # Final untouched test-set evaluation (trained on full X_tv)
    test_results: dict[str, Any] = {}
    t0 = time.perf_counter()
    prep_lin_full = TabularFoldPreprocessor(winsorize=True)
    X_tv_lin = prep_lin_full.fit_transform(X_tv)
    X_te_lin = prep_lin_full.transform(X_te)
    w, b = fit_lr(X_tv_lin, y_tv)
    p_lr_te = 1.0 / (1.0 + np.exp(-np.clip(X_te_lin @ w + b, -20.0, 20.0)))
    m_lr_te = classification_metrics(y_te, (p_lr_te >= 0.5).astype(int), p_lr_te)
    m_lr_te["pr_auc"] = round(pr_auc_binary(y_te, p_lr_te), 4)
    test_results["logistic_regression"] = {"metrics": m_lr_te, "runtime_ms": round((time.perf_counter() - t0) * 1000.0, 2)}

    prep_tree_full = TabularFoldPreprocessor(winsorize=False)
    X_tv_t = prep_tree_full.fit_transform(X_tv)
    X_te_t = prep_tree_full.transform(X_te)

    t1 = time.perf_counter()
    rf_full = TunedRandomForest(n_estimators=50, max_depth=8, random_state=42).fit(X_tv_t, y_tv)
    p_rf_te = rf_full.predict_proba(X_te_t)
    m_rf_te = classification_metrics(y_te, (p_rf_te >= 0.5).astype(int), p_rf_te)
    m_rf_te["pr_auc"] = round(pr_auc_binary(y_te, p_rf_te), 4)
    test_results["random_forest"] = {"metrics": m_rf_te, "runtime_ms": round((time.perf_counter() - t1) * 1000.0, 2)}

    t2 = time.perf_counter()
    gb_full = PureNumpyGBDT(n_estimators=80, learning_rate=0.08, max_depth=3, random_state=42).fit(X_tv_t, y_tv)
    p_gb_te = gb_full.predict_proba(X_te_t)
    m_gb_te = classification_metrics(y_te, (p_gb_te >= 0.20).astype(int), p_gb_te)
    m_gb_te["pr_auc"] = round(pr_auc_binary(y_te, p_gb_te), 4)
    test_results["gradient_boosting"] = {"metrics": m_gb_te, "runtime_ms": round((time.perf_counter() - t2) * 1000.0, 2)}

    # Isolation Forest on deduplicated rows
    t3 = time.perf_counter()
    tv_dicts = [{names[j]: (None if np.isnan(X_tv[i, j]) else float(X_tv[i, j])) for j in range(len(names))} for i in range(len(y_tv))]
    te_dicts = [{names[j]: (None if np.isnan(X_te[i, j]) else float(X_te[i, j])) for j in range(len(names))} for i in range(len(y_te))]
    iforest = IsolationForestDetector(n_estimators=100, contamination=0.05, random_state=42, feature_names=tuple(names)).fit(tv_dicts)
    p_if_te = iforest.score_samples(te_dicts)
    m_if_te = classification_metrics(y_te, (p_if_te >= iforest.threshold_).astype(int), p_if_te)
    m_if_te["pr_auc"] = round(pr_auc_binary(y_te, p_if_te), 4)
    test_results["isolation_forest"] = {"metrics": m_if_te, "runtime_ms": round((time.perf_counter() - t3) * 1000.0, 2)}

    return {
        "raw_rows": int(len(y_raw)),
        "exact_duplicates_removed": int(n_dups),
        "unique_rows": int(len(y_dedup)),
        "train_val_n": int(len(y_tv)),
        "test_n": int(len(y_te)),
        "cv_5fold": cv_agg,
        "untouched_test": test_results,
        "xgboost": {"status": "NOT EVALUATED", "reason": "xgboost not installed in backend/requirements.txt"},
    }


if __name__ == "__main__":
    p = Path(__file__).resolve().parents[3] / "datasets/m3_fundamental/raw/polish_bankruptcy/1year.arff"
    print(json.dumps(run_cv_and_test(p), indent=2))

