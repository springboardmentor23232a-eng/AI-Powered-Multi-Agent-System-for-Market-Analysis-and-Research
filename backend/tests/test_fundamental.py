import copy
import json

import pytest

from app.fundamental.agent import NoStatements, analyze
from app.fundamental.checks import find_issues
from app.fundamental.metrics import build_series, cagr, summary, valuation
from app.marketdata.providers.sample import DATA_DIR, SampleProvider

provider = SampleProvider()
PLANTED = json.loads((DATA_DIR / "financial_defects.json").read_text())
ALL = [s["symbol"] for s in provider.symbols()]

FIN = {
    "income_statement": {
        "2023-03-31": {"Total Revenue": 100, "Cost Of Revenue": 60, "Gross Profit": 40, "Operating Income": 20, "Interest Expense": 2, "Net Income": 15, "Basic EPS": 1.5},
        "2024-03-31": {"Total Revenue": 120, "Cost Of Revenue": 70, "Gross Profit": 50, "Operating Income": 30, "Interest Expense": 3, "Net Income": 24, "Basic EPS": 2.4},
        "2025-03-31": {"Total Revenue": 150, "Cost Of Revenue": 84, "Gross Profit": 66, "Operating Income": 33, "Interest Expense": 3, "Net Income": 30, "Basic EPS": 3.0},
    },
    "balance_sheet": {
        "2023-03-31": {"Total Assets": 200, "Total Liabilities": 120, "Stockholders Equity": 80, "Total Debt": 40, "Cash And Cash Equivalents": 20},
        "2024-03-31": {"Total Assets": 250, "Total Liabilities": 150, "Stockholders Equity": 100, "Total Debt": 50, "Cash And Cash Equivalents": 30},
        "2025-03-31": {"Total Assets": 300, "Total Liabilities": 180, "Stockholders Equity": 120, "Total Debt": 60, "Cash And Cash Equivalents": 40},
    },
    "cash_flow": {
        "2023-03-31": {"Operating Cash Flow": 25, "Capital Expenditure": -8, "Free Cash Flow": 17},
        "2024-03-31": {"Operating Cash Flow": 32, "Capital Expenditure": -9, "Free Cash Flow": 23},
        "2025-03-31": {"Operating Cash Flow": 40, "Capital Expenditure": -10, "Free Cash Flow": 30},
    },
}
PROFILE = {"name": "Test Co", "sector": "Technology", "currency": "INR"}


def codes(issues):
    return sorted((i["code"], i["item"], i["year"]) for i in issues)


# ---- ratios, checked against hand calculations -------------------------------------------------

def test_ratios_match_hand_calculation():
    years, s = build_series(FIN)
    y = years[-1]
    assert years == ["2023-03-31", "2024-03-31", "2025-03-31"]
    assert s["revenue_growth"][y] == pytest.approx(0.25)
    assert s["earnings_growth"][y] == pytest.approx(30 / 24 - 1)
    assert s["net_margin"][y] == pytest.approx(0.20)
    assert s["gross_margin"][y] == pytest.approx(66 / 150)
    assert s["operating_margin"][y] == pytest.approx(33 / 150)
    assert s["roe"][y] == pytest.approx(0.25)
    assert s["roa"][y] == pytest.approx(0.10)
    assert s["debt_to_equity"][y] == pytest.approx(0.5)
    assert s["net_debt"][y] == 20
    assert s["interest_coverage"][y] == pytest.approx(11)
    assert s["cash_conversion"][y] == pytest.approx(40 / 30)
    assert s["revenue_growth"][years[0]] is None  # no prior year to compare with


def test_compound_growth():
    assert cagr(100, 150, 2) == pytest.approx((1.5) ** 0.5 - 1)
    assert cagr(100, 150, 0) is None and cagr(-5, 10, 2) is None and cagr(None, 10, 2) is None


