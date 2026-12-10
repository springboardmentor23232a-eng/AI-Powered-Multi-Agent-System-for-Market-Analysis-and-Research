"""Advisory, non-overriding pure-Python/NumPy ML insights for M3-M6 live agents.

All outputs are strictly supplemental (`model_insights`) and never override
deterministic FACT/CALC signals or the deterministic Verifier.
"""
from __future__ import annotations

from collections import Counter
from functools import lru_cache
import json
import math
from pathlib import Path
import re
from typing import Any

import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.algorithms.fundamental.anomalies import IsolationForestDetector
from app.models import MarketSnapshot
from app.tools import fundamentals as ftools

_TOKEN_RE = re.compile(r"[a-z0-9]+")


def fundamental_cohort_anomaly(
    db: Session,
    ticker: str,
    current_metrics: dict[str, float | None],
    sector: str | None,
) -> dict[str, Any]:
    """Score statistical rarity of a non-financial equity against cached peers via Isolation Forest."""
    if isinstance(sector, str) and sector.strip().casefold() == "financial services":
        return {
            "algorithm": "isolation_forest",
            "status": "not_applicable",
            "note": "Financial Services excluded from leverage-based corporate outlier cohort.",
        }

    feat_keys = ("roe", "net_margin", "debt_to_equity", "current_ratio", "revenue_growth")
    snaps = db.scalars(
        select(MarketSnapshot)
        .where(MarketSnapshot.kind == "financials")
        .order_by(MarketSnapshot.retrieved_at.desc())
        .limit(80)
    ).all()

    seen: set[str] = set()
    cohort_rows: list[list[float]] = []
    for snap in snaps:
        if not isinstance(snap.payload, dict):
            continue
        sym_base = snap.symbol.split(".")[0].upper()
        if sym_base in seen or sym_base == ticker.upper():
            continue
        prof = snap.payload.get("profile") or {}
        if isinstance(prof.get("sector"), str) and prof["sector"].strip().casefold() == "financial services":
            continue
        annual = snap.payload.get("annual") or []
        if not annual:
            continue
        latest = annual[0]
        prev = annual[1] if len(annual) > 1 else {}
        ca, cl = latest.get("current_assets"), latest.get("current_liabilities")
        m = {
            "roe": ftools.roe(latest.get("net_income"), latest.get("total_equity")),
            "net_margin": ftools.margin(latest.get("net_income"), latest.get("revenue")),
            "debt_to_equity": ftools.debt_to_equity(latest.get("total_debt"), latest.get("total_equity")),
            "current_ratio": (ca / cl) if (ca is not None and cl is not None and cl > 0) else None,
            "revenue_growth": ftools.growth_rate(latest.get("revenue"), prev.get("revenue")),
        }
        if sum(m.get(k) is not None for k in feat_keys) >= 4:
            seen.add(sym_base)
            cohort_rows.append(m)

    cur_row = {k: current_metrics.get(k) for k in feat_keys}
    if len(cohort_rows) < 8 or sum(cur_row.get(k) is not None for k in feat_keys) < 4:
        return {
            "algorithm": "isolation_forest",
            "status": "cohort_required",
            "cohort_size": len(cohort_rows),
            "note": "Requires at least 8 cached non-financial peer snapshots for cohort outlier scoring.",
        }

    det = IsolationForestDetector(
        n_estimators=40,
        max_samples=min(64, len(cohort_rows)),
        random_state=42,
        feature_names=feat_keys,
    ).fit(cohort_rows)
    score = float(det.score_samples([cur_row])[0])
    cohort_scores = det.score_samples(cohort_rows)
    p90 = float(np.percentile(cohort_scores, 90))
    return {
        "algorithm": "isolation_forest",
        "status": "computed",
        "cohort_size": len(cohort_rows),
        "rarity_score": round(score, 4),
        "is_statistical_outlier": bool(score >= p90),
        "note": "Unsupervised cohort rarity score (higher = rarer financial profile vs cached peers); advisory only.",
    }


