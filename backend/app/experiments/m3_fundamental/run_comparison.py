"""Reproducible M3 algorithm comparison runner (read-only against cached snapshots)."""
from __future__ import annotations

import json
from pathlib import Path
import sqlite3
import time
from typing import Any

import numpy as np

from app.agents.fundamental import score_fundamentals
from app.algorithms.common.dataset import FEATURE_NAMES, build_fundamental_dataset, is_financial_services
from app.algorithms.fundamental.anomalies import IsolationForestDetector
from app.algorithms.fundamental.distress import evaluate_supervised_distress_candidates
from app.algorithms.fundamental.scoring import altman_z_score, weighted_health_score


def load_cached_observations(db_path: Path) -> list[dict[str, Any]]:
    con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    try:
        rows = con.execute(
            "SELECT symbol, payload, content_hash, retrieved_at "
            "FROM market_snapshots WHERE kind = 'financials' ORDER BY symbol"
        ).fetchall()
    finally:
        con.close()

    observations: list[dict[str, Any]] = []
    for symbol, payload_raw, content_hash, retrieved_at in rows:
        payload = json.loads(payload_raw) if isinstance(payload_raw, str) else payload_raw
        if not isinstance(payload, dict):
            continue
        market = "NSE" if symbol.endswith(".NS") else "BSE" if symbol.endswith(".BO") else "US"
        observations.append({
            "ticker": symbol,
            "market": market,
            "profile": payload.get("profile") or {},
            "annual": payload.get("annual") or [],
            "provenance": {"content_hash": content_hash, "retrieved_at": str(retrieved_at)},
        })
    return observations


def run_m3_experiment(db_path: Path) -> dict[str, Any]:
    observations = load_cached_observations(db_path)
    records = build_fundamental_dataset(observations)

    # Deduplicate dual-listed NSE/BSE tickers by keeping primary (.NS or US) for cohort analysis
    seen_base: set[str] = set()
    unique_records = []
    for rec in records:
        base = rec.ticker.removesuffix(".NS").removesuffix(".BO")
        if base in seen_base:
            continue
        seen_base.add(base)
        unique_records.append(rec)

    t0 = time.perf_counter()
    baseline_signals = {"bullish": 0, "neutral": 0, "bearish": 0}
    for rec in unique_records:
        sig = score_fundamentals(rec.features, rec.sector)
        baseline_signals[sig.value] += 1
    baseline_ms = (time.perf_counter() - t0) * 1000.0

    t1 = time.perf_counter()
    weighted_bands = {"strong": 0, "moderate": 0, "weak": 0, "insufficient_data": 0}
    weighted_scores: list[float] = []
    for rec in unique_records:
        res = weighted_health_score(rec.features, rec.sector)
        if res["status"] == "computed" and res["score"] is not None:
            weighted_bands[res["band"]] += 1
            weighted_scores.append(res["score"])
        else:
            weighted_bands["insufficient_data"] += 1
    weighted_ms = (time.perf_counter() - t1) * 1000.0

    t2 = time.perf_counter()
    altman_statuses = {"computed": 0, "not_applicable": 0, "incomplete_inputs": 0}
    for rec in unique_records:
        z = altman_z_score(rec.raw_inputs, rec.sector)
        altman_statuses[z["status"]] += 1
    altman_ms = (time.perf_counter() - t2) * 1000.0

    non_fin = [r for r in unique_records if not is_financial_services(r.sector)]
    non_fin_rows = [r.features for r in non_fin]

    # Train/eval split for Isolation Forest (fit on first 70% sorted by ticker, evaluate on remaining 30%)
    split_idx = max(5, int(len(non_fin) * 0.7))
    train_rows = non_fin_rows[:split_idx]
    eval_rows = non_fin_rows[split_idx:]

    t3 = time.perf_counter()
    iforest = IsolationForestDetector(n_estimators=100, contamination=0.10, random_state=42).fit(train_rows)
    eval_preds = iforest.predict(eval_rows) if eval_rows else []
    iforest_ms = (time.perf_counter() - t3) * 1000.0

    # Stability check across seeds on the same train/eval split
    iforest_s2 = IsolationForestDetector(n_estimators=100, contamination=0.10, random_state=99).fit(train_rows)
    s1 = iforest.score_samples(eval_rows) if eval_rows else np.array([])
    s2 = iforest_s2.score_samples(eval_rows) if eval_rows else np.array([])
    score_corr = float(np.corrcoef(s1, s2)[0, 1]) if len(s1) >= 2 else None

    flagged_eval = [
        {"ticker": non_fin[split_idx + i].ticker, **pred}
        for i, pred in enumerate(eval_preds)
        if pred["is_unusual_profile"]
    ]

    supervised_records = [
        r.to_dict()
        for r in evaluate_supervised_distress_candidates(
            [r.features for r in unique_records],
            labels=None,
            dataset_source=str(db_path),
        )
    ]

    return {
        "total_cached_snapshots": len(observations),
        "usable_records": len(records),
        "unique_companies": len(unique_records),
        "non_financial_companies": len(non_fin),
        "baseline": {"signals": baseline_signals, "runtime_ms": round(baseline_ms, 3)},
        "weighted_health_score": {
            "bands": weighted_bands,
            "mean_score": round(float(np.mean(weighted_scores)), 2) if weighted_scores else None,
            "runtime_ms": round(weighted_ms, 3),
        },
        "altman_z_score": {"statuses": altman_statuses, "runtime_ms": round(altman_ms, 3)},
        "isolation_forest": {
            "train_n": len(train_rows),
            "eval_n": len(eval_rows),
            "threshold": round(iforest.threshold_, 4),
            "eval_flagged": flagged_eval,
            "seed_stability_corr": round(score_corr, 4) if score_corr is not None else None,
            "runtime_ms": round(iforest_ms, 3),
        },
        "supervised_distress": supervised_records,
    }


if __name__ == "__main__":
    db = Path(__file__).resolve().parents[3] / "veritas_dev.db"
    print(json.dumps(run_m3_experiment(db), indent=2))

