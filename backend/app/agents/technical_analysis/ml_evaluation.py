"""
Module 4: Technical Analysis Agent — Chronological Splitting & Evaluation Engine

Implements:
- Purged chronological 70% / 15% / 15% split with embargo = horizon to prevent target-window leakage.
- Strict data sufficiency and class-balance checks.
- Real classification & regression metrics, confusion matrices, and baseline comparisons.
"""

from dataclasses import dataclass
from typing import List, Dict, Optional, Any, Tuple
import math
import numpy as np
from sklearn.metrics import (
    accuracy_score,
    balanced_accuracy_score,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
    average_precision_score,
    log_loss,
    brier_score_loss,
    confusion_matrix,
    mean_squared_error,
    mean_absolute_error,
    r2_score,
)


@dataclass
class ChronologicalSplit:
    train_idx: np.ndarray
    val_idx: np.ndarray
    test_idx: np.ndarray
    embargo_sessions: int


def purged_chronological_split(
    n_samples: int,
    horizon: int,
    train_ratio: float = 0.70,
    val_ratio: float = 0.15,
) -> ChronologicalSplit:
    """
    Splits indices [0, ..., n_samples - 1] chronologically into Train / Validation / Test
    with an embargo gap of `horizon` rows between splits so no future target window
    [t, t + horizon] in an earlier split overlaps the next split.
    """
    embargo = max(1, int(horizon))
    usable = n_samples - 2 * embargo
    if usable < 15:
        return ChronologicalSplit(
            train_idx=np.empty(0, dtype=int),
            val_idx=np.empty(0, dtype=int),
            test_idx=np.empty(0, dtype=int),
            embargo_sessions=embargo,
        )

    n_train = max(1, int(math.floor(usable * train_ratio)))
    n_val = max(1, int(math.floor(usable * val_ratio)))
    n_test = usable - n_train - n_val
    if n_test < 1:
        n_test = 1
        n_train = max(1, usable - n_val - n_test)

    train_end = n_train
    val_start = train_end + embargo
    val_end = val_start + n_val
    test_start = val_end + embargo

    return ChronologicalSplit(
        train_idx=np.arange(0, train_end, dtype=int),
        val_idx=np.arange(val_start, val_end, dtype=int),
        test_idx=np.arange(test_start, n_samples, dtype=int),
        embargo_sessions=embargo,
    )


def check_data_sufficiency(
    y: np.ndarray,
    split: ChronologicalSplit,
    is_classification: bool = True,
    min_train_samples: int = 60,
    min_val_samples: int = 12,
    min_test_samples: int = 12,
    min_class_samples_train: int = 3,
) -> Tuple[bool, Optional[str]]:
    """
    Verifies whether chronological splits have enough samples and class diversity
    to train and evaluate an honest ML model.
    """
    n_train = len(split.train_idx)
    n_val = len(split.val_idx)
    n_test = len(split.test_idx)

    if n_train < min_train_samples or n_val < min_val_samples or n_test < min_test_samples:
        return False, (
            f"Insufficient historical samples for chronological ML training/testing "
            f"(train={n_train}, val={n_val}, test={n_test}, embargo={split.embargo_sessions}; "
            f"requires at least train>={min_train_samples}, val>={min_val_samples}, test>={min_test_samples}). "
            f"Select a longer historical period such as 2y or 5y."
        )

    if is_classification:
        y_train = y[split.train_idx]
        unique_train, counts_train = np.unique(y_train, return_counts=True)
        if len(unique_train) < 2:
            return False, (
                f"Training split contains only 1 target class ({unique_train.tolist()}); "
                f"at least 2 distinct classes are required to train a classifier."
            )
        too_rare = {str(cls): int(cnt) for cls, cnt in zip(unique_train, counts_train) if cnt < min_class_samples_train}
        if too_rare:
            return False, (
                f"Insufficient training examples for rare class(es) {too_rare} "
                f"(minimum {min_class_samples_train} required per class in training split)."
            )

    return True, None


def _safe_float(val: Any) -> Optional[float]:
    if val is None:
        return None
    try:
        f = float(val)
        return round(f, 4) if math.isfinite(f) else None
    except (ValueError, TypeError):
        return None


