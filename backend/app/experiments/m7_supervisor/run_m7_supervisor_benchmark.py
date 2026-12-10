"""M7 Supervisor Agent & Multi-Agent Orchestration ML Benchmark.

Evaluates 4-class Supervisor Agent Routing (`fundamental` | `technical` | `news` | `risk`)
on 1,599 deduplicated real claims from `veritas_dev.db` + `evaluation.db`, using
strict ticker-grouped splits (zero shared tickers across train/val/test, zero duplicate texts).
"""
from __future__ import annotations

from collections import Counter
import json
import math
from pathlib import Path
import re
import sqlite3
import time
from typing import Any

import numpy as np

_TOKEN_RE = re.compile(r"[a-z0-9]+")


def _ngrams(text: str) -> list[str]:
    toks = _TOKEN_RE.findall(text.lower())
    return toks + [f"{toks[i]}_{toks[i + 1]}" for i in range(len(toks) - 1)]


def _rule_route(text: str) -> str:
    low = text.lower()
    if any(k in low for k in ("volatility", "drawdown", "contradiction", "scenario", "risk")):
        return "risk"
    if any(k in low for k in ("sma", "ema", "rsi", "macd", "support", "resistance", "52w", "session")):
        return "technical"
    if any(k in low for k in ("revenue", "margin", "roe", "roa", "debt", "equity", "cash flow", "p/e", "p/b", "fiscal")):
        return "fundamental"
    return "news"


def _load_dedup_claims(repo_root: Path) -> list[tuple[str, str, str]]:
    rows: list[tuple[str, str, str]] = []
    for rel in ("backend/veritas_dev.db", "backend/eval_output/evaluation.db"):
        db_path = repo_root / rel
        if not db_path.exists():
            continue
        con = sqlite3.connect(db_path)
        q = """
        SELECT rt.ticker, c.agent_name, c.text
        FROM claims c
        JOIN research_tasks rt ON c.task_id = rt.task_id
        WHERE c.text IS NOT NULL AND length(trim(c.text)) > 0
        """
        rows.extend(con.execute(q).fetchall())
        con.close()

    seen: set[str] = set()
    dedup: list[tuple[str, str, str]] = []
    for ticker, agent, text in rows:
        norm = re.sub(r"\s+", " ", text.strip().lower())
        if norm not in seen:
            seen.add(norm)
            dedup.append((ticker, agent, text.strip()))
    return dedup