def test_valuation_uses_earnings_and_book_value_per_share():
    years, s = build_series(FIN)
    v = valuation(s, years[-1], 36.0, None)
    assert v["shares_estimate"] == pytest.approx(10)          # net income / EPS
    assert v["book_value_per_share"] == pytest.approx(12)     # equity / shares
    assert v["pe"] == pytest.approx(12) and v["pb"] == pytest.approx(3)
    assert v["market_cap"] == pytest.approx(360)


def test_ratios_are_not_calculated_for_non_positive_denominators():
    bad = copy.deepcopy(FIN)
    bad["balance_sheet"]["2025-03-31"]["Stockholders Equity"] = -10
    bad["income_statement"]["2025-03-31"]["Net Income"] = -5
    bad["income_statement"]["2025-03-31"]["Basic EPS"] = -0.5
    years, s = build_series(bad)
    v = valuation(s, years[-1], 36.0, None)
    assert s["roe"][years[-1]] is None and s["debt_to_equity"][years[-1]] is None
    assert v["pe"] is None and v["pb"] is None and v["notes"]


def test_alternate_line_item_names_are_understood():
    alt = copy.deepcopy(FIN)
    alt["balance_sheet"]["2025-03-31"]["Total Liabilities Net Minority Interest"] = alt["balance_sheet"]["2025-03-31"].pop("Total Liabilities")
    alt["income_statement"]["2025-03-31"]["Diluted EPS"] = alt["income_statement"]["2025-03-31"].pop("Basic EPS")
    years, s = build_series(alt)
    assert s["debt_ratio"][years[-1]] == pytest.approx(0.6) and s["eps"][years[-1]] == 3.0


# ---- missing and inconsistent figures ----------------------------------------------------------

def issues_for(fin, profile=PROFILE):
    years, s = build_series(fin)
    return find_issues(fin, years, s, profile)


def test_clean_statements_raise_no_issues():
    assert issues_for(FIN) == []


def test_missing_item_for_one_year_is_reported_with_the_year():
    f = copy.deepcopy(FIN)
    del f["balance_sheet"]["2024-03-31"]["Total Debt"]
    assert codes(issues_for(f)) == [("missing_item", "Total Debt", "2024-03-31")]


def test_item_missing_everywhere_is_one_issue():
    f = copy.deepcopy(FIN)
    for y in f["income_statement"]:
        del f["income_statement"][y]["Basic EPS"]
    assert codes(issues_for(f)) == [("missing_item", "Basic EPS", None)]


def test_missing_statement_and_missing_profile():
    f = {k: v for k, v in FIN.items() if k != "cash_flow"}
    assert [i["code"] for i in issues_for(f, None)] == ["missing_statement", "no_profile"]


def test_too_few_years():
    f = {k: {"2025-03-31": v["2025-03-31"]} for k, v in FIN.items()}
    assert "too_few_years" in [i["code"] for i in issues_for(f)]


def test_inconsistent_gross_profit():
    f = copy.deepcopy(FIN)
    f["income_statement"]["2024-03-31"]["Gross Profit"] = 80
    assert codes(issues_for(f)) == [("inconsistent_gross_profit", None, "2024-03-31")]


def test_inconsistent_balance_sheet():
    f = copy.deepcopy(FIN)
    f["balance_sheet"]["2025-03-31"]["Total Assets"] = 400
    assert codes(issues_for(f)) == [("inconsistent_balance", None, "2025-03-31")]


def test_inconsistent_free_cash_flow_accepts_either_sign_convention():
    f = copy.deepcopy(FIN)
    f["cash_flow"]["2025-03-31"]["Free Cash Flow"] = 99
    assert codes(issues_for(f)) == [("inconsistent_fcf", None, "2025-03-31")]
    g = copy.deepcopy(FIN)
    g["cash_flow"]["2025-03-31"]["Capital Expenditure"] = 10  # positive capex, FCF = OCF - capex
    assert issues_for(g) == []


