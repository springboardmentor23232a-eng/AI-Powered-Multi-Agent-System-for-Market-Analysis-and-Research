"""Loads the trained models (from the notebooks) and runs predictions for the agents.

Models live in app/ml/models/ as <name>.joblib with a <name>.json metadata file holding
features, thresholds and test metrics. If a model file is missing, predictions return
None and the agents carry on with their rule-based analysis.
"""

import json
import logging
import threading
from functools import lru_cache
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
from pydantic import BaseModel

from app.ml.features import (
    STABILITY_FEATURES,
    TREND_DISPLAY,
    TREND_FEATURES,
    TREND_MIN_BARS,
    stability_features_from_balance_sheet,
    trend_feature_frame,
)

log = logging.getLogger(__name__)
MODEL_DIR = Path(__file__).parent / "models"
_lock = threading.Lock()


class ModelInfo(BaseModel):
    name: str
    algorithm: str
    test_accuracy: float
    dataset: str
    caveats: list[str] = []


class TrendPrediction(BaseModel):
    label: str  # rising | stable | dropping
    display: str  # Rising | Stable | Dropping
    confidence: float
    probabilities: dict[str, float]
    window_days: int
    as_of: str | None = None
    model: ModelInfo


class StabilityPrediction(BaseModel):
    available: bool
    label: str | None = None  # stable | distress_risk
    display: str | None = None
    risk_probability: float | None = None
    threshold: float | None = None
    features: dict[str, float | None] = {}
    imputed: list[str] = []
    reason: str | None = None
    model: ModelInfo | None = None


@lru_cache
def _load(name: str) -> tuple[Any, dict] | None:
    model_path, meta_path = MODEL_DIR / f"{name}.joblib", MODEL_DIR / f"{name}.json"
    if not model_path.exists() or not meta_path.exists():
        log.warning("Model %s not found in %s; run the notebooks to create it", name, MODEL_DIR)
        return None
    with _lock:
        model = joblib.load(model_path)
    return model, json.loads(meta_path.read_text())


def _info(meta: dict, accuracy_key: str) -> ModelInfo:
    acc = meta.get(accuracy_key)
    if isinstance(acc, dict):
        acc = acc.get("accuracy")
    return ModelInfo(
        name=meta["name"], algorithm=meta["algorithm"], test_accuracy=float(acc or 0),
        dataset=meta.get("dataset", ""), caveats=meta.get("caveats", []),
    )


def load_news_sentiment() -> tuple[Any, ModelInfo] | None:
    """The text-classification pipeline from notebook 04 and its metadata, or None if it is not there
    (the News Agent then uses its lexicon)."""
    try:
        loaded = _load("news_sentiment")
        if loaded is None:
            return None
        model, meta = loaded
        return model, _info(meta, "test_accuracy")
    except Exception:  # a corrupt or incompatible model file must not break news analysis
        log.exception("news_sentiment model could not be loaded; using the lexicon")
        return None


def model_metadata(name: str) -> dict | None:
    """The saved metadata of a trained model (accuracies, caveats), or None if the model files are missing."""
    try:
        loaded = _load(name)
    except Exception:
        return None
    return None if loaded is None else loaded[1]


def trend_model_available() -> bool:
    return _load("trend_model") is not None


def predict_trend(df: pd.DataFrame) -> TrendPrediction | None:
    """Classify the current trend from daily bars (columns date, high, low, close; oldest first)."""
    loaded = _load("trend_model")
    if loaded is None or len(df) < TREND_MIN_BARS:
        return None
    model, meta = loaded
    feats = trend_feature_frame(df.reset_index(drop=True)).iloc[[-1]]
    if feats[TREND_FEATURES].isna().any(axis=None):
        return None
    proba = model.predict_proba(feats[TREND_FEATURES])[0]
    classes = [str(c) for c in model.classes_]
    best = int(np.argmax(proba))
    return TrendPrediction(
        label=classes[best],
        display=TREND_DISPLAY[classes[best]],
        confidence=round(float(proba[best]), 4),
        probabilities={c: round(float(p), 4) for c, p in zip(classes, proba)},
        window_days=int(meta.get("window_days", 20)),
        as_of=str(df["date"].iloc[-1]) if "date" in df else None,
        model=_info(meta, "test_accuracy"),
    )


def predict_trend_from_bars(bars) -> TrendPrediction | None:
    df = pd.DataFrame(
        [{"date": b.date, "high": b.high if b.high is not None else b.close,
          "low": b.low if b.low is not None else b.close, "close": b.close} for b in bars if b.close is not None]
    )
    return predict_trend(df) if not df.empty else None


def predict_stability(balance_values: dict[str, float | None]) -> StabilityPrediction:
    """Distress-risk estimate from one fiscal year's standardised balance-sheet values."""
    loaded = _load("stability_model")
    if loaded is None:
        return StabilityPrediction(available=False, reason="Model file not found; run notebook 2")
    model, meta = loaded
    info = _info(meta, "test_metrics")
    feats = stability_features_from_balance_sheet(balance_values)

    if feats["debt_ratio"] is None:
        return StabilityPrediction(available=False, features=feats, model=info,
                                   reason="Total assets or total liabilities not reported")
    if feats["current_assets_to_assets"] is None and feats["current_liabilities_to_assets"] is None:
        return StabilityPrediction(
            available=False, features=feats, model=info,
            reason="No current assets/liabilities split (typical for banks and insurers); model not applicable",
        )
    medians = meta.get("feature_medians", {})
    imputed = [k for k, v in feats.items() if v is None]
    if len(imputed) > 2:
        return StabilityPrediction(available=False, features=feats, model=info,
                                   reason=f"Too many inputs missing ({', '.join(imputed)})")
    row = {k: (medians.get(k) if v is None else v) for k, v in feats.items()}
    p = float(model.predict_proba(pd.DataFrame([row])[STABILITY_FEATURES])[0, 1])
    threshold = float(meta["threshold"])
    label = "distress_risk" if p >= threshold else "stable"
    return StabilityPrediction(
        available=True,
        label=label,
        display="Distress risk" if label == "distress_risk" else "Stable",
        risk_probability=round(p, 4),
        threshold=round(threshold, 4),
        features={k: (None if v is None else round(v, 4)) for k, v in feats.items()},
        imputed=imputed,
        model=info,
    )
