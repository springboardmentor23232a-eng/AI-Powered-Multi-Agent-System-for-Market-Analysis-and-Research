"""Isolated FinBERT evaluation on untouched Financial PhraseBank test split (484 rows).

Run inside the isolated /tmp/finbert_eval_venv environment so the main project
venv and backend/requirements.txt remain untouched.
"""
from __future__ import annotations

import json
from pathlib import Path
import resource
import time


def main() -> None:
    import numpy as np
    import torch
    from transformers import AutoModelForSequenceClassification, AutoTokenizer

    test_path = Path(__file__).resolve().parents[3] / "datasets/m5_news/raw/fpb_test.jsonl"
    texts, y_true = [], []
    for line in test_path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        texts.append(row["sentence"])
        y_true.append(int(row["label"]))  # 0=negative, 1=neutral, 2=positive
    y_true_arr = np.asarray(y_true, dtype=int)

    t_load0 = time.perf_counter()
    model_id = "ProsusAI/finbert"
    tokenizer = AutoTokenizer.from_pretrained(model_id)
    model = AutoModelForSequenceClassification.from_pretrained(model_id)
    model.eval()
    load_ms = (time.perf_counter() - t_load0) * 1000.0

    # Map model's id2label strings to FPB integer encoding (0=negative, 1=neutral, 2=positive)
    fpb_map = {"negative": 0, "neutral": 1, "positive": 2}
    id2label = {int(k): v.lower() for k, v in model.config.id2label.items()}

    preds = []
    t_inf0 = time.perf_counter()
    batch_size = 32
    with torch.no_grad():
        for i in range(0, len(texts), batch_size):
            batch = texts[i : i + batch_size]
            enc = tokenizer(batch, padding=True, truncation=True, max_length=128, return_tensors="pt")
            logits = model(**enc).logits
            top = torch.argmax(logits, dim=-1).tolist()
            for idx in top:
                preds.append(fpb_map[id2label[int(idx)]])
    inf_ms = (time.perf_counter() - t_inf0) * 1000.0
    y_pred = np.asarray(preds, dtype=int)

    classes = (0, 1, 2)
    names = {0: "negative", 1: "neutral", 2: "positive"}
    cm = [[int(np.sum((y_true_arr == r) & (y_pred == c))) for c in classes] for r in classes]
    acc = float(np.mean(y_true_arr == y_pred))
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

    peak_rss_mb = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024.0
    print(json.dumps({
        "model_id": model_id,
        "id2label": id2label,
        "n_test": len(texts),
        "load_ms": round(load_ms, 2),
        "inference_ms": round(inf_ms, 2),
        "ms_per_headline": round(inf_ms / len(texts), 2),
        "peak_rss_mb": round(peak_rss_mb, 1),
        "accuracy": round(acc, 4),
        "macro_f1": round(float(np.mean(f1s)), 4),
        "per_class": per_class,
        "confusion_matrix": cm,
    }, indent=2))


if __name__ == "__main__":
    main()

