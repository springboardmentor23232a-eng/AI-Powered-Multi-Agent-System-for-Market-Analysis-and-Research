"""Feature 8 (Supervisor side): checks across the agents' outputs that the Risk agent cannot make.

The Risk agent finds disagreements between the analyses' conclusions (technical vs fundamental vs news). The Supervisor adds:
different price dates or currencies across agents, an agent that is unavailable while another agent's conclusion relies on it,
and validation gaps. Each item says it was found by the Supervisor.
"""

from typing import Any

LABEL = {"technical": "Technical analysis", "fundamental": "Fundamental analysis", "news": "News analysis", "risk": "Risk analysis",
         "market_data": "Market data", "report": "Report generation agent"}
FOUND_BY = "Supervisor"


def _c(kind: str, severity: str, summary: str, why: str) -> dict[str, str]:
    return {"kind": kind, "severity": severity, "summary": summary, "why_it_matters": why, "found_by": FOUND_BY}


def supervisor_conflicts(outputs: dict[str, dict | None], steps: dict[str, dict[str, Any]]) -> list[dict[str, str]]:
    """outputs: step -> dumped output (None if the step produced nothing). steps: step -> {status, validation, error}."""
    found: list[dict[str, str]] = []
    md, tech, fund, risk = (outputs.get(k) for k in ("market_data", "technical", "fundamental", "risk"))

    # different price dates across agents
    dates = {}
    if md:
        dates["Market data"] = (md.get("summary") or {}).get("last_date")
    if tech:
        dates["Technical analysis"] = (tech.get("analysis") or {}).get("analysis_end")
    if risk:
        dates["Risk analysis"] = risk.get("as_of")
    dates = {k: str(v)[:10] for k, v in dates.items() if v}
    if len(set(dates.values())) > 1:
        found.append(_c("price_date", "medium", "The agents used different last price dates: " + "; ".join(f"{k} {v}" for k, v in dates.items()) + ".",
                        "Indicators, volatility and drawdown were not all measured on the same day, so they may not line up."))

    # different currencies
    cur = {}
    if md:
        cur["Market data"] = md.get("currency")
    if tech:
        cur["Technical analysis"] = (tech.get("analysis") or {}).get("currency")
    if risk:
        cur["Risk analysis"] = risk.get("currency")
    cur = {k: v for k, v in cur.items() if v}
    if len(set(cur.values())) > 1:
        found.append(_c("currency", "high", "The agents report prices in different currencies: " + "; ".join(f"{k} {v}" for k, v in cur.items()) + ".",
                        "Price levels and returns cannot be compared across the findings until the currencies are reconciled."))
    if fund and md and (fund.get("metrics") or {}).get("currency") and md.get("currency") and fund["metrics"]["currency"] != md["currency"]:
        val = fund["metrics"].get("valuation") or {}
        if val.get("fx_rate"):
            found.append(_c("currency", "low", f"Financial statements are in {fund['metrics']['currency']} but the stock trades in {md['currency']}; "
                            f"EPS and book value per share were {(val.get('basis') or '').replace('Calculated - ', '')} for P/E and P/B.",
                            "P/E and P/B depend on the exchange rate used; ratios inside the statements (margins, debt-to-equity, growth) are unaffected."))
        else:
            found.append(_c("currency", "low", f"Financial statements are in {fund['metrics']['currency']} but the stock trades in {md['currency']}.",
                            "Per-share and valuation figures mix two currencies, so P/E and P/B are not shown; ratios (margins, debt-to-equity) are unaffected."))

    # an unavailable agent that another agent's conclusion depends on
    ran_risk = steps.get("risk", {}).get("status") in ("completed", "completed_with_gaps")
    for dep in ("technical", "fundamental", "news"):
        if steps.get(dep, {}).get("status") in ("unavailable", "failed") and ran_risk:
            found.append(_c("missing_dependency", "medium" if dep != "news" else "low",
                            f"{LABEL[dep]} is not available, but the risk analysis was produced without it.",
                            f"The risk level and the check for disagreements do not include the {dep} findings, so they are less complete."))

    # validation gaps
    for step, info in steps.items():
        v = info.get("validation") or {}
        if v.get("status") == "valid_with_gaps":
            details = "; ".join(i["detail"] for i in v["issues"][:3])
            found.append(_c("validation_gap", "low", f"{LABEL.get(step, step)} finished with gaps: {details}.",
                            "The result is usable, but the listed parts are missing or weaker than a complete result."))
    return found
