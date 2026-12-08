"""Fine-tune ProsusAI/finbert on Financial PhraseBank train split (3,872 rows),
select best checkpoint on validation split (484 rows), and evaluate once on
the untouched held-out test split (484 rows).

Run inside an isolated GPU/CPU venv so the main project venv remains untouched.
"""
from __future__ import annotations

import copy
import json
from pathlib import Path
import random
import resource
import time


def _load_jsonl(path: Path) -> tuple[list[str], list[int]]:
    texts, labels = [], []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        texts.append(row["sentence"])
        labels.append(int(row["label"]))  # 0=negative, 1=neutral, 2=positive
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


def main() -> None:
    import numpy as np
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

    raw_dir = Path(__file__).resolve().parents[3] / "datasets/m5_news/raw"
    tr_texts, tr_labels = _load_jsonl(raw_dir / "fpb_train.jsonl")
    va_texts, va_labels = _load_jsonl(raw_dir / "fpb_validation.jsonl")
    te_texts, te_labels = _load_jsonl(raw_dir / "fpb_test.jsonl")

    model_id = "ProsusAI/finbert"
    tokenizer = AutoTokenizer.from_pretrained(model_id)
    model = AutoModelForSequenceClassification.from_pretrained(model_id).to(device)

    fpb_to_model = {}
    model_to_fpb = {}
    for mid_str, lbl in model.config.id2label.items():
        mid = int(mid_str)
        name = lbl.lower()
        if name == "negative":
            fpb_to_model[0] = mid
            model_to_fpb[mid] = 0
        elif name == "neutral":
            fpb_to_model[1] = mid
            model_to_fpb[mid] = 1
        elif name == "positive":
            fpb_to_model[2] = mid
            model_to_fpb[mid] = 2

    tr_model_labels = [fpb_to_model[y] for y in tr_labels]

    class FpbDataset(Dataset):
        def __init__(self, texts: list[str], labels: list[int]):
            self.enc = tokenizer(texts, padding=True, truncation=True, max_length=96, return_tensors="pt")
            self.labels = torch.tensor(labels, dtype=torch.long)

        def __len__(self) -> int:
            return len(self.labels)

        def __getitem__(self, idx: int) -> dict[str, torch.Tensor]:
            return {
                "input_ids": self.enc["input_ids"][idx],
                "attention_mask": self.enc["attention_mask"][idx],
                "labels": self.labels[idx],
            }

    def predict(texts: list[str], batch_size: int = 64) -> tuple[list[int], float]:
        model.eval()
        preds: list[int] = []
        t0 = time.perf_counter()
        with torch.no_grad():
            for i in range(0, len(texts), batch_size):
                enc = tokenizer(
                    texts[i : i + batch_size],
                    padding=True,
                    truncation=True,
                    max_length=96,
                    return_tensors="pt",
                )
                enc = {k: v.to(device) for k, v in enc.items()}
                with torch.amp.autocast("cuda", enabled=use_amp):
                    logits = model(**enc).logits
                top = torch.argmax(logits, dim=-1).tolist()
                preds.extend(model_to_fpb[int(idx)] for idx in top)
        return preds, (time.perf_counter() - t0) * 1000.0

    train_loader = DataLoader(FpbDataset(tr_texts, tr_model_labels), batch_size=32, shuffle=True)
    epochs = 4
    optimizer = torch.optim.AdamW(model.parameters(), lr=2e-5, weight_decay=0.01)
    total_steps = len(train_loader) * epochs
    scheduler = get_linear_schedule_with_warmup(
        optimizer, num_warmup_steps=max(1, int(0.1 * total_steps)), num_training_steps=total_steps
    )
    scaler = torch.amp.GradScaler("cuda", enabled=use_amp)

    best_val_f1 = -1.0
    best_epoch = 0
    best_state = None
    val_history = []
    t_train0 = time.perf_counter()

    for epoch in range(1, epochs + 1):
        model.train()
        total_loss = 0.0
        for batch in train_loader:
            optimizer.zero_grad()
            input_ids = batch["input_ids"].to(device)
            attention_mask = batch["attention_mask"].to(device)
            labels = batch["labels"].to(device)
            with torch.amp.autocast("cuda", enabled=use_amp):
                out = model(input_ids=input_ids, attention_mask=attention_mask, labels=labels)
                loss = out.loss
            scaler.scale(loss).backward()
            scaler.unscale_(optimizer)
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            scaler.step(optimizer)
            scaler.update()
            scheduler.step()
            total_loss += float(loss.item())

        va_preds, _ = predict(va_texts)
        va_m = _metrics(va_labels, va_preds)
        val_history.append({
            "epoch": epoch,
            "train_loss": round(total_loss / len(train_loader), 4),
            "val_accuracy": va_m["accuracy"],
            "val_macro_f1": va_m["macro_f1"],
        })
        print(
            f"epoch={epoch} loss={total_loss/len(train_loader):.4f} "
            f"val_acc={va_m['accuracy']:.4f} val_macro_f1={va_m['macro_f1']:.4f}",
            flush=True,
        )
        if va_m["macro_f1"] > best_val_f1:
            best_val_f1 = va_m["macro_f1"]
            best_epoch = epoch
            best_state = {k: v.detach().cpu().clone() for k, v in model.state_dict().items()}

    train_ms = (time.perf_counter() - t_train0) * 1000.0
    assert best_state is not None
    model.load_state_dict({k: v.to(device) for k, v in best_state.items()})

    te_preds, te_inf_ms = predict(te_texts)
    te_m = _metrics(te_labels, te_preds)
    peak_rss_mb = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024.0

    print(json.dumps({
        "model_id": model_id,
        "device": str(device),
        "fine_tuned": True,
        "n_train": len(tr_texts),
        "n_val": len(va_texts),
        "n_test": len(te_texts),
        "best_epoch": best_epoch,
        "best_val_macro_f1": best_val_f1,
        "val_history": val_history,
        "train_ms": round(train_ms, 2),
        "test_inference_ms": round(te_inf_ms, 2),
        "ms_per_headline": round(te_inf_ms / len(te_texts), 2),
        "peak_rss_mb": round(peak_rss_mb, 1),
        "test_metrics": te_m,
    }, indent=2))


if __name__ == "__main__":
    main()