def test_eps_with_the_wrong_sign():
    f = copy.deepcopy(FIN)
    f["income_statement"]["2025-03-31"]["Basic EPS"] = -3.0
    assert ("eps_sign", None, "2025-03-31") in codes(issues_for(f))


def test_extreme_change_and_negative_equity_are_notes():
    f = copy.deepcopy(FIN)
    f["income_statement"]["2025-03-31"]["Total Revenue"] = 600
    f["balance_sheet"]["2025-03-31"]["Stockholders Equity"] = -1
    kinds = {i["code"]: i["kind"] for i in issues_for(f)}
    assert kinds["extreme_change"] == "note" and kinds["negative_equity"] == "note"


# ---- the model dataset -------------------------------------------------------------------------

@pytest.mark.parametrize("symbol", sorted(PLANTED))
def test_planted_financial_defects_are_found_exactly(symbol):
    fin = provider.financials(symbol)
    expected = sorted((d["code"], d["item"], d["year"]) for d in PLANTED[symbol])
    assert codes(issues_for(fin, provider.profile(symbol))) == expected


@pytest.mark.parametrize("symbol", [s for s in ALL if s not in PLANTED])
def test_clean_sample_statements_have_no_issues(symbol):
    assert issues_for(provider.financials(symbol), provider.profile(symbol)) == []


@pytest.mark.parametrize("symbol", ALL)
def test_agent_runs_on_every_sample_company_and_writes_clean_text(symbol):
    r = analyze(provider.financials(symbol), provider.profile(symbol), provider.profile(symbol)["market"], 100.0, "2026-11-13")
    text = [t for sec in r["sections"].values() for t in sec] + [s["text"] for s in r["signals"]]
    assert all(r["sections"][k] for k in ("Revenue and earnings", "Profitability", "Debt and stability", "Valuation", "Historical comparison"))
    assert text and not any(bad in t for t in text for bad in ("None", "nan", "inf", "{", "}"))
    assert {s["area"] for s in r["signals"]} >= {"Growth", "Profitability", "Financial stability", "Data quality"}


def test_missing_eps_leaves_pe_empty_and_says_why():
    r = analyze(provider.financials("XOM"), provider.profile("XOM"), "NYSE", 134.4, "2026-11-13")
    assert r["valuation"]["pe"] is None and any("Earnings per share is missing" in n for n in r["valuation"]["notes"])


def test_no_statements_is_refused():
    with pytest.raises(NoStatements):
        analyze({}, PROFILE, "NSE", 10.0, "2026-11-13")
    with pytest.raises(NoStatements):
        analyze({"income_statement": {}}, PROFILE, "NSE", 10.0, "2026-11-13")


def test_peer_comparison_direction_and_median():
    years, s = build_series(FIN)
    peers = [{"ticker": f"P{i}", "company": f"Peer {i}", "market": "NSE",
              "metrics": {"net_margin": nm, "roe": 0.30, "debt_to_equity": 0.5, "pe": 12.0, "pb": 3.0, "revenue_growth": 0.25}}
             for i, nm in enumerate((0.10, 0.30, 0.15))]
    r = analyze(FIN, PROFILE, "NSE", 36.0, "2026-11-13", peers)
    by = {c["metric"]: c for c in r["peers"]["comparison"]}
    assert by["net_margin"]["median"] == pytest.approx(0.15) and by["net_margin"]["relation"] == "above"   # 20% vs 15%
    assert by["roe"]["relation"] == "below"                                                                   # 25% vs 30%
    assert by["debt_to_equity"]["relation"] == "in line with" and by["pe"]["relation"] == "in line with"


def test_peer_block_explains_when_there_are_no_peers():
    r = analyze(FIN, PROFILE, "NSE", 36.0, "2026-11-13", [], ["INFY.NS"])
    assert r["peers"]["rows"] == [] and "Technology" in r["peers"]["message"] and r["peers"]["suggestions"] == ["INFY.NS"]
