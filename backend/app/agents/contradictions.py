from app.schemas.agents import AgentResult, AgentStatus, ContradictionOut

OPPOSITE = {"bullish": "bearish", "bearish": "bullish"}


def _signal(r: AgentResult | None) -> str | None:
    return r.data.get("signal") if r and r.status == AgentStatus.success else None


def _claim_id(r: AgentResult | None, key: str) -> str | None:
    if not r or r.status != AgentStatus.success:
        return None
    return (r.data.get("claim_ids") or {}).get(key)


def detect_contradictions(upstream: dict[str, AgentResult]) -> list[ContradictionOut]:
    """Rule-based. The LLM may later explain these, but never decides them."""
    out: list[ContradictionOut] = []
    names = [n for n in ("fundamental", "technical", "news") if _signal(upstream.get(n))]
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            sa, sb = _signal(upstream[a]), _signal(upstream[b])
            if OPPOSITE.get(sa) == sb:
                dis_type = "temporal" if "technical" in (a, b) else "interpretive"
                out.append(ContradictionOut(
                    agent_a=a,
                    agent_b=b,
                    severity="high",
                    description=f"{a.capitalize()} analysis is {sa} while {b} analysis is {sb}",
                    disagreement_type=dis_type,
                    claim_a=f"{a} signal: {sa}",
                    claim_b=f"{b} signal: {sb}",
                    evidence_a=[c for c in [_claim_id(upstream[a], "summary")] if c],
                    evidence_b=[c for c in [_claim_id(upstream[b], "summary")] if c],
                    resolution_needed="Compare reporting period of latest financials against recent price/news window.",
                ))
    fund, tech, news = upstream.get("fundamental"), upstream.get("technical"), upstream.get("news")
    m = (fund.data.get("metrics") or {}) if fund and fund.status == AgentStatus.success else {}
    fy = fund.data.get("fiscal_year") if fund and fund.status == AgentStatus.success else None
    nm, nmp, g = m.get("net_margin"), m.get("net_margin_prev"), m.get("revenue_growth")
    if _signal(tech) == "bullish" and nm is not None and nmp is not None and nm < nmp:
        out.append(ContradictionOut(
            agent_a="technical",
            agent_b="fundamental",
            severity="medium",
            description="Price momentum is positive but net margin declined year over year",
            disagreement_type="temporal",
            claim_a="Technical trend is bullish",
            claim_b=f"FY{fy} net margin declined vs prior year" if fy else "Net margin declined year over year",
            evidence_a=[c for c in [_claim_id(tech, "sma50"), _claim_id(tech, "rsi14")] if c],
            evidence_b=[c for c in [_claim_id(fund, "net_margin")] if c],
            periods=f"Trailing technical window vs FY{fy}" if fy else None,
            resolution_needed="Verify whether recent price rally reflects newer developments not yet in annual filings.",
        ))
    if _signal(news) == "bullish" and g is not None and g < 0:
        out.append(ContradictionOut(
            agent_a="news",
            agent_b="fundamental",
            severity="medium",
            description="News flow is positive but revenue declined year over year",
            disagreement_type="interpretive",
            claim_a="Recent news sentiment is bullish",
            claim_b=f"FY{fy} revenue declined year over year" if fy else "Revenue declined year over year",
            evidence_a=[c.claim_id for c in news.claims if c.type.value == "FACT"][:2],
            evidence_b=[c for c in [_claim_id(fund, "revenue_growth")] if c],
            periods=f"Last 30d news vs FY{fy}" if fy else None,
            resolution_needed="Check whether positive headlines reflect forward-looking announcements vs trailing revenue.",
        ))
    health_signals = (fund.data.get("health_signals") or []) if fund and fund.status == AgentStatus.success else []
    if _signal(tech) == "bullish" and health_signals:
        first_hs = health_signals[0]
        out.append(ContradictionOut(
            agent_a="technical",
            agent_b="fundamental",
            severity="medium",
            description=f"Technical momentum is bullish despite financial health warning ({first_hs.get('category')})",
            disagreement_type="temporal",
            claim_a="Technical trend is bullish",
            claim_b=first_hs.get("description"),
            evidence_a=[c for c in [_claim_id(tech, "sma50")] if c],
            evidence_b=list(first_hs.get("supporting_claim_ids", [])),
            periods=f"Trailing technical window vs {first_hs.get('reporting_period')}",
            resolution_needed="Assess whether cash-flow or margin deterioration is temporary or persistent.",
        ))
    return out
