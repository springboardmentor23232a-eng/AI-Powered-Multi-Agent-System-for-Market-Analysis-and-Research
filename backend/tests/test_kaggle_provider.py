import pandas as pd
import pytest

from app.fundamental.agent import analyze
from app.marketdata.providers.base import ProviderError, SymbolNotFound
from app.marketdata.providers.kaggle import KaggleProvider
from app.marketdata.validation import validate_and_clean

DAYS = pd.bdate_range("2016-01-04", periods=60)


@pytest.fixture()
def folder(tmp_path):
    """Small files laid out exactly like the Kaggle download (original column names)."""
    rows = []
    for sym, base in (("AAPL", 100.0), ("JPM", 60.0)):
        for i, d in enumerate(DAYS):
            c = base + i * 0.5
            rows.append({"date": d.strftime("%Y-%m-%d"), "symbol": sym, "open": c - 0.2, "close": c, "low": c - 1, "high": c + 1, "volume": 1_000_000.0 + i})
    prices = pd.DataFrame(rows)
    prices.loc[5, "close"] = None                                  # a missing value
    prices = pd.concat([prices, prices.iloc[[10]]], ignore_index=True)  # a duplicate date
    prices.to_csv(tmp_path / "prices-split-adjusted.csv", index=False)
    pd.DataFrame({"Ticker symbol": ["AAPL", "JPM"], "Security": ["Apple Inc.", "JPMorgan Chase & Co."], "SEC filings": ["reports"] * 2,
                  "GICS Sector": ["Information Technology", "Financials"], "GICS Sub Industry": ["Computer Hardware", "Banks"]}).to_csv(tmp_path / "securities.csv", index=False)
    fund = []
    for sym, scale in (("AAPL", 1.0), ("JPM", 2.0)):
        for n, y in enumerate((2013, 2014, 2015)):
            rev = 1000 * scale * (1.1 ** n)
            fund.append({"Ticker Symbol": sym, "Period Ending": f"{y}-12-31", "Total Revenue": rev, "Cost of Revenue": rev * 0.6,
                         "Gross Profit": rev * 0.4, "Operating Income": rev * 0.2, "Interest Expense": 10.0, "Net Income": rev * 0.15,
                         "Earnings Per Share": 1.5, "Total Assets": rev * 2, "Total Liabilities": rev * 1.2, "Total Equity": rev * 0.8,
                         "Long-Term Debt": 100.0, "Short-Term Debt / Current Portion of Long-Term Debt": 20.0,
                         "Cash and Cash Equivalents": 50.0, "Total Current Assets": 300.0, "Total Current Liabilities": 200.0,
                         "Net Cash Flow-Operating": 180.0, "Capital Expenditures": -40.0})
    pd.DataFrame(fund).to_csv(tmp_path / "fundamentals.csv", index=False)
    return tmp_path


def test_history_is_returned_raw_and_cleaned_by_validation(folder):
    p = KaggleProvider(folder)
    raw = p.history("aapl", "5Y")
    assert list(raw.columns) == ["date", "open", "high", "low", "close", "volume"] and len(raw) == 61
    clean, report = validate_and_clean(raw)
    assert {i["check"]: i["count"] for i in report["issues"]} == {"missing_prices": 1, "duplicate_dates": 1}
    assert len(clean) == 59


def test_period_is_counted_back_from_the_end_of_the_data(folder):
    one_month = KaggleProvider(folder).history("JPM", "1M")
    assert 18 <= len(one_month) <= 24 and one_month["date"].max() == DAYS[-1].strftime("%Y-%m-%d")


def test_profile_comes_from_securities(folder):
    prof = KaggleProvider(folder).profile("JPM")
    assert prof["name"] == "JPMorgan Chase & Co." and prof["sector"] == "Financials" and prof["currency"] == "USD"
    assert KaggleProvider(folder).profile("NOPE") is None


