"""Trained models: required accuracy, sensible predictions, and graceful handling of missing inputs."""

import json
import math
import random
from datetime import date, timedelta

import pandas as pd
import pytest

from app.fundamentals.analysis import compute_fundamental_metrics
from app.market_data.markets import AnalysisPeriod, Market
from app.ml.features import STABILITY_FEATURES, TREND_FEATURES, stability_features_from_balance_sheet
from app.ml.registry import MODEL_DIR, predict_stability, predict_trend
from app.technicals.analysis import compute_technical_analysis
from tests.fakes import FakeProvider
from tests.test_technical_agent import _bars


def _frame(prices):
    d0 = date(2020, 1, 1)
    return pd.DataFrame(
        {"date": [(d0 + timedelta(days=i)).isoformat() for i in range(len(prices))],
         "close": prices, "high": [p * 1.005 for p in prices], "low": [p * 0.995 for p in prices]}
    )


def _walk(drift, n=150, seed=1, vol=0.004):
    rng = random.Random(seed)
    p, out = 100.0, []
    for _ in range(n):
        p *= math.exp(drift + rng.gauss(0, vol))
        out.append(p)
    return out


# ---------------- assignment accuracy requirements ----------------


def test_trend_model_meets_accuracy_targets():
    meta = json.loads((MODEL_DIR / "trend_model.json").read_text())
    accs = {m: r["test_accuracy"] for m, r in meta["all_results"].items()}
    assert set(accs) >= {"KNN", "Decision Tree", "Random Forest", "Gradient Boosting", "Logistic Regression"}
    assert min(accs.values()) >= 0.85  # every algorithm above 85%
    assert meta["test_accuracy"] >= 0.90  # deployed model above 90%
    assert meta["features"] == TREND_FEATURES


def test_stability_model_meets_accuracy_targets():
    meta = json.loads((MODEL_DIR / "stability_model.json").read_text())
    deployable = [r for r in meta["all_results"] if r["features"] == "6 deployable"]
    assert len(deployable) == 6 and min(r["test_accuracy"] for r in deployable) >= 0.85
    assert meta["test_metrics"]["accuracy"] >= 0.90
    assert meta["test_metrics"]["roc_auc"] > 0.75  # genuinely ranks risky companies higher, not just "always stable"
    assert meta["features"] == STABILITY_FEATURES


# ---------------- trend model behaviour ----------------


@pytest.mark.parametrize("drift,expected", [(0.006, "rising"), (-0.006, "dropping"), (0.0, "stable")])
def test_trend_model_labels_clear_cases(drift, expected):
    pred = predict_trend(_frame(_walk(drift)))
    assert pred is not None and pred.label == expected
    assert pred.display == expected.capitalize()
    assert sum(pred.probabilities.values()) == pytest.approx(1.0, abs=1e-3)
    assert pred.model.test_accuracy >= 0.9


def test_trend_model_needs_enough_history():
    assert predict_trend(_frame(_walk(0.01, n=40))) is None


def test_technical_analysis_includes_ml_trend():
    a = compute_technical_analysis(_bars([100 * 1.004**i for i in range(300)]), "UP", "NSE", AnalysisPeriod.SIX_MONTHS)
    assert a.ml_trend is not None and a.ml_trend.label == "rising"
    assert a.ml_trend.as_of == a.latest.date


# ---------------- stability model behaviour ----------------


def test_stability_features_from_balance_sheet():
    f = stability_features_from_balance_sheet(
        {"total_assets": 1000, "total_liabilities": 400, "current_assets": 500, "inventory": 100,
         "cash": 120, "current_liabilities": 250, "net_ppe": 300}
    )
    assert f == {"debt_ratio": 0.4, "current_assets_to_assets": 0.5, "quick_assets_to_assets": 0.4,
                 "cash_to_assets": 0.12, "current_liabilities_to_assets": 0.25, "fixed_assets_to_assets": 0.3}
    assert stability_features_from_balance_sheet({"total_assets": 100, "total_liabilities": 150})["debt_ratio"] == 1.5


def test_stability_predictions_are_sensible():
    healthy = predict_stability({"total_assets": 1000, "total_liabilities": 250, "current_assets": 600, "inventory": 50,
                                 "cash": 300, "current_liabilities": 150, "net_ppe": 250})
    stressed = predict_stability({"total_assets": 1000, "total_liabilities": 900, "current_assets": 300, "inventory": 200,
                                  "cash": 5, "current_liabilities": 600, "net_ppe": 600})
    assert healthy.available and healthy.label == "stable"
    assert stressed.available and stressed.label == "distress_risk"
    assert stressed.risk_probability > healthy.risk_probability


def test_stability_not_applicable_cases():
    bank = predict_stability({"total_assets": 1000, "total_liabilities": 900, "cash": 50})
    assert not bank.available and "banks" in bank.reason
    assert not predict_stability({"total_liabilities": 10}).available
    partial = predict_stability({"total_assets": 1000, "total_liabilities": 900, "current_assets": 300,
                                 "current_liabilities": 600})
    assert partial.available and set(partial.imputed) == {"cash_to_assets", "fixed_assets_to_assets"}


def test_fundamental_metrics_include_stability_model():
    p = FakeProvider()
    m = compute_fundamental_metrics(p.get_profile("ACME", Market.NASDAQ), p.get_financials("ACME", Market.NASDAQ))
    assert m.stability_model.available and m.stability_model.label in {"stable", "distress_risk"}
    r = compute_fundamental_metrics(p.get_profile("RELIANCE", Market.NSE), p.get_financials("RELIANCE", Market.NSE))
    assert r.stability_model.available is False  # fake RELIANCE reports no current assets/liabilities
