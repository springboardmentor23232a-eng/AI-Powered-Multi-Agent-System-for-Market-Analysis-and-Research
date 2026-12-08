"""Supervised financial-distress classifiers and blockage guards for M3."""
from __future__ import annotations

import importlib.util
from typing import Any

import numpy as np

from app.algorithms.common.dataset import FEATURE_NAMES
from app.algorithms.common.evaluation import ExperimentRecord, classification_metrics
from app.algorithms.common.preprocessing import LeakageSafePreprocessor, stratified_train_test_split


class BlockedClassifierError(RuntimeError):
    """Raised when a supervised distress model cannot be trained legally/reproducibly."""


class LogisticRegressionDistress:
    """Pure-NumPy L2-regularized Logistic Regression with leakage-safe preprocessing.

    Intended for reproducible evaluation when a genuine externally labelled
    financial-distress dataset is supplied. Never fabricates labels.
    """

    version = "1.0.0"

    def __init__(self, lr: float = 0.1, l2: float = 1.0, max_iter: int = 400) -> None:
        self.lr = lr
        self.l2 = l2
        self.max_iter = max_iter
        self.preprocessor = LeakageSafePreprocessor(FEATURE_NAMES)
        self.weights_: np.ndarray | None = None
        self.bias_: float = 0.0

    def fit(self, rows: list[dict[str, float | None]], y: np.ndarray) -> "LogisticRegressionDistress":
        y_arr = np.asarray(y, dtype=float)
        if len(rows) != len(y_arr) or len(rows) < 4:
            raise ValueError("Need at least 4 labelled observations to fit LogisticRegressionDistress")
        if len(np.unique(y_arr)) < 2:
            raise ValueError("Need both positive and negative distress classes to fit classifier")

        X = self.preprocessor.fit_transform(rows)
        n, d = X.shape
        w = np.zeros(d, dtype=float)
        b = 0.0
        for _ in range(self.max_iter):
            logits = np.clip(X @ w + b, -30.0, 30.0)
            probs = 1.0 / (1.0 + np.exp(-logits))
            err = probs - y_arr
            grad_w = (X.T @ err) / n + (self.l2 / n) * w
            grad_b = float(np.mean(err))
            w -= self.lr * grad_w
            b -= self.lr * grad_b
        self.weights_ = w
        self.bias_ = b
        return self

    def predict_proba(self, rows: list[dict[str, float | None]]) -> np.ndarray:
        if self.weights_ is None:
            raise RuntimeError("Model must be fitted before predict_proba")
        X = self.preprocessor.transform(rows)
        logits = np.clip(X @ self.weights_ + self.bias_, -30.0, 30.0)
        return 1.0 / (1.0 + np.exp(-logits))

    def predict(self, rows: list[dict[str, float | None]], threshold: float = 0.5) -> np.ndarray:
        return (self.predict_proba(rows) >= threshold).astype(int)


def evaluate_supervised_distress_candidates(
    rows: list[dict[str, float | None]],
    labels: np.ndarray | None,
    dataset_source: str,
    test_size: float = 0.25,
    random_state: int = 42,
) -> list[ExperimentRecord]:
    """Evaluate Logistic Regression, Random Forest, and XGBoost if labelled data & libs exist."""
    if labels is None:
        reason = (
            "No labelled financial-distress ground-truth dataset is available; "
            "distress labels are never fabricated from internal scoring rules."
        )
        return [
            ExperimentRecord(
                algorithm="LogisticRegressionDistress",
                version=LogisticRegressionDistress.version,
                algorithm_type="supervised_ml",
                status="blocked",
                dataset_source=dataset_source,
                n_observations=len(rows),
                limitations=[reason],
                notes="Requires external verified distress/default labels.",
            ),
            ExperimentRecord(
                algorithm="RandomForestDistress",
                version="blocked",
                algorithm_type="supervised_ml",
                status="blocked",
                dataset_source=dataset_source,
                n_observations=len(rows),
                limitations=[
                    reason,
                    "scikit-learn is not installed in backend/requirements.txt.",
                ],
                notes="Blocked on both labelled dataset and optional sklearn dependency.",
            ),
            ExperimentRecord(
                algorithm="XGBoostDistress",
                version="blocked",
                algorithm_type="supervised_ml",
                status="blocked",
                dataset_source=dataset_source,
                n_observations=len(rows),
                limitations=[
                    reason,
                    "xgboost is not installed in backend/requirements.txt.",
                ],
                notes="Blocked on both labelled dataset and optional xgboost dependency.",
            ),
        ]

    y = np.asarray(labels, dtype=int)
    train_idx, test_idx = stratified_train_test_split(y, test_size=test_size, random_state=random_state)
    train_rows = [rows[i] for i in train_idx]
    test_rows = [rows[i] for i in test_idx]
    y_train, y_test = y[train_idx], y[test_idx]

    results: list[ExperimentRecord] = []

    lr_model = LogisticRegressionDistress().fit(train_rows, y_train)
    lr_probs = lr_model.predict_proba(test_rows)
    lr_preds = (lr_probs >= 0.5).astype(int)
    results.append(
        ExperimentRecord(
            algorithm="LogisticRegressionDistress",
            version=LogisticRegressionDistress.version,
            algorithm_type="supervised_ml",
            status="implemented",
            dataset_source=dataset_source,
            n_observations=len(rows),
            metrics=classification_metrics(y_test, lr_preds, lr_probs),
            notes="Evaluated on untouched stratified test split with train-only preprocessing.",
        )
    )

    for name, pkg in (("RandomForestDistress", "sklearn"), ("XGBoostDistress", "xgboost")):
        if importlib.util.find_spec(pkg) is None:
            results.append(
                ExperimentRecord(
                    algorithm=name,
                    version="blocked",
                    algorithm_type="supervised_ml",
                    status="blocked",
                    dataset_source=dataset_source,
                    n_observations=len(rows),
                    limitations=[f"Optional dependency '{pkg}' is not installed."],
                )
            )
    return results

