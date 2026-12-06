"""Trains the XGBoost and Random Forest models and saves them in backend/models/.

  python scripts/train_models.py                                   # the custom synthetic dataset
  python scripts/train_models.py --data data/ml/kaggle_training.csv --trained-on "Kaggle NYSE dataset"
"""
import argparse
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("SECRET_KEY", "script")
import pandas as pd  # noqa: E402

from app.ml import training  # noqa: E402
from app.ml.predict import SYNTHETIC  # noqa: E402

root = Path(__file__).resolve().parents[1]
ap = argparse.ArgumentParser()
ap.add_argument("--data", default=str(root / "data" / "ml" / "training_data.csv"))
ap.add_argument("--trained-on", default=SYNTHETIC)
a = ap.parse_args()
xgb, rf, card = training.train(pd.read_csv(a.data), a.trained_on)
training.save(xgb, rf, card)
print(f"Trained on {card['rows']} rows ({card['companies']} companies); {card['split']}")
for name, m in card["metrics"].items():
    print(f"  {name}: {m}")
print(f"Saved to {training.MODEL_DIR}")
