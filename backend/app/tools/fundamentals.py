"""Financial ratios. Pure functions.

Every function returns None when the result would be undefined or misleading
(missing input, zero/negative denominator, negative earnings for P/E). Callers must
report such gaps as limitations rather than substitute a number.
"""
from statistics import median

from app.tools._common import valid


def growth_rate(current: float | None, previous: float | None) -> float | None:
    if not valid(current, previous) or previous <= 0:
        return None
    return (current - previous) / previous


def cagr(begin: float | None, end: float | None, years: float) -> float | None:
    if not valid(begin, end, years) or begin <= 0 or end <= 0 or years <= 0:
        return None
    return (end / begin) ** (1.0 / years) - 1.0


def margin(numerator: float | None, revenue: float | None) -> float | None:
    if not valid(numerator, revenue) or revenue <= 0:
        return None
    return numerator / revenue


def debt_to_equity(total_debt: float | None, total_equity: float | None) -> float | None:
    if not valid(total_debt, total_equity) or total_equity <= 0:
        return None
    return total_debt / total_equity


def roe(net_income: float | None, equity_end: float | None, equity_begin: float | None = None) -> float | None:
    """Return on equity. Uses average equity when `equity_begin` is given."""
    if equity_begin is not None:
        if not valid(net_income, equity_end, equity_begin):
            return None
        base = (equity_end + equity_begin) / 2.0
    else:
        if not valid(net_income, equity_end):
            return None
        base = equity_end
    return net_income / base if base > 0 else None


def eps(net_income: float | None, shares: float | None) -> float | None:
    if not valid(net_income, shares) or shares <= 0:
        return None
    return net_income / shares


def book_value_per_share(total_equity: float | None, shares: float | None) -> float | None:
    if not valid(total_equity, shares) or shares <= 0:
        return None
    return total_equity / shares


def pe_ratio(price: float | None, earnings_per_share: float | None) -> float | None:
    if not valid(price, earnings_per_share) or earnings_per_share <= 0:
        return None
    return price / earnings_per_share


def pb_ratio(price: float | None, book_value_ps: float | None) -> float | None:
    if not valid(price, book_value_ps) or book_value_ps <= 0:
        return None
    return price / book_value_ps


def ps_ratio(price: float | None, revenue: float | None, shares: float | None) -> float | None:
    """Price-to-sales using latest fiscal-year revenue per share."""
    if not valid(price, revenue, shares) or price < 0 or revenue <= 0 or shares <= 0:
        return None
    rev_ps = revenue / shares
    return price / rev_ps if rev_ps > 0 else None


def roa(net_income: float | None, assets_end: float | None, assets_begin: float | None = None) -> float | None:
    """Return on assets. Uses average total assets when `assets_begin` is given."""
    if assets_begin is not None:
        if not valid(net_income, assets_end, assets_begin):
            return None
        base = (assets_end + assets_begin) / 2.0
    else:
        if not valid(net_income, assets_end):
            return None
        base = assets_end
    return net_income / base if base > 0 else None


def net_debt(total_debt: float | None, cash: float | None) -> float | None:
    """Net debt = total_debt - cash."""
    if not valid(total_debt, cash):
        return None
    return total_debt - cash


def debt_to_assets(total_debt: float | None, total_assets: float | None) -> float | None:
    """Total debt divided by total assets."""
    if not valid(total_debt, total_assets) or total_assets <= 0:
        return None
    return total_debt / total_assets


def interest_coverage(ebit: float | None, interest_expense: float | None) -> float | None:
    """EBIT divided by absolute interest expense."""
    if not valid(ebit, interest_expense) or abs(interest_expense) <= 0:
        return None
    return ebit / abs(interest_expense)


def current_ratio(current_assets: float | None, current_liabilities: float | None) -> float | None:
    """Current assets divided by current liabilities."""
    if not valid(current_assets, current_liabilities) or current_liabilities <= 0:
        return None
    return current_assets / current_liabilities


def cash_conversion(operating_cash_flow: float | None, net_income: float | None) -> float | None:
    """Operating cash flow divided by positive net income."""
    if not valid(operating_cash_flow, net_income) or net_income <= 0:
        return None
    return operating_cash_flow / net_income


_PEER_LOWER_IS_BETTER = {"debt_to_equity", "debt_to_assets"}


def _peer_calculators():
    return {
        "net_margin": lambda p: margin(p.get("net_income"), p.get("revenue")),
        "gross_margin": lambda p: margin(p.get("gross_profit"), p.get("revenue")),
        "operating_margin": lambda p: margin(p.get("operating_income"), p.get("revenue")),
        "roe": lambda p: _peer_roe(p),
        "roa": lambda p: roa(p.get("net_income"), p.get("total_assets"), p.get("assets_begin")),
        "debt_to_equity": lambda p: debt_to_equity(p.get("total_debt"), p.get("total_equity")),
        "debt_to_assets": lambda p: debt_to_assets(p.get("total_debt"), p.get("total_assets")),
    }


def peer_median(metric: str, peers: list[dict], fiscal_year: int) -> float | None:
    """Median of a ratio derived from each peer's raw annual financial values."""
    for peer in peers:
        if peer.get("fiscal_year") != fiscal_year:
            raise ValueError("Peer inputs must match the comparison fiscal year")

    calculators = _peer_calculators()
    if metric not in calculators:
        raise ValueError(f"Unsupported peer metric: {metric}")

    values = [value for peer in peers if (value := calculators[metric](peer)) is not None]
    return float(median(values)) if len(values) >= 2 else None


def peer_rank(metric: str, target_value: float | None, peers: list[dict], fiscal_year: int) -> dict | None:
    """1-based rank of target_value among valid same-sector peers + target (requires >= 2 valid peers)."""
    if not valid(target_value):
        return None
    for peer in peers:
        if peer.get("fiscal_year") != fiscal_year:
            raise ValueError("Peer inputs must match the comparison fiscal year")
    calculators = _peer_calculators()
    if metric not in calculators:
        raise ValueError(f"Unsupported peer metric: {metric}")
    peer_vals = [value for peer in peers if (value := calculators[metric](peer)) is not None]
    if len(peer_vals) < 2:
        return None
    all_vals = peer_vals + [float(target_value)]
    reverse = metric not in _PEER_LOWER_IS_BETTER
    ordered = sorted(all_vals, reverse=reverse)
    return {"rank": ordered.index(float(target_value)) + 1, "total": len(all_vals)}


def _peer_roe(peer: dict) -> float | None:
    basis = peer.get("roe_basis")
    if basis == "average_equity":
        if peer.get("equity_begin_fiscal_year") != peer.get("fiscal_year") - 1:
            raise ValueError("Average-equity ROE requires preceding fiscal-year equity")
        return roe(peer.get("net_income"), peer.get("total_equity"), peer.get("equity_begin"))
    if basis == "closing_equity_fallback":
        if peer.get("equity_begin") is not None or peer.get("equity_begin_fiscal_year") is not None:
            raise ValueError("Closing-equity ROE fallback must not include preceding-year equity")
        return roe(peer.get("net_income"), peer.get("total_equity"))
    raise ValueError(f"Unsupported ROE basis: {basis}")