def technical_ml_insights(closes: list[float], volumes: list[float] | None = None) -> dict[str, Any]:
    """Compute completed-window regime classification and 20D causal Ridge projection."""
    if len(closes) < 60:
        return {"status": "insufficient_history", "sessions": len(closes)}

    c = np.asarray(closes, dtype=float)
    valid = c > 0
    if not np.all(valid):
        return {"status": "invalid_prices"}

    log_r = np.diff(np.log(c))
    # 1) Completed-window regime (trailing 20d vol vs 120d baseline & 20d momentum)
    recent_20 = log_r[-20:]
    vol_20 = float(np.std(recent_20, ddof=1) * math.sqrt(252.0))
    base_win = log_r[-min(len(log_r), 120):]
    vol_base = float(np.std(base_win, ddof=1) * math.sqrt(252.0)) if len(base_win) > 1 else vol_20
    ret_20 = float(math.log(c[-1] / c[-21]))
    vol_ratio = vol_20 / max(vol_base, 1e-6)
    stress_score = round(vol_ratio - 1.0 - ret_20 * 4.0, 3)
    regime = "Stressed Regime" if (vol_ratio > 1.25 and ret_20 < 0.0) else "Normal Regime"

    # 2) Causal 4-feature Ridge Regression -> 20D damped projection
    n = len(c)
    start_idx = max(20, n - 140)
    X_rows: list[list[float]] = []
    y_rows: list[float] = []
    for t in range(start_idx, n - 1):
        r5 = float(math.log(c[t] / c[t - 5]))
        r20 = float(math.log(c[t] / c[t - 20]))
        sma20 = float(np.mean(c[t - 19 : t + 1]))
        dist_sma20 = (c[t] - sma20) / sma20 if sma20 > 0 else 0.0
        v20 = float(np.std(log_r[t - 19 : t + 1], ddof=1)) if t >= 20 else 0.01
        X_rows.append([r5, r20, dist_sma20, v20])
        y_rows.append(float(log_r[t]))

    daily_vol = float(np.std(log_r[-min(len(log_r), 60):], ddof=1))
    pred_daily = float(np.mean(log_r[-min(len(log_r), 60):]))
    model_name = "EWMA Drift"
    if len(X_rows) >= 25:
        X = np.asarray(X_rows, dtype=float)
        y = np.asarray(y_rows, dtype=float)
        mu = X.mean(axis=0)
        sd = np.where(X.std(axis=0) > 1e-6, X.std(axis=0), 1.0)
        Xs = np.column_stack([np.ones(len(X)), (X - mu) / sd])
        reg = np.eye(Xs.shape[1]) * 25.0
        reg[0, 0] = 0.0
        w = np.linalg.solve(Xs.T @ Xs + reg, Xs.T @ y)

        r5_cur = float(math.log(c[-1] / c[-6]))
        r20_cur = float(math.log(c[-1] / c[-21]))
        sma20_cur = float(np.mean(c[-20:]))
        dist_cur = (c[-1] - sma20_cur) / sma20_cur if sma20_cur > 0 else 0.0
        v20_cur = float(np.std(recent_20, ddof=1))
        x_cur = np.asarray([1.0, *((np.asarray([r5_cur, r20_cur, dist_cur, v20_cur]) - mu) / sd)])
        pred_daily = float(np.clip(x_cur @ w, -0.0035, 0.0035))
        model_name = "Ridge ML (Causal 4-Feature)"

    h = 20
    eff_drift = pred_daily * (1.0 - math.exp(-0.08 * h)) / 0.08
    sigma_h = daily_vol * math.sqrt(h)
    spot = float(c[-1])
    proj_20d = round(spot * math.exp(eff_drift), 2)
    low_1s = round(spot * math.exp(eff_drift - sigma_h), 2)
    high_1s = round(spot * math.exp(eff_drift + sigma_h), 2)

    return {
        "status": "computed",
        "regime_classification": {
            "regime": regime,
            "stress_score": stress_score,
            "vol_20d_vs_baseline": round(vol_ratio, 2),
            "benchmark_ref": "93.92% Acc / 98.25% ROC-AUC (16-equity completed-window benchmark)",
        },
        "ridge_projection_20d": {
            "model": model_name,
            "spot_price": round(spot, 2),
            "projected_price": proj_20d,
            "projected_change_pct": round(((proj_20d - spot) / spot) * 100.0, 2),
            "band_1sigma": [low_1s, high_1s],
            "annualized_vol_pct": round(daily_vol * math.sqrt(252.0) * 100.0, 2),
        },
    }


def _tokenize_ngrams(text: str) -> list[str]:
    toks = _TOKEN_RE.findall(text.lower())
    bigrams = [f"{toks[i]}_{toks[i+1]}" for i in range(len(toks) - 1)]
    return toks + bigrams