def run_m7_benchmark(repo_root: Path) -> dict[str, Any]:
    dedup = _load_dedup_claims(repo_root)
    tickers = sorted({r[0] for r in dedup})
    rng = np.random.default_rng(42)
    perm = rng.permutation(len(tickers))
    n_tr_t = int(0.60 * len(tickers))
    n_va_t = int(0.20 * len(tickers))
    tr_tickers = {tickers[i] for i in perm[:n_tr_t]}
    va_tickers = {tickers[i] for i in perm[n_tr_t : n_tr_t + n_va_t]}
    te_tickers = {tickers[i] for i in perm[n_tr_t + n_va_t :]}

    tr = [r for r in dedup if r[0] in tr_tickers]
    va = [r for r in dedup if r[0] in va_tickers]
    te = [r for r in dedup if r[0] in te_tickers]

    classes = sorted({r[1] for r in dedup})  # ['fundamental', 'news', 'risk', 'technical']
    cls_to_idx = {c: i for i, c in enumerate(classes)}
    y_tr = np.asarray([cls_to_idx[r[1]] for r in tr], dtype=int)
    y_va = np.asarray([cls_to_idx[r[1]] for r in va], dtype=int)
    y_te = np.asarray([cls_to_idx[r[1]] for r in te], dtype=int)

    tr_texts = [r[2] for r in tr]
    va_texts = [r[2] for r in va]
    te_texts = [r[2] for r in te]

    def _metrics_4c(yt: np.ndarray, yp: np.ndarray) -> dict[str, Any]:
        cm = [[int(np.sum((yt == r) & (yp == c))) for c in range(len(classes))] for r in range(len(classes))]
        acc = float(np.mean(yt == yp))
        per_cls = {}
        f1s = []
        for idx, cname in enumerate(classes):
            tp = cm[idx][idx]
            fp = sum(cm[r][idx] for r in range(len(classes)) if r != idx)
            fn = sum(cm[idx][c] for c in range(len(classes)) if c != idx)
            prec = tp / (tp + fp) if (tp + fp) > 0 else 0.0
            rec = tp / (tp + fn) if (tp + fn) > 0 else 0.0
            f1 = (2 * prec * rec / (prec + rec)) if (prec + rec) > 0 else 0.0
            f1s.append(f1)
            per_cls[cname] = {"precision": round(prec, 4), "recall": round(rec, 4), "f1": round(f1, 4)}
        return {
            "accuracy": round(acc, 4),
            "macro_f1": round(float(np.mean(f1s)), 4),
            "per_class": per_cls,
            "confusion_matrix": cm,
        }

    models_out: dict[str, Any] = {}

    # 1. Keyword Rule Baseline
    t0 = time.perf_counter()
    yp_rule = np.asarray([cls_to_idx[_rule_route(t)] for t in te_texts], dtype=int)
    models_out["keyword_rule_baseline"] = {
        "test_metrics": _metrics_4c(y_te, yp_rule),
        "runtime_ms": round((time.perf_counter() - t0) * 1000.0, 2),
    }

    # 2. Multinomial Naive Bayes (unigram + bigram, alpha tuned on val)
    t0 = time.perf_counter()
    best_alpha, best_va_f1 = 0.2, -1.0
    for cand_a in (0.1, 0.2, 0.5, 1.0):
        counts = {i: Counter() for i in range(len(classes))}
        doc_c = Counter()
        vocab: set[str] = set()
        for text, lbl in zip(tr_texts, y_tr):
            toks = _ngrams(text)
            doc_c[int(lbl)] += 1
            counts[int(lbl)].update(toks)
            vocab.update(toks)
        v = len(vocab)
        priors = {i: math.log(doc_c[i] / len(tr_texts)) for i in range(len(classes))}
        totals = {i: sum(counts[i].values()) + cand_a * v for i in range(len(classes))}
        yp_va = np.asarray([
            max(range(len(classes)), key=lambda c: priors[c] + sum(math.log((counts[c][tok] + cand_a) / totals[c]) for tok in _ngrams(t)))
            for t in va_texts
        ], dtype=int)
        f1_va = _metrics_4c(y_va, yp_va)["macro_f1"]
        if f1_va > best_va_f1:
            best_va_f1, best_alpha = f1_va, cand_a

    counts = {i: Counter() for i in range(len(classes))}
    doc_c = Counter()
    vocab = set()
    for text, lbl in zip(tr_texts, y_tr):
        toks = _ngrams(text)
        doc_c[int(lbl)] += 1
        counts[int(lbl)].update(toks)
        vocab.update(toks)
    v = len(vocab)
    priors = {i: math.log(doc_c[i] / len(tr_texts)) for i in range(len(classes))}
    totals = {i: sum(counts[i].values()) + best_alpha * v for i in range(len(classes))}
    yp_nb = np.asarray([
        max(range(len(classes)), key=lambda c: priors[c] + sum(math.log((counts[c][tok] + best_alpha) / totals[c]) for tok in _ngrams(t)))
        for t in te_texts
    ], dtype=int)
    models_out["multinomial_nb_ngrams"] = {
        "alpha": best_alpha,
        "val_macro_f1": best_va_f1,
        "test_metrics": _metrics_4c(y_te, yp_nb),
        "runtime_ms": round((time.perf_counter() - t0) * 1000.0, 2),
    }

    # 3 & 4. Pure-NumPy TF-IDF + Logistic Regression & Ridge Classifier
    df_counts: Counter[str] = Counter()
    for t in tr_texts:
        df_counts.update(set(_ngrams(t)))
    top_terms = [tok for tok, _ in df_counts.most_common(2500)]
    vocab_map = {tok: idx for idx, tok in enumerate(top_terms)}
    n_docs = len(tr_texts)
    idf = np.array([math.log((1 + n_docs) / (1 + df_counts[t])) + 1.0 for t in top_terms], dtype=float)

    def _tfidf(texts: list[str]) -> np.ndarray:
        M = np.zeros((len(texts), len(top_terms)), dtype=float)
        for r, text in enumerate(texts):
            tc = Counter(_ngrams(text))
            for tok, cnt in tc.items():
                idx = vocab_map.get(tok)
                if idx is not None:
                    M[r, idx] = (1.0 + math.log(cnt)) * idf[idx]
            norm = float(np.linalg.norm(M[r]))
            if norm > 0:
                M[r] /= norm
        return M

    X_tr = _tfidf(tr_texts)
    X_te = _tfidf(te_texts)

    # One-vs-Rest L2 Logistic Regression
    t1 = time.perf_counter()
    W_lr = np.zeros((X_tr.shape[1], len(classes)), dtype=float)
    b_lr = np.zeros(len(classes), dtype=float)
    for c in range(len(classes)):
        yc = (y_tr == c).astype(float)
        w = np.zeros(X_tr.shape[1], dtype=float)
        b = 0.0
        for _ in range(120):
            p = 1.0 / (1.0 + np.exp(-np.clip(X_tr @ w + b, -20.0, 20.0)))
            err = p - yc
            w -= 1.2 * ((X_tr.T @ err) / len(yc) + 1e-4 * w)
            b -= 1.2 * float(np.mean(err))
        W_lr[:, c], b_lr[c] = w, b
    yp_lr = np.argmax(X_te @ W_lr + b_lr, axis=1)
    models_out["tfidf_logistic_regression"] = {
        "test_metrics": _metrics_4c(y_te, yp_lr),
        "runtime_ms": round((time.perf_counter() - t1) * 1000.0, 2),
    }

    # Exact closed-form Multi-Class Ridge Classifier
    t2 = time.perf_counter()
    Y_oh = np.eye(len(classes))[y_tr]
    W_ridge = np.linalg.solve(X_tr.T @ X_tr + 1.0 * np.eye(X_tr.shape[1]), X_tr.T @ Y_oh)
    yp_ridge = np.argmax(X_te @ W_ridge, axis=1)
    models_out["tfidf_ridge_classifier"] = {
        "test_metrics": _metrics_4c(y_te, yp_ridge),
        "runtime_ms": round((time.perf_counter() - t2) * 1000.0, 2),
    }

    return {
        "task": "m7_supervisor_agent_routing_4class",
        "classes": classes,
        "unique_claims": len(dedup),
        "unique_tickers": len(tickers),
        "splits": {
            "train": {"rows": len(tr), "tickers": len(tr_tickers)},
            "val": {"rows": len(va), "tickers": len(va_tickers)},
            "untouched_test": {"rows": len(te), "tickers": len(te_tickers)},
        },
        "models": models_out,
    }


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[4]
    print(json.dumps(run_m7_benchmark(root), indent=2))
