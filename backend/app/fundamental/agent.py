"""The Fundamental Analysis Agent.

Takes a company's reported statements, works out ratios, compares the company with
peers and with its own history, and explains the result in plain language. The
explanation comes from fixed rules over the calculated figures. It describes reported
numbers and does not recommend buying or selling.
"""
from statistics import median

from .checks import find_issues, fy
from .metrics import STATEMENTS, build_series, cagr, summary, valuation

DISCLAIMER = ("This analysis describes reported figures and simple ratios. It is not investment advice. "
              "Thresholds such as 'high' or 'low' are fixed rules of thumb and are not adjusted for the company's sector.")
SYMBOL = {"INR": "₹", "USD": "$"}
CURRENCY_OF = {"NSE": "INR", "BSE": "INR", "NASDAQ": "USD", "NYSE": "USD"}
PEER_METRICS = [  # key, label, kind
    ("revenue_growth", "Revenue growth", "pct"), ("net_margin", "Net margin", "pct"), ("roe", "Return on equity", "pct"),
    ("debt_to_equity", "Debt to equity", "ratio"), ("pe", "P/E", "mult"), ("pb", "P/B", "mult"),
]


class NoStatements(Exception):
    pass


def pct(v):
    return f"{v * 100:.1f}%"


def _fmt(v, kind):
    return pct(v) if kind == "pct" else f"{v:.2f}" if kind == "ratio" else f"{v:.1f}"


def _money(v, cur):
    if v is None:
        return "n/a"
    sym = SYMBOL.get(cur, cur + " ")
    for size, suffix in ((1e12, "T"), (1e9, "B"), (1e6, "M"), (1e3, "K")):
        if abs(v) >= size:
            return f"{'-' if v < 0 else ''}{sym}{abs(v) / size:.2f}{suffix}"
    return f"{'-' if v < 0 else ''}{sym}{abs(v):.2f}"


def _price(v, cur):
    """Share prices and per-share figures are shown in full, not abbreviated."""
    return "n/a" if v is None else f"{SYMBOL.get(cur, cur + ' ')}{v:,.2f}"


def _move(g):
    return "up" if g > 0.005 else "down" if g < -0.005 else "broadly flat,"


def _margin_band(m):
    return "a loss" if m < 0 else "thin" if m < 0.05 else "moderate" if m < 0.10 else "healthy" if m < 0.20 else "high"


def _leverage_band(d):
    return "low" if d < 0.5 else "moderate" if d <= 1.5 else "high"


def _coverage_band(c):
    return "weak" if c < 1.5 else "adequate" if c < 3 else "comfortable"


