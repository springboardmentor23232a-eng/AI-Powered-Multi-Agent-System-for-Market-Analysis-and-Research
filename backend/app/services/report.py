"""Report Generation Agent. Deterministic assembly: only verified claims are printed, and every line is
tagged FACT / CALC / AI so a reader can tell data, computation and interpretation apart."""
import re
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from zoneinfo import ZoneInfo

from app.schemas.agents import AgentResult, AgentStatus
from app.schemas.claims import ClaimType, VerifiedClaim

TAG = {ClaimType.FACT: "FACT", ClaimType.CALCULATED: "CALC", ClaimType.INTERPRETATION: "AI"}
PCT_FUNCS = {"growth_rate", "cagr", "margin", "roe", "historical_volatility", "max_drawdown", "total_return"}
SECTIONS = [("fundamental", "Fundamental Analysis"), ("technical", "Technical Analysis"),
            ("news", "News and Sentiment"), ("risk", "Risk Assessment")]
OVERVIEW_FIELDS = (
    ("company_name", "Company name"),
    ("sector", "Sector"),
    ("industry", "Industry"),
    ("market_cap", "Market capitalisation"),
    ("currency", "Currency"),
)
IST = ZoneInfo("Asia/Kolkata")


def format_calc(function: str, result) -> str:
    if isinstance(result, dict):
        if function == "condition_check":
            status = result.get("status", "unavailable")
            cross = result.get("crossover_date")
            return f"{status} (crossover {cross})" if cross else str(status)
        if function == "peer_rank" and "rank" in result and "total" in result:
            return f"Rank {result['rank']} of {result['total']}"
        return ", ".join(
            f"{k} {v:,.3f}" if isinstance(v, float) else f"{k} {v}"
            for k, v in result.items() if v is not None
        )
    if result is None:
        return "n/a"
    return f"{result * 100:.2f}%" if function in PCT_FUNCS else f"{result:,.2f}"


def evidence_score(claims: list[VerifiedClaim], blocked: int | None = None) -> dict:
    total = len(claims)
    ok = sum(c.verified for c in claims)
    return {"total": total, "verified": ok, "blocked": total - ok,
            "percent": round(100 * ok / total, 1) if total else 0.0}


def _line(c: VerifiedClaim) -> str:
    text = c.text
    if c.type == ClaimType.CALCULATED:
        function = c.evidence.function
        if function == "peer_median":
            function = {"net_margin": "margin"}.get(c.evidence.inputs.get("metric"),
                                                    c.evidence.inputs.get("metric", function))
        text = f"{c.text}: **{format_calc(function, c.evidence.result)}**"
    elif c.type == ClaimType.FACT and c.text.startswith("Market capitalisation: "):
        raw_value = c.text.removeprefix("Market capitalisation: ")
        try:
            value = Decimal(raw_value)
        except InvalidOperation:
            pass
        else:
            if value.is_finite():
                text = f"Market capitalisation: {_format_indian_number(value)}"
    return f"- {text} `[{TAG[c.type]} · {c.claim_id}]`"


def _format_indian_number(value: Decimal) -> str:
    sign = "-" if value < 0 else ""
    integer, _, fraction = format(abs(value), "f").partition(".")
    if len(integer) > 3:
        groups = [integer[-3:]]
        integer = integer[:-3]
        while integer:
            groups.append(integer[-2:])
            integer = integer[:-2]
        integer = ",".join(reversed(groups))
    return f"{sign}{integer}{'.' + fraction if fraction else ''}"


def _source_as_of(source) -> str:
    if source.source_type == "price":
        matches = re.findall(r"last_close=(\d{4}-\d{2}-\d{2}):", source.content_excerpt or "")
        if matches:
            return matches[-1]
    if source.published_at:
        return source.published_at.strftime("%Y-%m-%d")
    fiscal_years = re.findall(r"\bFY(\d{4})\b", source.content_excerpt or "")
    return f"FY{max(fiscal_years)}" if fiscal_years else "-"


def _retrieved_ist(source) -> str:
    retrieved_at = source.retrieved_at
    if retrieved_at.tzinfo is None:
        retrieved_at = retrieved_at.replace(tzinfo=timezone.utc)
    return retrieved_at.astimezone(IST).strftime("%Y-%m-%d %H:%M IST")


