"""Unsupervised Isolation Forest financial anomaly detection for M3.

Implements Liu, Ting & Zhou (2008) Isolation Forest in pure NumPy with
leakage-safe train-only preprocessing. Flags unusual financial profiles
for analyst review without equating anomalies with fraud or distress.
"""
from __future__ import annotations

import math
from typing import Any

import numpy as np

from app.algorithms.common.dataset import FEATURE_NAMES
from app.algorithms.common.preprocessing import LeakageSafePreprocessor

_EULER_GAMMA = 0.5772156649015329


def _c_factor(n: int) -> float:
    if n <= 1:
        return 0.0
    if n == 2:
        return 1.0
    return 2.0 * (math.log(n - 1) + _EULER_GAMMA) - (2.0 * (n - 1) / n)


class _IsolationTree:
    def __init__(self, height_limit: int, rng: np.random.Generator) -> None:
        self.height_limit = height_limit
        self.rng = rng
        self.split_attr: int | None = None
        self.split_val: float | None = None
        self.left: _IsolationTree | None = None
        self.right: _IsolationTree | None = None
        self.size: int = 0

    def fit(self, X: np.ndarray, depth: int = 0) -> "_IsolationTree":
        n, d = X.shape
        self.size = n
        if depth >= self.height_limit or n <= 1:
            return self
        attrs = [j for j in range(d) if np.ptp(X[:, j]) > 1e-12]
        if not attrs:
            return self
        attr = int(self.rng.choice(attrs))
        col = X[:, attr]
        lo, hi = float(np.min(col)), float(np.max(col))
        split = float(self.rng.uniform(lo, hi))
        mask = col < split
        if np.all(mask) or not np.any(mask):
            return self
        self.split_attr = attr
        self.split_val = split
        self.left = _IsolationTree(self.height_limit, self.rng).fit(X[mask], depth + 1)
        self.right = _IsolationTree(self.height_limit, self.rng).fit(X[~mask], depth + 1)
        return self

    def path_length(self, x: np.ndarray, depth: int = 0) -> float:
        if self.split_attr is None or self.left is None or self.right is None:
            return float(depth) + _c_factor(self.size)
        if x[self.split_attr] < self.split_val:
            return self.left.path_length(x, depth + 1)
        return self.right.path_length(x, depth + 1)


class IsolationForestDetector:
    """Pure-NumPy Isolation Forest with train-only standardization."""

    version = "1.0.0"

    def __init__(
        self,
        n_estimators: int = 100,
        max_samples: int = 256,
        contamination: float = 0.10,
        random_state: int = 42,
        feature_names: tuple[str, ...] = FEATURE_NAMES,
    ) -> None:
        if not (0.0 < contamination < 0.5):
            raise ValueError("contamination must be in (0, 0.5)")
        self.n_estimators = n_estimators
        self.max_samples = max_samples
        self.contamination = contamination
        self.random_state = random_state
        self.preprocessor = LeakageSafePreprocessor(feature_names)
        self.trees_: list[_IsolationTree] = []
        self.subsample_size_: int = 0
        self.threshold_: float = 0.6

    def fit(self, rows: list[dict[str, float | None]]) -> "IsolationForestDetector":
        if len(rows) < 5:
            raise ValueError("Need at least 5 observations to fit IsolationForestDetector")
        X = self.preprocessor.fit_transform(rows)
        n = X.shape[0]
        psi = min(self.max_samples, n)
        height_limit = max(1, int(math.ceil(math.log2(psi))))
        rng = np.random.default_rng(self.random_state)

        self.trees_ = []
        self.subsample_size_ = psi
        for _ in range(self.n_estimators):
            idx = rng.choice(n, size=psi, replace=False)
            tree = _IsolationTree(height_limit=height_limit, rng=rng).fit(X[idx])
            self.trees_.append(tree)

        train_scores = self.score_samples(rows)
        self.threshold_ = float(np.quantile(train_scores, 1.0 - self.contamination))
        return self

    def score_samples(self, rows: list[dict[str, float | None]]) -> np.ndarray:
        if not self.trees_:
            raise RuntimeError("IsolationForestDetector must be fitted before scoring")
        X = self.preprocessor.transform(rows)
        c_n = _c_factor(self.subsample_size_)
        if c_n <= 0:
            return np.full(len(rows), 0.5, dtype=float)
        scores = np.zeros(X.shape[0], dtype=float)
        for i in range(X.shape[0]):
            avg_h = float(np.mean([tree.path_length(X[i]) for tree in self.trees_]))
            scores[i] = 2.0 ** (-avg_h / c_n)
        return scores

    def predict(self, rows: list[dict[str, float | None]]) -> list[dict[str, Any]]:
        scores = self.score_samples(rows)
        return [
            {
                "anomaly_score": round(float(s), 4),
                "is_unusual_profile": bool(s >= self.threshold_),
                "threshold": round(self.threshold_, 4),
                "note": (
                    "Unusual financial ratio profile relative to reference cohort (requires analyst review; not evidence of fraud or distress)."
                    if s >= self.threshold_
                    else "Within normal reference cohort ratio distribution."
                ),
            }
            for s in scores
        ]