def analyze(fin, profile, market, price, price_date, peers=(), suggestions=()) -> dict:
    if not any((fin or {}).get(s) for s in STATEMENTS):
        raise NoStatements("No financial statements are available for this company.")
    cur = (profile or {}).get("currency") or CURRENCY_OF.get(market, "USD")
    years, s = build_series(fin)
    ly = years[-1]
    py = years[-2] if len(years) > 1 else None
    val = valuation(s, ly, price, profile)
    latest = summary(s, ly, val)
    m = lambda k, y=ly: s[k].get(y) if y else None  # noqa: E731
    money = lambda v: _money(v, cur)  # noqa: E731

    n_int = len(years) - 1
    growth = {"intervals": n_int, "revenue_cagr": cagr(s["revenue"][years[0]], s["revenue"][ly], n_int),
              "net_income_cagr": cagr(s["net_income"][years[0]], s["net_income"][ly], n_int)}

    # --- revenue and earnings
    rev_s = []
    if m("revenue") is None:
        rev_s.append("Revenue is not reported for the latest fiscal year.")
    else:
        t = f"Revenue for the fiscal year ending {fy(ly)} was {money(m('revenue'))}"
        g = m("revenue_growth")
        if g is not None:
            t += f", {_move(g)} {pct(abs(g))} from {money(m('revenue', py))} the year before" if abs(g) > 0.005 else f", broadly flat against {money(m('revenue', py))} the year before"
        rev_s.append(t + ".")
    if growth["revenue_cagr"] is not None and n_int >= 2:
        rev_s.append(f"Over the {len(years)} fiscal years available, revenue has grown at a compound annual rate of {pct(growth['revenue_cagr'])}.")
    ni = m("net_income")
    if ni is not None:
        eg = m("earnings_growth")
        t = f"Net income was {money(ni)}" if ni >= 0 else f"The company reported a net loss of {money(abs(ni))}"
        if eg is not None and ni > 0:
            t += f", {'up' if eg > 0.005 else 'down' if eg < -0.005 else 'broadly flat,'} {pct(abs(eg))} on the year before" if abs(eg) > 0.005 else ", broadly flat on the year before"
        rev_s.append(t + ".")
        rg = m("revenue_growth")
        if eg is not None and rg is not None:
            if eg > rg + 0.02:
                rev_s.append("Earnings grew faster than revenue, which points to improving profitability.")
            elif eg < rg - 0.02:
                rev_s.append("Earnings grew more slowly than revenue, so profitability came under some pressure.")

    # --- profitability
    prof_s = []
    nm, pnm = m("net_margin"), m("net_margin", py)
    if nm is not None:
        t = f"Net margin was {pct(nm)}, which is {_margin_band(nm)}"
        if pnm is not None and abs(nm - pnm) >= 0.005:
            t += f", {'up' if nm > pnm else 'down'} {abs(nm - pnm) * 100:.1f} percentage points from the year before"
        prof_s.append(t + ".")
    parts = [f"{lab} {pct(m(k))}" for k, lab in (("gross_margin", "gross margin"), ("operating_margin", "operating margin")) if m(k) is not None]
    if parts:
        prof_s.append("Other margins: " + " and ".join(parts) + ".")
    if m("roe") is not None:
        t = f"Return on equity was {pct(m('roe'))}"
        if m("roa") is not None:
            t += f" and return on assets was {pct(m('roa'))}"
        prof_s.append(t + ".")
    elif m("equity") is not None and m("equity") <= 0:
        prof_s.append("Return on equity is not meaningful because stockholders' equity is not positive.")

    # --- debt and stability
    debt_s = []
    de = m("debt_to_equity")
    if de is not None:
        debt_s.append(f"Total debt of {money(m('total_debt'))} against equity of {money(m('equity'))} gives a debt to equity ratio of {de:.2f}, which is {_leverage_band(de)}.")
    elif m("total_debt") is None:
        debt_s.append("Total debt is not reported for the latest fiscal year, so leverage could not be worked out.")
    nd = m("net_debt")
    if nd is not None:
        debt_s.append(f"The company holds net cash of {money(-nd)} after debt." if nd < 0 else f"Debt exceeds cash by {money(nd)}.")
    ic = m("interest_coverage")
    if ic is not None:
        debt_s.append(f"Operating income covers interest expense {ic:.1f} times, which is {_coverage_band(ic)}.")
    if m("current_ratio") is not None:
        debt_s.append(f"The current ratio is {m('current_ratio'):.2f}.")
    fcf = m("free_cash_flow")
    if fcf is not None:
        debt_s.append(f"Free cash flow was {money(fcf)}" + (", so operations funded investment without outside money." if fcf > 0 else ", so operations did not fully fund investment."))

    # --- valuation
    val_s = []
    basis = f"the latest fiscal year ({fy(ly)})" + (f" and the last close of {_price(price, cur)} on {fy(price_date)}" if price is not None and price_date else "")
    if val["pe"] is not None:
        val_s.append(f"Price to earnings is {val['pe']:.1f}, using earnings per share of {_price(val['eps'], cur)} from {basis}.")
    if val["pb"] is not None:
        val_s.append(f"Price to book is {val['pb']:.1f}, using an estimated book value of {_price(val['book_value_per_share'], cur)} per share.")
    val_s += val["notes"]
    if val["pe"] is not None or val["pb"] is not None:
        val_s.append("A valuation ratio says little on its own. Read it against peers and the company's own history.")

    # --- history
    hist_s = []
    if len(years) >= 2:
        r0, r1 = s["revenue"][years[0]], s["revenue"][ly]
        if r0 is not None and r1 is not None:
            hist_s.append(f"Revenue moved from {money(r0)} in the fiscal year ending {fy(years[0])} to {money(r1)} in the year ending {fy(ly)}.")
        for key, label in (("net_margin", "Net margin"), ("roe", "Return on equity")):
            vals = [v for v in s[key].values() if v is not None]
            if len(vals) >= 2:
                a, b = s[key][years[0]], s[key][ly]
                trend = "" if a is None or b is None else (" It has risen over the period." if b - a > 0.01 else " It has fallen over the period." if a - b > 0.01 else " It has been broadly stable.")
                hist_s.append(f"{label} ranged from {pct(min(vals))} to {pct(max(vals))} across the years.{trend}")
    else:
        hist_s.append("Only one fiscal year is available, so no historical comparison is possible.")

    # --- peers
    sector = (profile or {}).get("sector")
    rows, med, comp = list(peers), {}, []
    for key, label, kind in PEER_METRICS:
        vals = [p["metrics"][key] for p in rows if p["metrics"].get(key) is not None]
        if not vals:
            continue
        med[key] = median(vals)
        v = latest.get(key)
        if v is None:
            continue
        close = abs(v - med[key]) <= (0.005 if kind == "pct" else 0.05 * abs(med[key]))
        rel = "in line with" if close else "above" if v > med[key] else "below"
        comp.append({"metric": key, "label": label, "value": v, "median": med[key], "relation": rel,
                     "text": f"{label} of {_fmt(v, kind)} is {rel} the peer median of {_fmt(med[key], kind)}."})
    if rows:
        message = f"Compared with {len(rows)} peer{'s' if len(rows) != 1 else ''} in the {sector} sector that you have collected data for."
    elif not sector:
        message = "The sector is unknown, so peers cannot be identified."
    else:
        message = f"No peers yet. Collect data for other {sector} companies to compare against."
    peer_block = {"sector": sector, "message": message, "rows": rows, "median": med,
                  "comparison": comp, "suggestions": list(suggestions)}

    issues = find_issues(fin, years, s, profile)

    # --- headline signals
    signals = []
    rg, eg = m("revenue_growth"), m("earnings_growth")
    if rg is not None:
        tone = "positive" if rg > 0.05 and (eg is None or eg > 0) else "caution" if rg < 0 or (eg is not None and eg < -0.1) else "neutral"
        signals.append({"area": "Growth", "tone": tone, "text": f"Revenue {_move(rg).rstrip(',')} {pct(abs(rg))}" + (f" and net income {'up' if eg > 0 else 'down'} {pct(abs(eg))}" if eg is not None else "") + " in the latest year."})
    if nm is not None:
        roe = m("roe")
        tone = "positive" if nm >= 0.10 and (roe is None or roe >= 0.12) else "caution" if nm < 0.03 else "neutral"
        signals.append({"area": "Profitability", "tone": tone, "text": f"Net margin {pct(nm)}" + (f" and return on equity {pct(roe)}." if roe is not None else ".")})
    if de is not None or nd is not None:
        weak = (de is not None and de > 1.5) or (ic is not None and ic < 1.5)
        strong = ((de is not None and de < 0.5) or (nd is not None and nd < 0)) and (ic is None or ic >= 3)
        signals.append({"area": "Financial stability", "tone": "caution" if weak else "positive" if strong else "neutral",
                        "text": (f"Debt to equity {de:.2f}" if de is not None else "Debt to equity not available") + (f", interest cover {ic:.1f} times." if ic is not None else ".")})
    if val["pe"] is not None or val["pb"] is not None:
        bits = [f"P/E {val['pe']:.1f}" if val["pe"] is not None else None, f"P/B {val['pb']:.1f}" if val["pb"] is not None else None]
        signals.append({"area": "Valuation", "tone": "neutral", "text": ", ".join(b for b in bits if b) + "."})
    problems = [i for i in issues if i["kind"] != "note"]
    signals.append({"area": "Data quality", "tone": "caution" if problems else "positive",
                    "text": f"{len(problems)} missing or inconsistent figure{'s' if len(problems) != 1 else ''} found in the statements." if problems else "No missing or inconsistent figures found in the statements."})

    series_out = {k: v for k, v in s.items() if k not in ("cogs",)}
    return {
        "currency": cur, "years": years, "latest_year": ly, "price": price, "price_date": price_date,
        "series": series_out, "latest": latest, "growth": growth, "valuation": val,
        "sections": {"Revenue and earnings": rev_s, "Profitability": prof_s, "Debt and stability": debt_s,
                     "Valuation": val_s, "Historical comparison": hist_s},
        "signals": signals, "peers": peer_block, "data_issues": issues, "disclaimer": DISCLAIMER,
    }
