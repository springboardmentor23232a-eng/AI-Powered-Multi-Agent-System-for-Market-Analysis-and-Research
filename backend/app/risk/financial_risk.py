"""Feature 3a: rule checks on a company's reported financials. Every check lists its value, threshold, severity and period.

A check whose inputs are missing is "not_checked"; it is never guessed. Banks and other financial companies do not
get the debt / liquidity / cash-flow checks because those ratios mean something different for them.
"""

from app.fundamentals.analysis import FundamentalMetrics, YearMetrics
from app.risk.types import RiskCheck

# ---- thresholds (latest fiscal year unless noted) ----
DE_MEDIUM = 1.0  # debt / equity above this is flagged medium ...
DE_HIGH = 2.0  # ... and above this high
COVERAGE_HIGH = 1.5  # EBIT / interest below this: profits barely cover interest
COVERAGE_MEDIUM = 3.0
CURRENT_RATIO_HIGH = 0.7  # current assets / current liabilities below this is a liquidity warning
CURRENT_RATIO_MEDIUM = 1.0
REVENUE_DROP_MEDIUM = 0.0  # revenue growth below this (a fall) is medium ...
REVENUE_DROP_HIGH = -0.10  # ... a fall of more than 10% is high
MARGIN_DROP_MEDIUM = 0.02  # a margin down by 2 percentage points year on year is medium ...
MARGIN_DROP_HIGH = 0.05  # ... 5 points is high
FCF_DROP_MEDIUM = 0.25  # positive free cash flow that fell by more than 25% year on year
DEBT_RISE_MEDIUM = 0.25  # total debt up by 25% year on year
DEBT_RISE_HIGH = 0.50
DISTRESS_PROB_MEDIUM = 0.40  # stability model probability: below its own 0.6 alert threshold but not low
FINANCIAL_SECTOR_WORDS = ("financial", "bank", "insurance")

NOT_APPLICABLE_FOR_FINANCIALS = {
    "debt_to_equity": "debt is a core input to a bank's business, so debt-to-equity is not comparable",
    "interest_coverage": "interest is a bank's main cost of doing business, so interest coverage is not meaningful",
    "current_ratio": "banks do not report a current / non-current balance sheet split",
    "free_cash_flow": "operating cash flow for banks includes deposits and lending, so free cash flow is not meaningful",
    "rising_debt": "bank borrowings and deposits move with the business, so rising debt is not a risk signal by itself",
}


def is_financial_company(sector: str | None, industry: str | None = None) -> bool:
    text = f"{sector or ''} {industry or ''}".lower()
    return any(w in text for w in FINANCIAL_SECTOR_WORDS)


def _pct(x: float) -> str:
    return f"{x * 100:.1f}%"


def _check(id_, name, status, threshold, explanation, *, severity=None, value=None, value_text=None, period=None) -> RiskCheck:
    return RiskCheck(id=id_, name=name, status=status, severity=severity, value=value, value_text=value_text,
                     threshold=threshold, explanation=explanation, period=period)


def _not_checked(id_, name, threshold, why) -> RiskCheck:
    return _check(id_, name, "not_checked", threshold, f"Not checked: {why}.")


def _graded(id_, name, value, text, severity, threshold, flagged_msg, ok_msg, period) -> RiskCheck:
    if severity is None:
        return _check(id_, name, "ok", threshold, ok_msg, severity="low", value=value, value_text=text, period=period)
    return _check(id_, name, "flagged", threshold, flagged_msg, severity=severity, value=value, value_text=text, period=period)


def _prev(years: list[YearMetrics]) -> YearMetrics | None:
    return years[-2] if len(years) >= 2 else None


def _margin_check(id_, name, years, attr) -> RiskCheck:
    thr = f"fall of {_pct(MARGIN_DROP_MEDIUM)} points year on year = medium, {_pct(MARGIN_DROP_HIGH)} = high; also flagged if it fell every year"
    vals = [(y.period_end, getattr(y, attr)) for y in years if getattr(y, attr) is not None]
    if len(vals) < 2:
        return _not_checked(id_, name, thr, "fewer than two years of the margin are available")
    (p0, v0), (p1, v1) = vals[-2], vals[-1]
    drop = v0 - v1
    falling_every_year = len(vals) >= 3 and all(vals[i][1] > vals[i + 1][1] for i in range(len(vals) - 1))
    sev = "high" if drop >= MARGIN_DROP_HIGH else "medium" if (drop >= MARGIN_DROP_MEDIUM or (falling_every_year and drop > 0)) else None
    text = f"{_pct(v0)} -> {_pct(v1)}" + (f" (fell every year since {vals[0][0][:4]})" if falling_every_year else "")
    return _graded(id_, name, v1, text, sev, thr,
                   f"The {name.lower()} fell from {_pct(v0)} to {_pct(v1)}: the company keeps less of each unit of sales as profit.",
                   f"The {name.lower()} did not fall materially ({_pct(v0)} -> {_pct(v1)}).", f"FY {p0[:4]} -> FY {p1[:4]}")


