"""Check a sentiment engine against a labelled headline dataset (for example the Kaggle "Sentiment Analysis for Financial
News" / Financial PhraseBank file). Usage:   python -m app.sentiment_eval path/to/file.csv [--limit 500] [--engine lexicon|finbert]
The file needs a text column (headline / sentence / text / title) and a label column (sentiment / label) with
positive / negative / neutral. Files without a header row (the PhraseBank CSV has label first, text second) are handled too.
The result is compared with a 'always predict the most common label' baseline, so a good-looking accuracy is not mistaken for skill."""
import argparse
from collections import Counter
from typing import Dict, List, Tuple

import pandas as pd

LABELS = ["positive", "neutral", "negative"]
TEXT_COLS = ("headline", "sentence", "text", "title", "news")
LABEL_COLS = ("sentiment", "label", "class")


def load_pairs(path: str, limit: int = 0) -> List[Tuple[str, str]]:
    df = None
    for enc in ("utf-8", "latin-1"):
        try:
            df = pd.read_csv(path, encoding=enc)
            break
        except UnicodeDecodeError:
            continue
    if df is None:
        raise ValueError("Could not read the file as text.")
    cols = {str(c).strip().lower(): c for c in df.columns}
    t = next((cols[c] for c in TEXT_COLS if c in cols), None)
    l = next((cols[c] for c in LABEL_COLS if c in cols), None)
    if t is None or l is None:                                   # no header row: the first row was data
        raw = pd.read_csv(path, header=None, encoding="latin-1")
        if raw.shape[1] < 2:
            raise ValueError("Expected at least two columns (label and text).")
        first = str(raw.iloc[0, 0]).strip().lower()
        l_i, t_i = (0, 1) if first in LABELS else (1, 0)
        df = raw.rename(columns={l_i: "label", t_i: "text"})
        t, l = "text", "label"
    pairs = [(str(a).strip(), str(b).strip().lower()) for a, b in zip(df[t], df[l])
             if str(b).strip().lower() in LABELS and str(a).strip()]
    return pairs[:limit] if limit else pairs


def evaluate(pairs: List[Tuple[str, str]], predict) -> Dict:
    """predict(list_of_texts) -> list_of_labels."""
    if not pairs:
        raise ValueError("No labelled rows to evaluate.")
    texts, truth = [p[0] for p in pairs], [p[1] for p in pairs]
    pred = predict(texts)
    n = len(truth)
    correct = sum(1 for a, b in zip(truth, pred) if a == b)
    majority, maj_n = Counter(truth).most_common(1)[0]
    per = {}
    for lab in LABELS:
        tp = sum(1 for a, b in zip(truth, pred) if a == lab and b == lab)
        fp = sum(1 for a, b in zip(truth, pred) if a != lab and b == lab)
        fn = sum(1 for a, b in zip(truth, pred) if a == lab and b != lab)
        per[lab] = {"precision": tp / (tp + fp) if tp + fp else None, "recall": tp / (tp + fn) if tp + fn else None, "support": tp + fn}
    matrix = {t: {p: sum(1 for a, b in zip(truth, pred) if a == t and b == p) for p in LABELS} for t in LABELS}
    return {"n": n, "accuracy": correct / n, "baseline_label": majority, "baseline_accuracy": maj_n / n,
            "per_label": per, "confusion": matrix}


def engine_predict(engine):
    def run(texts):
        items = [{"title": t, "summary": ""} for t in texts]
        return [s["label"] for s in engine.score(items)]
    return run


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("csv")
    ap.add_argument("--limit", type=int, default=500)
    ap.add_argument("--engine", default=None, help="lexicon | finbert (default: SENTIMENT_ENGINE or lexicon)")
    a = ap.parse_args()
    from .news_sentiment import get_engine
    engine, note = get_engine(a.engine)
    if note:
        print("NOTE:", note)
    res = evaluate(load_pairs(a.csv, a.limit), engine_predict(engine))
    print(f"Engine: {engine.label}\nRows evaluated: {res['n']}")
    print(f"Accuracy: {res['accuracy']:.1%}   Baseline (always '{res['baseline_label']}'): {res['baseline_accuracy']:.1%}")
    for lab, m in res["per_label"].items():
        p = "n/a" if m["precision"] is None else f"{m['precision']:.0%}"
        r = "n/a" if m["recall"] is None else f"{m['recall']:.0%}"
        print(f"  {lab:9s} precision {p:>4s}  recall {r:>4s}  (n={m['support']})")
    print("Confusion (rows = true label, columns = predicted):")
    print(pd.DataFrame(res["confusion"]).T[LABELS].to_string())


if __name__ == "__main__":
    main()
