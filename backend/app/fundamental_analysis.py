"""Module 3 calculation engine (pure Python: no network, no database).

Input  : `tables`  {"income_annual": {"Total Revenue": {"2024-03-31": 123.0, ...}, ...}, "balance_quarterly": ..., ...}
         `info`    the Yahoo Finance quote/info dictionary (may be empty)
Output : a dict shaped like fundamental_schemas.FundamentalReport (without the retrieval metadata).

Rules: a value is either taken from the retrieved data or computed from it. Anything that cannot be
computed is returned as None together with the reason. Nothing is estimated or filled in.
The explanations are rule-based text built from the numbers; no AI model is involved.
"""
import math
from datetime import date
from typing import Any, Dict, List, Optional

ITEM_ALIASES = {
    "revenue": ["Total Revenue", "Operating Revenue", "Revenue"],
    "gross_profit": ["Gross Profit"],
    "operating_income": ["Operating Income", "EBIT"],
    "net_income": ["Net Income Common Stockholders", "Net Income"],
    "ebitda": ["EBITDA", "Normalized EBITDA"],
    "eps": ["Diluted EPS", "Basic EPS"],
    "interest_expense": ["Interest Expense", "Interest Expense Non Operating"],
    "total_assets": ["Total Assets"],
    "total_liabilities": ["Total Liabilities Net Minority Interest"],
    "total_equity": ["Stockholders Equity", "Common Stock Equity"],
    "total_equity_gross": ["Total Equity Gross Minority Interest"],
    "total_debt": ["Total Debt"],
    "cash": ["Cash And Cash Equivalents", "Cash Cash Equivalents And Short Term Investments"],
    "current_assets": ["Current Assets"],
    "current_liabilities": ["Current Liabilities"],
    "operating_cash_flow": ["Operating Cash Flow", "Cash Flow From Continuing Operating Activities"],
    "free_cash_flow": ["Free Cash Flow"],
}
GROUPS = {
    "income": ["revenue", "gross_profit", "operating_income", "net_income", "ebitda", "eps", "interest_expense"],
    "balance": ["total_assets", "total_liabilities", "total_equity", "total_equity_gross", "total_debt",
                "cash", "current_assets", "current_liabilities"],
    "cashflow": ["operating_cash_flow", "free_cash_flow"],
}
ALL_FIELDS = [f for fs in GROUPS.values() for f in fs]
CORE_FIELDS = ["revenue", "net_income", "operating_income", "total_assets", "total_equity", "total_debt",
               "operating_cash_flow"]
LABELS = {
    "revenue": "Revenue", "gross_profit": "Gross profit", "operating_income": "Operating income",
    "net_income": "Net income", "ebitda": "EBITDA", "eps": "EPS", "interest_expense": "Interest expense",
    "total_assets": "Total assets", "total_liabilities": "Total liabilities", "total_equity": "Shareholders' equity",
    "total_equity_gross": "Total equity", "total_debt": "Total debt", "cash": "Cash",
    "current_assets": "Current assets", "current_liabilities": "Current liabilities",
    "operating_cash_flow": "Operating cash flow", "free_cash_flow": "Free cash flow",
}
TABLE_KEYS = [f"{g}_{f}" for f in ("annual", "quarterly") for g in GROUPS]
DISCLAIMER = ("Figures come from Yahoo Finance statements. Explanations are rule-based descriptions of the "
              "reported numbers (no AI model) and are not investment advice.")


# ------------------------------------------------------------------ helpers
def clean(v) -> Optional[float]:
    try:
        if v is None:
            return None
        f = float(v)
        return None if math.isnan(f) or math.isinf(f) else f
    except (TypeError, ValueError):
        return None


def _div(a, b):
    a, b = clean(a), clean(b)
    if a is None or b is None or b == 0:
        return None
    return a / b


def _pct(a, b):
    r = _div(a, b)
    return None if r is None else r * 100


def _growth(cur, prev):
    """Percent change; only meaningful when the base is positive."""
    cur, prev = clean(cur), clean(prev)
    if cur is None or prev is None or prev <= 0:
        return None
    return (cur - prev) / prev * 100


def _first(table: Dict[str, Dict[str, Any]], aliases: List[str], d: str):
    for a in aliases:
        v = clean(table.get(a, {}).get(d))
        if v is not None:
            return v
    return None


def _days(a: str, b: str) -> int:
    return (date.fromisoformat(a) - date.fromisoformat(b)).days


def _find_prior(rows, i, target, tol):
    d = rows[i]["period_end"]
    for j in range(i - 1, -1, -1):
        gap = _days(d, rows[j]["period_end"])
        if abs(gap - target) <= tol:
            return rows[j]
        if gap > target + tol:
            break
    return None


