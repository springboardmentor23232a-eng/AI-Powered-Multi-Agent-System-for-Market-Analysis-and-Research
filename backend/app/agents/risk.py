"""Reads the other agents' outputs. Never fetches or invents data."""
from datetime import date

from .schemas import AgentResult, Finding, Request, num, pct

SECTOR_RISKS = {
    "Technology": "client spending cycles, currency movement and rapid technology change",
    "Financial Services": "credit quality, interest rates and regulation",
    "Energy": "commodity prices and environmental policy",
    "Healthcare": "drug approvals, pricing rules and litigation",
    "Consumer Cyclical": "demand slowdowns and input costs",
    "Consumer Defensive": "input costs and margin pressure",
    "Basic Materials": "commodity price cycles",
    "Industrials": "order-book cycles and project delays",
}


def age_days(iso: str) -> int:
    return (date.today() - date.fromisoformat(iso[:10])).days


def run(req: Request, results: dict[str, AgentResult]) -> AgentResult:
    f, t, n = (results.get(k) for k in ("fundamental", "technical", "news"))
    findings, risks, conflicts, gaps, data = [], [], [], [], {}

    def add(claim, ids, kind="calculated"):
        findings.append(Finding(claim=claim, kind=kind, source_ids=ids))

    if t and t.data:
        d = t.data
        vol, mdd, price = d["volatility"], d["max_drawdown"], d["price"]
        data.update(volatility=vol, max_drawdown=mdd)
        add(f"Maximum drawdown over {req.period}: {pct(mdd)}; annualised volatility {pct(vol)}.", ["P1"])
        if vol > 0.4:
            risks.append("High price volatility (above 40% a year)")
        if mdd < -0.3:
            risks.append("Fell more than 30% from a peak within the period")
        low, high = price * max(0, 1 - vol), price * (1 + vol)
        data["scenarios"] = {"downside": low, "current": price, "upside": high}
        add(f"Scenario illustration, not a forecast: a one-year move of one historical volatility would span "
            f"{num(low)} to {num(high)}.", ["P1"], "interpretation")
        if age_days(d["as_of"]) > 7:
            gaps.append(f"Latest price is {age_days(d['as_of'])} days old")
    if f and f.data.get("years"):
        y = f.data["years"][0]
        if (y["debt_to_equity"] or 0) > 2:
            risks.append(f"High leverage: debt to equity {num(y['debt_to_equity'])}")
        if y["current_ratio"] is not None and y["current_ratio"] < 1:
            risks.append(f"Current liabilities exceed current assets (ratio {num(y['current_ratio'])})")
        if (y["earnings_growth"] or 0) < 0:
            risks.append(f"Net income declined {pct(-y['earnings_growth'])} year on year")
        if y["net_margin"] is not None and y["net_margin"] < 0:
            risks.append("Company was loss-making in the latest year")
        if age_days(y["period"]) > 455:
            gaps.append("Latest annual statements are more than 15 months old")
        sector = f.data["profile"].get("sector")
        if sector in SECTOR_RISKS:
            add(f"General {sector} sector risks include {SECTOR_RISKS[sector]}.", [], "interpretation")
    for r in risks:
        add(f"Risk: {r}.", ["F1"] if any(w in r for w in ("leverage", "liabilities", "income", "loss")) else ["P1"])

    signals = {k: r.signal for k, r in results.items() if r.signal in ("positive", "negative")}
    pos, neg = [k for k, v in signals.items() if v == "positive"], [k for k, v in signals.items() if v == "negative"]
    if pos and neg:
        conflicts.append(f"{', '.join(pos)} analysis looks positive while {', '.join(neg)} analysis looks negative")
    if t and f and t.signal == "positive" and f.data.get("years") and (f.data["years"][0]["earnings_growth"] or 0) < 0:
        conflicts.append("Price trend is upward although profitability declined")
    if n:
        conflicts += [f"Headlines on {c['event']} disagree ({', '.join(c['source_ids'])})" for c in n.data.get("conflicts", [])]
        uncertain = [i["source_id"] for i in n.data.get("items", []) if i["uncertain"]]
        if uncertain:
            gaps.append(f"Unconfirmed or speculative headlines: {', '.join(uncertain)}")
    for c in conflicts:
        ids = sorted({s for r in results.values() for x in r.findings for s in x.source_ids})
        add(f"Conflict: {c}.", ids, "interpretation")
    for name in ("fundamental", "technical", "news"):
        r = results.get(name)
        if not r or r.status in ("failed", "unavailable"):
            gaps.append(f"{name.title()} analysis is unavailable")
    data.update(risks=risks, conflicts=conflicts, gaps=gaps)
    return AgentResult(agent="risk", status="partial" if gaps else "completed", signal="negative" if len(risks) >= 2 else "mixed",
                       data=data, findings=findings, limitations=gaps + ["Risk list is rule-based and not exhaustive"])
