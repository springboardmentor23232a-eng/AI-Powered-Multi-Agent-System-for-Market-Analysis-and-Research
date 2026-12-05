"""
Module 4: Technical Analysis Agent — ML Model Definitions, Training, Tuning & Persistence

Supports:
- scikit-learn models: RandomForestClassifier, RandomForestRegressor, LogisticRegression,
  DecisionTreeClassifier, KNeighborsClassifier, LinearRegression, GradientBoostingClassifier.
- Optional XGBoost (XGBClassifier) with graceful fallback to GradientBoostingClassifier if unavailable.
- Strict training-only preprocessing (StandardScaler fit exclusively on train fold).
- Validation-based hyperparameter selection (never tuned on test data).
- Permutation / tree / coefficient feature importance extraction.
- Optional joblib disk caching keyed by ticker + period + task + latest observation date.
"""

from pathlib import Path
from typing import List, Dict, Optional, Any, Tuple
import hashlib
import joblib
import numpy as np
from sklearn.preprocessing import StandardScaler, LabelEncoder
from sklearn.pipeline import Pipeline
from sklearn.linear_model import LogisticRegression, LinearRegression
from sklearn.tree import DecisionTreeClassifier
from sklearn.neighbors import KNeighborsClassifier
from sklearn.ensemble import (
    RandomForestClassifier,
    RandomForestRegressor,
    GradientBoostingClassifier,
)
from sklearn.inspection import permutation_importance
from sklearn.metrics import f1_score, mean_squared_error

try:
    from xgboost import XGBClassifier
    XGBOOST_AVAILABLE = True
except Exception:
    XGBClassifier = None  # type: ignore
    XGBOOST_AVAILABLE = False

MODEL_CACHE_DIR = Path(__file__).resolve().parent / ".ml_cache"


def _make_rf_classifier(max_depth: int, class_weight: Optional[str] = "balanced") -> RandomForestClassifier:
    return RandomForestClassifier(
        n_estimators=120,
        max_depth=max_depth,
        min_samples_leaf=3,
        class_weight=class_weight,
        random_state=42,
        n_jobs=1,
    )


def _make_rf_regressor(max_depth: int) -> RandomForestRegressor:
    return RandomForestRegressor(
        n_estimators=120,
        max_depth=max_depth,
        min_samples_leaf=3,
        random_state=42,
        n_jobs=1,
    )


def _make_xgb_or_gb_classifier(n_classes: int, max_depth: int) -> Tuple[Any, str]:
    if XGBOOST_AVAILABLE and XGBClassifier is not None:
        eval_m = "logloss" if n_classes == 2 else "mlogloss"
        model = XGBClassifier(
            n_estimators=100,
            max_depth=max_depth,
            learning_rate=0.05,
            subsample=0.85,
            colsample_bytree=0.85,
            eval_metric=eval_m,
            random_state=42,
            n_jobs=1,
            verbosity=0,
        )
        return model, "XGBClassifier"
    model = GradientBoostingClassifier(
        n_estimators=100,
        max_depth=max_depth,
        learning_rate=0.05,
        random_state=42,
    )
    return model, "GradientBoostingClassifier (XGBoost fallback)"


