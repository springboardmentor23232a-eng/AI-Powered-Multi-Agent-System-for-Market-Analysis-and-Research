"""Tests for the Module 3 calculation engine. Synthetic numbers are used ONLY here, to check the maths."""
from datetime import date

from app.fundamental_analysis import analyse, build_periods
from app.fundamental_schemas import FundamentalReport


def tbl(**items):
    return {k: dict(v) for k, v in items.items()}


Y = ["2022-03-31", "2023-03-31", "2024-03-31"]


def sample():
    return {
        "income_annual": tbl(**{
            "Total Revenue": zip(Y, [100.0, 120.0, 150.0]), "Gross Profit": zip(Y, [40.0, 50.0, 66.0]),
            "Operating Income": zip(Y, [20.0, 24.0, 30.0]), "Net Income": zip(Y, [10.0, 12.0, 18.0]),
            "Diluted EPS": zip(Y, [1.0, 1.2, 1.8]), "Interest Expense": zip(Y, [2.0, 2.0, 3.0])}),
        "balance_annual": tbl(**{
            "Total Assets": zip(Y, [200.0, 220.0, 250.0]),
            "Total Liabilities Net Minority Interest": zip(Y, [120.0, 130.0, 150.0]),
            "Total Equity Gross Minority Interest": zip(Y, [80.0, 90.0, 100.0]),
            "Stockholders Equity": zip(Y, [80.0, 90.0, 100.0]), "Total Debt": zip(Y, [50.0, 50.0, 40.0]),
            "Cash And Cash Equivalents": zip(Y, [10.0, 15.0, 25.0]),
            "Current Assets": zip(Y, [90.0, 100.0, 120.0]), "Current Liabilities": zip(Y, [60.0, 60.0, 60.0])}),
        "cashflow_annual": tbl(**{"Operating Cash Flow": zip(Y, [12.0, 15.0, 25.0]), "Free Cash Flow": zip(Y, [5.0, 8.0, 15.0])}),
    }


def run(tables=None, info=None, price=None):
    return analyse(tables or sample(), info or {}, price, today=date(2024, 12, 1))


def test_growth_and_ratios_are_computed_correctly():
    a = build_periods(sample(), "annual")
    assert [p["period_end"] for p in a] == Y
    last = a[-1]
    assert round(last["revenue_growth"], 2) == 25.0          # 150 vs 120
    assert round(last["net_income_growth"], 2) == 50.0       # 18 vs 12
    assert round(last["net_margin"], 2) == 12.0
    assert round(last["roe"], 2) == 18.0                     # 18 / 100
    assert round(last["debt_to_equity"], 2) == 0.4
    assert round(last["current_ratio"], 2) == 2.0
    assert round(last["interest_coverage"], 2) == 10.0
    assert last["net_debt"] == 15.0
    assert a[0]["revenue_growth"] is None                    # no prior year -> not invented


def test_valuation_computed_and_validated_by_pydantic():
    info = {"currentPrice": 36.0, "trailingEps": 1.8, "bookValue": 20.0, "currency": "INR", "financialCurrency": "INR"}
    r = run(info=info)
    vals = {v["key"]: v for v in r["valuation"]}
    assert round(vals["pe"]["value"], 2) == 20.0 and vals["pe"]["method"].startswith("Computed")
    assert round(vals["pb"]["value"], 2) == 1.8
    assert round(vals["roe"]["value"], 2) == 18.0
    FundamentalReport(symbol="X.NS", market="NSE", source="t", retrieved_at="t", **r)  # schema accepts it


def test_missing_data_is_reported_not_filled():
    t = sample()
    del t["balance_annual"]["Total Debt"]
    r = run(tables=t)
    ratios = {k["key"]: k for k in r["key_ratios"]}
    assert ratios["debt_to_equity"]["value"] is None and not ratios["debt_to_equity"]["available"]
    assert "Total debt" in ratios["debt_to_equity"]["reason"]
    assert any("missing" in i["message"].lower() and "Total debt" in i["message"] for i in r["issues"])
    assert r["valuation"][0]["available"] is False and "not available" in r["valuation"][0]["reason"].lower()
    assert r["availability"]["income_quarterly"] is False


def test_negative_eps_gives_no_pe_and_currency_mismatch_blocks_computation():
    r = run(info={"currentPrice": 10.0, "trailingEps": -1.0})
    assert r["valuation"][0]["value"] is None and "negative" in r["valuation"][0]["reason"]
    r = run(info={"currentPrice": 10.0, "trailingEps": 2.0, "currency": "USD", "financialCurrency": "INR", "trailingPE": 7.0})
    pe = r["valuation"][0]
    assert pe["method"] == "Reported by Yahoo Finance" and pe["value"] == 7.0
    assert any("currency" in i["message"].lower() for i in r["issues"])


def test_inconsistent_balance_sheet_is_flagged():
    t = sample()
    t["balance_annual"]["Total Assets"]["2024-03-31"] = 400.0
    r = run(tables=t)
    assert any(i["severity"] == "error" and "does not balance" in i["message"] for i in r["issues"])


def test_negative_equity_and_stale_data():
    t = sample()
    t["balance_annual"]["Stockholders Equity"]["2024-03-31"] = -5.0
    r = analyse(t, {}, None, today=date(2026, 6, 1))
    assert {k["key"]: k for k in r["key_ratios"]}["roe"]["value"] is None
    msgs = " ".join(i["message"] for i in r["issues"])
    assert "zero or negative" in msgs and "days old" in msgs


def test_empty_input_does_not_crash():
    r = analyse({}, {})
    assert r["annual"] == [] and r["insights"] == [] and r["completeness_pct"] is None
    assert not any(r["availability"].values())


def test_insights_are_built_from_numbers():
    text = " ".join(i["text"] for i in run()["insights"])
    assert "25.0%" in text and "compound annual" in text and "Debt-to-equity is 0.40x" in text
