"""Runs against the real Kaggle files when they are present in data/kaggle/, and is skipped otherwise."""
import pytest

from app.config import KAGGLE_DATA_DIR
from app.fundamental.agent import analyze
from app.marketdata.providers.kaggle import KaggleProvider
from app.marketdata.validation import validate_and_clean
from pathlib import Path

FILES = ("prices-split-adjusted.csv", "securities.csv", "fundamentals.csv")
pytestmark = pytest.mark.skipif(not all((Path(KAGGLE_DATA_DIR) / f).exists() for f in FILES), reason="Kaggle files not downloaded")
p = KaggleProvider(KAGGLE_DATA_DIR)


def test_the_dataset_has_the_expected_size():
    assert len(p.catalog()) == 505 and p.profile("AAPL")["sector"] == "Information Technology"
    assert len(p.history("AAPL", "5Y")) == 1258 and p.history("AAPL", "5Y")["date"].max() == "2016-12-30"


def test_real_prices_validate_cleanly_and_statements_load():
    clean, report = validate_and_clean(p.history("JPM", "5Y"))
    assert report["issues"] == [] and len(clean) == 1258
    fin = p.financials("JPM")
    assert set(fin) == {"income_statement", "balance_sheet", "cash_flow"} and len(fin["income_statement"]) >= 4


@pytest.mark.parametrize("sym", ["AAPL", "MSFT", "KO", "XOM", "JPM"])
def test_agent_produces_sensible_figures_for_real_companies(sym):
    clean, _ = validate_and_clean(p.history(sym, "1Y"))
    r = analyze(p.financials(sym), p.profile(sym), "NYSE", float(clean["close"].iloc[-1]), str(clean["date"].iloc[-1]))
    assert r["latest_year"] >= "2015-01-01" and 3 < r["latest"]["pe"] < 60 and 0 < r["latest"]["pb"] < 30
    assert r["peers"]["sector"] == p.profile(sym)["sector"]


def test_companies_without_statements_are_reported_not_crashed():
    assert p.financials("ACN") == {}     # in the prices file but not in fundamentals.csv


def test_missing_eps_is_reported_and_leaves_pe_empty():
    from app.marketdata.providers.kaggle import _norm  # noqa: F401
    gaps = [c["symbol"] for c in p.catalog()[:120] if p.financials(c["symbol"]) and p.financials(c["symbol"])["income_statement"]
            and "Basic EPS" not in p.financials(c["symbol"])["income_statement"][max(p.financials(c["symbol"])["income_statement"])]]
    assert gaps, "expected some companies to lack earnings per share in the latest year"
    sym = gaps[0]
    clean, _ = validate_and_clean(p.history(sym, "1Y"))
    r = analyze(p.financials(sym), p.profile(sym), "NYSE", float(clean["close"].iloc[-1]), str(clean["date"].iloc[-1]))
    assert r["latest"]["pe"] is None and any(i["item"] == "Basic EPS" for i in r["data_issues"])
