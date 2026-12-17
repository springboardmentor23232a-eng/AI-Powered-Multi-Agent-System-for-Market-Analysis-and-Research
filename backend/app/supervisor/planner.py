"""Feature 2: plan the research steps from what the Supervisor understood.

Order: market_data -> technical, fundamental, news -> risk -> report.
- market_data is always required: without prices nothing else can run (the task fails).
- technical needs prices; fundamental needs financial statements; news is independent of the others.
- risk needs the other analyses but runs with whatever turns out to be available.
- With a focus, the focus areas are required and the other analyses still run but are optional.
- A step the data source cannot provide (the offline dataset has no financials or news) is planned as unavailable up front.
"""

from app.market_data.base import MarketDataProvider
from app.supervisor.types import ANALYSES, ParsedRequest, PlanStep, ResearchPlan

# step -> (agent that gets the task, display label, depends_on)
STEPS: dict[str, tuple[str, str, list[str]]] = {
    "market_data": ("market_data", "Market data", []),
    "technical": ("technical_analysis", "Technical analysis", ["market_data"]),
    "fundamental": ("fundamental_analysis", "Fundamental analysis", ["market_data"]),
    "news": ("news_analysis", "News & sentiment", []),
    "risk": ("risk_analysis", "Risk analysis", ["market_data", "technical", "fundamental", "news"]),
    "report": ("report_builder", "Report", ["market_data", "technical", "fundamental", "news", "risk"]),
}
WHY = {
    "market_data": "Prices are needed by every other step, so this is always required.",
    "technical": "Indicators and the trend model are calculated from the price history.",
    "fundamental": "Ratios, peer comparison and the stability model are calculated from the financial statements.",
    "news": "Recent headlines and press releases are read independently of the other steps.",
    "risk": "Volatility, drawdown and scenarios come from prices; conflicts and data quality are checked across the other agents' findings.",
    "report": "The report combines whatever the steps above produced, and says what is missing.",
}
NO_DATA = {
    "fundamental": "unavailable for this data source: it has no financial statements",
    "news": "unavailable for this data source: it has no news",
}


def build_plan(parsed: ParsedRequest, provider: MarketDataProvider) -> ResearchPlan:
    has = {"fundamental": getattr(provider, "has_financials", True), "news": getattr(provider, "has_news", True)}
    focus = set(parsed.focus)
    steps: list[PlanStep] = []
    for step, (agent, label, depends) in STEPS.items():
        if step in ("market_data", "report"):
            required = True
            reason = WHY[step]
        elif parsed.full_analysis:
            required = True
            reason = WHY[step] + " Part of the full analysis."
        elif step in focus:
            required = True
            reason = WHY[step] + f" Required: you asked to focus on {step}."
        else:
            required = False
            extra = " Feeds the risk analysis." if step != "risk" else ""
            reason = WHY[step] + f" Optional: not in your focus, but it still runs.{extra}"
        availability = "planned"
        if step in NO_DATA and not has[step]:
            availability, reason = "unavailable", f"Planned as {NO_DATA[step]}."
        steps.append(PlanStep(step=step, agent=agent, label=label, depends_on=list(depends), required=required,
                              availability=availability, reason=reason))
    source = getattr(provider, "name", "") or ""
    note = ("Full analysis: every analysis is required." if parsed.full_analysis
            else "Focus on " + ", ".join(a for a in ANALYSES if a in focus) + ": those analyses are required, the others are optional.")
    return ResearchPlan(steps=steps, data_source=source, note=note)
