"""Trains the technical-analysis models on the Kaggle NYSE daily prices and saves them in backend/models/.

  python scripts/train_technical.py
"""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("SECRET_KEY", "script")
import pandas as pd  # noqa: E402

from app.technical import model  # noqa: E402

root = Path(__file__).resolve().parents[1]
px = pd.read_csv(root / "data" / "kaggle" / "prices-split-adjusted.csv")
data = model.build_dataset(px)
print(f"{len(data)} training rows from {data.symbol.nunique()} symbols")
models, card = model.train(data, "Kaggle: New York Stock Exchange (S&P 500 daily prices, 2010-2016)")
model.save(models, card, Path(os.getenv("OUT_DIR", model.MODEL_DIR)))
print(card["split"])
for t, m in card["metrics"].items():
    e = m["ensemble"]
    print(f"  {t}: accuracy {e['accuracy']}  auc {e['roc_auc']}  f1 {e['f1']}  baseline {m['baseline_accuracy']}  (test rows {m['test_rows']})")
