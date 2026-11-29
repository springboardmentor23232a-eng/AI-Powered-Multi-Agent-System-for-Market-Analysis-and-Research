"""Finds missing and inconsistent figures in reported financial statements."""
from datetime import datetime

from .metrics import CORE, ITEMS, STATEMENTS, get

LABEL = {"income_statement": "income statement", "balance_sheet": "balance sheet", "cash_flow": "cash flow statement"}


def fy(year: str) -> str:
    d = datetime.strptime(year, "%Y-%m-%d")
    return f"{d.day} {d.strftime('%b %Y')}"


def _issue(kind, code, message, item=None, year=None):
    return {"kind": kind, "code": code, "item": item, "year": year, "message": message}


def find_issues(fin: dict, years: list[str], series: dict, profile: dict | None) -> list[dict]:
    out = []
    present = {s for s in STATEMENTS if (fin or {}).get(s)}
    for s in STATEMENTS:
        if s not in present:
            out.append(_issue("missing", "missing_statement", f"The {LABEL[s]} is not available from this source."))
    if len(years) < 2:
        out.append(_issue("missing", "too_few_years", "Fewer than two fiscal years are available, so growth and trends cannot be worked out."))
    if not profile:
        out.append(_issue("missing", "no_profile", "No company profile is available, so the sector and peers cannot be identified."))

    for key, name in CORE.items():
        if ITEMS[key][0] not in present:
            continue  # already reported as a missing statement
        gaps = [y for y in years if series[key][y] is None]
        if len(gaps) == len(years) and years:
            out.append(_issue("missing", "missing_item", f"{name} is not reported in any fiscal year.", name))
        else:
            for y in gaps:
                out.append(_issue("missing", "missing_item", f"{name} is missing for the fiscal year ending {fy(y)}.", name, y))

    for y in years:
        rev, cogs, gp = (get(fin, k, y) for k in ("revenue", "cogs", "gross_profit"))
        if None not in (rev, cogs, gp) and rev and abs(rev - cogs - gp) > 0.01 * abs(rev):
            out.append(_issue("inconsistent", "inconsistent_gross_profit",
                              f"For the fiscal year ending {fy(y)}, gross profit does not equal revenue minus cost of revenue.", None, y))
        assets, liab, eq = (get(fin, k, y) for k in ("total_assets", "total_liabilities", "equity"))
        if None not in (assets, liab, eq) and assets and abs(assets - liab - eq) > 0.02 * abs(assets):
            out.append(_issue("inconsistent", "inconsistent_balance",
                              f"For the fiscal year ending {fy(y)}, total assets differ from liabilities plus equity by more than 2%. Minority interests can cause this.", None, y))
        ocf, capex, fcf = (get(fin, k, y) for k in ("operating_cash_flow", "capex", "free_cash_flow"))
        if None not in (ocf, capex, fcf):
            tol = 0.02 * max(abs(ocf), abs(fcf), 1)
            if abs(ocf + capex - fcf) > tol and abs(ocf - capex - fcf) > tol:
                out.append(_issue("inconsistent", "inconsistent_fcf",
                                  f"For the fiscal year ending {fy(y)}, free cash flow does not equal operating cash flow less capital expenditure.", None, y))
        ni, eps = series["net_income"][y], series["eps"][y]
        if ni and eps and (ni > 0) != (eps > 0):
            out.append(_issue("inconsistent", "eps_sign", f"For the fiscal year ending {fy(y)}, net income and earnings per share have opposite signs.", None, y))

    for name, label in (("revenue_growth", "Revenue"), ("earnings_growth", "Net income")):
        for y in years:
            g = series[name][y]
            if g is not None and abs(g) > (1.0 if name == "revenue_growth" else 2.0):
                out.append(_issue("note", "extreme_change", f"{label} changed by {g * 100:.0f}% in the fiscal year ending {fy(y)}. Check for a one-off item or a data error.", None, y))

    if years and series["equity"][years[-1]] is not None and series["equity"][years[-1]] <= 0:
        out.append(_issue("note", "negative_equity", "Stockholders' equity is negative in the latest year, so ROE, debt to equity and P/B are not meaningful.", "Stockholders Equity", years[-1]))
    return out