def money(v, cur: Optional[str] = None) -> str:
    v = clean(v)
    if v is None:
        return "n/a"
    a = abs(v)
    for div, suf in ((1e12, "T"), (1e9, "B"), (1e6, "M"), (1e3, "K")):
        if a >= div:
            s = f"{v / div:.2f}{suf}"
            break
    else:
        s = f"{v:.2f}"
    return f"{s} {cur}" if cur else s


# ------------------------------------------------------------------ periods
def build_periods(tables: Dict[str, Dict], freq: str) -> List[Dict[str, Any]]:
    src = {g: tables.get(f"{g}_{freq}") or {} for g in GROUPS}
    dates = {d for t in src.values() for series in t.values() for d in series}
    rows = []
    for d in sorted(dates):
        row: Dict[str, Any] = {"period_end": d}
        for g, fields in GROUPS.items():
            for f in fields:
                row[f] = _first(src[g], ITEM_ALIASES[f], d)
        if all(row[f] is None for f in ALL_FIELDS):
            continue  # a column that exists but holds no data
        rows.append(row)
    for i, r in enumerate(rows):
        _add_ratios(r)
        _add_growth(rows, i, freq)
    return rows


def _add_ratios(r: Dict[str, Any]):
    eq = r["total_equity"]
    pos_eq = eq if eq is not None and eq > 0 else None
    r["gross_margin"] = _pct(r["gross_profit"], r["revenue"])
    r["operating_margin"] = _pct(r["operating_income"], r["revenue"])
    r["net_margin"] = _pct(r["net_income"], r["revenue"])
    r["roe"] = _pct(r["net_income"], pos_eq)
    r["roa"] = _pct(r["net_income"], r["total_assets"])
    r["debt_to_equity"] = _div(r["total_debt"], pos_eq)
    r["debt_to_assets"] = _div(r["total_debt"], r["total_assets"])
    r["current_ratio"] = _div(r["current_assets"], r["current_liabilities"])
    ie = r["interest_expense"]
    r["interest_coverage"] = _div(r["operating_income"], abs(ie)) if ie not in (None, 0) else None
    r["net_debt"] = (r["total_debt"] - r["cash"]) if r["total_debt"] is not None and r["cash"] is not None else None
    r["net_debt_to_ebitda"] = _div(r["net_debt"], r["ebitda"]) if (r["ebitda"] or 0) > 0 else None


def _add_growth(rows, i, freq):
    r = rows[i]
    yoy = _find_prior(rows, i, 365, 45 if freq == "annual" else 20)
    r["revenue_growth"] = _growth(r["revenue"], yoy["revenue"]) if yoy else None
    r["net_income_growth"] = _growth(r["net_income"], yoy["net_income"]) if yoy else None
    r["eps_growth"] = _growth(r["eps"], yoy["eps"]) if yoy else None
    qoq = _find_prior(rows, i, 91, 30) if freq == "quarterly" else None
    r["revenue_growth_qoq"] = _growth(r["revenue"], qoq["revenue"]) if qoq else None
    r["net_income_growth_qoq"] = _growth(r["net_income"], qoq["net_income"]) if qoq else None


# ------------------------------------------------------------------ ratios
KEY_RATIO_SPEC = [
    ("gross_margin", "Gross margin", "%", ["gross_profit", "revenue"]),
    ("operating_margin", "Operating margin", "%", ["operating_income", "revenue"]),
    ("net_margin", "Net margin", "%", ["net_income", "revenue"]),
    ("roe", "Return on equity (ROE)", "%", ["net_income", "total_equity"]),
    ("roa", "Return on assets (ROA)", "%", ["net_income", "total_assets"]),
    ("debt_to_equity", "Debt-to-equity", "x", ["total_debt", "total_equity"]),
    ("current_ratio", "Current ratio", "x", ["current_assets", "current_liabilities"]),
    ("interest_coverage", "Interest coverage", "x", ["operating_income", "interest_expense"]),
]


def _why(row, inputs):
    missing = [LABELS[f] for f in inputs if row[f] is None]
    if missing:
        return "Missing in the retrieved statements: " + ", ".join(missing) + "."
    return "Not meaningful for the reported values (zero or negative denominator)."


