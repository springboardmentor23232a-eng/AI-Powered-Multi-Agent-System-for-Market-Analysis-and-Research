"""Module 4 AI models: Logistic Regression and Random Forest on technical features.

Question asked of the models: "will the close be higher than today's close HORIZON trading days from now?"
They are trained only on this stock's own past prices. Each model is judged with walk-forward testing (train on the past,
test on the following period, with a gap of HORIZON days so labels never overlap) and compared with a no-skill baseline
(always predict the majority class of the training period). If a model does not beat that baseline, the result is
flagged as having no demonstrated edge. Output is a probability estimate, never a promise.
"""
from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd

HORIZON = 5
MIN_ROWS = 250
FEATURES = ["ret_1", "ret_5", "ret_10", "ret_20", "dist_sma20", "dist_sma50", "ema_gap", "rsi", "macd_norm",
            "macd_hist_norm", "hv20", "vol_ratio"]
FEATURE_LABELS = {
    "ret_1": "1-day return", "ret_5": "5-day return", "ret_10": "10-day return", "ret_20": "20-day return",
    "dist_sma20": "Distance from SMA 20", "dist_sma50": "Distance from SMA 50", "ema_gap": "EMA 12 vs EMA 26 gap",
    "rsi": "RSI (14)", "macd_norm": "MACD / price", "macd_hist_norm": "MACD histogram / price",
    "hv20": "20-day volatility", "vol_ratio": "Volume vs 20-day average",
}
DISCLAIMER = ("These models estimate probabilities from past price patterns of this one stock. Markets change, past patterns "
              "often stop working, and a high probability is not a guarantee. Not investment advice.")


def make_features(ind: pd.DataFrame, horizon: int = HORIZON) -> pd.DataFrame:
    c = ind["close"].astype(float)
    f = pd.DataFrame({"date": ind["date"]})
    for n in (1, 5, 10, 20):
        f[f"ret_{n}"] = c.pct_change(n) * 100
    f["dist_sma20"] = (c / ind["sma20"] - 1) * 100
    f["dist_sma50"] = (c / ind["sma50"] - 1) * 100
    f["ema_gap"] = (ind["ema12"] / ind["ema26"] - 1) * 100
    f["rsi"] = ind["rsi"]
    f["macd_norm"] = ind["macd"] / c * 100
    f["macd_hist_norm"] = ind["macd_hist"] / c * 100
    f["hv20"] = ind["hv20"]
    vol = ind["volume"].astype(float)
    avg = vol.rolling(20, min_periods=20).mean()
    f["vol_ratio"] = (vol / avg.replace(0, np.nan))
    fut = c.shift(-horizon)
    f["target"] = np.where(fut.notna(), (fut > c).astype(float), np.nan)
    return f


def _unavailable(reason: str) -> Dict[str, Any]:
    return {"status": "unavailable", "reason": reason, "horizon_days": HORIZON, "models": [], "disclaimer": DISCLAIMER}


