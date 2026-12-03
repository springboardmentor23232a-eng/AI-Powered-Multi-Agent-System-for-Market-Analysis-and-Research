"""Map provider line items to a standard set of fields, one row per fiscal year.

Providers name the same line item differently (and banks/insurers lack some
items entirely), so each field lists the names to try in order.
"""

from pydantic import BaseModel

from app.market_data.base import FinancialStatements, Statement

INCOME_FIELDS: dict[str, list[str]] = {
    "revenue": ["Total Revenue", "Operating Revenue", "Revenue"],
    "gross_profit": ["Gross Profit"],
    "operating_income": ["Operating Income", "Total Operating Income As Reported"],
    "ebit": ["EBIT", "Operating Income"],
    "net_income": [
        "Net Income",
        "Net Income Common Stockholders",
        "Net Income From Continuing Operation Net Minority Interest",
    ],
    "interest_expense": ["Interest Expense", "Interest Expense Non Operating"],
    "diluted_eps": ["Diluted EPS", "Basic EPS"],
    "diluted_shares": ["Diluted Average Shares", "Basic Average Shares"],
}

BALANCE_FIELDS: dict[str, list[str]] = {
    "total_assets": ["Total Assets"],
    "total_liabilities": ["Total Liabilities Net Minority Interest", "Total Liabilities"],
    "shareholders_equity": ["Stockholders Equity", "Common Stock Equity", "Total Equity Gross Minority Interest"],
    "total_debt": ["Total Debt"],
    "current_assets": ["Current Assets"],
    "current_liabilities": ["Current Liabilities"],
    "cash": ["Cash And Cash Equivalents", "Cash Cash Equivalents And Short Term Investments"],
    "shares_outstanding": ["Ordinary Shares Number", "Share Issued"],
    "inventory": ["Inventory"],
    "net_ppe": ["Net PPE", "Gross PPE"],
}

CASH_FLOW_FIELDS: dict[str, list[str]] = {
    "operating_cash_flow": ["Operating Cash Flow", "Cash Flow From Continuing Operating Activities"],
    "capital_expenditure": ["Capital Expenditure"],
    "free_cash_flow": ["Free Cash Flow"],
}

ALL_FIELDS = {**INCOME_FIELDS, **BALANCE_FIELDS, **CASH_FLOW_FIELDS}


class FiscalYear(BaseModel):
    period_end: str
    values: dict[str, float | None]
    sources: dict[str, str | None]  # standard field -> provider line item actually used


def _pick(row: dict[str, float | None], names: list[str]) -> tuple[float | None, str | None]:
    for name in names:
        if row.get(name) is not None:
            return row[name], name
    return None, None


def _extract(statement: Statement, fields: dict[str, list[str]], period: str) -> tuple[dict, dict]:
    row = statement.get(period, {})
    values, sources = {}, {}
    for field, names in fields.items():
        values[field], sources[field] = _pick(row, names)
    return values, sources


def standardize(fin: FinancialStatements) -> list[FiscalYear]:
    """Return fiscal years sorted oldest -> newest, with standard field names."""
    periods = sorted(set(fin.income_statement) | set(fin.balance_sheet) | set(fin.cash_flow))
    years: list[FiscalYear] = []
    for period in periods:
        values: dict[str, float | None] = {}
        sources: dict[str, str | None] = {}
        for statement, fields in (
            (fin.income_statement, INCOME_FIELDS),
            (fin.balance_sheet, BALANCE_FIELDS),
            (fin.cash_flow, CASH_FLOW_FIELDS),
        ):
            v, s = _extract(statement, fields, period)
            values.update(v)
            sources.update(s)
        # Skip periods with essentially nothing in them (providers sometimes add an empty column)
        if sum(v is not None for v in values.values()) >= 3:
            years.append(FiscalYear(period_end=period, values=values, sources=sources))
    return years
