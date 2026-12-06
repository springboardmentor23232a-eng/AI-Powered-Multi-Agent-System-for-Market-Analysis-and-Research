import json
import math

import numpy as np
import pandas as pd
import pytest

from app.fundamental.agent import analyze
from app.fundamental.metrics import build_series, valuation
from app.marketdata.providers.sample import SampleProvider
from app.ml import predict as predict_mod
from app.ml import training
from app.ml.features import CAPS, FEATURES, extract
from app.ml.rules import model_label, rule_verdict, validate
from app.ml.synthetic import generate

provider = SampleProvider()
TRAINED = "Custom synthetic dataset (generated, not real market data)"


@pytest.fixture(scope="module")
def bundle():
    xgb, rf, card = training.train(generate(n_companies=300), TRAINED)
    return xgb, rf, card


def sig(growth="neutral", prof="neutral", stab="neutral"):
    return [{"area": a, "tone": t, "text": ""} for a, t in (("Growth", growth), ("Profitability", prof), ("Financial stability", stab))]


# ---- features ----------------------------------------------------------------------------------

def test_features_match_the_statement_ratios():
    fin = {"income_statement": {"2024-12-31": {"Total Revenue": 100, "Net Income": 10, "Basic EPS": 1.0, "Gross Profit": 40, "Operating Income": 20},
                                "2025-12-31": {"Total Revenue": 120, "Net Income": 15, "Basic EPS": 1.5, "Gross Profit": 54, "Operating Income": 30}},
           "balance_sheet": {"2025-12-31": {"Total Assets": 200, "Stockholders Equity": 100, "Total Debt": 50}}}
    years, s = build_series(fin)
    f = extract(s, years[-1], valuation(s, years[-1], 30.0, None))
    assert f["revenue_growth"] == pytest.approx(0.2) and f["net_margin"] == pytest.approx(0.125) and f["roe"] == pytest.approx(0.15)
    assert f["pe"] == pytest.approx(20) and f["log_revenue"] == pytest.approx(math.log(120)) and f["current_ratio"] is None
    assert set(f) == set(FEATURES)


def test_extreme_values_are_capped():
    s = {k: {"y": None} for k in ("revenue_growth", "earnings_growth", "gross_margin", "operating_margin", "net_margin", "roe", "roa",
                                  "debt_to_equity", "interest_coverage", "current_ratio", "cash_conversion", "revenue")}
    s["interest_coverage"]["y"], s["debt_to_equity"]["y"] = 5000.0, 400.0
    f = extract(s, "y", {"pe": 9999.0, "pb": None})
    assert f["interest_coverage"] == CAPS["interest_coverage"][1] and f["debt_to_equity"] == 20 and f["pe"] == 200 and f["pb"] is None


# ---- the custom training dataset ---------------------------------------------------------------

def test_synthetic_dataset_layout_and_labels():
    df = generate()
    assert list(df.columns) == ["company_id", "fiscal_year"] + FEATURES + ["forward_return", "outperform"]
    assert df.groupby("fiscal_year")["outperform"].mean().between(0.45, 0.55).all()   # beat the yearly median, so balanced
    assert df["pe"].isna().any() and df.loc[df["net_margin"] < 0, "pe"].isna().all()   # no P/E for loss-making rows
    assert generate().equals(df)                                                       # reproducible


def test_the_shipped_training_file_matches_the_generator():
    from app.ml.training import MODEL_DIR  # noqa: F401
    shipped = pd.read_csv(training.Path(__file__).resolve().parents[1] / "data" / "ml" / "training_data.csv")
    assert len(shipped) == 4000 and list(shipped.columns) == list(generate().columns)


# ---- training and prediction -------------------------------------------------------------------

def test_models_beat_chance_on_held_out_years(bundle):
    card = bundle[2]
    assert "out of time" in card["split"] and card["trained_on"] == TRAINED
    for name in ("xgboost", "random_forest", "ensemble"):
        assert card["metrics"][name]["roc_auc"] > 0.6
    assert set(card["feature_stats"]) == set(FEATURES)


def strong(**kw):
    base = dict(revenue_growth=0.15, earnings_growth=0.25, gross_margin=0.5, operating_margin=0.25, net_margin=0.2, roe=0.3, roa=0.15,
                debt_to_equity=0.2, interest_coverage=30, current_ratio=2, cash_conversion=1.3, pe=12, pb=3, log_revenue=23)
    return {**base, **kw}