def test_statements_are_mapped_to_the_internal_line_items(folder):
    fin = KaggleProvider(folder).financials("AAPL")
    assert set(fin) == {"income_statement", "balance_sheet", "cash_flow"}
    assert sorted(fin["income_statement"]) == ["2013-12-31", "2014-12-31", "2015-12-31"]
    bs = fin["balance_sheet"]["2015-12-31"]
    assert bs["Total Debt"] == 120.0 and bs["Stockholders Equity"] == pytest.approx(1000 * 1.1 ** 2 * 0.8 * 1.0 * 1.0 * 1)
    assert fin["income_statement"]["2015-12-31"]["Basic EPS"] == 1.5 and fin["cash_flow"]["2015-12-31"]["Capital Expenditure"] == -40.0
    assert KaggleProvider(folder).financials("NOPE") == {}


def test_column_names_are_matched_loosely(folder):
    f = pd.read_csv(folder / "prices-split-adjusted.csv")
    f.columns = [c.upper() for c in f.columns]
    f.to_csv(folder / "prices-split-adjusted.csv", index=False)
    assert len(KaggleProvider(folder).history("AAPL", "5Y")) == 61


def test_unknown_symbol_and_missing_files_give_clear_errors(folder, tmp_path_factory):
    with pytest.raises(SymbolNotFound, match="S&P 500"):
        KaggleProvider(folder).history("INFY.NS", "1Y")
    with pytest.raises(ProviderError, match="README"):
        KaggleProvider(tmp_path_factory.mktemp("empty")).history("AAPL", "1Y")
    (folder / "securities.csv").write_text("a,b\n1,2\n")
    with pytest.raises(ProviderError, match="missing the expected columns"):
        KaggleProvider(folder).profile("AAPL")


def test_symbol_lists_for_the_interface_and_for_peers(folder):
    p = KaggleProvider(folder)
    assert {s["symbol"] for s in p.catalog()} == {"AAPL", "JPM"}
    assert {(s["symbol"], s["market"]) for s in p.symbols()} == {("AAPL", "NYSE"), ("AAPL", "NASDAQ"), ("JPM", "NYSE"), ("JPM", "NASDAQ")}


def test_agent_runs_on_kaggle_format_data(folder):
    p = KaggleProvider(folder)
    r = analyze(p.financials("AAPL"), p.profile("AAPL"), "NASDAQ", 130.0, "2016-03-25")
    assert r["years"] == ["2013-12-31", "2014-12-31", "2015-12-31"] and r["latest"]["pe"] == pytest.approx(130 / 1.5)
    assert r["latest"]["debt_to_equity"] == pytest.approx(120 / (1000 * 1.1 ** 2 * 0.8))
    assert r["peers"]["sector"] == "Information Technology"


def test_full_collection_and_analysis_through_the_api(folder, monkeypatch):
    from fastapi.testclient import TestClient
    from app.main import app
    import app.routers.fundamental as fa_router
    import app.routers.marketdata as md_router
    provider = KaggleProvider(folder)
    monkeypatch.setattr(md_router, "get_provider", lambda: provider)
    monkeypatch.setattr(fa_router, "get_provider", lambda: provider)
    with TestClient(app) as c:
        c.headers.update({"X-Requested-With": "XMLHttpRequest"})
        pw = {"full_name": "Kaggle Tester", "email": "kaggle@example.com", "password": "abcd1234", "confirm_password": "abcd1234"}
        assert c.post("/api/auth/register", json=pw).status_code == 201
        c.post("/api/auth/login", json={"email": pw["email"], "password": pw["password"]})
        src = c.get("/api/market-data/source").json()
        assert src["kind"] == "kaggle" and src["name"].startswith("Kaggle")
        col = c.post("/api/market-data/collect", json={"ticker": "AAPL", "market": "NASDAQ"})
        assert col.status_code == 201 and col.json()["status"] == "Cleaned" and col.json()["company_name"] == "Apple Inc."
        a = c.post("/api/fundamental/analyze", json={"ticker": "JPM", "market": "NYSE"})
        assert a.status_code == 201 and a.json()["source"].startswith("Kaggle")
        assert c.post("/api/market-data/collect", json={"ticker": "TCS.NS", "market": "NSE"}).status_code == 404
