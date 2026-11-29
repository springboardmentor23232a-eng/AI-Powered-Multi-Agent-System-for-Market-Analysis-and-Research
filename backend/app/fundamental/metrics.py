"""Financial ratios worked out from reported statements.

Statements arrive as {statement: {fiscal_year_end: {line_item: value}}}. Both the
sample dataset and yfinance are mapped onto the same internal keys through ALIASES,
because the two name some line items differently.
"""
STATEMENTS = ("income_statement", "balance_sheet", "cash_flow")

# internal key -> (statement, accepted line item names, best first)
ITEMS = {
    "revenue": ("income_statement", ["Total Revenue", "Operating Revenue", "Revenue"]),
    "cogs": ("income_statement", ["Cost Of Revenue", "Cost Of Goods Sold"]),
    "gross_profit": ("income_statement", ["Gross Profit"]),
    "operating_income": ("income_statement", ["Operating Income", "Total Operating Income As Reported"]),
    "interest_expense": ("income_statement", ["Interest Expense"]),
    "net_income": ("income_statement", ["Net Income", "Net Income Common Stockholders"]),
    "eps": ("income_statement", ["Basic EPS", "Diluted EPS"]),
    "total_assets": ("balance_sheet", ["Total Assets"]),
    "total_liabilities": ("balance_sheet", ["Total Liabilities", "Total Liabilities Net Minority Interest"]),
    "equity": ("balance_sheet", ["Stockholders Equity", "Common Stock Equity", "Total Equity Gross Minority Interest"]),
    "total_debt": ("balance_sheet", ["Total Debt"]),
    "cash": ("balance_sheet", ["Cash And Cash Equivalents", "Cash Cash Equivalents And Short Term Investments"]),
    "current_assets": ("balance_sheet", ["Current Assets", "Total Current Assets"]),
    "current_liabilities": ("balance_sheet", ["Current Liabilities", "Total Current Liabilities"]),
    "operating_cash_flow": ("cash_flow", ["Operating Cash Flow", "Cash Flow From Continuing Operating Activities"]),
    "capex": ("cash_flow", ["Capital Expenditure"]),
    "free_cash_flow": ("cash_flow", ["Free Cash Flow"]),
}

# Items every analysis needs. A gap in one of these is reported as missing data.
CORE = {
    "revenue": "Total Revenue", "net_income": "Net Income", "total_assets": "Total Assets",
    "equity": "Stockholders Equity", "total_debt": "Total Debt", "eps": "Basic EPS",
}


def fiscal_years(fin: dict) -> list[str]:
    income = (fin or {}).get("income_statement") or {}
    years = set(income) or {y for s in STATEMENTS for y in ((fin or {}).get(s) or {})}
    return sorted(years)


def get(fin: dict, key: str, year: str):
    statement, names = ITEMS[key]
    row = ((fin or {}).get(statement) or {}).get(year) or {}
    for name in names:
        if row.get(name) is not None:
            return float(row[name])
    return None


def div(a, b):
    return None if a is None or b is None or b == 0 else a / b


def _positive_div(a, b):
    """A ratio that is only meaningful when the denominator is positive."""
    return None if b is None or b <= 0 else div(a, b)


def build_series(fin: dict):
    """Returns (years, series) where series[name][year] is a float or None."""
    years = fiscal_years(fin)
    s = {k: {y: get(fin, k, y) for y in years} for k in ITEMS}
    for y in years:
        g = lambda k: s[k][y]  # noqa: E731
        s.setdefault("gross_margin", {})[y] = div(g("gross_profit"), g("revenue"))
        s.setdefault("operating_margin", {})[y] = div(g("operating_income"), g("revenue"))
        s.setdefault("net_margin", {})[y] = div(g("net_income"), g("revenue"))
        s.setdefault("roe", {})[y] = _positive_div(g("net_income"), g("equity"))
        s.setdefault("roa", {})[y] = _positive_div(g("net_income"), g("total_assets"))
        s.setdefault("debt_to_equity", {})[y] = _positive_div(g("total_debt"), g("equity"))
        s.setdefault("debt_ratio", {})[y] = _positive_div(g("total_liabilities"), g("total_assets"))
        ie = g("interest_expense")
        s.setdefault("interest_coverage", {})[y] = div(g("operating_income"), abs(ie) if ie else None)
        s.setdefault("current_ratio", {})[y] = div(g("current_assets"), g("current_liabilities"))
        s.setdefault("cash_conversion", {})[y] = div(g("operating_cash_flow"), g("net_income"))
        d, c = g("total_debt"), g("cash")
        s.setdefault("net_debt", {})[y] = None if d is None or c is None else d - c
    for name, base in (("revenue_growth", "revenue"), ("earnings_growth", "net_income")):
        s[name] = {y: None for y in years}
        for prev, cur in zip(years, years[1:]):
            p, c = s[base][prev], s[base][cur]
            s[name][cur] = None if p is None or c is None or p <= 0 else c / p - 1
    return years, s


def cagr(first, last, intervals):
    if first is None or last is None or first <= 0 or last <= 0 or intervals < 1:
        return None
    return (last / first) ** (1 / intervals) - 1


def valuation(series: dict, year: str, price: float | None, profile: dict | None) -> dict:
    """P/E, P/B and an estimated share count from the latest fiscal year and the latest price."""
    notes = []
    eps, ni, equity = series["eps"].get(year), series["net_income"].get(year), series["equity"].get(year)
    shares = ni / eps if ni and eps and ni / eps > 0 else None
    pe = pb = bvps = None
    if price is None:
        notes.append("No price was available, so valuation ratios could not be calculated.")
    else:
        if eps is None:
            notes.append("Earnings per share is missing for the latest fiscal year, so P/E could not be calculated.")
        elif eps <= 0:
            notes.append("Earnings per share is not positive, so P/E is not meaningful.")
        else:
            pe = price / eps
        if equity is None or shares is None:
            notes.append("Book value per share could not be worked out, so P/B could not be calculated.")
        elif equity <= 0:
            notes.append("Stockholders' equity is not positive, so P/B is not meaningful.")
        else:
            bvps = equity / shares
            pb = price / bvps
    cap = (profile or {}).get("market_cap") or (price * shares if price and shares else None)
    return {"price": price, "eps": eps, "pe": pe, "book_value_per_share": bvps, "pb": pb,
            "shares_estimate": shares, "market_cap": cap, "notes": notes}


def summary(series: dict, year: str, val: dict) -> dict:
    """The handful of unit-free figures used to compare companies."""
    return {
        "revenue_growth": series["revenue_growth"].get(year), "earnings_growth": series["earnings_growth"].get(year),
        "net_margin": series["net_margin"].get(year), "operating_margin": series["operating_margin"].get(year),
        "roe": series["roe"].get(year), "debt_to_equity": series["debt_to_equity"].get(year),
        "pe": val["pe"], "pb": val["pb"],
    }
