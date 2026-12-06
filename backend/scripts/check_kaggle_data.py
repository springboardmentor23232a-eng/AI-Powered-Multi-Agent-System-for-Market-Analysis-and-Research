"""Checks that the downloaded Kaggle files load, and runs the pipeline on a few companies.

Run from the backend folder:  python scripts/check_kaggle_data.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import os  # noqa: E402

os.environ.setdefault("SECRET_KEY", "check")
from app.config import KAGGLE_DATA_DIR  # noqa: E402
from app.fundamental.agent import analyze  # noqa: E402
from app.marketdata.providers.base import ProviderError  # noqa: E402
from app.marketdata.providers.kaggle import KaggleProvider  # noqa: E402
from app.marketdata.validation import validate_and_clean  # noqa: E402

p = KaggleProvider(KAGGLE_DATA_DIR)
try:
    print(f"{len(p.catalog())} companies in securities.csv")
    for sym in ("AAPL", "JPM", "KO", "XOM"):
        raw = p.history(sym, "5Y")
        clean, rep = validate_and_clean(raw)
        fin = p.financials(sym)
        r = analyze(fin, p.profile(sym), "NYSE", float(clean["close"].iloc[-1]), str(clean["date"].iloc[-1]))
        print(f"{sym}: {rep['rows_in']} price rows, {rep['rows_out']} kept, {len(rep['issues'])} issue types; "
              f"{len(r['years'])} fiscal years, P/E {r['latest']['pe'] and round(r['latest']['pe'], 1)}, {len(r['data_issues'])} data notes")
    print("OK")
except ProviderError as e:
    print("Problem:", e)
    sys.exit(1)