def _extract_feature_importance(
    model: Any,
    feature_names: List[str],
    X_val: np.ndarray,
    y_val: np.ndarray,
    use_permutation: bool = False,
) -> List[Dict[str, Any]]:
    """
    Extracts normalized feature importance or absolute coefficients.
    """
    raw_scores: Optional[np.ndarray] = None

    if use_permutation and len(X_val) >= 5:
        try:
            perm = permutation_importance(model, X_val, y_val, n_repeats=5, random_state=42, n_jobs=1)
            raw_scores = np.maximum(perm.importances_mean, 0.0)
        except Exception:
            raw_scores = None

    if raw_scores is None:
        # Unwrap Pipeline if needed
        estimator = model.named_steps.get("clf", model.named_steps.get("reg", model)) if isinstance(model, Pipeline) else model
        if hasattr(estimator, "feature_importances_"):
            raw_scores = np.asarray(estimator.feature_importances_, dtype=float)
        elif hasattr(estimator, "coef_"):
            coef = np.asarray(estimator.coef_, dtype=float)
            raw_scores = np.mean(np.abs(coef), axis=0) if coef.ndim > 1 else np.abs(coef)

    if raw_scores is None or len(raw_scores) != len(feature_names):
        return []

    total = float(np.sum(raw_scores))
    items = []
    for name, val in zip(feature_names, raw_scores):
        norm_val = (float(val) / total) if total > 0 else 0.0
        items.append({"feature": name, "importance": round(norm_val, 4)})

    items.sort(key=lambda x: x["importance"], reverse=True)
    return items


