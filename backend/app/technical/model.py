"""Two models on technical features, trained on real daily prices (Kaggle NYSE dataset, S&P 500, 2010-2016).

  trend       will the stock show an UPWARD trend (the agent's own indicator rules) 10 trading days from now?
  volatility  will the next 10 days be more volatile than this stock's own 1-year median?  (volatility clusters, so it is learnable)

Quality is measured out of time: trained before 2015-07, tested after, with a 10-day gap so no label overlaps.
"""
import json
import logging
import os
from datetime import datetime, timezone
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.metrics import accuracy_score, confusion_matrix, f1_score, roc_auc_score, roc_curve
from sklearn.pipeline import Pipeline

from .indicators import FEATURES, LABELS, add_indicators, feature_frame, trend_score

log = logging.getLogger(__name__)
MODEL_DIR = Path(os.getenv("ORIONNEX_MODEL_DIR") or Path(__file__).resolve().parents[2] / "models")
HORIZON, STEP, SPLIT_DATE = 10, 5, pd.Timestamp("2015-07-01")
TARGETS = {"trend": "Upward trend (by the indicator rules) 10 trading days from now", "volatility": "Next 10 days more volatile than the stock's 1-year median"}


def make_models():
    gb = HistGradientBoostingClassifier(max_depth=4, learning_rate=0.05, max_iter=250, min_samples_leaf=200, l2_regularization=1.0, random_state=7)
    rf = Pipeline([("impute", SimpleImputer(strategy="median", keep_empty_features=True)),
                   ("forest", RandomForestClassifier(n_estimators=100, max_depth=8, min_samples_leaf=100, max_features="sqrt", random_state=7, n_jobs=-1))])
    return gb, rf


def labels(df: pd.DataFrame, d: pd.DataFrame) -> pd.DataFrame:
    c = df["close"]
    ret = c.pct_change()
    fut_vol = ret[::-1].rolling(HORIZON, min_periods=HORIZON).std()[::-1].shift(-1)  # std of the next 10 daily returns
    base = ret.rolling(10, min_periods=10).std().rolling(252, min_periods=120).median()
    ts = trend_score(d).shift(-HORIZON)
    out = pd.DataFrame(index=df.index)
    out["trend"] = np.where(ts.isna(), np.nan, (ts >= 3).astype(float))
    out["volatility"] = np.where(fut_vol.isna() | base.isna(), np.nan, (fut_vol > base).astype(float))
    return out


def build_dataset(prices: pd.DataFrame) -> pd.DataFrame:
    """prices: date, symbol, open, high, low, close, volume (several symbols)."""
    parts = []
    for sym, g in prices.groupby("symbol"):
        g = g.sort_values("date").reset_index(drop=True)
        if len(g) < 400:
            continue
        ind = add_indicators(g)
        x = pd.concat([feature_frame(g, ind), labels(g, ind)], axis=1)
        x["date"], x["symbol"] = pd.to_datetime(g["date"]), sym
        parts.append(x.iloc[::STEP].dropna(subset=["ret_60", "vol60", "dist_sma200"]))
    return pd.concat(parts, ignore_index=True)


def _fit(gb, rf, X, y):
    gb.fit(X, y)
    rf.fit(X, y)


def _predict(gb, rf, X):
    return (gb.predict_proba(X)[:, 1] + rf.predict_proba(X)[:, 1]) / 2


def _scores(y, p):
    pred = p >= 0.5
    fpr, tpr, _ = roc_curve(y, p)
    k = np.linspace(0, len(fpr) - 1, 40).astype(int)
    return {"accuracy": round(float(accuracy_score(y, pred)), 4), "roc_auc": round(float(roc_auc_score(y, p)), 4),
            "f1": round(float(f1_score(y, pred)), 4), "confusion": confusion_matrix(y, pred).tolist(),
            "roc": {"fpr": [round(float(v), 4) for v in fpr[k]], "tpr": [round(float(v), 4) for v in tpr[k]]}}


