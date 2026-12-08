"""Leakage-safe preprocessing and stratified splitting utilities."""
from __future__ import annotations

import numpy as np


def stratified_train_test_split(
    y: np.ndarray,
    test_size: float = 0.25,
    random_state: int = 42,
) -> tuple[np.ndarray, np.ndarray]:
    """Deterministic stratified split returning (train_indices, test_indices)."""
    if not (0.0 < test_size < 1.0):
        raise ValueError("test_size must be strictly between 0 and 1")
    y_arr = np.asarray(y)
    if len(y_arr) < 4:
        raise ValueError("Need at least 4 samples for stratified train/test split")

    rng = np.random.default_rng(random_state)
    train_idx: list[int] = []
    test_idx: list[int] = []

    for cls in np.unique(y_arr):
        cls_indices = np.where(y_arr == cls)[0]
        if len(cls_indices) < 2:
            raise ValueError(f"Class {cls!r} has fewer than 2 samples; cannot stratify")
        shuffled = cls_indices.copy()
        rng.shuffle(shuffled)
        n_test = max(1, int(round(len(shuffled) * test_size)))
        if n_test >= len(shuffled):
            n_test = len(shuffled) - 1
        test_idx.extend(shuffled[:n_test].tolist())
        train_idx.extend(shuffled[n_test:].tolist())

    rng.shuffle(train_idx)
    rng.shuffle(test_idx)
    return np.asarray(train_idx, dtype=int), np.asarray(test_idx, dtype=int)


class LeakageSafePreprocessor:
    """Fits median imputation and z-score standardization on training data only."""

    def __init__(self, feature_names: tuple[str, ...] | list[str]) -> None:
        self.feature_names = tuple(feature_names)
        self.medians_: np.ndarray | None = None
        self.means_: np.ndarray | None = None
        self.stds_: np.ndarray | None = None

    def _to_matrix(self, rows: list[dict[str, float | None]]) -> np.ndarray:
        mat = np.full((len(rows), len(self.feature_names)), np.nan, dtype=float)
        for i, row in enumerate(rows):
            for j, name in enumerate(self.feature_names):
                val = row.get(name)
                if val is not None and np.isfinite(val):
                    mat[i, j] = float(val)
        return mat

    def fit(self, rows: list[dict[str, float | None]]) -> "LeakageSafePreprocessor":
        if not rows:
            raise ValueError("Cannot fit preprocessor on empty dataset")
        mat = self._to_matrix(rows)
        medians = np.zeros(mat.shape[1], dtype=float)
        for j in range(mat.shape[1]):
            col = mat[:, j]
            valid = col[~np.isnan(col)]
            medians[j] = float(np.median(valid)) if len(valid) else 0.0

        imputed = np.where(np.isnan(mat), medians, mat)
        means = np.mean(imputed, axis=0)
        stds = np.std(imputed, axis=0)
        stds = np.where(stds < 1e-12, 1.0, stds)

        self.medians_ = medians
        self.means_ = means
        self.stds_ = stds
        return self

    def transform(self, rows: list[dict[str, float | None]]) -> np.ndarray:
        if self.medians_ is None or self.means_ is None or self.stds_ is None:
            raise RuntimeError("Preprocessor must be fitted before transform")
        mat = self._to_matrix(rows)
        imputed = np.where(np.isnan(mat), self.medians_, mat)
        return (imputed - self.means_) / self.stds_

    def fit_transform(self, rows: list[dict[str, float | None]]) -> np.ndarray:
        return self.fit(rows).transform(rows)

