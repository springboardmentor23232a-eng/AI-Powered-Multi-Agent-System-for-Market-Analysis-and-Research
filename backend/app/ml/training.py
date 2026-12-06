import json
import logging
import os
from datetime import datetime, timezone
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import sklearn
import xgboost
from sklearn.ensemble import RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.metrics import accuracy_score, roc_auc_score
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from xgboost import XGBClassifier

from .features import FEATURES

log = logging.getLogger(__name__)
MODEL_DIR = Path(os.getenv("ORIONNEX_MODEL_DIR") or Path(__file__).resolve().parents[2] / "models")
TARGET = "Next fiscal year's profitability (net margin) above the median company"


def make_models():
    xgb = XGBClassifier(n_estimators=200, max_depth=3, learning_rate=0.05, subsample=0.8, colsample_bytree=0.8,
                        min_child_weight=5, eval_metric="logloss", random_state=7, n_jobs=1)
    rf = Pipeline([("impute", SimpleImputer(strategy="median", keep_empty_features=True)),
                   ("forest", RandomForestClassifier(n_estimators=200, max_depth=6, min_samples_leaf=20, random_state=7, n_jobs=1))])
    return xgb, rf


def _scores(y, p):
    return {"accuracy": round(float(accuracy_score(y, p >= 0.5)), 4), "roc_auc": round(float(roc_auc_score(y, p)), 4)}


def train(df: pd.DataFrame, trained_on: str):
    """Fits both models. Quality is measured on the latest fiscal year, which is held out, then both are refit on all rows."""
    df = df.dropna(subset=["outperform"]).reset_index(drop=True)
    if df["outperform"].nunique() < 2 or len(df) < 40:
        raise ValueError("Need at least 40 labelled rows with both outcomes to train")
    X, y = df[FEATURES].astype(float), df["outperform"].astype(int)
    years = sorted(df["fiscal_year"].unique())
    if len(years) >= 3:
        test = df["fiscal_year"] == years[-1]
        split = f"out of time: trained on fiscal years up to {years[-2]}, tested on {years[-1]}"
    else:
        test = pd.Series(False, index=df.index)
        test.loc[train_test_split(df.index, test_size=0.25, random_state=7, stratify=y)[1]] = True
        split = "random 75/25 split (too few fiscal years for an out-of-time split)"
    xgb, rf = make_models()
    xgb.fit(X[~test], y[~test])
    rf.fit(X[~test], y[~test])
    px, pr = xgb.predict_proba(X[test])[:, 1], rf.predict_proba(X[test])[:, 1]
    metrics = {"xgboost": _scores(y[test], px), "random_forest": _scores(y[test], pr), "ensemble": _scores(y[test], (px + pr) / 2),
               "baseline_accuracy": round(float(max(y[test].mean(), 1 - y[test].mean())), 4)}
    xgb, rf = make_models()
    xgb.fit(X, y)
    rf.fit(X, y)
    stats = {f: {"p1": float(np.nanpercentile(X[f], 1)), "p99": float(np.nanpercentile(X[f], 99)), "median": float(np.nanmedian(X[f]))} for f in FEATURES}
    card = {"trained_on": trained_on, "target": TARGET, "features": FEATURES, "rows": int(len(df)),
            "companies": int(df["company_id"].nunique()), "fiscal_years": [int(a) for a in years], "split": split,
            "test_rows": int(test.sum()), "metrics": metrics, "feature_stats": stats,
            "trained_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "versions": {"xgboost": xgboost.__version__, "scikit_learn": sklearn.__version__}}
    return xgb, rf, card


def save(xgb, rf, card, folder: Path = MODEL_DIR):
    folder.mkdir(parents=True, exist_ok=True)
    xgb.save_model(folder / "fundamental_xgb.json")
    joblib.dump(rf, folder / "fundamental_rf.joblib", compress=3)
    (folder / "model_card.json").write_text(json.dumps(card, indent=1))


def load(folder: Path = MODEL_DIR):
    card = json.loads((folder / "model_card.json").read_text())
    if card["features"] != FEATURES:
        raise ValueError("The saved models use different features than this version of the code")
    xgb = XGBClassifier()
    xgb.load_model(folder / "fundamental_xgb.json")
    return xgb, joblib.load(folder / "fundamental_rf.joblib"), card
