"""Evaluate zero-shot and fine-tuned ProsusAI/finbert on Financial PhraseBank
Sentences_75Agree.txt and Sentences_AllAgree.txt with strict deduplication
and stratified 80/10/10 (train/val/test) splits.
"""
from __future__ import annotations

import json
from pathlib import Path
import random
import time


def _load_fpb_txt(path: Path) -> tuple[list[str], list[int]]:
    lbl_map = {"negative": 0, "neutral": 1, "positive": 2}
    seen: set[str] = set()
    texts, labels = [], []
    for raw in path.read_text(encoding="latin-1").splitlines():
        line = raw.strip()
        if not line or "@" not in line:
            continue
        sent, lbl_str = line.rsplit("@", 1)
        sent = sent.strip()
        norm = " ".join(sent.lower().split())
        lbl = lbl_map.get(lbl_str.strip().lower())
        if not sent or lbl is None or norm in seen:
            continue
        seen.add(norm)
        texts.append(sent)
        labels.append(lbl)
    return texts, labels


def _metrics(y_true: list[int], y_pred: list[int]) -> dict:
    import numpy as np

    yt = np.asarray(y_true, dtype=int)
    yp = np.asarray(y_pred, dtype=int)
    classes = (0, 1, 2)
    names = {0: "negative", 1: "neutral", 2: "positive"}
    cm = [[int(np.sum((yt == r) & (yp == c))) for c in classes] for r in classes]
    acc = float(np.mean(yt == yp))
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
        per_class[names[c]] = {
            "precision": round(prec, 4),
            "recall": round(rec, 4),
            "f1": round(f1, 4),
        }
    return {
        "accuracy": round(acc, 4),
        "macro_f1": round(float(np.mean(f1s)), 4),
        "per_class": per_class,
        "confusion_matrix": cm,
    }


def eval_split(name: str, txt_path: Path) -> dict:
    import numpy as np
    from sklearn.model_selection import train_test_split
    import torch
    from torch.utils.data import DataLoader, Dataset
    from transformers import AutoModelForSequenceClassification, AutoTokenizer, get_linear_schedule_with_warmup

    seed = 42
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(seed)

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    use_amp = device.type == "cuda"

    texts, labels = _load_fpb_txt(txt_path)
    idx = np.arange(len(texts))
    tr_idx, tmp_idx = train_test_split(idx, test_size=0.20, stratify=labels, random_state=seed)
    tmp_labels = [labels[i] for i in tmp_idx]
    va_idx, te_idx = train_test_split(tmp_idx, test_size=0.50, stratify=tmp_labels, random_state=seed)

    tr_texts = [texts[i] for i in tr_idx]
    tr_labels = [labels[i] for i in tr_idx]
    va_texts = [texts[i] for i in va_idx]
    va_labels = [labels[i] for i in va_idx]
    te_texts = [texts[i] for i in te_idx]
    te_labels = [labels[i] for i in te_idx]

    model_id = "ProsusAI/finbert"
    tokenizer = AutoTokenizer.from_pretrained(model_id)
    model = AutoModelForSequenceClassification.from_pretrained(model_id).to(device)

    fpb_to_model = {}
    model_to_fpb = {}
    for mid_str, lbl in model.config.id2label.items():
        mid = int(mid_str)
        lname = lbl.lower()
        if lname == "negative":
            fpb_to_model[0] = mid
            model_to_fpb[mid] = 0
        elif lname == "neutral":
            fpb_to_model[1] = mid
            model_to_fpb[mid] = 1
        elif lname == "positive":
            fpb_to_model[2] = mid
            model_to_fpb[mid] = 2

    def predict(txts: list[str], batch_size: int = 64) -> list[int]:
        model.eval()
        preds: list[int] = []
        with torch.no_grad():
            for i in range(0, len(txts), batch_size):
                enc = tokenizer(
                    txts[i : i + batch_size],
                    padding=True,
                    truncation=True,
                    max_length=96,
                    return_tensors="pt",
                )
                enc = {k: v.to(device) for k, v in enc.items()}
                with torch.amp.autocast("cuda", enabled=use_amp):
                    logits = model(**enc).logits
                top = torch.argmax(logits, dim=-1).tolist()
                preds.extend(model_to_fpb[int(k)] for k in top)
        return preds

    zeroshot_test = _metrics(te_labels, predict(te_texts))

    class FpbDataset(Dataset):
        def __init__(self, txts: list[str], lbls: list[int]):
            self.enc = tokenizer(txts, padding=True, truncation=True, max_length=96, return_tensors="pt")
            self.labels = torch.tensor(lbls, dtype=torch.long)

        def __len__(self) -> int:
            return len(self.labels)

        def __getitem__(self, i: int) -> dict[str, torch.Tensor]:
            return {
                "input_ids": self.enc["input_ids"][i],
                "attention_mask": self.enc["attention_mask"][i],
                "labels": self.labels[i],
            }

    tr_model_labels = [fpb_to_model[y] for y in tr_labels]
    loader = DataLoader(FpbDataset(tr_texts, tr_model_labels), batch_size=32, shuffle=True)
    epochs = 3
    opt = torch.optim.AdamW(model.parameters(), lr=2e-5, weight_decay=0.01)
    total_steps = len(loader) * epochs
    sched = get_linear_schedule_with_warmup(opt, num_warmup_steps=max(1, int(0.1 * total_steps)), num_training_steps=total_steps)
    scaler = torch.amp.GradScaler("cuda", enabled=use_amp)

    best_val_f1 = -1.0
    best_epoch = 0
    best_state = None
    t0 = time.perf_counter()

    for epoch in range(1, epochs + 1):
        model.train()
        for batch in loader:
            opt.zero_grad()
            with torch.amp.autocast("cuda", enabled=use_amp):
                loss = model(
                    input_ids=batch["input_ids"].to(device),
                    attention_mask=batch["attention_mask"].to(device),
                    labels=batch["labels"].to(device),
                ).loss
            scaler.scale(loss).backward()
            scaler.unscale_(opt)
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            scaler.step(opt)
            scaler.update()
            sched.step()

        va_m = _metrics(va_labels, predict(va_texts))
        if va_m["macro_f1"] > best_val_f1:
            best_val_f1 = va_m["macro_f1"]
            best_epoch = epoch
            best_state = {k: v.detach().cpu().clone() for k, v in model.state_dict().items()}

    train_ms = (time.perf_counter() - t0) * 1000.0
    assert best_state is not None
    model.load_state_dict({k: v.to(device) for k, v in best_state.items()})
    ft_test = _metrics(te_labels, predict(te_texts))

    return {
        "split_name": name,
        "n_unique": len(texts),
        "n_train": len(tr_texts),
        "n_val": len(va_texts),
        "n_test": len(te_texts),
        "zeroshot_test": zeroshot_test,
        "finetuned_best_epoch": best_epoch,
        "finetuned_best_val_macro_f1": best_val_f1,
        "train_ms": round(train_ms, 2),
        "finetuned_test": ft_test,
    }


def main() -> None:
    base = Path(__file__).resolve().parents[3] / "datasets/m5_news/raw/fpb_v1"
    results = [
        eval_split("Sentences_75Agree", base / "Sentences_75Agree.txt"),
        eval_split("Sentences_AllAgree", base / "Sentences_AllAgree.txt"),
    ]
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()