def key_ratios(latest: Optional[Dict[str, Any]]) -> List[Dict[str, Any]]:
    out = []
    for key, label, unit, inputs in KEY_RATIO_SPEC:
        if latest is None:
            out.append(dict(key=key, label=label, unit=unit, value=None, available=False,
                            method="Not computed", reason="No annual statements were retrieved."))
            continue
        v = latest.get(key)
        out.append(dict(key=key, label=label, unit=unit, value=v, available=v is not None,
                        method=f"Computed from the annual statements for the year ending {latest['period_end']}",
                        reason=None if v is not None else _why(latest, inputs)))
    return out


def valuation(latest, info: Dict[str, Any], fallback_price: Optional[Dict[str, Any]], issues: List[Dict]):
    """P/E, P/B, ROE. Computed whenever the inputs are consistent; otherwise Yahoo's reported value, labelled."""
    cur, fin = info.get("currency"), info.get("financialCurrency")
    currency_ok = not (cur and fin and cur != fin)
    if not currency_ok:
        issues.append(dict(severity="warning", area="Valuation",
                           message=f"Price currency ({cur}) differs from financial statement currency ({fin}). "
                                   "Ratios mixing price and statements were not computed; Yahoo-reported values are shown where available."))
    price = clean(info.get("currentPrice")) or clean(info.get("regularMarketPrice"))
    price_note = "latest Yahoo Finance quote"
    if price is None and fallback_price:
        price = clean(fallback_price.get("close"))
        price_note = f"last stored close ({fallback_price.get('date')})"
    out = []

    # P/E
    eps, rep_pe = clean(info.get("trailingEps")), clean(info.get("trailingPE"))
    pe, method, reason = None, "", None
    if price is not None and eps and eps > 0 and currency_ok:
        pe, method = price / eps, f"Computed: price ({price_note}) / trailing EPS"
    elif rep_pe is not None:
        pe, method = rep_pe, "Reported by Yahoo Finance"
    else:
        method = "Not available"
        reason = ("Trailing EPS is zero or negative, so P/E is not meaningful." if eps is not None and eps <= 0
                  else "Price or trailing EPS is not available.")
    if pe is not None and rep_pe and method.startswith("Computed") and abs(pe - rep_pe) / rep_pe > 0.25:
        issues.append(dict(severity="warning", area="Valuation",
                           message=f"Computed P/E ({pe:.1f}x) differs from Yahoo's reported P/E ({rep_pe:.1f}x) by more than 25%."))
    out.append(dict(key="pe", label="P/E (trailing)", unit="x", value=pe, available=pe is not None, method=method, reason=reason))

    # P/B
    bv, rep_pb = clean(info.get("bookValue")), clean(info.get("priceToBook"))
    pb, method, reason = None, "", None
    if price is not None and bv and bv > 0 and currency_ok:
        pb, method = price / bv, f"Computed: price ({price_note}) / book value per share"
    elif rep_pb is not None:
        pb, method = rep_pb, "Reported by Yahoo Finance"
    else:
        method = "Not available"
        reason = ("Book value per share is zero or negative, so P/B is not meaningful." if bv is not None and bv <= 0
                  else "Price or book value per share is not available.")
    out.append(dict(key="pb", label="P/B", unit="x", value=pb, available=pb is not None, method=method, reason=reason))

    # ROE
    comp = latest.get("roe") if latest else None
    rep = clean(info.get("returnOnEquity"))
    rep = rep * 100 if rep is not None else None
    if comp is not None:
        roe, method, reason = comp, f"Computed: net income / year-end equity ({latest['period_end']})", None
        if rep is not None and abs(comp - rep) > 10:
            issues.append(dict(severity="info", area="Valuation",
                               message=f"Computed ROE ({comp:.1f}%) and Yahoo's reported ROE ({rep:.1f}%) differ by more than 10 points; "
                                       "definitions differ (year-end vs average equity, annual vs trailing)."))
    elif rep is not None:
        roe, method, reason = rep, "Reported by Yahoo Finance", None
    else:
        roe, method = None, "Not available"
        reason = _why(latest, ["net_income", "total_equity"]) if latest else "No annual statements were retrieved."
    out.append(dict(key="roe", label="ROE", unit="%", value=roe, available=roe is not None, method=method, reason=reason))
    if price is None:
        issues.append(dict(severity="info", area="Valuation", message="No current price available, so price-based ratios could not be computed."))
    return out


