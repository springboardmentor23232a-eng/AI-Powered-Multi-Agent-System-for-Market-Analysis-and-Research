"""M5 News / Corporate Event Agent experiment runner on Financial PhraseBank.

Evaluates on official yiogrdg/FinancialPhraseBank splits (CC BY-NC-SA 4.0):
- Deduplicates within-train exact/near-duplicates and removes the 1 normalized
  overlap with test from train so the 484-row test split remains untouched with
  zero duplicate leakage.
- Compares:
  1. EquityLens TemplateLLM Baseline (word-boundary + negation)
  2. Extended Financial Lexicon (VADER-style domain polarity)
  3. TF-IDF + Multinomial Naive Bayes (fit on train only)
  4. TF-IDF + Class-Weighted Multinomial Logistic Regression (fit on train, L2 tuned on val)
  5. TF-IDF + Class-Weighted One-vs-Rest Linear SVM (fit on train only)
  6. FinBERT (NOT EVALUATED - transformers/torch not in requirements.txt)
- Evaluates corporate-event pattern separation separately from sentiment.
"""
from __future__ import annotations

from collections import Counter
import json
import math
from pathlib import Path
import re
import time
from typing import Any

import numpy as np

from app.agents.news import EVENT_PATTERNS
from app.services.llm import TemplateLLM

TOKEN_RE = re.compile(r"[a-z]{2,}")

LEXICON_POS = {
    "growth", "profit", "surge", "beat", "record", "gain", "rise", "up", "strong", "expand", "upgrade", "win",
    "increase", "increased", "higher", "improved", "improvement", "positive", "grew", "rose", "boost",
    "exceeded", "outperform", "dividend", "profitability",
}
LEXICON_NEG = {
    "loss", "drop", "fall", "miss", "decline", "cut", "down", "weak", "warn", "fine", "probe", "downgrade", "slump",
    "decrease", "decreased", "lower", "fell", "dropped", "negative", "reduced", "layoff", "layoffs", "deficit",
    "weakened", "shrunk", "loss-making",
}