def weak():
    return strong(revenue_growth=-0.05, earnings_growth=-0.3, gross_margin=0.3, operating_margin=0.03, net_margin=0.01, roe=0.02,
                  roa=0.01, debt_to_equity=3.0, interest_coverage=1.0, pe=80, pb=9)


def test_a_strong_profile_scores_above_a_weak_one(bundle, monkeypatch):
    monkeypatch.setattr(predict_mod, "get_models", lambda: bundle)
    s, w = predict_mod.predict(strong()), predict_mod.predict(weak())
    assert s["ensemble"] > w["ensemble"] + 0.15 and s["xgboost"] > w["xgboost"] and s["random_forest"] > w["random_forest"]
    assert all(0 <= p <= 1 for p in (s["xgboost"], s["random_forest"], s["ensemble"]))


def test_missing_inputs_are_handled_and_not_listed_as_drivers(bundle, monkeypatch):
    monkeypatch.setattr(predict_mod, "get_models", lambda: bundle)
    out = predict_mod.predict(strong(current_ratio=None, pe=None, pb=None))
    assert 0 <= out["ensemble"] <= 1 and not {"current_ratio", "pe", "pb"} & {d["feature"] for d in out["drivers"]}


def test_saved_models_round_trip(bundle, tmp_path):
    training.save(*bundle, folder=tmp_path)
    x2, r2, c2 = training.load(tmp_path)
    row = pd.DataFrame([strong()], columns=FEATURES)
    assert x2.predict_proba(row)[0, 1] == pytest.approx(bundle[0].predict_proba(row)[0, 1])
    assert r2.predict_proba(row)[0, 1] == pytest.approx(bundle[1].predict_proba(row)[0, 1]) and c2["rows"] == bundle[2]["rows"]


def test_incompatible_or_missing_models_are_retrained_automatically(tmp_path, monkeypatch):
    monkeypatch.setattr(training, "MODEL_DIR", tmp_path)
    monkeypatch.setattr(training, "load", lambda folder=None: (_ for _ in ()).throw(ValueError("saved with another version")))
    monkeypatch.setattr(predict_mod, "generate", lambda: generate(n_companies=120))
    predict_mod.get_models.cache_clear()
    try:
        x, r, card = predict_mod.get_models()
        assert card["trained_on"] == TRAINED
    finally:
        predict_mod.get_models.cache_clear()


# ---- the rule-based validator ------------------------------------------------------------------

def check_status(features, px, pr, signals, issues=(), card=None):
    card = card or {"feature_stats": {f: {"p1": -1e9, "p99": 1e9, "median": 0} for f in FEATURES}}
    return validate(features, px, pr, card, signals, list(issues))


def test_labels_and_rule_verdict():
    assert [model_label(p) for p in (0.7, 0.5, 0.3)] == ["favourable", "neutral", "unfavourable"]
    assert rule_verdict(sig("positive", "positive", "neutral")) == "favourable"
    assert rule_verdict(sig("caution", "caution", "positive")) == "unfavourable"
    assert rule_verdict(sig("caution", "neutral", "neutral")) == "unfavourable"
    assert rule_verdict(sig("positive", "neutral", "neutral")) == "neutral"


def test_validated_when_everything_agrees():
    v = check_status(strong(), 0.70, 0.66, sig("positive", "positive", "positive"))
    assert v["status"] == "validated" and v["agreement"] == "agree" and all(c["passed"] for c in v["checks"])


def test_conflict_between_models_and_rules_is_flagged():
    v = check_status(strong(), 0.70, 0.66, sig("caution", "caution", "neutral"))
    assert v["status"] == "conflict" and "Do not rely" in v["summary"]


def test_neutral_against_favourable_is_not_a_conflict():
    v = check_status(strong(), 0.50, 0.52, sig("positive", "positive", "positive"))
    assert v["status"] == "validated" and v["agreement"] == "partial" and "do not contradict" in v["summary"]