def build_report(*, ticker: str, market: str, period: str, as_of, generated_at: datetime,
                 results: dict[str, AgentResult], claims: list[VerifiedClaim], contradictions: list,
                 sources: list, company_name: str | None = None) -> dict:
    verified = [c for c in claims if c.verified]
    score = evidence_score(claims)
    signals = {n: r.data.get("signal") for n, r in results.items() if r.status == AgentStatus.success and "signal" in r.data}
    limitations: list[str] = []
    for n, r in results.items():
        limitations += [f"[{n}] {l}" for l in r.limitations]
        if r.status != AgentStatus.success:
            limitations.append(f"[{n}] section unavailable" + (f": {r.error}" if r.error else ""))
    if score["blocked"]:
        limitations.append(f"{score['blocked']} claim(s) failed verification and were excluded from this report")

    sig_text = ", ".join(f"{n} {s}" for n, s in signals.items()) or "no signals available"
    summary = (f"Signals: {sig_text}. {len(contradictions)} contradiction(s) between agents. "
               f"{score['verified']} of {score['total']} claims verified.")

    title = f"{company_name} ({ticker})" if company_name else ticker
    md = [f"# Research Report: {title}", "",
          f"Market: {market} · Period: {period} · Generated: {generated_at:%Y-%m-%d %H:%M} UTC"
          + (f" · **Replay as of {as_of}**" if as_of else ""), "",
          f"**Evidence score: {score['verified']}/{score['total']} claims verified ({score['percent']}%)**", "",
          "Legend: `FACT` = sourced data · `CALC` = reproducible computation · `AI` = interpretation built on verified claims.",
          "", "## Summary", "", summary, ""]
    price_source = next((source for source in sources if source.source_type == "price"), None)
    if price_source:
        session_date = _source_as_of(price_source)
        if session_date != "-":
            md[2] += f" · Price data as of last completed session ({session_date})"
            md.insert(3, f"Price data retrieved at {_retrieved_ist(price_source)}.")
            md.insert(4, "")

    fundamental = results.get("fundamental")
    overview_ids = (fundamental.data.get("company_overview_claim_ids", {}) if fundamental else {})
    unavailable = set(fundamental.data.get("company_overview_unavailable", [])) if fundamental else set()
    verified_by_id = {c.claim_id: c for c in verified}
    md += ["## Company Overview", ""]
    for key, label in OVERVIEW_FIELDS:
        claim_id = overview_ids.get(key)
        claim = verified_by_id.get(claim_id)
        if claim:
            md.append(_line(claim))
        else:
            reason = "unavailable"
            if claim_id and key not in unavailable:
                reason = "unavailable (source claim could not be verified)"
                limitations.append(f"[fundamental] {label} claim failed verification and was excluded")
            md.append(f"- {label}: {reason}")
    md.append("")

    for name, heading in SECTIONS:
        r = results.get(name)
        md += [f"## {heading}", ""]
        if r is None or r.status != AgentStatus.success:
            reason = (r.error or "; ".join(r.limitations)) if r else "not run"
            md += [f"> **Unavailable.** {reason}", ""]
            continue
        excluded = set(overview_ids.values()) if name == "fundamental" else set()
        mine = [c for c in verified if c.agent == name and c.claim_id not in excluded]
        for ctype in (ClaimType.FACT, ClaimType.CALCULATED, ClaimType.INTERPRETATION):
            md += [_line(c) for c in mine if c.type == ctype]
        if name == "news":
            md += ["", "| Date | Sentiment | Event | Headline |", "|---|---|---|---|"]
            for i in r.data.get("items", []):
                d = (i.get("published_at") or "")[:10] or "undated"
                md.append(f"| {d} | {i['sentiment']} | {i['event_type']} | [{i['title']}]({i['url']}) |")
        if name == "technical":
            md += ["", "Conditions: " + ("; ".join(r.data.get("conditions", [])) or "none")]
        md.append("")

    md += ["## Conflicting Findings", ""]
    md += [f"- **{c.severity.upper()}**: {c.description}" for c in contradictions] or ["No contradictions detected."]
    md += ["", "## Data Limitations and Uncertainty", ""]
    md += [f"- {l}" for l in limitations] or ["None recorded."]
    md += ["", "## Sources", "", "| Type | Source | As of | Retrieved (IST) | Hash |", "|---|---|---|---|---|"]
    for s in sources:
        title_s = f"[{s.title}]({s.source_url})" if s.source_url else s.title
        md.append(f"| {s.source_type} | {title_s} | {_source_as_of(s)} | "
                  f"{_retrieved_ist(s)} | `{s.content_hash[:10]}` |")
    md += ["", "---", "_This report is generated from public data for research purposes. It is not investment advice. "
           "Technical indicators describe historical conditions and are not predictions._", ""]
    return {"content": "\n".join(md), "summary": summary, "limitations": "\n".join(limitations), "score": score}
