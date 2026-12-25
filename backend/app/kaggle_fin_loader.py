"""Load the Kaggle "Financial Statements of Major Companies (2009-2023)" dataset into the database.

    python -m app.kaggle_fin_loader                       # download with the Kaggle API, then load
    python -m app.kaggle_fin_loader --path ./folder       # load CSV files you already downloaded
    python -m app.kaggle_fin_loader --multiplier 1000000  # if the dataset states amounts in millions

Kaggle credentials: KAGGLE_USERNAME + KAGGLE_KEY (or ~/.kaggle/kaggle.json). Works with SQLite or PostgreSQL
(whatever DATABASE_URL points to). The columns that were matched and not matched are printed; check them.
Amounts are loaded as stored in the file multiplied by --multiplier (default 1): the loader cannot know the units.
"""
import argparse
import os
import sys
import tempfile
from pathlib import Path

import pandas as pd

from .database import SessionLocal, init_db
from .kaggle_fin_mapping import frame_to_records, map_columns, norm_name
from .kaggle_fin_models import KaggleFinancial

DEFAULT_DATASET = os.getenv("KAGGLE_FIN_DATASET", "rish59/financial-statements-of-major-companies2009-2023")


def download(dest: Path, slug: str) -> Path:
    from kaggle.api.kaggle_api_extended import KaggleApi  # lazy: needs credentials
    api = KaggleApi()
    api.authenticate()
    api.dataset_download_files(slug, path=str(dest), unzip=True)
    return dest


def load_folder(folder: Path, slug: str, multiplier: float) -> int:
    init_db()
    files = sorted(folder.rglob("*.csv"))
    if not files:
        print("No CSV files found in", folder)
        return 0
    db = SessionLocal()
    total = 0
    try:
        for f in files:
            try:
                df = pd.read_csv(f)
            except Exception as exc:
                print(f"skip {f.name}: cannot read ({exc})")
                continue
            mapping, unmatched = map_columns(list(df.columns))
            print(f"\n== {f.name}: {len(df)} rows, {len(df.columns)} columns")
            print("   matched  :", {k: v for k, v in mapping.items()})
            print("   unmatched:", unmatched, "(kept in the 'raw' column, not used in calculations)")
            try:
                records = frame_to_records(df, mapping, multiplier)
            except ValueError as exc:
                print(f"   skipped: {exc} Columns are: {list(df.columns)}")
                continue
            for r in records:
                key = norm_name(r["company"])
                row = (db.query(KaggleFinancial).filter_by(company_key=key, year=r["year"]).first()
                       or KaggleFinancial(company_key=key, year=r["year"]))
                row.company, row.category, row.data, row.raw = r["company"], r["category"], r["data"], r["raw"]
                row.dataset, row.multiplier = slug, multiplier
                db.add(row)
            db.commit()
            total += len(records)
            print(f"   loaded   : {len(records)} company-year rows")
    finally:
        db.close()
    print(f"\nDone. {total} company-year rows from '{slug}'. Amounts multiplied by {multiplier:g}.")
    if multiplier == 1:
        print("NOTE: amounts are used exactly as in the file. If the dataset states them in millions/billions, "
              "re-run with --multiplier 1000000 (or 1000000000).")
    return total


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--path", help="Folder with CSV files (skips the Kaggle download)")
    p.add_argument("--dataset", default=DEFAULT_DATASET)
    p.add_argument("--multiplier", type=float, default=1.0)
    a = p.parse_args()
    if a.path:
        load_folder(Path(a.path), a.dataset, a.multiplier)
        return
    try:
        with tempfile.TemporaryDirectory() as tmp:
            load_folder(download(Path(tmp), a.dataset), a.dataset, a.multiplier)
    except Exception as exc:
        print(f"Kaggle download failed: {exc}\nSet KAGGLE_USERNAME and KAGGLE_KEY, or use --path.", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