def train_and_select_classifier(
    algorithm_key: str,
    X_train: np.ndarray,
    y_train: np.ndarray,
    X_val: np.ndarray,
    y_val: np.ndarray,
    feature_names: List[str],
    use_permutation_importance: bool = False,
) -> Tuple[Any, str, Optional[LabelEncoder], List[Dict[str, Any]]]:
    """
    Trains candidate models on X_train, tunes hyperparameters on X_val (never test),
    and returns (fitted_best_model, algorithm_display_name, optional_label_encoder, feature_importances).
    """
    le = LabelEncoder()
    y_tr_enc = le.fit_transform(y_train)
    # Transform validation safely; if unseen label appears in val, fallback to mapping known
    known = set(le.classes_)
    val_mask = np.array([val in known for val in y_val])
    X_val_f = X_val[val_mask] if np.any(val_mask) else X_val
    y_val_enc = le.transform(y_val[val_mask]) if np.any(val_mask) else np.zeros(len(X_val), dtype=int)
    n_classes = len(le.classes_)

    best_model = None
    best_name = algorithm_key
    best_score = -1.0

    if algorithm_key == "random_forest_classifier":
        best_name = "RandomForestClassifier"
        for depth in (4, 6, 8):
            clf = _make_rf_classifier(max_depth=depth, class_weight="balanced")
            clf.fit(X_train, y_tr_enc)
            if len(X_val_f) > 0:
                preds = clf.predict(X_val_f)
                score = float(f1_score(y_val_enc, preds, average="macro", zero_division=0))
            else:
                score = 0.0
            if score > best_score or best_model is None:
                best_score = score
                best_model = clf

    elif algorithm_key == "xgboost_classifier":
        for depth in (3, 4, 5):
            clf, resolved_name = _make_xgb_or_gb_classifier(n_classes=n_classes, max_depth=depth)
            best_name = resolved_name
            # Scale features cleanly inside Pipeline (fit on train only)
            pipe = Pipeline([("scaler", StandardScaler()), ("clf", clf)])
            pipe.fit(X_train, y_tr_enc)
            if len(X_val_f) > 0:
                preds = pipe.predict(X_val_f)
                score = float(f1_score(y_val_enc, preds, average="macro", zero_division=0))
            else:
                score = 0.0
            if score > best_score or best_model is None:
                best_score = score
                best_model = pipe

    elif algorithm_key == "logistic_regression":
        best_name = "LogisticRegression"
        for c_val in (0.1, 1.0, 10.0):
            pipe = Pipeline([
                ("scaler", StandardScaler()),
                ("clf", LogisticRegression(C=c_val, max_iter=1000, class_weight="balanced", random_state=42)),
            ])
            pipe.fit(X_train, y_tr_enc)
            if len(X_val_f) > 0:
                preds = pipe.predict(X_val_f)
                score = float(f1_score(y_val_enc, preds, average="macro", zero_division=0))
            else:
                score = 0.0
            if score > best_score or best_model is None:
                best_score = score
                best_model = pipe

    elif algorithm_key == "decision_tree":
        best_name = "DecisionTreeClassifier"
        for depth in (3, 4, 5):
            clf = DecisionTreeClassifier(max_depth=depth, min_samples_leaf=5, class_weight="balanced", random_state=42)
            clf.fit(X_train, y_tr_enc)
            if len(X_val_f) > 0:
                preds = clf.predict(X_val_f)
                score = float(f1_score(y_val_enc, preds, average="macro", zero_division=0))
            else:
                score = 0.0
            if score > best_score or best_model is None:
                best_score = score
                best_model = clf

    elif algorithm_key == "knn_classifier":
        best_name = "KNeighborsClassifier"
        max_k = min(15, max(3, len(X_train) // 3))
        candidates = [k for k in (3, 5, 7, 11) if k <= max_k] or [min(3, len(X_train))]
        for k in candidates:
            pipe = Pipeline([("scaler", StandardScaler()), ("clf", KNeighborsClassifier(n_neighbors=k))])
            pipe.fit(X_train, y_tr_enc)
            if len(X_val_f) > 0:
                preds = pipe.predict(X_val_f)
                score = float(f1_score(y_val_enc, preds, average="macro", zero_division=0))
            else:
                score = 0.0
            if score > best_score or best_model is None:
                best_score = score
                best_model = pipe
    else:
        raise ValueError(f"Unsupported classifier key: {algorithm_key}")

    importances = _extract_feature_importance(
        best_model, feature_names, X_val_f, y_val_enc, use_permutation=use_permutation_importance
    )
    return best_model, best_name, le, importances


def train_and_select_regressor(
    algorithm_key: str,
    X_train: np.ndarray,
    y_train: np.ndarray,
    X_val: np.ndarray,
    y_val: np.ndarray,
    feature_names: List[str],
) -> Tuple[Any, str, List[Dict[str, Any]]]:
    """
    Trains regression model on X_train, tunes max_depth on X_val RMSE, and returns
    (fitted_best_model, algorithm_display_name, feature_importances).
    """
    best_model = None
    best_name = algorithm_key
    best_rmse = float("inf")

    if algorithm_key == "random_forest_regressor":
        best_name = "RandomForestRegressor"
        for depth in (4, 6, 8):
            reg = _make_rf_regressor(max_depth=depth)
            reg.fit(X_train, y_train)
            if len(X_val) > 0:
                preds = reg.predict(X_val)
                rmse = float(np.sqrt(mean_squared_error(y_val, preds)))
            else:
                rmse = 0.0
            if rmse < best_rmse or best_model is None:
                best_rmse = rmse
                best_model = reg

    elif algorithm_key == "linear_regression":
        best_name = "LinearRegression (HAR-style)"
        pipe = Pipeline([("scaler", StandardScaler()), ("reg", LinearRegression())])
        pipe.fit(X_train, y_train)
        best_model = pipe
    else:
        raise ValueError(f"Unsupported regressor key: {algorithm_key}")

    importances = _extract_feature_importance(best_model, feature_names, X_val, y_val, use_permutation=False)
    return best_model, best_name, importances


def save_model_artifact(cache_key: str, payload: Dict[str, Any]) -> Optional[str]:
    """
    Persists trained model metadata safely via joblib without exposing paths externally.
    """
    try:
        MODEL_CACHE_DIR.mkdir(parents=True, exist_ok=True)
        digest = hashlib.sha256(cache_key.encode("utf-8")).hexdigest()[:24]
        path = MODEL_CACHE_DIR / f"{digest}.joblib"
        joblib.dump(payload, path, compress=3)
        return digest
    except Exception:
        return None


def load_model_artifact(cache_key: str) -> Optional[Dict[str, Any]]:
    try:
        digest = hashlib.sha256(cache_key.encode("utf-8")).hexdigest()[:24]
        path = MODEL_CACHE_DIR / f"{digest}.joblib"
        if path.exists():
            return joblib.load(path)
    except Exception:
        return None
    return None