def check_financial_risks(m: FundamentalMetrics | None) -> list[RiskCheck]:
    """All financial-risk checks, in a fixed order. m=None (no statements) gives every check as not_checked."""
    names = [("debt_to_equity", "High debt-to-equity", f"above {DE_MEDIUM:g} = medium, above {DE_HIGH:g} = high"),
             ("interest_coverage", "Low interest coverage", f"below {COVERAGE_MEDIUM:g}x = medium, below {COVERAGE_HIGH:g}x = high"),
             ("current_ratio", "Weak current ratio", f"below {CURRENT_RATIO_MEDIUM:g} = medium, below {CURRENT_RATIO_HIGH:g} = high"),
             ("quick_ratio", "Weak quick ratio", "quick ratio needs inventory, which is not retrieved"),
             ("revenue_trend", "Falling revenue", f"fall = medium, fall of more than {_pct(-REVENUE_DROP_HIGH)} = high"),
             ("net_margin_trend", "Falling net margin", ""), ("operating_margin_trend", "Falling operating margin", ""),
             ("free_cash_flow", "Negative or falling free cash flow", f"negative = medium (high if also negative the year before), or down more than {_pct(FCF_DROP_MEDIUM)}"),
             ("rising_debt", "Rising debt", f"total debt up {_pct(DEBT_RISE_MEDIUM)} = medium, {_pct(DEBT_RISE_HIGH)} = high"),
             ("distress_model", "Financial distress model", f"probability at or above the model's alert threshold = high, from {DISTRESS_PROB_MEDIUM:.0%} = medium")]
    if m is None or not m.years:
        return [_not_checked(i, n, t, "no financial statements were retrieved") for i, n, t in names]

    yrs, latest, prev = m.years, m.years[-1], _prev(m.years)
    per = f"FY {latest.period_end[:4]}"
    financial = is_financial_company(m.sector, m.industry)
    out: list[RiskCheck] = []

    def na(id_, name, thr):
        return _check(id_, name, "not_applicable", thr, f"Does not apply to {m.sector or 'financial'} companies: {NOT_APPLICABLE_FOR_FINANCIALS[id_]}.")

    # --- debt to equity
    thr = names[0][2]
    if financial:
        out.append(na("debt_to_equity", names[0][1], thr))
    elif latest.debt_to_equity is None:
        out.append(_not_checked("debt_to_equity", names[0][1], thr, "debt or shareholders' equity is missing (or equity is not positive)"))
    else:
        v = latest.debt_to_equity
        sev = "high" if v > DE_HIGH else "medium" if v > DE_MEDIUM else None
        out.append(_graded("debt_to_equity", names[0][1], v, f"{v:.2f}", sev, thr,
                           f"Debt is {v:.2f} times shareholders' equity, so a larger share of the business is funded by borrowing.",
                           f"Debt is {v:.2f} times equity, within the threshold.", per))
    # --- interest coverage
    thr = names[1][2]
    if financial:
        out.append(na("interest_coverage", names[1][1], thr))
    elif latest.interest_coverage is None:
        out.append(_not_checked("interest_coverage", names[1][1], thr, "operating profit or interest expense is missing"))
    else:
        v = latest.interest_coverage
        sev = "high" if v < COVERAGE_HIGH else "medium" if v < COVERAGE_MEDIUM else None
        out.append(_graded("interest_coverage", names[1][1], v, f"{v:.1f}x", sev, thr,
                           f"Operating profit covers interest only {v:.1f} times, leaving little room if profits fall.",
                           f"Operating profit covers interest {v:.1f} times.", per))
    # --- current ratio
    thr = names[2][2]
    if financial:
        out.append(na("current_ratio", names[2][1], thr))
    elif latest.current_ratio is None:
        out.append(_not_checked("current_ratio", names[2][1], thr, "current assets or current liabilities are missing"))
    else:
        v = latest.current_ratio
        sev = "high" if v < CURRENT_RATIO_HIGH else "medium" if v < CURRENT_RATIO_MEDIUM else None
        out.append(_graded("current_ratio", names[2][1], v, f"{v:.2f}", sev, thr,
                           f"Short-term assets are only {v:.2f} times short-term liabilities, which can strain paying bills on time.",
                           f"Short-term assets are {v:.2f} times short-term liabilities.", per))
    out.append(_not_checked("quick_ratio", names[3][1], names[3][2], "inventory is not part of the retrieved data, so a quick ratio would be a guess"))
    # --- revenue
    thr = names[4][2]
    g = latest.revenue_growth
    if g is None:
        out.append(_not_checked("revenue_trend", names[4][1], thr, "revenue for two consecutive years is needed"))
    else:
        sev = "high" if g < REVENUE_DROP_HIGH else "medium" if g < REVENUE_DROP_MEDIUM else None
        pp = prev.period_end[:4] if prev else "previous year"
        out.append(_graded("revenue_trend", names[4][1], g, _pct(g), sev, thr,
                           f"Revenue fell {_pct(-g)} compared with the year before.", f"Revenue grew {_pct(g)} year on year.",
                           f"FY {pp} -> FY {latest.period_end[:4]}"))
    # --- margins
    out.append(_margin_check("net_margin_trend", names[5][1], yrs, "net_margin"))
    out.append(_margin_check("operating_margin_trend", names[6][1], yrs, "operating_margin"))
    # --- free cash flow
    thr = names[7][2]
    if financial:
        out.append(na("free_cash_flow", names[7][1], thr))
    elif latest.free_cash_flow is None:
        out.append(_not_checked("free_cash_flow", names[7][1], thr, "operating cash flow or capital expenditure is missing"))
    else:
        v, pv = latest.free_cash_flow, prev.free_cash_flow if prev else None
        if v < 0:
            sev = "high" if (pv is not None and pv < 0) else "medium"
            msg = "Free cash flow was negative" + (" for the second year running" if sev == "high" else "") + ": the business spent more than it generated."
        elif pv is not None and pv > 0 and (pv - v) / pv > FCF_DROP_MEDIUM:
            sev, msg = "medium", f"Free cash flow fell {_pct((pv - v) / pv)} from the year before."
        else:
            sev, msg = None, "Free cash flow is positive and not falling sharply."
        out.append(_graded("free_cash_flow", names[7][1], v, f"{v:,.0f} {m.currency or ''}".strip(), sev, thr, msg, msg, per))
    # --- rising debt
    thr = names[8][2]
    if financial:
        out.append(na("rising_debt", names[8][1], thr))
    elif latest.total_debt is None or prev is None or not prev.total_debt:
        out.append(_not_checked("rising_debt", names[8][1], thr, "total debt for two consecutive years is needed"))
    else:
        rise = latest.total_debt / prev.total_debt - 1
        sev = "high" if rise >= DEBT_RISE_HIGH else "medium" if rise >= DEBT_RISE_MEDIUM else None
        out.append(_graded("rising_debt", names[8][1], rise, _pct(rise), sev, thr,
                           f"Total debt rose {_pct(rise)} year on year.", f"Total debt changed {_pct(rise)} year on year.",
                           f"FY {prev.period_end[:4]} -> FY {latest.period_end[:4]}"))
    # --- stability model
    thr = names[9][2]
    sm = m.stability_model
    if sm is None or not sm.available or sm.risk_probability is None:
        out.append(_not_checked("distress_model", names[9][1], thr, (sm.reason if sm and sm.reason else "the stability model could not run on these statements")))
    else:
        p, alert = sm.risk_probability, sm.threshold or 0.6
        sev = "high" if p >= alert else "medium" if p >= DISTRESS_PROB_MEDIUM else None
        acc = f" (model test accuracy {sm.model.test_accuracy:.0%}, but it is weaker at spotting the rare distressed companies)" if sm.model else ""
        out.append(_graded("distress_model", names[9][1], p, f"{p:.0%} distress probability", sev,
                           f"{thr}; alert threshold {alert:.0%}",
                           f"The trained stability model gives {p:.0%} probability of financial distress{acc}.",
                           f"The trained stability model gives {p:.0%} probability of financial distress, below its alert level{acc}.", per))
    return out


def not_applicable_summary(checks: list[RiskCheck]) -> list[str]:
    return [f"{c.name}: {c.explanation}" for c in checks if c.status == "not_applicable"]
