"""Builds a training dataset from real statements and prices, in the same layout as the synthetic one.

For each company and fiscal year it takes the statement ratios, the price at fiscal year end, and the
return over the next 12 months. The label is whether that return beat the median of all companies for
that fiscal year, which removes market-wide moves.

  python scripts/build_training_data.py --source kaggle --out data/ml/kaggle_training.csv
  python scripts/build_training_data.py --source yfinance --symbols AAPL,MSFT,JPM,KO --out data/ml/yf_training.csv

Then:  python scripts/train_models.py --data data/ml/kaggle_training.csv --trained-on "Kaggle NYSE dataset"
"""
import argparse
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("SECRET_KEY", "script")
import pandas as pd  # noqa: E402

from app.fundamental.metrics import build_series, valuation  # noqa: E402
from app.marketdata.providers.base import ProviderError  # noqa: E402
from app.marketdata.validation import validate_and_clean  # noqa: E402
from app.ml.features import FEATURES, extract  # noqa: E402

HORIZON_DAYS = 365
MIN_PER_YEAR = 8


def provider_for(source):
    if source == "kaggle":
        from app.config import KAGGLE_DATA_DIR
        from app.marketdata.providers.kaggle import KaggleProvider
        return KaggleProvider(KAGGLE_DATA_DIR)
    if source == "yfinance":
        from app.marketdata.providers.yf import YFinanceProvider
        return YFinanceProvider()
    from app.marketdata.providers.sample import SampleProvider
    return SampleProvider()


def first_close(prices: pd.DataFrame, on_or_after: pd.Timestamp, window_days=10):
    sub = prices[(prices["date"] >= on_or_after) & (prices["date"] <= on_or_after + pd.Timedelta(days=window_days))]
    return None if sub.empty else float(sub.iloc[0]["close"])


def build_rows(provider, symbols, period="5Y") -> pd.DataFrame:
    rows = []
    for sym in symbols:
        try:
            clean, _ = validate_and_clean(provider.history(sym, period))
            fin = provider.financials(sym)
        except ProviderError:
            continue
        if clean.empty or not fin:
            continue
        clean["date"] = pd.to_datetime(clean["date"])
        years, series = build_series(fin)
        for fy, nxt in zip(years, years[1:]):
            end = pd.Timestamp(fy)
            p0, nm = first_close(clean, end), series["net_margin"].get(nxt)
            if not p0 or nm is None:
                continue
            feats = extract(series, fy, valuation(series, fy, p0, None))
            rows.append({"company_id": sym, "fiscal_year": end.year, **feats, "forward_return": nm})
    df = pd.DataFrame(rows, columns=["company_id", "fiscal_year"] + FEATURES + ["forward_return"])
    counts = df.groupby("fiscal_year")["company_id"].transform("count")
    df = df[counts >= MIN_PER_YEAR].copy()
    # forward_return holds NEXT fiscal year's net margin; label = stronger profitability than the median company that year
    df["outperform"] = (df["forward_return"] > df.groupby("fiscal_year")["forward_return"].transform("median")).astype(int)
    return df.reset_index(drop=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", choices=["kaggle", "yfinance", "sample"], default="kaggle")
    ap.add_argument("--symbols", help="comma separated; defaults to every company the source lists")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    prov = provider_for(a.source)
    syms = [s.strip().upper() for s in a.symbols.split(",")] if a.symbols else sorted({c["symbol"] for c in prov.catalog()})
    if not syms:
        sys.exit("This source cannot list its companies. Pass --symbols.")
    try:
        data = build_rows(prov, syms)
    except ProviderError as e:
        sys.exit(f"Problem: {e}")
    data.to_csv(a.out, index=False, float_format="%.5f")
    print(f"{len(data)} rows from {data.company_id.nunique()} companies, fiscal years {sorted(data.fiscal_year.unique())} -> {a.out}")