# ------------------------------------------------------------------ data quality
def find_issues(annual, quarterly, tables, info, today: Optional[date] = None) -> List[Dict[str, str]]:
    today = today or date.today()
    issues: List[Dict[str, str]] = []
    add = lambda sev, area, msg: issues.append(dict(severity=sev, area=area, message=msg))

    names = {"income_annual": "Annual income statement", "balance_annual": "Annual balance sheet",
             "cashflow_annual": "Annual cash flow statement", "income_quarterly": "Quarterly income statement",
             "balance_quarterly": "Quarterly balance sheet", "cashflow_quarterly": "Quarterly cash flow statement"}
    for k, n in names.items():
        if not tables.get(k):
            add("warning" if k.endswith("annual") else "info", "Availability", f"{n} is not available from the data source for this company.")

    if 0 < len(annual) < 3:
        add("info", "History", f"Only {len(annual)} annual period(s) available, so trend and growth analysis is limited.")
    for r in annual[-4:]:
        miss = [LABELS[f] for f in CORE_FIELDS if r[f] is None]
        if miss:
            add("warning", "Missing data", f"Year ending {r['period_end']}: missing {', '.join(miss)}.")
    for r in quarterly[-2:]:
        miss = [LABELS[f] for f in CORE_FIELDS if r[f] is None]
        if miss:
            add("info", "Missing data", f"Quarter ending {r['period_end']}: missing {', '.join(miss)}.")

    if annual:
        age = (today - date.fromisoformat(annual[-1]["period_end"])).days
        if age > 540:
            add("warning", "Freshness", f"Latest annual statements are for the year ending {annual[-1]['period_end']} ({age} days old).")
    for a, b in zip(annual, annual[1:]):
        gap = _days(b["period_end"], a["period_end"])
        if not 300 <= gap <= 430:
            add("warning", "History", f"Irregular spacing between {a['period_end']} and {b['period_end']} ({gap} days); growth for that year is not computed.")

    for label, rows in (("Year", annual), ("Quarter", quarterly)):
        for r in rows:
            tag = f"{label} ending {r['period_end']}"
            ta, tl, te = r["total_assets"], r["total_liabilities"], r["total_equity_gross"]
            if None not in (ta, tl, te) and ta > 0 and abs(ta - (tl + te)) / ta > 0.01:
                add("error", "Consistency", f"{tag}: balance sheet does not balance (assets {money(ta)} vs liabilities + equity {money(tl + te)}).")
            if r["revenue"] is not None and r["revenue"] < 0:
                add("error", "Consistency", f"{tag}: revenue is negative.")
            if None not in (r["gross_profit"], r["revenue"]) and r["revenue"] > 0 and r["gross_profit"] > r["revenue"]:
                add("error", "Consistency", f"{tag}: gross profit exceeds revenue.")
            if None not in (r["net_income"], r["revenue"]) and r["revenue"] > 0 and r["net_income"] > r["revenue"]:
                add("warning", "Consistency", f"{tag}: net income exceeds revenue (check for one-off gains).")
            if r["total_equity"] is not None and r["total_equity"] <= 0:
                add("warning", "Consistency", f"{tag}: shareholders' equity is zero or negative; equity-based ratios are not meaningful.")

    if info.get("sector") == "Financial Services":
        add("info", "Interpretation", "For banks and insurers, debt, current ratio and interest coverage are not comparable to other sectors.")
    return issues