def evaluate_classification(
    y_true: np.ndarray,
    y_pred: np.ndarray,
    y_proba: Optional[np.ndarray],
    labels: List[Any],
    baseline_pred: np.ndarray,
) -> Dict[str, Any]:
    """
    Computes real out-of-sample classification metrics and confusion matrix on untouched test data.
    Never fabricates metrics when a class is absent in the test set.
    """
    notes: List[str] = []
    acc = _safe_float(accuracy_score(y_true, y_pred))
    bal_acc = _safe_float(balanced_accuracy_score(y_true, y_pred))
    macro_f1 = _safe_float(f1_score(y_true, y_pred, average="macro", zero_division=0))

    # Binary vs multiclass
    is_binary = len(labels) == 2
    f1_bin = None
    roc_auc = None
    pr_auc = None
    brier = None

    if is_binary:
        pos_label = labels[1]
        f1_bin = _safe_float(f1_score(y_true, y_pred, pos_label=pos_label, zero_division=0))
        if y_proba is not None and y_proba.shape[1] >= 2:
            y_true_bin = (y_true == pos_label).astype(int)
            p_pos = y_proba[:, 1]
            if len(np.unique(y_true_bin)) == 2:
                roc_auc = _safe_float(roc_auc_score(y_true_bin, p_pos))
                pr_auc = _safe_float(average_precision_score(y_true_bin, p_pos))
            else:
                notes.append("ROC-AUC / PR-AUC unavailable because test split contains only one class.")
            brier = _safe_float(brier_score_loss(y_true_bin, p_pos))
    else:
        f1_bin = macro_f1

    ll = None
    if y_proba is not None:
        try:
            ll = _safe_float(log_loss(y_true, y_proba, labels=labels))
        except ValueError as exc:
            notes.append(f"Log loss unavailable: {exc}")

    prec_arr = precision_score(y_true, y_pred, labels=labels, average=None, zero_division=0)
    rec_arr = recall_score(y_true, y_pred, labels=labels, average=None, zero_division=0)
    per_class_precision = {str(lbl): round(float(p), 4) for lbl, p in zip(labels, prec_arr)}
    per_class_recall = {str(lbl): round(float(r), 4) for lbl, r in zip(labels, rec_arr)}

    cm = confusion_matrix(y_true, y_pred, labels=labels).tolist()

    # Baseline metrics
    base_acc = _safe_float(accuracy_score(y_true, baseline_pred))
    base_bal_acc = _safe_float(balanced_accuracy_score(y_true, baseline_pred))
    base_macro_f1 = _safe_float(f1_score(y_true, baseline_pred, average="macro", zero_division=0))
    base_f1 = (
        _safe_float(f1_score(y_true, baseline_pred, pos_label=labels[1], zero_division=0))
        if is_binary
        else base_macro_f1
    )

    # Edge comparison: beats baseline on primary metric (Macro F1 for multi-class, F1/Accuracy for binary)
    primary_ml = f1_bin if is_binary else macro_f1
    primary_base = base_f1 if is_binary else base_macro_f1
    beats_baseline = False
    if primary_ml is not None and primary_base is not None:
        if primary_ml > primary_base:
            beats_baseline = True
        elif primary_ml == primary_base and (acc or 0.0) > (base_acc or 0.0):
            beats_baseline = True

    return {
        "metrics": {
            "accuracy": acc,
            "balanced_accuracy": bal_acc,
            "f1_score": f1_bin,
            "macro_f1": macro_f1,
            "roc_auc": roc_auc,
            "pr_auc": pr_auc,
            "log_loss": ll,
            "brier_score": brier,
            "per_class_precision": per_class_precision,
            "per_class_recall": per_class_recall,
        },
        "confusion_matrix": {
            "labels": [str(l) for l in labels],
            "matrix": cm,
        },
        "baseline_metrics": {
            "accuracy": base_acc,
            "balanced_accuracy": base_bal_acc,
            "f1_score": base_f1,
            "macro_f1": base_macro_f1,
        },
        "beats_baseline": beats_baseline,
        "notes": notes,
    }


def _qlike_loss(y_true_pct: np.ndarray, y_pred_pct: np.ndarray) -> Optional[float]:
    """
    Quasi-Likelihood (QLIKE) volatility loss computed on variance proxies (sigma^2).
    """
    try:
        t_var = np.maximum(np.asarray(y_true_pct, dtype=float) ** 2, 1e-4)
        p_var = np.maximum(np.asarray(y_pred_pct, dtype=float) ** 2, 1e-4)
        ratio = t_var / p_var
        qlike = float(np.mean(ratio - np.log(ratio) - 1.0))
        return round(qlike, 4) if math.isfinite(qlike) else None
    except Exception:
        return None


def evaluate_regression(
    y_true: np.ndarray,
    y_pred: np.ndarray,
    baseline_pred: np.ndarray,
) -> Dict[str, Any]:
    """
    Computes real out-of-sample regression metrics (RMSE, MAE, R2, QLIKE) vs. baseline.
    """
    y_t = np.asarray(y_true, dtype=float)
    y_p = np.asarray(y_pred, dtype=float)
    b_p = np.asarray(baseline_pred, dtype=float)

    rmse = _safe_float(math.sqrt(mean_squared_error(y_t, y_p)))
    mae = _safe_float(mean_absolute_error(y_t, y_p))
    r2 = _safe_float(r2_score(y_t, y_p)) if len(y_t) >= 2 else None
    qlike = _qlike_loss(y_t, y_p)

    base_rmse = _safe_float(math.sqrt(mean_squared_error(y_t, b_p)))
    base_mae = _safe_float(mean_absolute_error(y_t, b_p))
    base_r2 = _safe_float(r2_score(y_t, b_p)) if len(y_t) >= 2 else None
    base_qlike = _qlike_loss(y_t, b_p)

    beats_baseline = False
    if rmse is not None and base_rmse is not None:
        beats_baseline = rmse < base_rmse

    return {
        "metrics": {
            "rmse": rmse,
            "mae": mae,
            "r_squared": r2,
            "qlike": qlike,
        },
        "baseline_metrics": {
            "rmse": base_rmse,
            "mae": base_mae,
            "r_squared": base_r2,
            "qlike": base_qlike,
        },
        "beats_baseline": beats_baseline,
        "notes": [],
    }