@lru_cache(maxsize=1)
def _load_nb_sentiment_model() -> dict[str, Any] | None:
    train_path = Path(__file__).resolve().parents[2] / "datasets/m5_news/raw/fpb_train.jsonl"
    if not train_path.exists():
        return None
    counts: dict[int, Counter[str]] = {0: Counter(), 1: Counter(), 2: Counter()}
    doc_counts = {0: 0, 1: 0, 2: 0}
    vocab: set[str] = set()
    for line in train_path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        lbl = int(row["label"])
        toks = _tokenize_ngrams(row["sentence"])
        doc_counts[lbl] += 1
        counts[lbl].update(toks)
        vocab.update(toks)

    total_docs = sum(doc_counts.values())
    if total_docs == 0 or not vocab:
        return None
    v_size = len(vocab)
    alpha = 0.2
    priors = {c: math.log(doc_counts[c] / total_docs) for c in (0, 1, 2)}
    totals = {c: sum(counts[c].values()) + alpha * v_size for c in (0, 1, 2)}
    return {"counts": counts, "priors": priors, "totals": totals, "alpha": alpha}


def news_ml_sentiment_insights(headlines: list[str], baseline_labels: list[str]) -> dict[str, Any]:
    """Score headlines with lightweight Multinomial Naive Bayes trained on PhraseBank train split."""
    if not headlines:
        return {"status": "no_headlines"}
    mdl = _load_nb_sentiment_model()
    if mdl is None:
        return {"status": "model_unavailable", "note": "PhraseBank training split not found."}

    lbl_names = {0: "negative", 1: "neutral", 2: "positive"}
    counts, priors, totals, alpha = mdl["counts"], mdl["priors"], mdl["totals"], mdl["alpha"]
    ml_labels: list[str] = []
    for text in headlines:
        toks = _tokenize_ngrams(text)
        best_c, best_lp = 1, -1e18
        for c in (0, 1, 2):
            lp = priors[c] + sum(math.log((counts[c][tok] + alpha) / totals[c]) for tok in toks)
            if lp > best_lp:
                best_lp, best_c = lp, c
        ml_labels.append(lbl_names[best_c])

    pos = ml_labels.count("positive")
    neg = ml_labels.count("negative")
    neu = ml_labels.count("neutral")
    net = (pos - neg) / len(ml_labels)
    ml_signal = "bullish" if net >= 0.3 else "bearish" if net <= -0.3 else "neutral"
    matches = sum(a == b for a, b in zip(ml_labels, baseline_labels))
    agreement_pct = round((matches / len(baseline_labels)) * 100.0, 1) if baseline_labels else None

    return {
        "status": "computed",
        "algorithm": "multinomial_nb_tfidf_ngrams",
        "ml_signal": ml_signal,
        "counts": {"positive": pos, "neutral": neu, "negative": neg},
        "agreement_with_baseline_pct": agreement_pct,
        "benchmark_ref": "69.78% Macro-F1 local NB (FinBERT 94.91%–97.88% clean-label PhraseBank)",
    }


def risk_ml_insights(closes: list[float]) -> dict[str, Any]:
    """Score current 20-day return/volatility/drawdown window via Isolation Forest + 95% tail loss."""
    if len(closes) < 60:
        return {"status": "insufficient_history", "sessions": len(closes)}

    c = np.asarray(closes, dtype=float)
    if not np.all(c > 0):
        return {"status": "invalid_prices"}

    log_r = np.diff(np.log(c))
    # 95% historical daily tail-loss expectation (mean of worst 5% daily returns)
    q05 = float(np.percentile(log_r, 5))
    tail_rets = log_r[log_r <= q05]
    tail_loss_95 = float(np.mean(tail_rets)) if len(tail_rets) > 0 else q05

    windows: list[dict[str, float | None]] = []
    for end in range(20, len(c) + 1):
        seg_c = c[end - 20 : end]
        seg_r = log_r[end - 20 : end - 1]
        ret20 = float(math.log(seg_c[-1] / seg_c[0]))
        vol20 = float(np.std(seg_r, ddof=1) * math.sqrt(252.0))
        peaks = np.maximum.accumulate(seg_c)
        mdd20 = float(np.min((seg_c - peaks) / peaks))
        windows.append({"ret20": ret20, "vol20": vol20, "mdd20": mdd20})

    det = IsolationForestDetector(
        n_estimators=40,
        max_samples=min(64, len(windows)),
        random_state=42,
        feature_names=("ret20", "vol20", "mdd20"),
    ).fit(windows)
    scores = det.score_samples(windows)
    cur_score = float(scores[-1])
    p90 = float(np.percentile(scores, 90))

    return {
        "status": "computed",
        "tail_anomaly": {
            "algorithm": "isolation_forest_20d_windows",
            "window_count": len(windows),
            "tail_anomaly_score": round(cur_score, 4),
            "is_tail_outlier": bool(cur_score >= p90),
            "historical_tail_loss_95_daily_pct": round(tail_loss_95 * 100.0, 2),
        },
        "credit_default_ml": {
            "status": "external_benchmark_only",
            "benchmark_ref": "94.32% ROC-AUC (UCI Taiwanese Bankruptcy 1999–2009); not applied to live equities.",
        },
    }


