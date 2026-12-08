"""Unit tests for M3 Fundamental Analysis algorithms, safeguards, and integration."""
from __future__ import annotations

import numpy as np
import pytest

from app.algorithms.common.dataset import FEATURE_NAMES, build_fundamental_dataset, extract_feature_record
from app.algorithms.common.evaluation import classification_metrics
from app.algorithms.common.preprocessing import LeakageSafePreprocessor, stratified_train_test_split
from app.algorithms.fundamental.anomalies import IsolationForestDetector
from app.algorithms.fundamental.distress import (
    LogisticRegressionDistress,
    evaluate_supervised_distress_candidates,
)
from app.algorithms.fundamental.scoring import altman_z_score, weighted_health_score


def _sample_annual(year: int = 2025, rev: float = 1000.0, ni: float = 150.0, equity: float = 600.0) -> list[dict]:
    return [
        {
            "year": year,
            "revenue": rev,
            "gross_profit": rev * 0.45,
            "ebit": rev * 0.22,
            "operating_income": rev * 0.22,
            "interest_expense": 15.0,
            "net_income": ni,
            "total_assets": 1200.0,
            "total_liabilities": 600.0,
            "current_assets": 450.0,
            "current_liabilities": 200.0,
            "total_debt": 150.0,
            "total_equity": equity,
            "cash": 120.0,
            "operating_cash_flow": ni * 1.1,
            "free_cash_flow": ni * 0.85,
            "retained_earnings": 350.0,
        },
        {
            "year": year - 1,
            "revenue": rev * 0.88,
            "gross_profit": rev * 0.88 * 0.43,
            "ebit": rev * 0.88 * 0.20,
            "operating_income": rev * 0.88 * 0.20,
            "interest_expense": 14.0,
            "net_income": ni * 0.82,
            "total_assets": 1100.0,
            "total_liabilities": 560.0,
            "current_assets": 400.0,
            "current_liabilities": 190.0,
            "total_debt": 160.0,
            "total_equity": equity * 0.9,
            "cash": 100.0,
            "operating_cash_flow": ni * 0.85,
            "free_cash_flow": ni * 0.65,
            "retained_earnings": 280.0,
        },
    ]


def test_dataset_preserves_missing_values_and_provenance():
    annual = [
        {"year": 2025, "revenue": 500.0, "net_income": 50.0, "total_assets": 1000.0},
    ]
    rec = extract_feature_record(
        ticker="TEST",
        market="NSE",
        profile={"sector": "Technology", "currency": "INR", "marketCap": 2000.0},
        annual=annual,
        provenance={"source_hash": "abc123", "retrieved_at": "2026-12-01T10:00:00Z"},
    )
    assert rec is not None
    assert rec.fiscal_year == 2025
    assert rec.currency == "INR"
    assert rec.provenance["source_hash"] == "abc123"
    # Missing inputs must remain None, never coerced to 0.0
    assert rec.features["debt_to_equity"] is None
    assert rec.features["current_ratio"] is None
    assert rec.features["revenue_growth"] is None
    assert rec.features["net_margin"] == pytest.approx(0.10)


def test_weighted_health_score_bands_and_financial_services_exclusion():
    strong_metrics = {
        "revenue_growth": 0.20,
        "net_income_growth": 0.25,
        "net_margin": 0.20,
        "roe": 0.22,
        "roa": 0.12,
        "debt_to_equity": 0.2,
        "debt_to_assets": 0.10,
        "current_ratio": 2.2,
        "interest_coverage": 9.0,
        "cash_conversion": 1.1,
        "fcf_margin": 0.15,
    }
    res_strong = weighted_health_score(strong_metrics, sector="Technology")
    assert res_strong["status"] == "computed"
    assert res_strong["band"] == "strong"
    assert res_strong["score"] >= 70.0

    weak_metrics = {
        "revenue_growth": -0.08,
        "net_income_growth": -0.18,
        "net_margin": -0.02,
        "roe": 0.01,
        "roa": 0.01,
        "debt_to_equity": 1.9,
        "debt_to_assets": 0.75,
        "current_ratio": 0.6,
        "interest_coverage": 1.2,
        "cash_conversion": 0.1,
        "fcf_margin": -0.04,
    }
    res_weak = weighted_health_score(weak_metrics, sector="Industrials")
    assert res_weak["status"] == "computed"
    assert res_weak["band"] == "weak"
    assert res_weak["score"] < 45.0

    # Financial Services excludes liquidity dimension & debt_to_equity
    res_bank = weighted_health_score(
        {"net_margin": 0.18, "roe": 0.16, "roa": 0.018, "debt_to_assets": 0.20},
        sector="Financial Services",
    )
    assert res_bank["status"] == "computed"
    assert res_bank["dimension_scores"]["liquidity"] is None
    assert any("Financial Services" in lim for lim in res_bank["limitations"])

    # Insufficient dimensions refuses to fabricate a score
    res_insufficient = weighted_health_score({"net_margin": 0.10}, sector="Technology")
    assert res_insufficient["status"] == "insufficient_data"
    assert res_insufficient["score"] is None


