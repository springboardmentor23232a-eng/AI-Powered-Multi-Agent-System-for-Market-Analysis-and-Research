"""Understanding the user's research request.

A request can be exact (ticker + market) or a sentence such as
"Analyse Infosys on NSE over 6 months, only risk and news". The sentence is
read with simple, visible rules, and every choice is written down in `notes`
so the user can see how the request was understood.
"""

import re

from app.models.enums import AnalysisPeriod, Market
from app.schemas.research import ALL_AGENTS, AgentKey, ResearchRequest, ResolvedRequest
from app.services.market_data import MarketDataService


class RequestNotUnderstoodError(Exception):
    """The request does not name a company we can find."""


PERIOD_WORDS = [
    (r"\b(?:5|five)[\s-]*(?:years?|yrs?|y)\b", AnalysisPeriod.FIVE_YEARS),
    (r"\b(?:2|two)[\s-]*(?:years?|yrs?|y)\b", AnalysisPeriod.TWO_YEARS),
    (r"\b(?:(?:1|one|a|last|past)[\s-]*(?:year|yr)|12[\s-]*months?|1y)\b", AnalysisPeriod.ONE_YEAR),
    (r"\b(?:(?:6|six)[\s-]*(?:months?|m)|half[\s-]*year)\b", AnalysisPeriod.SIX_MONTHS),
    (r"\b(?:(?:3|three)[\s-]*(?:months?|m)|(?:a|last|past|one)[\s-]*quarter)\b", AnalysisPeriod.THREE_MONTHS),
    (r"\b(?:(?:1|one|a|last|past)[\s-]*month|1m)\b", AnalysisPeriod.ONE_MONTH),
]
MARKET_WORDS = {"nse": Market.NSE, "bse": Market.BSE, "nyse": Market.NYSE, "nasdaq": Market.NASDAQ}
AGENT_WORDS: dict[AgentKey, str] = {
    "fundamental": r"\b(?:fundamentals?|financials?|valuation|ratios?|earnings)\b",
    "technical": r"\b(?:technicals?|trend|chart|indicators?|rsi|macd|momentum)\b",
    "news": r"\b(?:news|sentiment|headlines?)\b",
    "risk": r"\b(?:risks?|volatility|drawdown|beta)\b",
}
# Words that belong to the request, not to the company's name.
FILLER = re.compile(
    r"\b(?:please|can|could|you|i|we|want|need|to|me|us|give|show|run|do|make|a|an|the|full|complete|quick|"
    r"analy[sz]e|analysis|research|report|study|check|review|look|at|into|about|on|of|for|over|in|from|with|and|"
    r"only|just|focus|focusing|during|last|past|stock|stocks|share|shares|company|market|price|how|is|are|doing|"
    r"what|tell|this|that|these|its|today|now)\b",
    re.IGNORECASE,
)


def _parse_period(text: str) -> tuple[AnalysisPeriod | None, str]:
    for pattern, period in PERIOD_WORDS:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            return period, text[: match.start()] + " " + text[match.end():]
    return None, text


def _parse_market(text: str) -> tuple[Market | None, str]:
    match = re.search(r"\b(nse|bse|nyse|nasdaq)\b", text, re.IGNORECASE)
    if not match:
        return None, text
    return MARKET_WORDS[match.group(1).lower()], text[: match.start()] + " " + text[match.end():]


def _parse_agents(text: str) -> tuple[list[AgentKey] | None, str]:
    """Topics limit the agents only when the user says "only", "just" or "focus on"."""
    limited = re.search(r"\b(?:only|just|focus(?:ing)?)\b", text, re.IGNORECASE)
    chosen: list[AgentKey] = []
    for agent, pattern in AGENT_WORDS.items():
        if re.search(pattern, text, re.IGNORECASE):
            chosen.append(agent)
            text = re.sub(pattern, " ", text, flags=re.IGNORECASE)
    return (chosen if limited and chosen else None), text


def resolve_request(
    request: ResearchRequest,
    market_data: MarketDataService,
    default_market: Market,
    default_period: AnalysisPeriod,
) -> ResolvedRequest:
    notes: list[str] = []
    ticker, market, period, agents = request.ticker, request.market, request.period, request.agents
    company = None

    if not (ticker and market):
        text = request.query or ticker or ""
        found_period, text = _parse_period(text)
        found_market, text = _parse_market(text)
        found_agents, text = _parse_agents(text)
        period = period or found_period
        market = market or found_market
        agents = agents or found_agents
        name = " ".join(re.sub(r"[^\w\s.&-]", " ", FILLER.sub(" ", text)).split()).strip(" .-")
        if len(name) < 2:
            raise RequestNotUnderstoodError("No company name or ticker was found in the request")

        matches = market_data.search(name, market)
        if not matches:
            where = f" on {market}" if market else ""
            raise RequestNotUnderstoodError(f"No listed company matches '{name}'{where}")
        # Prefer an exact ticker, then the user's usual market, then the search order.
        best = min(
            enumerate(matches),
            key=lambda item: (item[1].ticker != name.upper(), item[1].market != (market or default_market), item[0]),
        )[1]
        ticker, market, company = best.ticker, best.market, best.name
        notes.append(f"'{name}' was matched to {company} ({ticker} on {market}).")

    if period is None:
        period = default_period
        notes.append(f"No period was given, so your default of {period} is used.")
    if agents is None:
        agents = list(ALL_AGENTS)
    else:
        agents = [a for a in ALL_AGENTS if a in agents]
        notes.append("Only these analyses were requested: " + ", ".join(agents) + ".")
    return ResolvedRequest(ticker=ticker, market=market, company_name=company, period=period, agents=agents, notes=notes)