def run_models(ind: pd.DataFrame, horizon: int = HORIZON) -> Dict[str, Any]:
    try:
        from sklearn.base import clone
        from sklearn.ensemble import RandomForestClassifier
        from sklearn.linear_model import LogisticRegression
        from sklearn.metrics import roc_auc_score
        from sklearn.model_selection import TimeSeriesSplit
        from sklearn.pipeline import make_pipeline
        from sklearn.preprocessing import StandardScaler
    except ImportError:
        return _unavailable("scikit-learn is not installed on the server (pip install scikit-learn).")

    f = make_features(ind, horizon)
    feats = list(FEATURES)
    if (ind["volume"].astype(float) > 0).mean() < 0.9:       # e.g. indices without volume
        feats.remove("vol_ratio")
    usable = f.dropna(subset=feats).reset_index(drop=True)
    labelled = usable.dropna(subset=["target"]).reset_index(drop=True)
    if len(labelled) < MIN_ROWS:
        return _unavailable(f"Needs at least {MIN_ROWS} usable trading days after indicator warm-up; only {len(labelled)} available. "
                            "Choose a stock with a longer price history.")
    X, y = labelled[feats].values, labelled["target"].values.astype(int)
    current = usable.iloc[[-1]][feats].values                 # latest session (its outcome is not known yet)

    models = {
        "Logistic Regression": make_pipeline(StandardScaler(), LogisticRegression(C=1.0, max_iter=1000)),
        "Random Forest": RandomForestClassifier(n_estimators=200, max_depth=4, min_samples_leaf=20, random_state=42, n_jobs=1),
    }
    n_splits = 5 if len(labelled) >= 500 else 3
    folds = list(TimeSeriesSplit(n_splits=n_splits, gap=horizon).split(X))
    stats = {m: {"acc": [], "auc": [], "beat": []} for m in models}
    base_acc, n_test = [], 0
    for tr, te in folds:
        majority = int(round(y[tr].mean()))
        base_fold = float((y[te] == majority).mean())
        base_acc.append(base_fold)
        n_test += len(te)
        for name, model in models.items():
            m = clone(model).fit(X[tr], y[tr])
            p = m.predict_proba(X[te])[:, 1]
            fold_acc = float(((p >= 0.5).astype(int) == y[te]).mean())
            stats[name]["acc"].append(fold_acc)
            stats[name]["beat"].append(fold_acc > base_fold)
            if len(set(y[te])) == 2:
                stats[name]["auc"].append(float(roc_auc_score(y[te], p)))
    baseline = float(np.mean(base_acc))

    results: List[Dict[str, Any]] = []
    for name, model in models.items():
        final = clone(model).fit(X, y)
        prob = float(final.predict_proba(current)[0, 1])
        acc = float(np.mean(stats[name]["acc"]))
        auc = float(np.mean(stats[name]["auc"])) if stats[name]["auc"] else None
        # "Edge" must be statistically meaningful, not luck: labels overlap (5-day horizon), so the effective number of
        # independent test points is n_test / horizon. Require z >= 2, AUC >= 0.55 and a win over the baseline in most folds.
        se = (max(baseline * (1 - baseline), 1e-6) / max(n_test / horizon, 1)) ** 0.5
        z = (acc - baseline) / se
        consistent = float(np.mean(stats[name]["beat"])) >= 0.6
        edge = bool(z >= 2.0 and auc is not None and auc >= 0.55 and consistent)
        if name == "Logistic Regression":
            coefs = final.named_steps["logisticregression"].coef_[0]
            drivers = [{"feature": FEATURE_LABELS[k], "weight": float(w)} for k, w in zip(feats, coefs)]
            kind = "Standardised coefficient (positive pushes the probability of a rise up)"
        else:
            drivers = [{"feature": FEATURE_LABELS[k], "weight": float(w)} for k, w in zip(feats, final.feature_importances_)]
            kind = "Feature importance (share of the model's decisions)"
        drivers.sort(key=lambda d: abs(d["weight"]), reverse=True)
        lean = "leans up" if prob >= 0.55 else "leans down" if prob <= 0.45 else "no clear lean"
        results.append({
            "name": name, "probability_up": prob, "lean": lean, "accuracy": acc, "baseline_accuracy": baseline,
            "auc": auc, "z_score": float(z), "folds": len(folds), "demonstrated_edge": edge, "driver_kind": kind, "drivers": drivers[:8],
            "verdict": ("Beat the no-skill baseline in walk-forward testing on this stock's past data (this may not continue)."
                        if edge else "Did not beat the no-skill baseline in walk-forward testing: treat this output as informational only."),
        })
    leans = {r["lean"] for r in results}
    agreement = ("Both models lean up" if leans == {"leans up"} else "Both models lean down" if leans == {"leans down"}
                 else "Models disagree or show no clear lean")
    return {
        "status": "ok", "reason": None, "horizon_days": horizon, "target": f"Close higher than today's close in {horizon} trading days",
        "rows_used": int(len(labelled)), "train_start": labelled["date"].iloc[0].strftime("%Y-%m-%d"),
        "train_end": labelled["date"].iloc[-1].strftime("%Y-%m-%d"), "as_of": usable["date"].iloc[-1].strftime("%Y-%m-%d"),
        "share_of_up_periods": float(y.mean()), "features": [FEATURE_LABELS[k] for k in feats],
        "models": results, "agreement": agreement, "any_edge": any(r["demonstrated_edge"] for r in results),
        "disclaimer": DISCLAIMER,
    }