def test_altman_z_score_applicability_and_missing_inputs():
    # Financial Services must be excluded
    bank = altman_z_score({"total_assets": 1000.0, "total_liabilities": 800.0}, sector="Financial Services")
    assert bank["status"] == "not_applicable"
    assert bank["score"] is None

    # Missing retained_earnings must NOT be substituted with 0
    no_re = altman_z_score(
        {
            "total_assets": 1200.0,
            "total_liabilities": 600.0,
            "working_capital": 250.0,
            "ebit": 220.0,
            "revenue": 1000.0,
            "market_cap": 2000.0,
        },
        sector="Industrials",
    )
    assert no_re["status"] == "incomplete_inputs"
    assert "retained_earnings" in no_re["missing_inputs"]
    assert no_re["score"] is None

    # Exact public manufacturing Z-Score calculation
    mfg = altman_z_score(
        {
            "total_assets": 1000.0,
            "total_liabilities": 500.0,
            "working_capital": 200.0,   # X1 = 0.20 -> 0.24
            "retained_earnings": 300.0, # X2 = 0.30 -> 0.42
            "ebit": 150.0,              # X3 = 0.15 -> 0.495
            "market_cap": 1500.0,       # X4 = 3.00 -> 1.80
            "revenue": 1200.0,          # X5 = 1.20 -> 1.20
        },
        sector="Industrials",
        variant="public_manufacturing",
    )
    assert mfg["status"] == "computed"
    assert mfg["score"] == pytest.approx(4.155, abs=1e-4)
    assert mfg["zone"] == "safe"

    # Non-manufacturing Z''-Score distress zone
    non_mfg = altman_z_score(
        {
            "total_assets": 1000.0,
            "total_liabilities": 950.0,
            "working_capital": -50.0,
            "retained_earnings": -100.0,
            "ebit": 10.0,
            "total_equity": 50.0,
        },
        sector="Consumer Cyclical",
        variant="non_manufacturing",
    )
    assert non_mfg["status"] == "computed"
    assert non_mfg["zone"] == "distress"


def test_supervised_distress_blocked_without_labels():
    dataset = build_fundamental_dataset([
        {"ticker": "AAA", "market": "NSE", "profile": {"sector": "Technology"}, "annual": _sample_annual()},
    ])
    rows = [r.features for r in dataset]
    records = evaluate_supervised_distress_candidates(rows, labels=None, dataset_source="test_cache")
    assert len(records) == 3
    assert all(r.status == "blocked" for r in records)


def test_leakage_safe_preprocessing_and_logistic_regression_pipeline():
    rng = np.random.default_rng(7)
    rows = []
    labels = []
    for i in range(40):
        distressed = i >= 20
        row = {k: 0.0 for k in FEATURE_NAMES}
        row["net_margin"] = float((-0.15 if distressed else 0.18) + rng.normal(0, 0.03))
        row["debt_to_equity"] = float((2.5 if distressed else 0.3) + rng.normal(0, 0.1))
        row["current_ratio"] = float((0.7 if distressed else 2.1) + rng.normal(0, 0.1))
        row["roe"] = float((-0.12 if distressed else 0.20) + rng.normal(0, 0.03))
        rows.append(row)
        labels.append(1 if distressed else 0)

    y = np.asarray(labels, dtype=int)
    train_idx, test_idx = stratified_train_test_split(y, test_size=0.25, random_state=42)
    assert len(set(train_idx) & set(test_idx)) == 0
    assert np.sum(y[test_idx] == 1) == 5
    assert np.sum(y[test_idx] == 0) == 5

    # Verify train-only preprocessing is unaffected by extreme values in test_rows
    train_rows = [rows[i] for i in train_idx]
    test_rows = [rows[i] for i in test_idx]
    prep = LeakageSafePreprocessor(FEATURE_NAMES).fit(train_rows)
    means_before = prep.means_.copy()
    extreme_test = [{k: 1e6 for k in FEATURE_NAMES}]
    _ = prep.transform(extreme_test)
    assert np.allclose(prep.means_, means_before)

    model_a = LogisticRegressionDistress().fit(train_rows, y[train_idx])
    model_b = LogisticRegressionDistress().fit(train_rows, y[train_idx])
    probs_a = model_a.predict_proba(test_rows)
    probs_b = model_b.predict_proba(test_rows)
    assert np.allclose(probs_a, probs_b)

    metrics = classification_metrics(y[test_idx], (probs_a >= 0.5).astype(int), probs_a)
    assert metrics["macro_f1"] >= 0.90
    assert metrics["roc_auc"] >= 0.95