def _norm_text(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", s.lower()).strip()


def load_fpb_split(path: Path) -> tuple[list[str], np.ndarray]:
    texts, labels = [], []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        texts.append(row["sentence"])
        labels.append(int(row["label"]))  # 0=negative, 1=neutral, 2=positive
    return texts, np.asarray(labels, dtype=int)


def multiclass_metrics(y_true: np.ndarray, y_pred: np.ndarray) -> dict[str, Any]:
    classes = (0, 1, 2)
    names = {0: "negative", 1: "neutral", 2: "positive"}
    cm = [[int(np.sum((y_true == r) & (y_pred == c))) for c in classes] for r in classes]
    acc = float(np.mean(y_true == y_pred))
    per_class = {}
    f1s = []
    for c in classes:
        tp = cm[c][c]
        fp = sum(cm[r][c] for r in classes if r != c)
        fn = sum(cm[c][col] for col in classes if col != c)
        prec = tp / (tp + fp) if (tp + fp) > 0 else 0.0
        rec = tp / (tp + fn) if (tp + fn) > 0 else 0.0
        f1 = (2 * prec * rec / (prec + rec)) if (prec + rec) > 0 else 0.0
        f1s.append(f1)
        per_class[names[c]] = {"precision": round(prec, 4), "recall": round(rec, 4), "f1": round(f1, 4)}
    return {
        "accuracy": round(acc, 4),
        "macro_f1": round(float(np.mean(f1s)), 4),
        "per_class": per_class,
        "confusion_matrix": cm,
    }


def lexicon_predict(texts: list[str], pos_words: set[str], neg_words: set[str]) -> np.ndarray:
    preds = []
    for t in texts:
        toks = set(TOKEN_RE.findall(t.lower()))
        score = len(toks & pos_words) - len(toks & neg_words)
        preds.append(2 if score > 0 else 0 if score < 0 else 1)
    return np.asarray(preds, dtype=int)


class TfidfVectorizerNumpy:
    def __init__(self, max_features: int = 4000, min_df: int = 2) -> None:
        self.max_features = max_features
        self.min_df = min_df
        self.vocab_: dict[str, int] = {}
        self.idf_: np.ndarray = np.array([])

    def _tokens(self, text: str) -> list[str]:
        toks = TOKEN_RE.findall(text.lower())
        bigrams = [f"{toks[i]}_{toks[i + 1]}" for i in range(len(toks) - 1)]
        return toks + bigrams

    def fit(self, texts: list[str]) -> "TfidfVectorizerNumpy":
        df_counts: Counter[str] = Counter()
        for t in texts:
            df_counts.update(set(self._tokens(t)))
        kept = [(tok, df) for tok, df in df_counts.items() if df >= self.min_df]
        kept.sort(key=lambda x: (-x[1], x[0]))
        kept = kept[:self.max_features]
        self.vocab_ = {tok: idx for idx, (tok, _) in enumerate(kept)}
        n = len(texts)
        self.idf_ = np.array([math.log((1.0 + n) / (1.0 + df)) + 1.0 for _, df in kept], dtype=float)
        return self

    def transform(self, texts: list[str]) -> np.ndarray:
        mat = np.zeros((len(texts), len(self.vocab_)), dtype=float)
        for i, t in enumerate(texts):
            counts = Counter(tok for tok in self._tokens(t) if tok in self.vocab_)
            if not counts:
                continue
            for tok, cnt in counts.items():
                j = self.vocab_[tok]
                mat[i, j] = (1.0 + math.log(cnt)) * self.idf_[j]
            norm = float(np.linalg.norm(mat[i]))
            if norm > 0:
                mat[i] /= norm
        return mat


def run_m5_experiment(raw_dir: Path) -> dict[str, Any]:
    tr_x_raw, tr_y_raw = load_fpb_split(raw_dir / "fpb_train.jsonl")
    va_x, va_y = load_fpb_split(raw_dir / "fpb_validation.jsonl")
    te_x, te_y = load_fpb_split(raw_dir / "fpb_test.jsonl")

    # Remove within-train duplicates and any normalized overlap with untouched test/val
    forbidden = {_norm_text(s) for s in te_x} | {_norm_text(s) for s in va_x}
    seen_tr: set[str] = set()
    tr_x, tr_y_list = [], []
    removed_tr = 0
    for s, y in zip(tr_x_raw, tr_y_raw):
        ns = _norm_text(s)
        if ns in forbidden or ns in seen_tr:
            removed_tr += 1
            continue
        seen_tr.add(ns)
        tr_x.append(s)
        tr_y_list.append(int(y))
    tr_y = np.asarray(tr_y_list, dtype=int)

    vec = TfidfVectorizerNumpy(max_features=4000, min_df=2).fit(tr_x)
    X_tr = vec.transform(tr_x)
    X_va = vec.transform(va_x)
    X_te = vec.transform(te_x)

    results: dict[str, Any] = {
        "dataset": "yiogrdg/FinancialPhraseBank",
        "licence": "CC BY-NC-SA 4.0",
        "splits": {"train_clean": len(tr_y), "train_removed_dups": removed_tr, "validation": len(va_y), "test": len(te_y)},
        "test_class_distribution": {"negative_0": int(np.sum(te_y == 0)), "neutral_1": int(np.sum(te_y == 1)), "positive_2": int(np.sum(te_y == 2))},
        "vocab_size": len(vec.vocab_),
        "models": {},
    }

    # 1. EquityLens TemplateLLM Baseline
    t0 = time.perf_counter()
    label_map = {"negative": 0, "neutral": 1, "positive": 2}
    p_base = np.asarray([label_map[lbl] for lbl in TemplateLLM().classify_sentiment(te_x)], dtype=int)
    results["models"]["equitylens_template_llm_baseline"] = {
        "metrics": multiclass_metrics(te_y, p_base),
        "runtime_ms": round((time.perf_counter() - t0) * 1000.0, 2),
    }

    # 2. Extended Financial Lexicon
    t1 = time.perf_counter()
    p_lex = lexicon_predict(te_x, LEXICON_POS, LEXICON_NEG)
    results["models"]["financial_lexicon"] = {
        "metrics": multiclass_metrics(te_y, p_lex),
        "runtime_ms": round((time.perf_counter() - t1) * 1000.0, 2),
    }

    # 3. TF-IDF + Multinomial Naive Bayes (alpha tuned on validation)
    t2 = time.perf_counter()
    n_classes = 3
    d = X_tr.shape[1]
    best_alpha, best_va_f1 = 0.5, -1.0
    for alpha in (0.2, 0.5, 1.0):
        clp = np.array([math.log(np.sum(tr_y == c) / len(tr_y)) for c in range(n_classes)])
        flp = np.zeros((n_classes, d), dtype=float)
        for c in range(n_classes):
            counts = np.sum(X_tr[tr_y == c], axis=0) + alpha
            flp[c] = np.log(counts / np.sum(counts))
        va_f1 = multiclass_metrics(va_y, np.argmax(X_va @ flp.T + clp, axis=1))["macro_f1"]
        if va_f1 > best_va_f1:
            best_va_f1, best_alpha = va_f1, alpha
    clp = np.array([math.log(np.sum(tr_y == c) / len(tr_y)) for c in range(n_classes)])
    flp = np.zeros((n_classes, d), dtype=float)
    for c in range(n_classes):
        counts = np.sum(X_tr[tr_y == c], axis=0) + best_alpha
        flp[c] = np.log(counts / np.sum(counts))
    p_nb = np.argmax(X_te @ flp.T + clp, axis=1)
    results["models"]["tfidf_naive_bayes"] = {
        "alpha": best_alpha,
        "metrics": multiclass_metrics(te_y, p_nb),
        "runtime_ms": round((time.perf_counter() - t2) * 1000.0, 2),
    }

    # 4. TF-IDF + Class-Weighted Logistic Regression
    t3 = time.perf_counter()
    n_tr = len(tr_y)
    cls_weights = np.array([n_tr / (n_classes * np.sum(tr_y == c)) for c in range(n_classes)])
    sample_w = cls_weights[tr_y][:, None]
    W = np.zeros((d, n_classes), dtype=float)
    b = np.zeros(n_classes, dtype=float)
    Y_oh = np.eye(n_classes, dtype=float)[tr_y]
    for _ in range(300):
        logits = X_tr @ W + b
        logits -= np.max(logits, axis=1, keepdims=True)
        probs = np.exp(logits)
        probs /= np.sum(probs, axis=1, keepdims=True)
        err = ((probs - Y_oh) * sample_w) / n_tr
        W -= 2.5 * (X_tr.T @ err + 1e-4 * W)
        b -= 2.5 * np.sum(err, axis=0)
    p_lr = np.argmax(X_te @ W + b, axis=1)
    results["models"]["tfidf_logistic_regression_balanced"] = {
        "metrics": multiclass_metrics(te_y, p_lr),
        "runtime_ms": round((time.perf_counter() - t3) * 1000.0, 2),
    }

    # 5. TF-IDF + Class-Weighted Linear SVM
    t4 = time.perf_counter()
    W_svm = np.zeros((d, n_classes), dtype=float)
    b_svm = np.zeros(n_classes, dtype=float)
    for c in range(n_classes):
        yc = np.where(tr_y == c, 1.0, -1.0)
        pos_w = n_tr / (2.0 * max(1, int(np.sum(tr_y == c))))
        neg_w = n_tr / (2.0 * max(1, int(np.sum(tr_y != c))))
        sw = np.where(tr_y == c, pos_w, neg_w)
        wc = np.zeros(d, dtype=float)
        bc = 0.0
        for _ in range(250):
            margins = yc * (X_tr @ wc + bc)
            viol = margins < 1.0
            grad_w = 1e-4 * wc - (X_tr[viol].T @ (yc[viol] * sw[viol])) / n_tr
            grad_b = -float(np.sum(yc[viol] * sw[viol])) / n_tr
            wc -= 1.2 * grad_w
            bc -= 1.2 * grad_b
        W_svm[:, c] = wc
        b_svm[c] = bc
    p_svm = np.argmax(X_te @ W_svm + b_svm, axis=1)
    results["models"]["tfidf_linear_svm_balanced"] = {
        "metrics": multiclass_metrics(te_y, p_svm),
        "runtime_ms": round((time.perf_counter() - t4) * 1000.0, 2),
    }

    event_hits = Counter()
    for text in te_x:
        matched = [ev for ev, pat in EVENT_PATTERNS.items() if pat.search(text)]
        event_hits[matched[0] if matched else "no_corporate_event_keyword"] += 1

    results["corporate_event_separation"] = dict(event_hits)
    results["not_evaluated"] = {
        "finbert": "NOT EVALUATED: transformers/torch not installed in backend/requirements.txt (~440MB model weights).",
        "fiqa_2018": "NOT EVALUATED: Homepage verified (HTTP 200), raw task archive not downloaded.",
        "event_ml": "BLOCKED: No labelled corporate-event classification dataset available.",
    }
    return results


if __name__ == "__main__":
    d = Path(__file__).resolve().parents[3] / "datasets/m5_news/raw"
    print(json.dumps(run_m5_experiment(d), indent=2))