# ------------------------------------------------------------------ insights
def build_insights(annual, quarterly, ratios, val, info) -> List[Dict[str, str]]:
    cur = info.get("financialCurrency") or info.get("currency")
    out: List[Dict[str, str]] = []
    add = lambda cat, tone, txt: out.append(dict(category=cat, tone=tone, text=txt))
    if not annual:
        return out
    last = annual[-1]
    yr = f"the year ending {last['period_end']}"

    # revenue and earnings
    if last["revenue"] is not None:
        txt = f"Revenue was {money(last['revenue'], cur)} for {yr}"
        g = last["revenue_growth"]
        if g is not None:
            txt += f", {g:+.1f}% compared with the previous year"
        usable = [r for r in annual if r["revenue"] and r["revenue"] > 0]
        if len(usable) >= 3:
            years = _days(usable[-1]["period_end"], usable[0]["period_end"]) / 365.25
            if years >= 1.5:
                cagr = ((usable[-1]["revenue"] / usable[0]["revenue"]) ** (1 / years) - 1) * 100
                txt += f". Over {years:.1f} years, revenue grew at a compound annual rate of {cagr:.1f}%"
        add("Revenue", "neutral" if g is None else "positive" if g > 5 else "caution" if g < 0 else "neutral", txt + ".")
    else:
        add("Revenue", "neutral", "Revenue is not available in the retrieved statements.")
    if last["net_income"] is not None:
        ni = last["net_income"]
        txt = f"Net income was {money(ni, cur)} for {yr}"
        if last["net_income_growth"] is not None:
            txt += f" ({last['net_income_growth']:+.1f}% year over year)"
        elif ni < 0:
            txt += ", a net loss"
        add("Earnings", "caution" if ni < 0 else "positive" if (last["net_income_growth"] or 0) > 0 else "neutral", txt + ".")

    # profitability
    nm, om = last["net_margin"], last["operating_margin"]
    if nm is not None or om is not None:
        parts = []
        if om is not None:
            parts.append(f"operating margin {om:.1f}%")
        if nm is not None:
            parts.append(f"net margin {nm:.1f}%")
        txt = "Profitability: " + " and ".join(parts) + f" for {yr}"
        margins = [r["net_margin"] for r in annual if r["net_margin"] is not None]
        tone = "neutral"
        if len(margins) >= 2 and abs(margins[-1] - margins[0]) >= 1:
            up = margins[-1] > margins[0]
            txt += f". Net margin moved from {margins[0]:.1f}% to {margins[-1]:.1f}% across the available years ({'expanding' if up else 'contracting'})"
            tone = "positive" if up else "caution"
        if nm is not None and nm < 0:
            tone = "caution"
        add("Profitability", tone, txt + ".")

    # leverage and stability
    de, cr, ic = last["debt_to_equity"], last["current_ratio"], last["interest_coverage"]
    if de is not None:
        level, tone = ("low", "positive") if de < 0.5 else ("moderate", "neutral") if de <= 1.5 else ("high", "caution")
        txt = f"Debt-to-equity is {de:.2f}x ({level} on a general scale)"
        if last["net_debt"] is not None:
            txt += f"; net debt is {money(last['net_debt'], cur)}" + (" (cash exceeds debt)" if last["net_debt"] < 0 else "")
        add("Debt", tone, txt + ".")
    elif last["total_debt"] is None:
        add("Debt", "neutral", "Debt data is not available, so leverage could not be assessed.")
    if cr is not None:
        add("Liquidity", "positive" if cr >= 1.5 else "neutral" if cr >= 1 else "caution",
            f"Current ratio is {cr:.2f}x" + (" (current liabilities exceed current assets)" if cr < 1 else "") + ".")
    if ic is not None:
        add("Debt", "positive" if ic >= 3 else "caution" if ic < 1.5 else "neutral", f"Operating income covers interest expense {ic:.1f} times.")

    # cash flow
    ocf, ni = last["operating_cash_flow"], last["net_income"]
    if ocf is not None:
        txt = f"Operating cash flow was {money(ocf, cur)}"
        tone = "caution" if ocf < 0 else "neutral"
        if ni and ni > 0 and ocf > 0:
            txt += f", {ocf / ni:.1f}x net income"
            tone = "positive" if ocf >= ni else "neutral"
        if last["free_cash_flow"] is not None:
            txt += f"; free cash flow was {money(last['free_cash_flow'], cur)}"
        add("Cash flow", tone, txt + ".")

    # valuation (descriptive only: no cheap/expensive verdicts)
    bits = [f"{v['label']} {v['value']:.1f}{'%' if v['unit'] == '%' else 'x'} ({v['method'].split(':')[0].lower()})"
            for v in val if v["available"]]
    if bits:
        add("Valuation", "neutral", "Valuation and return metrics: " + "; ".join(bits) + ". These are shown without a buy/sell judgement.")
    return out


def completeness(annual) -> Optional[float]:
    rows = annual[-4:]
    if not rows:
        return None
    present = sum(1 for r in rows for f in CORE_FIELDS if r[f] is not None)
    return round(present / (len(rows) * len(CORE_FIELDS)) * 100, 1)


# ------------------------------------------------------------------ entry point
def analyse(tables: Dict[str, Dict], info: Dict[str, Any], fallback_price: Optional[Dict[str, Any]] = None,
            today: Optional[date] = None) -> Dict[str, Any]:
    annual = build_periods(tables, "annual")
    quarterly = build_periods(tables, "quarterly")
    latest = annual[-1] if annual else None
    issues = find_issues(annual, quarterly, tables, info, today)
    val = valuation(latest, info, fallback_price, issues)
    ratios = key_ratios(latest)
    return {
        "name": info.get("longName") or info.get("shortName"),
        "sector": info.get("sector"), "industry": info.get("industry"),
        "price_currency": info.get("currency"), "financial_currency": info.get("financialCurrency"),
        "availability": {k: bool(tables.get(k)) for k in TABLE_KEYS},
        "completeness_pct": completeness(annual),
        "annual": annual, "quarterly": quarterly,
        "key_ratios": ratios, "valuation": val,
        "insights": build_insights(annual, quarterly, ratios, val, info),
        "issues": issues, "disclaimer": DISCLAIMER,
    }