def test_isolation_forest_reproducibility_and_outlier_detection():
    rng = np.random.default_rng(123)
    normal_rows = []
    for _ in range(25):
        row = {k: 0.0 for k in FEATURE_NAMES}
        row["net_margin"] = float(0.15 + rng.normal(0, 0.02))
        row["roe"] = float(0.18 + rng.normal(0, 0.02))
        row["debt_to_equity"] = float(0.35 + rng.normal(0, 0.05))
        row["current_ratio"] = float(1.8 + rng.normal(0, 0.1))
        normal_rows.append(row)

    outlier = {k: 0.0 for k in FEATURE_NAMES}
    outlier["net_margin"] = -0.85
    outlier["roe"] = -0.90
    outlier["debt_to_equity"] = 8.5
    outlier["current_ratio"] = 0.2

    det1 = IsolationForestDetector(n_estimators=60, contamination=0.10, random_state=42).fit(normal_rows)
    det2 = IsolationForestDetector(n_estimators=60, contamination=0.10, random_state=42).fit(normal_rows)

    s1 = det1.score_samples(normal_rows + [outlier])
    s2 = det2.score_samples(normal_rows + [outlier])
    assert np.allclose(s1, s2)
    assert s1[-1] > float(np.median(s1[:-1]))
    preds = det1.predict([outlier])
    assert preds[0]["is_unusual_profile"] is True
    assert "not evidence of fraud or distress" in preds[0]["note"]


