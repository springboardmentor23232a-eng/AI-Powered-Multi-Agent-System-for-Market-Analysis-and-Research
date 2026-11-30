"""Financial ratio formulas.

Pure functions: no I/O, no LLM. Every function returns None when an input is
missing or the result would be meaningless (division by zero, negative
earnings for P/E, ...). These are the numbers the graders check against
independent calculations, so each one is unit-tested.
"""

Number = float | int | None


def safe_div(numerator: Number, denominator: Number) -> float | None:
    if numerator is None or denominator is None or denominator == 0:
        return None
    return numerator / denominator


def growth_rate(current: Number, previous: Number) -> float | None:
    """Period-over-period change. Uses |previous| so a move from -10 to -5 counts as growth (+50%)."""
    if current is None or previous is None or previous == 0:
        return None
    return (current - previous) / abs(previous)


def cagr(first: Number, last: Number, years: float) -> float | None:
    """Compound annual growth rate. Undefined when either end is <= 0."""
    if first is None or last is None or years <= 0 or first <= 0 or last <= 0:
        return None
    return (last / first) ** (1 / years) - 1


# ----- Profitability -----


def gross_margin(gross_profit: Number, revenue: Number) -> float | None:
    return safe_div(gross_profit, revenue) if revenue and revenue > 0 else None


def operating_margin(operating_income: Number, revenue: Number) -> float | None:
    return safe_div(operating_income, revenue) if revenue and revenue > 0 else None


def net_margin(net_income: Number, revenue: Number) -> float | None:
    return safe_div(net_income, revenue) if revenue and revenue > 0 else None


def return_on_equity(net_income: Number, shareholders_equity: Number) -> float | None:
    """ROE = net income / shareholders' equity (period-end). Not meaningful when equity <= 0."""
    if shareholders_equity is None or shareholders_equity <= 0:
        return None
    return safe_div(net_income, shareholders_equity)


def return_on_assets(net_income: Number, total_assets: Number) -> float | None:
    if total_assets is None or total_assets <= 0:
        return None
    return safe_div(net_income, total_assets)


# ----- Financial stability -----


def debt_to_equity(total_debt: Number, shareholders_equity: Number) -> float | None:
    if shareholders_equity is None or shareholders_equity <= 0:
        return None
    return safe_div(total_debt, shareholders_equity)


def current_ratio(current_assets: Number, current_liabilities: Number) -> float | None:
    return safe_div(current_assets, current_liabilities)


def interest_coverage(ebit: Number, interest_expense: Number) -> float | None:
    """EBIT / interest expense. Providers report interest with either sign, so use its magnitude."""
    if interest_expense is None or interest_expense == 0:
        return None
    return safe_div(ebit, abs(interest_expense))


def free_cash_flow(operating_cash_flow: Number, capital_expenditure: Number) -> float | None:
    """OCF minus capex. Capex is usually reported as a negative number; handle both signs."""
    if operating_cash_flow is None or capital_expenditure is None:
        return None
    return operating_cash_flow - abs(capital_expenditure)


# ----- Per share & valuation -----


def earnings_per_share(net_income: Number, shares_outstanding: Number) -> float | None:
    if shares_outstanding is None or shares_outstanding <= 0:
        return None
    return safe_div(net_income, shares_outstanding)


def book_value_per_share(shareholders_equity: Number, shares_outstanding: Number) -> float | None:
    if shares_outstanding is None or shares_outstanding <= 0:
        return None
    return safe_div(shareholders_equity, shares_outstanding)


def price_to_earnings(price: Number, eps: Number) -> float | None:
    """P/E. Not meaningful for zero or negative earnings, so returns None."""
    if price is None or eps is None or eps <= 0 or price <= 0:
        return None
    return price / eps


def price_to_book(price: Number, bvps: Number) -> float | None:
    """P/B. Not meaningful for zero or negative book value."""
    if price is None or bvps is None or bvps <= 0 or price <= 0:
        return None
    return price / bvps
