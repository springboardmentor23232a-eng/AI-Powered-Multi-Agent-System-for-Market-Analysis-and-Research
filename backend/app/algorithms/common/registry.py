"""Metadata registry of M3-M6 candidate algorithms and their operational status."""
from __future__ import annotations

from typing import Any

ALGORITHM_REGISTRY: dict[str, dict[str, Any]] = {
    "m3_baseline_ratios": {
        "module": "M3",
        "name": "Existing Financial Ratio Baseline",
        "version": "1.0.0",
        "type": "deterministic",
        "status": "implemented",
        "notes": "Authoritative rule-based signal from app.agents.fundamental.score_fundamentals.",
    },
    "m3_weighted_health_score": {
        "module": "M3",
        "name": "Weighted Financial Health Scoring",
        "version": "1.0.0",
        "type": "rule_based",
        "status": "implemented",
        "notes": "Composite 0-100 score across growth, profitability, leverage, liquidity, and cash quality.",
    },
    "m3_altman_z_score": {
        "module": "M3",
        "name": "Altman Z-Score (Z / Z'' variants)",
        "version": "1.0.0",
        "type": "statistical",
        "status": "implemented",
        "notes": "Excluded for Financial Services; requires retained_earnings (unavailable in current yfinance extracts).",
    },
    "m3_logistic_regression": {
        "module": "M3",
        "name": "Logistic Regression Distress Classifier",
        "version": "1.0.0",
        "type": "supervised_ml",
        "status": "blocked",
        "notes": "Blocked on live equity data: no labelled financial-distress ground-truth dataset in repository.",
    },
    "m3_random_forest": {
        "module": "M3",
        "name": "Random Forest Distress Classifier",
        "version": "1.0.0",
        "type": "supervised_ml",
        "status": "blocked",
        "notes": "Blocked: no labelled financial-distress dataset and scikit-learn not installed in requirements.txt.",
    },
    "m3_xgboost": {
        "module": "M3",
        "name": "XGBoost Distress Classifier",
        "version": "1.0.0",
        "type": "supervised_ml",
        "status": "blocked",
        "notes": "Blocked: no labelled financial-distress dataset and xgboost not installed in requirements.txt.",
    },
    "m3_isolation_forest": {
        "module": "M3",
        "name": "Isolation Forest Financial Anomaly Detector",
        "version": "1.0.0",
        "type": "unsupervised_ml",
        "status": "implemented",
        "notes": "Pure-NumPy Liu-Ting-Zhou (2008) Isolation Forest on standardized non-financial ratios.",
    },
}