def test_fundamental_agent_peer_inputs_currency_check_fcf_and_insight_isolation(db):
    from datetime import datetime, timezone
    from app.agents.base import AgentContext
    from app.agents.fundamental import FundamentalAgent
    from app.models import ResearchTask, User
    from app.services.llm import TemplateLLM
    from tests.fakes import FakeNews, FakeProvider, make_ohlcv

    user = User(email="m3@example.com", password_hash="x", full_name="M3 Tester")
    db.add(user)
    db.flush()
    task = ResearchTask(user_id=user.user_id, ticker="AAPL", market="NASDAQ", status="running")
    db.add(task)
    db.flush()

    def _fin(sector: str, currency: str, rev: float, ni: float):
        return {
            "profile": {
                "longName": "Test Co",
                "sector": sector,
                "industry": "IT Services",
                "currency": currency,
                "marketCap": 1_000_000.0,
                "sharesOutstanding": 1000.0,
            },
            "annual": [
                {
                    "year": 2025,
                    "revenue": rev,
                    "gross_profit": rev * 0.40,
                    "operating_income": rev * 0.22,
                    "ebit": rev * 0.22,
                    "interest_expense": 10.0,
                    "net_income": ni,
                    "total_assets": 2000.0,
                    "total_liabilities": 800.0,
                    "current_assets": 900.0,
                    "current_liabilities": 400.0,
                    "total_debt": 200.0,
                    "total_equity": 1200.0,
                    "cash": 300.0,
                    "operating_cash_flow": ni * 1.1,
                    "free_cash_flow": ni * 0.9,
                },
                {
                    "year": 2024,
                    "revenue": rev * 0.9,
                    "gross_profit": rev * 0.9 * 0.38,
                    "operating_income": rev * 0.9 * 0.20,
                    "ebit": rev * 0.9 * 0.20,
                    "interest_expense": 10.0,
                    "net_income": ni * 0.85,
                    "total_assets": 1800.0,
                    "total_liabilities": 750.0,
                    "current_assets": 800.0,
                    "current_liabilities": 380.0,
                    "total_debt": 220.0,
                    "total_equity": 1050.0,
                    "cash": 250.0,
                    "operating_cash_flow": ni * 0.9,
                    "free_cash_flow": ni * 0.7,
                },
            ],
        }

    # AAPL is Technology; peers in NASDAQ_SECTORS are MSFT, NVDA, AVGO
    class PeerProvider(FakeProvider):
        def __init__(self):
            super().__init__(financials=_fin("Technology", "USD", 1000.0, 150.0))

        def get_financials(self, symbol: str):
            if symbol == "MSFT":
                return _fin("Technology", "USD", 2000.0, 320.0)
            if symbol == "NVDA":
                return _fin("Technology", "USD", 1500.0, 210.0)
            if symbol == "AVGO":
                # Incompatible currency must be excluded
                return _fin("Technology", "EUR", 1200.0, 180.0)
            return super().get_financials(symbol)

    ctx = AgentContext(
        db=db,
        market=PeerProvider(),
        news=FakeNews(),
        llm=TemplateLLM(),
        ticker="AAPL",
        market_code="NASDAQ",
        period="1y",
        task_id=task.task_id,
        now=datetime(2026, 11, 2, 12, tzinfo=timezone.utc),
    )
    res = FundamentalAgent().run(ctx)
    assert res.status.value == "success"
    d = res.data

    # Free cash flow exposed in metrics without fabrication
    assert d["metrics"]["free_cash_flow"] == pytest.approx(150.0 * 0.9)

    # Extended peer metrics (ROA, debt_to_assets, gross_margin, operating_margin) now populated
    for metric in ("net_margin", "roe", "roa", "debt_to_assets", "gross_margin", "operating_margin", "debt_to_equity"):
        assert metric in d["peer_comparisons"], f"Missing peer comparison for {metric}"
        assert d["peer_sample_sizes"][metric] >= 2

    # Currency-incompatible peer HCLTECH.NS excluded with explicit limitation
    assert any("incompatible reporting currency" in lim for lim in res.limitations)

    # model_insights is supplementary and never overrides authoritative signal/metrics
    assert d["model_insights"]["authoritative_baseline"] == "deterministic_ratios_and_rule_criteria"
    assert d["model_insights"]["weighted_health_score"]["status"] == "computed"
    assert d["model_insights"]["altman_z_score"]["status"] == "incomplete_inputs"
    assert d["model_insights"]["distress_ml"]["status"] == "blocked"


def test_uci_deduplication_fold_preprocessor_and_gbdt_reproducibility():
    from app.experiments.m3_fundamental.run_uci_cv_benchmark import (
        PureNumpyGBDT,
        TabularFoldPreprocessor,
        deduplicate_arff,
        stratified_kfold_indices,
    )

    rng = np.random.default_rng(11)
    X_base = rng.normal(0, 1, size=(30, 40))
    y_base = np.array([0] * 24 + [1] * 6, dtype=int)
    # Inject 2 exact duplicates
    X_with_dup = np.vstack([X_base, X_base[:2]])
    y_with_dup = np.concatenate([y_base, y_base[:2]])

    X_dedup, y_dedup, n_dups = deduplicate_arff(X_with_dup, y_with_dup)
    assert n_dups == 2
    assert len(y_dedup) == 30

    folds = stratified_kfold_indices(y_dedup, n_splits=3, seed=42)
    assert len(folds) == 3
    for tr_f, va_f in folds:
        assert len(set(tr_f) & set(va_f)) == 0
        prep = TabularFoldPreprocessor(winsorize=True)
        X_tr = prep.fit_transform(X_dedup[tr_f])
        means_before = prep.means_.copy()
        _ = prep.transform(X_dedup[va_f] + 1000.0)
        assert np.allclose(prep.means_, means_before)

    gb1 = PureNumpyGBDT(n_estimators=10, max_depth=2, random_state=42).fit(X_base, y_base)
    gb2 = PureNumpyGBDT(n_estimators=10, max_depth=2, random_state=42).fit(X_base, y_base)
    assert np.allclose(gb1.predict_proba(X_base), gb2.predict_proba(X_base))


