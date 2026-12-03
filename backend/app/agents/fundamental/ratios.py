"""Financial ratio formulas used by the Fundamental Analysis Agent.

Every function is small and pure (numbers in, number out) so it can be checked
by hand and against reference data. They return None instead of raising when
the inputs are missing or the result would be meaningless (division by zero,
growth from a negative base), so one missing number never breaks the analysis.

All ratios are returned as fractions: 0.153 means 15.3%.
"""


def safe_div(numerator: float | None, denominator: float | None) -> float | None:
    if numerator is None or denominator is None or denominator == 0:
        return None
    return numerator / denominator


def growth(current: float | None, previous: float | None) -> float | None:
    """Year-over-year change: current / previous - 1.

    Undefined when the previous value is zero or negative (e.g. growth from a loss).
    """
    if current is None or previous is None or previous <= 0:
        return None
    return current / previous - 1


def cagr(latest: float | None, earliest: float | None, years: int) -> float | None:
    """Compound annual growth rate over `years` years: (latest / earliest)^(1/years) - 1."""
    if latest is None or earliest is None or years <= 0 or earliest <= 0 or latest <= 0:
        return None
    return (latest / earliest) ** (1 / years) - 1


def margin(part: float | None, revenue: float | None) -> float | None:
    """Gross, operating or net margin: profit line / revenue."""
    if revenue is None or revenue <= 0:
        return None
    return safe_div(part, revenue)


def average(current: float | None, previous: float | None) -> float | None:
    """Average of two balance sheet values; falls back to the current one."""
    if current is None:
        return None
    if previous is None:
        return current
    return (current + previous) / 2


def return_on_equity(net_income: float | None, equity: float | None, previous_equity: float | None = None) -> float | None:
    """ROE = net income / shareholders' equity.

    Uses average equity when last year's figure is given, otherwise year-end equity.
    Not meaningful when either year's equity is zero or negative: averaging a
    negative and a positive figure would give a misleading result.
    """
    if equity is None or equity <= 0 or (previous_equity is not None and previous_equity <= 0):
        return None
    return safe_div(net_income, average(equity, previous_equity))


def return_on_assets(net_income: float | None, assets: float | None, previous_assets: float | None = None) -> float | None:
    if assets is None or assets <= 0 or (previous_assets is not None and previous_assets <= 0):
        return None
    return safe_div(net_income, average(assets, previous_assets))


def debt_to_equity(total_debt: float | None, equity: float | None) -> float | None:
    if equity is None or equity <= 0:
        return None
    return safe_div(total_debt, equity)


def current_ratio(current_assets: float | None, current_liabilities: float | None) -> float | None:
    return safe_div(current_assets, current_liabilities)


def interest_coverage(operating_income: float | None, interest_expense: float | None) -> float | None:
    """How many times operating profit covers interest. Interest is used as a positive amount."""
    if interest_expense is None or interest_expense == 0:
        return None
    return safe_div(operating_income, abs(interest_expense))


def earnings_per_share(net_income: float | None, shares: float | None) -> float | None:
    if shares is None or shares <= 0:
        return None
    return safe_div(net_income, shares)


def price_to_earnings(price: float | None, eps: float | None) -> float | None:
    """P/E. Not meaningful when earnings are zero or negative."""
    if eps is None or eps <= 0:
        return None
    return safe_div(price, eps)


def price_to_book(price: float | None, equity: float | None, shares: float | None) -> float | None:
    """P/B = price / (equity / shares)."""
    book_value_per_share = None if shares is None or shares <= 0 else safe_div(equity, shares)
    if book_value_per_share is None or book_value_per_share <= 0:
        return None
    return safe_div(price, book_value_per_share)


def price_to_sales(market_cap: float | None, revenue: float | None) -> float | None:
    if revenue is None or revenue <= 0:
        return None
    return safe_div(market_cap, revenue)
