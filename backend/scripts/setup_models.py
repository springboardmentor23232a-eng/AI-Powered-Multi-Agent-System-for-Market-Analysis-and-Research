"""One command to (re)train every model on the real Kaggle data. Run from backend/:

  python scripts/setup_models.py

Module 3 (fundamental): statements + next-12-month price return, XGBoost + Random Forest.
Module 4 (technical):   daily prices, 10-day direction and volatility-regime models.
Both report accuracy on a held-out LATER period next to a naive baseline.
"""
import os
import subprocess
import sys
from pathlib import Path

root = Path(__file__).resolve().parents[1]
py = sys.executable
run = lambda *a: subprocess.run([py, *a], cwd=root, check=True)  # noqa: E731
print("== Module 3: building fundamental training data from Kaggle ==")
run("scripts/build_training_data.py", "--source", "kaggle", "--out", "data/ml/kaggle_training.csv")
print("== Module 3: training ==")
run("scripts/train_models.py", "--data", "data/ml/kaggle_training.csv", "--trained-on", "Kaggle: New York Stock Exchange (S&P 500 statements and prices, 2012-2016)")
print("== Module 4: training technical models ==")
run("scripts/train_technical.py")
print("Done.")
