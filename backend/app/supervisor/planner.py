"""Feature 2: plan the research steps from what the Supervisor understood, and route the request to the agents it needs.

Routing (market_data and report are always part of the plan):
- full analysis (no focus)      technical, fundamental, news and risk are all requested.
- focus technical / fundamental / news   market_data -> that analysis -> report.
- several focus areas           the union of them.
- focus risk                    risk is requested; technical, fundamental and news run as SUPPORTING steps, because the risk analysis
                                evaluates the combined findings of the other agents (Module 6) and would be hollow without them.
- comparison ("vs", "versus", "compare X with Y", two or more companies)
                                market data for each company (at most four), then one "comparison" step that builds the side-by-side
                                table. The single-company analyses are not run separately: the comparison measures every company itself.
                                With a risk focus it also runs the risk agent for each company.
A step that is not needed is kept in the plan with role "not_needed" and the reason, but it is never run.
A step the data source cannot provide (the offline dataset has no financials or news) is planned as unavailable up front.
"""

from app.market_data.base import MarketDataProvider
from app.supervisor.types import ANALYSES, MAX_COMPANIES, ParsedRequest, PeerRef, PlanStep, ResearchPlan

# step -> (agent that gets the task, display label, depends_on)
STEPS: dict[str, tuple[str, str, list[str]]] = {
    "market_data": ("market_data", "Market data", []),
    "technical": ("technical_analysis", "Technical analysis", ["market_data"]),
    "fundamental": ("fundamental_analysis", "Fundamental analysis", ["market_data"]),
    "news": ("news_analysis", "News & sentiment", []),
    "risk": ("risk_analysis", "Risk analysis", ["market_data", "technical", "fundamental", "news"]),
    "comparison": ("comparison_agent", "Comparison", ["market_data"]),
    "report": ("report_agent", "Report generation agent", ["market_data", "technical", "fundamental", "news", "risk"]),
}
WHY = {
    "market_data": "Prices are needed by every other step, so this is always required.",
    "technical": "Indicators and the trend model are calculated from the price history.",
    "fundamental": "Ratios, peer comparison and the stability model are calculated from the financial statements.",
    "news": "Recent headlines and press releases are read independently of the other steps.",
    "risk": "Volatility, drawdown and scenarios come from prices; conflicts and data quality are checked across the other agents' findings.",
    "comparison": "Puts the companies side by side on the same measures, using each company's own data.",
    "report": "The report combines whatever the steps above produced, and says what is missing.",
}
NO_DATA = {
    "fundamental": "unavailable for this data source: it has no financial statements",
    "news": "unavailable for this data source: it has no news",
}
SUPPORTING = ("technical", "fundamental", "news")  # what the risk analysis reads


def companies_of(parsed: ParsedRequest) -> list[PeerRef]:
    """The subject first, then the other companies named in the request (at most MAX_COMPANIES in all, no repeats)."""
    out = [PeerRef(ticker=parsed.ticker or "", name=parsed.company_name)]
    for p in parsed.peers:
        if p.ticker and all(p.ticker != o.ticker for o in out):
            out.append(p)
    return out[:MAX_COMPANIES]


def is_comparison(parsed: ParsedRequest) -> bool:
    return bool(parsed.comparison) and len(companies_of(parsed)) >= 2


def scope_label(parsed: ParsedRequest) -> str:
    """The chip shown on the report and the research page."""
    focus = [a for a in ANALYSES if a in parsed.focus]
    if is_comparison(parsed):
        label = "Comparison: " + " vs ".join(c.ticker for c in companies_of(parsed))
        return label + (f" (focus: {', '.join(focus)})" if focus and not parsed.full_analysis else "")
    return "Full analysis" if parsed.full_analysis or not focus else "Focus: " + ", ".join(focus)


