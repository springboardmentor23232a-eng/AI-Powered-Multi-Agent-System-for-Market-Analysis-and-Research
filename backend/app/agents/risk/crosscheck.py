"""Reading the other agents' results: their stance, the risks they reveal,
where they disagree, and what information is missing or out of date.

The PDF's example: "If the technical analysis looks positive but the
fundamental analysis identifies declining profitability, the Risk Agent
highlights the disagreement rather than ignoring it." That is `find_conflicts`.
"""

from app.models.enums import AgentStatus
from app.schemas.agents import (
    AgentConflict,
    AgentSummary,
    FundamentalAnalysis,
    NewsAnalysis,
    RiskFactor,
    TechnicalAnalysis,
)

# General, well-known risks per Yahoo sector (shown as interpretation, not as facts about the company).
SECTOR_RISKS = {
    "Energy": "Earnings follow oil and gas prices and government pricing and tax decisions.",
    "Financial Services": "Exposed to the interest-rate cycle, loan defaults and regulator decisions.",
    "Technology": "Fast-changing products, dependence on a few large clients and high valuations that react strongly to growth surprises.",
    "Healthcare": "Drug approvals, price controls and patent expiries can change earnings quickly.",
    "Consumer Cyclical": "Demand falls when household budgets are squeezed.",
    "Consumer Defensive": "Stable demand, but raw-material inflation squeezes margins.",
    "Basic Materials": "Earnings follow commodity cycles and global demand.",
    "Industrials": "Orders follow the economic and investment cycle.",
    "Utilities": "Returns are set by regulators and are sensitive to interest rates.",
    "Real Estate": "Sensitive to interest rates, borrowing costs and property cycles.",
    "Communication Services": "Heavy investment needs, regulation and price competition.",
}


def stance_of(fundamental: FundamentalAnalysis | None, technical: TechnicalAnalysis | None,
              news: NewsAnalysis | None) -> list[AgentSummary]:
    rows = []
    if fundamental is not None:
        stance = {"strong": "bullish", "weak": "bearish", "mixed": "neutral"}.get(fundamental.overall, "unavailable")
        rows.append(AgentSummary(agent="fundamental_analysis", status=fundamental.status,
                                 stance=stance if fundamental.status == AgentStatus.SUCCESS else "unavailable",
                                 verdict=f"Fundamentals: {fundamental.overall.replace('_', ' ')}"))
    if technical is not None:
        stance = {"upward": "bullish", "downward": "bearish", "mixed": "neutral"}.get(technical.verdict, "unavailable")
        rows.append(AgentSummary(agent="technical_analysis", status=technical.status,
                                 stance=stance if technical.status == AgentStatus.SUCCESS else "unavailable",
                                 verdict=f"Technical trend: {technical.verdict.replace('_', ' ')}"))
    if news is not None:
        stance = {"positive": "bullish", "negative": "bearish", "neutral": "neutral"}.get(news.overall_sentiment, "unavailable")
        rows.append(AgentSummary(agent="news_sentiment", status=news.status,
                                 stance=stance if news.status == AgentStatus.SUCCESS else "unavailable",
                                 verdict=f"News tone: {news.overall_sentiment.replace('_', ' ')}"))
    return rows


def _metric(fundamental: FundamentalAnalysis | None, key: str):
    if fundamental is None:
        return None
    return next((m for m in fundamental.metrics if m.key == key), None)


def _weak_profitability(fundamental: FundamentalAnalysis | None) -> list[str]:
    """Evidence that profits are shrinking or thin."""
    evidence = []
    for key, text in (("net_income_growth", "net income growth"), ("revenue_growth", "revenue growth")):
        m = _metric(fundamental, key)
        if m and m.value is not None and m.value < 0:
            evidence.append(f"{text} was {m.value:.1%} in FY{m.fiscal_year}")
    for key in ("net_margin", "operating_margin", "roe"):
        m = _metric(fundamental, key)
        if m and m.assessment == "weak" and m.value is not None:
            evidence.append(f"{m.label.lower()} is weak at {m.value:.1%}")
    return evidence


def find_conflicts(fundamental, technical, news) -> list[AgentConflict]:
    conflicts = []
    stances = {row.agent: row.stance for row in stance_of(fundamental, technical, news)}
    names = {"fundamental_analysis": "fundamental", "technical_analysis": "technical", "news_sentiment": "news"}

    # 1. The PDF's case: price trend up while profits are falling.
    if technical is not None and technical.verdict == "upward":
        evidence = _weak_profitability(fundamental)
        if evidence:
            conflicts.append(AgentConflict(
                agents=["technical_analysis", "fundamental_analysis"],
                description="The price trend is upward, but the fundamentals show weakening profitability. "
                            "The share price may be running ahead of the business.",
                evidence=evidence + [f"technical verdict: upward ({technical.period.value})"],
            ))
    if technical is not None and technical.verdict == "downward" and stances.get("fundamental_analysis") == "bullish":
        conflicts.append(AgentConflict(
            agents=["technical_analysis", "fundamental_analysis"],
            description="The fundamentals look strong, but the price trend is downward. The market may be "
                        "pricing in something the annual figures do not show yet.",
            evidence=[f"fundamental verdict: {fundamental.overall}", f"technical verdict: downward ({technical.period.value})"],
        ))

    # 2. Any other pair pointing in opposite directions.
    for a, b in (("news_sentiment", "technical_analysis"), ("news_sentiment", "fundamental_analysis")):
        sa, sb = stances.get(a), stances.get(b)
        if {sa, sb} == {"bullish", "bearish"}:
            conflicts.append(AgentConflict(
                agents=[a, b],
                description=f"The {names[a]} view is {sa} while the {names[b]} view is {sb}.",
                evidence=[row.verdict for row in stance_of(fundamental, technical, news) if row.agent in (a, b)],
            ))

    # 3. Disagreement inside the news itself.
    if news is not None and news.conflicts:
        conflicts.append(AgentConflict(
            agents=["news_sentiment"],
            description=f"News coverage disagrees on {len(news.conflicts)} topic(s).",
            evidence=[f"{c.topic}: '{c.positive_title}' vs '{c.negative_title}'" for c in news.conflicts[:3]],
        ))
    return conflicts


