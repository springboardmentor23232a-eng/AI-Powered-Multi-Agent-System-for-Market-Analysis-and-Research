"""Financial ratio formulas.

1. Hand-calculated examples for every function, including the edge cases where
   a ratio is not meaningful.
2. An independent reference check: the Kaggle dataset "Financial Statements of
   Major Companies (2009-2023)" (tests/data, Open Database License) lists revenue,
   net income and equity from 10-K reports together with the ROE and net profit
   margin its author calculated. Our functions must reproduce those values.
"""

from pathlib import Path

import pandas as pd
import pytest

from app.agents.fundamental import ratios

approx = pytest.approx


# ---------- hand-calculated examples ----------


def test_growth():
    assert ratios.growth(110, 100) == approx(0.10)
    assert ratios.growth(90, 100) == approx(-0.10)
    assert ratios.growth(100, 0) is None  # no base
    assert ratios.growth(100, -50) is None  # growth from a loss is not meaningful
    assert ratios.growth(None, 100) is None


def test_cagr():
    # 100 -> 133.1 in 3 years is exactly 10% a year (1.1^3 = 1.331)
    assert ratios.cagr(133.1, 100, 3) == approx(0.10)
    assert ratios.cagr(100, 100, 2) == approx(0.0)
    assert ratios.cagr(100, 0, 2) is None
    assert ratios.cagr(-5, 100, 2) is None
    assert ratios.cagr(100, 50, 0) is None


def test_margin():
    assert ratios.margin(25, 200) == approx(0.125)
    assert ratios.margin(-10, 200) == approx(-0.05)  # a loss gives a negative margin
    assert ratios.margin(10, 0) is None
    assert ratios.margin(None, 100) is None


def test_return_on_equity_uses_average_equity():
    # 30 / ((220 + 180) / 2) = 30 / 200 = 0.15
    assert ratios.return_on_equity(30, 220, 180) == approx(0.15)
    # without last year's equity: 30 / 220
    assert ratios.return_on_equity(30, 220) == approx(30 / 220)
    assert ratios.return_on_equity(30, -10) is None  # negative equity
    assert ratios.return_on_equity(30, -10, 500) is None  # average would hide this year's negative equity
    assert ratios.return_on_equity(30, 100, -50) is None
    assert ratios.return_on_equity(None, 100) is None


def test_return_on_assets():
    assert ratios.return_on_assets(12, 110, 90) == approx(0.12)
    assert ratios.return_on_assets(12, 0) is None


def test_debt_to_equity():
    assert ratios.debt_to_equity(50, 200) == approx(0.25)
    assert ratios.debt_to_equity(0, 200) == approx(0.0)
    assert ratios.debt_to_equity(50, 0) is None
    assert ratios.debt_to_equity(50, -20) is None


def test_current_ratio_and_interest_coverage():
    assert ratios.current_ratio(150, 100) == approx(1.5)
    assert ratios.current_ratio(150, 0) is None
    assert ratios.interest_coverage(200, 40) == approx(5.0)
    assert ratios.interest_coverage(200, -40) == approx(5.0)  # sign convention of the source does not matter
    assert ratios.interest_coverage(200, 0) is None


def test_valuation_ratios():
    assert ratios.earnings_per_share(1_000, 400) == approx(2.5)
    assert ratios.price_to_earnings(50, 2.5) == approx(20.0)
    assert ratios.price_to_earnings(50, -1) is None  # loss-making: P/E not meaningful
    # book value per share = 2000 / 400 = 5, so P/B = 50 / 5 = 10
    assert ratios.price_to_book(50, 2_000, 400) == approx(10.0)
    assert ratios.price_to_book(50, -100, 400) is None
    assert ratios.price_to_book(50, 2_000, None) is None
    assert ratios.price_to_sales(20_000, 4_000) == approx(5.0)


# ---------- independent reference data ----------

DATASET = Path(__file__).parent / "data" / "kaggle_financial_statements.csv"
# Companies where the dataset's ROE is plain net income / year-end equity.
# For the banks, PG&E and Sears (AIG, BCS, PCG, SHLDQ) and a few GOOG years
# the dataset uses a different equity base, so they are not used for ROE.
ROE_COMPANIES = {"AAPL", "AMZN", "INTC", "MCD", "MSFT", "NVDA", "PYPL"}


@pytest.fixture(scope="module")
def reference():
    df = pd.read_csv(DATASET, encoding="utf-8-sig")
    df.columns = [c.strip() for c in df.columns]
    return df


def test_reference_dataset_is_present(reference):
    assert len(reference) == 161
    assert {"Revenue", "Net Income", "Share Holder Equity", "ROE", "Net Profit Margin"} <= set(reference.columns)


def test_net_margin_matches_reference(reference):
    rows = reference[reference["Company"].str.strip() != "BCS"]  # BCS margins use a different revenue figure
    for _, row in rows.iterrows():
        ours = ratios.margin(row["Net Income"], row["Revenue"]) * 100
        assert ours == approx(row["Net Profit Margin"], abs=0.01), f"{row['Company']} {row['Year']}"


def test_roe_matches_reference(reference):
    rows = reference[reference["Company"].str.strip().isin(ROE_COMPANIES)]
    assert len(rows) == 95
    compared = 0
    for _, row in rows.iterrows():
        ours = ratios.return_on_equity(row["Net Income"], row["Share Holder Equity"])
        if row["Share Holder Equity"] <= 0:
            # McDonald's has negative equity in recent years (buybacks). The dataset still
            # divides; we deliberately report ROE as not meaningful instead.
            assert ours is None
            continue
        assert ours * 100 == approx(row["ROE"], abs=0.01), f"{row['Company']} {row['Year']}"
        compared += 1
    assert compared >= 85


def test_growth_matches_reference_revenue(reference):
    """Apple revenue FY2021 -> FY2022 from the dataset: 365,817 -> 394,328 (+7.79%)."""
    apple = reference[reference["Company"].str.strip() == "AAPL"].set_index("Year")
    assert ratios.growth(apple.loc[2022, "Revenue"], apple.loc[2021, "Revenue"]) == approx(0.0779, abs=0.0001)