def test_models_that_disagree_lower_confidence():
    v = check_status(strong(), 0.80, 0.50, sig("positive", "positive", "neutral"))
    assert v["status"] == "low_confidence" and not next(c for c in v["checks"] if "agree" in c["name"] and "XGBoost" in c["name"])["passed"]


def test_missing_inputs_and_negative_earnings_lower_confidence():
    v = check_status(strong(pe=None, pb=None, roe=None, current_ratio=None), 0.6, 0.6, sig("positive", "positive", "neutral"))
    failed = [c["name"] for c in v["checks"] if not c["passed"]]
    assert v["status"] == "low_confidence" and "Inputs are present" in failed and "Earnings are positive" in failed


def test_unusual_inputs_lower_confidence():
    card = {"feature_stats": {f: {"p1": 0.0, "p99": 0.1, "median": 0.05} for f in FEATURES}}
    v = check_status(strong(), 0.6, 0.6, sig("positive", "positive", "neutral"), card=card)
    assert v["status"] == "low_confidence" and not next(c for c in v["checks"] if "range" in c["name"])["passed"]


def test_data_problems_lower_confidence_but_notes_do_not():
    bad = [{"kind": "missing", "code": "missing_item", "item": "Total Debt", "year": None, "message": ""}]
    note = [{"kind": "note", "code": "extreme_change", "item": None, "year": None, "message": ""}]
    s = sig("positive", "positive", "neutral")
    assert check_status(strong(), 0.6, 0.6, s, bad)["status"] == "low_confidence"
    assert check_status(strong(), 0.6, 0.6, s, note)["status"] == "validated"


# ---- the whole agent ---------------------------------------------------------------------------

def result_for(sym, price=100.0):
    prof = provider.profile(sym)
    return analyze(provider.financials(sym), prof, prof["market"], price, "2026-11-13")


@pytest.mark.parametrize("sym", [s["symbol"] for s in provider.symbols()])
def test_every_sample_company_gets_a_complete_validated_assessment(sym, bundle, monkeypatch):
    monkeypatch.setattr(predict_mod, "get_models", lambda: bundle)
    ml = predict_mod.assess(result_for(sym))
    assert ml["available"] and ml["trained_on"] == TRAINED and 0 <= ml["ensemble"] <= 1
    assert ml["validation"]["status"] in ("validated", "low_confidence", "conflict") and len(ml["validation"]["checks"]) == 6
    assert json.dumps(ml)            # must be storable as JSON
    text = ml["validation"]["summary"] + " ".join(c["detail"] for c in ml["validation"]["checks"])
    assert not any(bad in text for bad in ("None", "nan", "{"))


def test_assessment_never_breaks_the_analysis(monkeypatch):
    monkeypatch.setattr(predict_mod, "get_models", lambda: (_ for _ in ()).throw(RuntimeError("boom")))
    ml = predict_mod.assess(result_for("TCS.BO"))
    assert ml["available"] is False and "boom" in ml["reason"]


def test_too_few_figures_withholds_the_score(bundle, monkeypatch):
    monkeypatch.setattr(predict_mod, "get_models", lambda: bundle)
    only_revenue = {"income_statement": {"2025-12-31": {"Total Revenue": 100.0}}}
    r = analyze(only_revenue, {"sector": "Energy", "currency": "USD"}, "NYSE", 10.0, "2026-11-13")
    assert predict_mod.assess(r)["available"] is False


# ---- building a training set from a data source ------------------------------------------------

def test_training_data_can_be_built_from_a_provider():
    import importlib.util
    from pathlib import Path
    spec = importlib.util.spec_from_file_location("btd", Path(__file__).resolve().parents[1] / "scripts" / "build_training_data.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    df = mod.build_rows(provider, ["RELIANCE.NS", "TCS.NS", "INFY.NS", "HDFCBANK.NS", "ICICIBANK.NS", "AAPL", "MSFT", "GOOGL", "JPM", "KO", "XOM"])
    assert list(df.columns) == ["company_id", "fiscal_year"] + FEATURES + ["forward_return", "outperform"]
    assert len(df) >= 8 and df["outperform"].isin([0, 1]).all() and df["forward_return"].notna().all()
    # every row's label is relative to the same fiscal year's median
    for _, g in df.groupby("fiscal_year"):
        assert (g["outperform"] == (g["forward_return"] > g["forward_return"].median())).all()