def financial_risks(fundamental: FundamentalAnalysis | None, sector: str | None) -> list[RiskFactor]:
    risks = []
    if fundamental is None or fundamental.status != AgentStatus.SUCCESS:
        return risks
    is_bank = sector == "Financial Services"

    def add(severity, title, detail):
        risks.append(RiskFactor(category="financial", severity=severity, title=title, detail=detail,
                                source_agent="fundamental_analysis"))

    de = _metric(fundamental, "debt_to_equity")
    if de and de.value is not None and not is_bank and de.value > 1.5:
        add("high" if de.value > 2.5 else "medium", "High debt",
            f"Debt is {de.value:.2f}x equity; interest and refinancing costs weigh on profits when rates rise.")
    ic = _metric(fundamental, "interest_coverage")
    if ic and ic.value is not None and ic.value < 2:
        add("high" if ic.value < 1 else "medium", "Thin interest cover",
            f"Operating profit covers interest only {ic.value:.1f}x.")
    cr = _metric(fundamental, "current_ratio")
    if cr and cr.value is not None and cr.value < 1:
        add("medium", "Tight short-term liquidity", f"Current ratio is {cr.value:.2f}: short-term bills exceed short-term assets.")
    nm = _metric(fundamental, "net_margin")
    if nm and nm.value is not None and nm.value < 0:
        add("high", "Loss-making", f"Net margin is {nm.value:.1%}: the company lost money in the last fiscal year.")
    fcf = _metric(fundamental, "fcf_margin")
    if fcf and fcf.value is not None and fcf.value < 0 and not is_bank:
        add("medium", "Negative free cash flow", f"Free cash flow was {fcf.value:.1%} of revenue: the business used more cash than it made.")
    rg = _metric(fundamental, "revenue_growth")
    if rg and rg.value is not None and rg.value < 0:
        add("medium", "Shrinking revenue", f"Revenue fell {abs(rg.value):.1%} in FY{rg.fiscal_year}.")
    pe = _metric(fundamental, "pe")
    if pe and pe.value is not None and pe.value > 40:
        add("medium", "High valuation", f"P/E of {pe.value:.1f}: a high price for current earnings leaves little room for disappointment.")
    for issue in fundamental.data_issues:
        if issue.code == "negative_equity":
            add("high", "Negative equity", issue.message)
    if sector in SECTOR_RISKS:
        risks.append(RiskFactor(category="sector", severity="low", title=f"Sector: {sector}",
                                detail=SECTOR_RISKS[sector], source_agent="fundamental_analysis"))
    return risks


def news_risks(news: NewsAnalysis | None) -> list[RiskFactor]:
    risks = []
    if news is None or news.status != AgentStatus.SUCCESS:
        return risks
    if news.overall_sentiment == "negative":
        risks.append(RiskFactor(category="news", severity="medium", title="Negative news flow",
                                detail=f"Recent coverage reads negative (score {news.average_score:+.2f}).",
                                source_agent="news_sentiment"))
    for event in news.events:
        if event.category == "legal_regulatory" and event.sentiment == "negative":
            risks.append(RiskFactor(category="news", severity="high" if not event.uncertain else "medium",
                                    title="Legal or regulatory issue in the news",
                                    detail=f"{event.date}: {event.title}", source_agent="news_sentiment"))
            break
    unconfirmed = [a for a in news.articles if a.uncertain]
    if unconfirmed:
        risks.append(RiskFactor(category="news", severity="low", title="Unconfirmed reports",
                                detail=f"{len(unconfirmed)} stor{'y is' if len(unconfirmed) == 1 else 'ies are'} based on unconfirmed information.",
                                source_agent="news_sentiment"))
    return risks


IMPORTANT_DATA_CODES = {
    "outdated_statements", "short_history", "short_for_sma200", "stale_news", "few_articles", "currency_mismatch",
    "no_official_source", "news_unavailable", "filings_unavailable", "price_unavailable", "single_year",
}


def missing_information(fundamental, technical, news) -> list[RiskFactor]:
    """Unavailable agents and the data warnings that limit how far the analysis can be trusted."""
    risks = []
    for name, result in (("fundamental_analysis", fundamental), ("technical_analysis", technical),
                         ("news_sentiment", news)):
        if result is None:
            risks.append(RiskFactor(category="data", severity="medium",
                                    title=f"{name.replace('_', ' ').capitalize()} missing",
                                    detail="This analysis did not produce a result for this run, so its risks are not covered.",
                                    source_agent=name))
            continue
        if result.status != AgentStatus.SUCCESS:
            risks.append(RiskFactor(category="data", severity="medium", title=f"{name.replace('_', ' ').capitalize()} unavailable",
                                    detail=result.summary, source_agent=name))
            continue
        for issue in result.data_issues:
            if issue.code in IMPORTANT_DATA_CODES:
                risks.append(RiskFactor(category="data", severity="low" if issue.severity == "info" else "medium",
                                        title=issue.code.replace("_", " ").capitalize(), detail=issue.message,
                                        source_agent=name))
    return risks
