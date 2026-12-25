"""Tests for the Kaggle financial-statements column mapping. Headers/values here are synthetic test data only."""
import pandas as pd

from app.fundamental_analysis import analyse
from app.fundamental_schemas import FundamentalReport
from app.kaggle_fin_mapping import frame_to_records, map_columns, name_matches, rows_to_tables

COLS = ["Company", "Category", "Year", "Market Cap(in B USD)", "Revenue", "Gross Profit", "Net Income", "EBITDA", "EPS",
        "Total Assets", "Total Liabilities", "Shareholders Equity", "Cash Flow from Operating", "Debt/Equity Ratio"]


def frame():
    rows = []
    for y, rev, ni in [(2021, 100.0, 10.0), (2022, 120.0, 14.0), (2023, 150.0, 21.0)]:
        rows.append(["Acme Corp", "Tech", y, 50.0, rev, rev * 0.4, ni, rev * 0.2, ni / 10, 300.0, 180.0, 120.0, ni * 1.2, 0.5])
    return pd.DataFrame(rows, columns=COLS)


def test_mapping_reports_unmatched_columns():
    m, unmatched = map_columns(COLS)
    assert m["company"] == "Company" and m["year"] == "Year" and m["revenue"] == "Revenue"
    assert m["operating_cash_flow"] == "Cash Flow from Operating" and m["market_cap"] == "Market Cap(in B USD)"
    assert unmatched == ["Debt/Equity Ratio"]          # kept in raw, not used in calculations
    assert "total_debt" not in m                        # missing columns are not invented


def test_multiplier_scales_only_amounts():
    df = frame()
    m, _ = map_columns(COLS)
    r = frame_to_records(df, m, multiplier=1_000_000)[0]
    assert r["data"]["revenue"] == 100.0 * 1_000_000
    assert r["data"]["eps"] == 1.0 and r["data"]["market_cap"] == 50.0   # per-share / market cap untouched
    assert r["raw"]["Debt/Equity Ratio"] == 0.5


def test_end_to_end_analysis_from_dataset_rows():
    m, _ = map_columns(COLS)
    recs = frame_to_records(frame(), m)
    tables = rows_to_tables(recs)
    report = analyse(tables, {"longName": "Acme Corp", "sector": "Tech"}, None)
    last = report["annual"][-1]
    assert last["period_end"] == "2023-12-31" and round(last["revenue_growth"], 2) == 25.0
    assert round(last["roe"], 2) == 17.5                                  # 21 / 120
    assert last["total_debt"] is None and last["debt_to_equity"] is None  # not in the data -> unavailable, not guessed
    assert not report["availability"]["income_quarterly"]
    FundamentalReport(symbol="Acme Corp", market="DATASET", source="Kaggle", retrieved_at="t", **report)


def test_missing_company_or_year_column_is_an_error():
    df = pd.DataFrame({"Revenue": [1.0]})
    m, _ = map_columns(list(df.columns))
    try:
        frame_to_records(df, m)
        assert False
    except ValueError:
        pass


def test_name_matching_is_conservative():
    assert name_matches("Apple Inc.", "AAPL", "Apple Inc.")
    assert name_matches("TCS", "TCS.NS")
    assert not name_matches("Apple Inc.", "AAP", "Advance Auto Parts, Inc.")
    assert not name_matches("Ford", "F", None)
