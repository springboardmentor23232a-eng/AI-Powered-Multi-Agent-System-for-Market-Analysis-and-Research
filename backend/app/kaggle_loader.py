"""Load a Kaggle OHLCV dataset into the price_bars table (source = 'kaggle').

Default dataset: rohanrao/nifty50-stock-market-data (one CSV per NIFTY-50 stock, NSE).
Requires Kaggle credentials: KAGGLE_USERNAME + KAGGLE_KEY env vars (or ~/.kaggle/kaggle.json).

Usage (inside the backend container):
    python -m app.kaggle_loader                      # download + load
    python -m app.kaggle_loader --path ./some_dir    # load already-downloaded CSVs
    python -m app.kaggle_loader --limit 5            # first 5 files only (quick test)
"""
import argparse
import re
import sys
import tempfile
from pathlib import Path

import pandas as pd

from .config import settings
from .database import SessionLocal, init_db
from .market_data import MARKETS, _upsert_bars
from .validation import validate_ohlcv

COLUMN_ALIASES = {
    "date": "Date", "timestamp": "Date", "open": "Open", "high": "High", "low": "Low",
    "close": "Close", "close price": "Close", "volume": "Volume",
}
NON_STOCK_FILES = {"nifty50_all", "stock_metadata"}


def download(dest: Path) -> Path:
    from kaggle.api.kaggle_api_extended import KaggleApi  # imported lazily: needs credentials

    api = KaggleApi()
    api.authenticate()
    api.dataset_download_files(settings.KAGGLE_DATASET, path=str(dest), unzip=True)
    return dest


def normalise(df: pd.DataFrame) -> pd.DataFrame:
    renamed = {c: COLUMN_ALIASES[c.strip().lower()] for c in df.columns if c.strip().lower() in COLUMN_ALIASES}
    df = df.rename(columns=renamed)
    needed = ["Date", "Open", "High", "Low", "Close", "Volume"]
    missing = [c for c in needed if c not in df.columns]
    if missing:
        raise ValueError(f"missing columns {missing}")
    df = df[needed].copy()
    df["Date"] = pd.to_datetime(df["Date"], errors="coerce").dt.tz_localize(None).dt.normalize()
    for c in needed[1:]:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    return df.dropna(subset=["Date"])


def symbol_for(file: Path, market: str) -> str:
    base = re.sub(r"[^A-Za-z0-9&\-]", "", file.stem).upper()
    suffix = MARKETS[market]
    return base if base.endswith(suffix) and suffix else base + suffix


def load_directory(folder: Path, market: str, limit: int = 0):
    init_db()
    files = [f for f in sorted(folder.rglob("*.csv")) if f.stem.lower() not in NON_STOCK_FILES]
    if limit:
        files = files[:limit]
    if not files:
        print("No stock CSV files found.")
        return 0
    db = SessionLocal()
    total = 0
    try:
        for f in files:
            try:
                df, report = validate_ohlcv(normalise(pd.read_csv(f)))
            except Exception as exc:
                print(f"skip {f.name}: {exc}")
                continue
            if df.empty:
                print(f"skip {f.name}: no valid rows")
                continue
            symbol = symbol_for(f, market)
            _upsert_bars(db, symbol, market, df, "kaggle")
            db.commit()
            total += len(df)
            print(f"{symbol}: {len(df)} rows ({report['rows_received'] - len(df)} dropped by validation)")
    finally:
        db.close()
    print(f"Done. {total} rows loaded from Kaggle dataset '{settings.KAGGLE_DATASET}'.")
    return total


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--path", help="Folder with CSVs (skips the Kaggle download)")
    p.add_argument("--market", default=settings.KAGGLE_MARKET, choices=list(MARKETS))
    p.add_argument("--limit", type=int, default=0)
    args = p.parse_args()

    if args.path:
        load_directory(Path(args.path), args.market, args.limit)
        return
    try:
        with tempfile.TemporaryDirectory() as tmp:
            load_directory(download(Path(tmp)), args.market, args.limit)
    except Exception as exc:  # no credentials / offline
        print(f"Kaggle download failed: {exc}\nSet KAGGLE_USERNAME and KAGGLE_KEY, or use --path.", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