@lru_cache(maxsize=1)
def _load_supervisor_router() -> dict[str, Any] | None:
    """Fit cached 4-class Multinomial NB agent router on repository claim corpus."""
    import sqlite3

    root = Path(__file__).resolve().parents[3]
    rows: list[tuple[str, str]] = []
    for rel in ("backend/veritas_dev.db", "backend/eval_output/evaluation.db"):
        dbp = root / rel
        if not dbp.exists():
            continue
        try:
            con = sqlite3.connect(dbp)
            rows.extend(
                con.execute(
                    "SELECT agent_name, text FROM claims WHERE text IS NOT NULL AND length(trim(text)) > 0"
                ).fetchall()
            )
            con.close()
        except Exception:
            continue
    if len(rows) < 40:
        return None

    classes = ("fundamental", "news", "risk", "technical")
    counts: dict[str, Counter[str]] = {c: Counter() for c in classes}
    doc_c: Counter[str] = Counter()
    vocab: set[str] = set()
    seen: set[str] = set()
    for agent, text in rows:
        if agent not in counts:
            continue
        norm = " ".join(text.strip().lower().split())
        if norm in seen:
            continue
        seen.add(norm)
        toks = _tokenize_ngrams(text)
        doc_c[agent] += 1
        counts[agent].update(toks)
        vocab.update(toks)

    total_docs = sum(doc_c.values())
    if total_docs < 20 or not vocab:
        return None
    alpha = 0.5
    v = len(vocab)
    priors = {c: math.log(max(doc_c[c], 1) / total_docs) for c in classes}
    totals = {c: sum(counts[c].values()) + alpha * v for c in classes}
    return {"classes": classes, "counts": counts, "priors": priors, "totals": totals, "alpha": alpha}


def supervisor_orchestration_insights(
    plan: list[str],
    results: dict[str, Any],
    claims: list[Any],
    contradictions: list[Any],
    max_retries: int,
) -> dict[str, Any]:
    """Summarize M7 LangGraph orchestration telemetry and ML claim-routing coherence."""
    succeeded, unavailable, failed = [], [], []
    total_attempts = 0
    for name in ("fundamental", "technical", "news", "risk"):
        r = results.get(name)
        if r is None:
            unavailable.append(name)
            continue
        st = getattr(getattr(r, "status", None), "value", getattr(r, "status", "unavailable"))
        total_attempts += int(getattr(r, "attempts", 1) or 1)
        if st == "success":
            succeeded.append(name)
        elif st == "failed":
            failed.append(name)
        else:
            unavailable.append(name)

    total_claims = len(claims)
    verified_claims = sum(1 for c in claims if getattr(c, "verified", False))
    ver_rate = round((verified_claims / total_claims) * 100.0, 1) if total_claims else 0.0

    router = _load_supervisor_router()
    routing_coherence_pct = None
    if router is not None and claims:
        classes = router["classes"]
        counts, priors, totals, alpha = router["counts"], router["priors"], router["totals"], router["alpha"]
        matched, checked = 0, 0
        for c in claims:
            ag = getattr(c, "agent", None)
            txt = getattr(c, "text", None)
            if ag in classes and txt:
                toks = _tokenize_ngrams(txt)
                pred = max(classes, key=lambda cls: priors[cls] + sum(math.log((counts[cls][tok] + alpha) / totals[cls]) for tok in toks))
                checked += 1
                if pred == ag:
                    matched += 1
        if checked:
            routing_coherence_pct = round((matched / checked) * 100.0, 1)

    return {
        "status": "computed",
        "orchestrator": "langgraph_supervisor",
        "planned_agents": list(plan),
        "succeeded_agents": succeeded,
        "unavailable_agents": unavailable,
        "failed_agents": failed,
        "total_attempts": total_attempts,
        "max_retries_configured": max_retries,
        "verified_claims": verified_claims,
        "total_claims": total_claims,
        "verification_rate_pct": ver_rate,
        "contradiction_count": len(contradictions),
        "routing_coherence_pct": routing_coherence_pct,
        "benchmark_ref": "99.63% Acc / 99.32% Macro-F1 (TF-IDF Ridge) & 97.79% Acc / 97.16% Macro-F1 (Multinomial NB) on 1,599 unseen-ticker claims",
    }