def train(data: pd.DataFrame, trained_on: str):
    models, card_t = {}, {}
    train_mask = data["date"] < SPLIT_DATE - pd.Timedelta(days=HORIZON + 4)
    test_mask = data["date"] >= SPLIT_DATE
    for t in TARGETS:
        d = data.dropna(subset=[t])
        tr, te = d[d["date"] < SPLIT_DATE - pd.Timedelta(days=HORIZON + 4)], d[d["date"] >= SPLIT_DATE]
        gb, rf = make_models()
        _fit(gb, rf, tr[FEATURES], tr[t].astype(int))
        p_te = _predict(gb, rf, te[FEATURES])
        m = {"ensemble": _scores(te[t].astype(int), p_te),
             "histgb": {"accuracy": round(float(accuracy_score(te[t], gb.predict_proba(te[FEATURES])[:, 1] >= .5)), 4)},
             "random_forest": {"accuracy": round(float(accuracy_score(te[t], rf.predict_proba(te[FEATURES])[:, 1] >= .5)), 4)},
             "baseline_accuracy": round(float(max(te[t].mean(), 1 - te[t].mean())), 4), "test_rows": int(len(te)), "train_rows": int(len(tr))}
        imp = rf.named_steps["forest"].feature_importances_
        m["importance"] = sorted(({"feature": f, "label": LABELS[f], "importance": round(float(i), 4)} for f, i in zip(FEATURES, imp)), key=lambda r: -r["importance"])[:10]
        gb, rf = make_models()
        _fit(gb, rf, d[FEATURES], d[t].astype(int))  # final models use every labelled row
        models[t], card_t[t] = (gb, rf), m
    stats = {f: {"median": float(np.nanmedian(data[f]))} for f in FEATURES}
    card = {"trained_on": trained_on, "features": FEATURES, "targets": TARGETS, "rows": int(len(data)), "symbols": int(data["symbol"].nunique()),
            "date_range": [str(data["date"].min().date()), str(data["date"].max().date())], "horizon_days": HORIZON,
            "split": f"out of time: trained before {SPLIT_DATE.date()} (10-day gap), tested from {SPLIT_DATE.date()}",
            "metrics": card_t, "feature_stats": stats, "trained_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    return models, card


def save(models, card, folder: Path = MODEL_DIR):
    folder.mkdir(parents=True, exist_ok=True)
    joblib.dump(models, folder / "technical_models.joblib", compress=3)
    (folder / "technical_card.json").write_text(json.dumps(card, indent=1))


@__import__("functools").lru_cache(maxsize=1)
def get_models():
    """Loads saved models; if they cannot load (library version change), retrains from the Kaggle prices."""
    try:
        card = json.loads((MODEL_DIR / "technical_card.json").read_text())
        if card["features"] != FEATURES:
            raise ValueError("feature mismatch")
        return joblib.load(MODEL_DIR / "technical_models.joblib"), card
    except Exception as e:
        log.warning("Technical models could not be loaded (%s); retraining from the Kaggle prices.", e)
        from ..config import KAGGLE_DATA_DIR
        px = pd.read_csv(Path(KAGGLE_DATA_DIR) / "prices-split-adjusted.csv")
        models, card = train(build_dataset(px), "Kaggle: New York Stock Exchange (S&P 500 daily prices)")
        try:
            save(models, card)
        except OSError:
            pass
        return models, card


def predict(prices: pd.DataFrame) -> dict:
    models, card = get_models()
    row = feature_frame(prices).iloc[[-1]]
    if row.isna().sum(axis=1).iloc[0] > 6:
        return {"available": False, "reason": "Not enough price history for the models (about 1 year of daily prices is needed)."}
    out = {"available": True, "trained_on": card["trained_on"], "split": card["split"], "horizon_days": card["horizon_days"],
           "date_range": card["date_range"], "symbols": card["symbols"], "rows": card["rows"], "predictions": {}}
    for t, (gb, rf) in models.items():
        p = float(_predict(gb, rf, row)[0])
        m = card["metrics"][t]
        out["predictions"][t] = {"target": TARGETS[t], "probability": p, "accuracy": m["ensemble"]["accuracy"], "roc_auc": m["ensemble"]["roc_auc"],
                                 "f1": m["ensemble"]["f1"], "baseline": m["baseline_accuracy"], "confusion": m["ensemble"]["confusion"],
                                 "roc": m["ensemble"]["roc"], "importance": m["importance"], "test_rows": m["test_rows"]}
    out["features"] = {f: (None if pd.isna(v) else float(v)) for f, v in row.iloc[0].items()}
    return out
