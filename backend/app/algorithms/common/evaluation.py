"""Standardized evaluation metrics and experiment record structures."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

import numpy as np


def _roc_auc_binary(y_true: np.ndarray, y_score: np.ndarray) -> float | None:
    pos = y_score[y_true == 1]
    neg = y_score[y_true == 0]
    if len(pos) == 0 or len(neg) == 0:
        return None
    # Exact Mann-Whitney U statistic with tie handling (0.5 for ties)
    comparisons = (pos[:, None] > neg[None, :]).astype(float) + 0.5 * (pos[:, None] == neg[None, :]).astype(float)
    return float(np.mean(comparisons))


def classification_metrics(
    y_true: np.ndarray,
    y_pred: np.ndarray,
    y_prob: np.ndarray | None = None,
) -> dict[str, Any]:
    """Compute accuracy, precision, recall, macro-F1, ROC-AUC, and confusion matrix."""
    yt = np.asarray(y_true, dtype=int)
    yp = np.asarray(y_pred, dtype=int)
    if len(yt) != len(yp) or len(yt) == 0:
        raise ValueError("y_true and y_pred must have equal non-zero length")

    tp = int(np.sum((yt == 1) & (yp == 1)))
    tn = int(np.sum((yt == 0) & (yp == 0)))
    fp = int(np.sum((yt == 0) & (yp == 1)))
    fn = int(np.sum((yt == 1) & (yp == 0)))

    accuracy = (tp + tn) / len(yt)
    precision_pos = tp / (tp + fp) if (tp + fp) > 0 else 0.0
    recall_pos = tp / (tp + fn) if (tp + fn) > 0 else 0.0
    f1_pos = (2 * precision_pos * recall_pos / (precision_pos + recall_pos)) if (precision_pos + recall_pos) > 0 else 0.0

    precision_neg = tn / (tn + fn) if (tn + fn) > 0 else 0.0
    recall_neg = tn / (tn + fp) if (tn + fp) > 0 else 0.0
    f1_neg = (2 * precision_neg * recall_neg / (precision_neg + recall_neg)) if (precision_neg + recall_neg) > 0 else 0.0

    macro_f1 = (f1_pos + f1_neg) / 2.0
    roc_auc = _roc_auc_binary(yt, np.asarray(y_prob, dtype=float)) if y_prob is not None else None

    return {
        "n_samples": int(len(yt)),
        "class_distribution": {"0": int(np.sum(yt == 0)), "1": int(np.sum(yt == 1))},
        "accuracy": round(float(accuracy), 4),
        "precision": round(float(precision_pos), 4),
        "recall": round(float(recall_pos), 4),
        "macro_f1": round(float(macro_f1), 4),
        "roc_auc": round(float(roc_auc), 4) if roc_auc is not None else None,
        "confusion_matrix": [[tn, fp], [fn, tp]],
    }


@dataclass
class ExperimentRecord:
    algorithm: str
    version: str
    algorithm_type: str
    status: str  # "implemented" | "blocked"
    dataset_source: str
    n_observations: int
    metrics: dict[str, Any] = field(default_factory=dict)
    runtime_ms: float | None = None
    limitations: list[str] = field(default_factory=list)
    notes: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