def route(parsed: ParsedRequest) -> dict[str, tuple[str, str]]:
    """step -> (role, reason) for the analyses of a single-company request."""
    focus = [a for a in ANALYSES if a in parsed.focus]
    out: dict[str, tuple[str, str]] = {}
    if parsed.full_analysis or not focus:
        for a in ANALYSES:
            out[a] = ("requested", WHY[a] + " Part of the full analysis.")
        return out
    for a in ANALYSES:
        if a in focus:
            out[a] = ("requested", WHY[a] + f" Requested: you asked to focus on {a}.")
        elif "risk" in focus and a in SUPPORTING:
            out[a] = ("supporting", WHY[a] + " Supporting: the risk analysis evaluates the combined findings of the other agents, so it runs but is not the focus.")
        else:
            out[a] = ("not_needed", "Not needed for this request: " + (f"you asked to focus on {', '.join(focus)}." if len(focus) else "it was not requested."))
    return out


def build_plan(parsed: ParsedRequest, provider: MarketDataProvider) -> ResearchPlan:
    has = {"fundamental": getattr(provider, "has_financials", True), "news": getattr(provider, "has_news", True)}
    focus = [a for a in ANALYSES if a in parsed.focus]
    companies = companies_of(parsed)
    comparing = is_comparison(parsed)
    specs: list[tuple[str, str, str, list[str], str, str, str | None]] = []  # step, agent, label, depends, role, reason, subject

    def add(step: str, role: str, reason: str, label: str | None = None, depends: list[str] | None = None, subject: str | None = None):
        agent, lab, deps = STEPS["market_data" if step.startswith("market_data:") else step]
        specs.append((step, agent, label or lab, deps if depends is None else depends, role, reason, subject))

    if comparing:
        for i, c in enumerate(companies):
            tag = c.name or c.ticker
            if i == 0:
                add("market_data", "always", WHY["market_data"] + f" Fetched for {tag}, the first company.", label=f"Market data - {c.ticker}", subject=c.ticker)
            else:
                add(f"market_data:{c.ticker}", "always", f"Prices for {tag}, one of the companies compared.", label=f"Market data - {c.ticker}", depends=[], subject=c.ticker)
        inside = "Not needed as a separate step: the comparison measures this for every company itself."
        for a in ANALYSES:
            if a == "risk" and "risk" in focus:
                add(a, "not_needed", "Not needed as a separate step: with a risk focus the comparison step runs the risk agent for each company.")
            else:
                add(a, "not_needed", inside)
        mk = [s[0] for s in specs if s[0].startswith("market_data")]
        reason = WHY["comparison"] + (f" Risk measures lead the table because you asked to focus on risk." if "risk" in focus
                                       else f" The table leads with {', '.join(focus)} measures." if focus else "")
        add("comparison", "requested", reason, depends=mk)
        add("report", "always", WHY["report"], depends=mk + ["comparison"])
    else:
        add("market_data", "always", WHY["market_data"])
        for a, (role, reason) in route(parsed).items():
            add(a, role, reason)
        add("report", "always", WHY["report"])

    steps: list[PlanStep] = []
    for step, agent, label, depends, role, reason, subject in specs:
        needed = role != "not_needed"
        availability = "planned"
        if step in NO_DATA and not has[step] and needed:
            availability, reason = "unavailable", f"Planned as {NO_DATA[step]}."
        steps.append(PlanStep(step=step, agent=agent, label=label, depends_on=list(depends), required=needed, role=role, needed=needed,
                              subject=subject, availability=availability, reason=reason))

    source = getattr(provider, "name", "") or ""
    if comparing:
        note = (f"Comparison of {len(companies)} companies ({', '.join(c.ticker for c in companies)}): market data for each, then one comparison step. "
                "The single-company analyses are not run separately.")
        mode = "comparison"
    elif parsed.full_analysis or not focus:
        note, mode = "Full analysis: every analysis is requested.", "full"
    else:
        sup = [s.label for s in steps if s.role == "supporting"]
        off = [s.label for s in steps if s.role == "not_needed"]
        note = f"Focus on {', '.join(focus)}: only the agents that request needs are run."
        if sup:
            note += f" Supporting (the risk analysis reads their findings): {', '.join(sup)}."
        if off:
            note += f" Not needed: {', '.join(off)}."
        mode = "focus"
    return ResearchPlan(steps=steps, data_source=source, note=note, mode=mode, scope=scope_label(parsed),
                        companies=companies if comparing else companies[:1], focus=focus)
