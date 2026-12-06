"""Writes the custom synthetic training dataset to data/ml/training_data.csv.

Run from the backend folder:  python scripts/generate_training_data.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.ml.synthetic import generate  # noqa: E402

out = Path(__file__).resolve().parents[1] / "data" / "ml" / "training_data.csv"
df = generate()
df.to_csv(out, index=False, float_format="%.5f")
print(f"{len(df)} rows, {df.company_id.nunique()} companies, fiscal years {df.fiscal_year.min()}-{df.fiscal_year.max()} -> {out}")
