"""Turning the provider's financial statements into a small, fixed set of line items.

Yahoo reports 40-80 rows per statement and the names vary between companies
(banks have no "Gross Profit", some firms report "Operating Revenue" instead of
"Total Revenue"). We pick the items the analysis needs, try a few alternative
names for each, and list what could not be found instead of guessing.
"""

import math
from datetime import date

import pandas as pd

from app.schemas.market import FinancialStatement, StatementItem

# key, label, provider row names to try in order
INCOME_ITEMS = [
    ("total_revenue", "Total revenue", ["Total Revenue", "Operating Revenue"]),
    ("cost_of_revenue", "Cost of revenue", ["Cost Of Revenue", "Reconciled Cost Of Revenue"]),
    ("gross_profit", "Gross profit", ["Gross Profit"]),
    ("operating_income", "Operating income", ["Operating Income", "Total Operating Income As Reported"]),
    ("ebitda", "EBITDA", ["EBITDA", "Normalized EBITDA"]),
    ("interest_expense", "Interest expense", ["Interest Expense", "Interest Expense Non Operating"]),
    ("pretax_income", "Profit before tax", ["Pretax Income"]),
    ("net_income", "Net income", ["Net Income", "Net Income Common Stockholders"]),
    ("diluted_eps", "Diluted EPS", ["Diluted EPS", "Basic EPS"]),
    ("diluted_shares", "Diluted shares", ["Diluted Average Shares", "Basic Average Shares"]),
]

BALANCE_ITEMS = [
    ("total_assets", "Total assets", ["Total Assets"]),
    ("total_liabilities", "Total liabilities", ["Total Liabilities Net Minority Interest", "Total Liabilities"]),
    ("stockholders_equity", "Shareholders' equity", ["Stockholders Equity", "Common Stock Equity"]),
    ("total_debt", "Total debt", ["Total Debt"]),
    ("cash", "Cash and equivalents", ["Cash And Cash Equivalents", "Cash Cash Equivalents And Short Term Investments"]),
    ("current_assets", "Current assets", ["Current Assets"]),
    ("current_liabilities", "Current liabilities", ["Current Liabilities"]),
    ("shares_outstanding", "Shares outstanding", ["Ordinary Shares Number", "Share Issued"]),
]

CASH_FLOW_ITEMS = [
    ("operating_cash_flow", "Operating cash flow", ["Operating Cash Flow", "Cash Flow From Continuing Operating Activities"]),
    ("capital_expenditure", "Capital expenditure", ["Capital Expenditure"]),
    ("free_cash_flow", "Free cash flow", ["Free Cash Flow"]),
    ("dividends_paid", "Dividends paid", ["Cash Dividends Paid", "Common Stock Dividend Paid"]),
]

MAX_YEARS = 5


def _clean(value) -> float | None:
    if value is None:
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(number) or math.isinf(number) else number


def normalise_statement(raw: pd.DataFrame | None, spec) -> tuple[FinancialStatement, list[str]]:
    """Return the statement in our shape plus the labels of items that were not found."""
    if raw is None or raw.empty:
        return FinancialStatement(periods=[], items=[]), [label for _key, label, _names in spec]

    columns = sorted(raw.columns, reverse=True)[:MAX_YEARS]
    periods: list[date] = [pd.Timestamp(c).date() for c in columns]

    items, missing = [], []
    for key, label, candidates in spec:
        row_name = next((name for name in candidates if name in raw.index), None)
        if row_name is None:
            missing.append(label)
            continue
        values = [_clean(raw.at[row_name, column]) for column in columns]
        if all(v is None for v in values):
            missing.append(label)
            continue
        items.append(StatementItem(key=key, label=label, values=values))

    # Yahoo often adds an older year with almost nothing filled in; drop years where
    # none of our items has a value.
    keep = [i for i in range(len(periods)) if any(item.values[i] is not None for item in items)]
    if len(keep) < len(periods):
        periods = [periods[i] for i in keep]
        for item in items:
            item.values = [item.values[i] for i in keep]
    return FinancialStatement(periods=periods, items=items), missing


def statement_value(statement: FinancialStatement, key: str, period_index: int = 0) -> float | None:
    """Value of one line item for one period (0 = latest), or None."""
    for item in statement.items:
        if item.key == key:
            if period_index < len(item.values):
                return item.values[period_index]
            return None
    return None
