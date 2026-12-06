import logging
from pathlib import Path
from functools import lru_cache

import pandas as pd
import xgboost

from . import training
from .features import FEATURES, LABELS, extract
from .rules import model_label, validate
from .synthetic import generate

log = logging.getLogger(__name__)
MIN_INPUTS = 4
KAGGLE = "Kaggle: New York Stock Exchange (S&P 500 statements and prices, 2012-2016)"
SYNTHETIC = "Custom synthetic dataset (generated, not real market data)"


@lru_cache(maxsize=1)
def get_models():
    """Loads the saved models. If they are missing or were saved by an incompatible library
    version, retrains on the real Kaggle-derived dataset (data/ml/kaggle_training.csv) when present,
    otherwise on the synthetic dataset, so the agent still works."""
    try:
        return training.load()
    except Exception as e:
        real = Path(__file__).resolve().parents[2] / "data" / "ml" / "kaggle_training.csv"
        log.warning("Saved models could not be loaded (%s). Retraining on %s.", e, "the Kaggle dataset" if real.exists() else "the synthetic dataset")
        if real.exists():
            xgb, rf, card = training.train(pd.read_csv(real), KAGGLE)
        else:
            xgb, rf, card = training.train(generate(), SYNTHETIC)
        try:
            training.save(xgb, rf, card)
        except OSError as e2:
            log.warning("Could not save the retrained models: %s", e2)
        return xgb, rf, card


def predict(features: dict) -> dict:
    xgb, rf, card = get_models()
    row = pd.DataFrame([[features.get(f) for f in FEATURES]], columns=FEATURES, dtype=float)
    px, pr = float(xgb.predict_proba(row)[0, 1]), float(rf.predict_proba(row)[0, 1])
    contrib = xgb.get_booster().predict(xgboost.DMatrix(row, feature_names=FEATURES), pred_contribs=True)[0][:-1]
    drivers = sorted(({"feature": f, "label": LABELS[f], "value": features.get(f), "effect": float(c)}
                      for f, c in zip(FEATURES, contrib) if features.get(f) is not None and abs(c) > 1e-9), key=lambda d: -abs(d["effect"]))[:6]
    return {"xgboost": px, "random_forest": pr, "ensemble": (px + pr) / 2, "drivers": drivers, "card": card}


def assess(result: dict) -> dict:
    """The models' view of one analysis result, checked by the rules. Never raises."""
    try:
        features = extract(result["series"], result["latest_year"], result["valuation"])
        if sum(v is not None for v in features.values()) < MIN_INPUTS:
            return {"available": False, "reason": "Too few figures were available to apply the models."}
        out = predict(features)
        card = out["card"]
        check = validate(features, out["xgboost"], out["random_forest"], card, result["signals"], result["data_issues"])
        m = card["metrics"]["ensemble"]
        return {"available": True, "target": card["target"], "trained_on": card["trained_on"], "split": card["split"],
                "trained_rows": card["rows"], "test_accuracy": m["accuracy"], "test_auc": m["roc_auc"],
                "baseline_accuracy": card["metrics"]["baseline_accuracy"],
                "xgboost": out["xgboost"], "random_forest": out["random_forest"], "ensemble": out["ensemble"],
                "label": model_label(out["ensemble"]), "drivers": out["drivers"], "features": features, "validation": check}
    except Exception as e:  # the analysis must still work without the models
        log.exception("Model assessment failed")
        return {"available": False, "reason": f"The models could not be applied: {e}"}
