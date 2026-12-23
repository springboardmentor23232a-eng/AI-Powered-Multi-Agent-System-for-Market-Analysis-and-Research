"""Report Generation Agent (Module 8): turns the agents' results into one report.

Nothing is calculated here. The builder picks what matters from each result,
labels it (fact, calculated or interpretation), attaches numbered sources and
lists the gaps. A missing analysis becomes a section that says so.
"""

from datetime import UTC, datetime

from app.agents.fundamental.agent import pct, short_number, times
from app.agents.report.summary import write_summary
from app.models.enums import AgentStatus
from app.schemas.agents import FundamentalAnalysis, NewsAnalysis, RiskAnalysis, TechnicalAnalysis
from app.schemas.market import CompanyProfile, DataSource
from app.schemas.report import (
    PriceChart,
    ReportClaim,
    ReportQuality,
    ReportSection,
    ReportSource,
    ReportTable,
    ResearchReportDocument,
)
from app.schemas.research import AgentKey, AgentRun, ResolvedRequest
from app.services.llm import LanguageModel

DISCLAIMER = (
    "This report was produced automatically for research and education. It describes past data, is not investment "
    "advice and does not predict prices."
)
TITLES = {
    "overview": "Company overview",
    "fundamental": "Fundamental analysis",
    "technical": "Technical analysis",
    "news": "News and sentiment",
    "risk": "Risk assessment",
    "conflicts": "Conflicting findings",
}
MAX_STORIES = 10


class Sources:
    """Numbers sources in the order they are first used; the same source keeps its number."""

    def __init__(self):
        self.items: list[ReportSource] = []
        self._ids: dict[tuple, int] = {}

    def add(self, kind, title, url, retrieved_at, published_at=None) -> int:
        key = (title, url)
        if key not in self._ids:
            self._ids[key] = len(self.items) + 1
            self.items.append(ReportSource(id=self._ids[key], kind=kind, title=title, url=url,
                                           published_at=published_at, retrieved_at=retrieved_at))
        return self._ids[key]

    def add_data(self, sources: list[DataSource]) -> list[int]:
        ids = [self.add("market_data", s.provider + (f": {s.note}" if s.note else ""), s.url, s.retrieved_at) for s in sources]
        return sorted(set(ids))


def _number(value: float | None, unit: str) -> str:
    if value is None:
        return "n/a"
    return pct(value) if unit == "percent" else times(value) if unit == "times" else f"{value:,.2f}"


def _claims(findings, kinds, ids, categories=None) -> list[ReportClaim]:
    # "Growth looks favourable" already names its topic; other texts get it in front.
    return [ReportClaim(text=f.text if f.category == "Trend" or f.text.startswith(f.category) else f"{f.category}: {f.text}", kind=f.kind, signal=f.signal, sources=ids)
            for f in findings if f.kind in kinds and (categories is None or f.category in categories)]


# ---------- sections ----------


def _overview(request: ResolvedRequest, profile: CompanyProfile | None, technical: TechnicalAnalysis | None, src: Sources) -> ReportSection:
    claims, tables = [], []
    if profile:
        ids = src.add_data([profile.source])
        rows = [["Company", profile.name], ["Ticker", f"{request.ticker} ({request.market})"], ["Sector", profile.sector],
                ["Industry", profile.industry], ["Country", profile.country],
                ["Employees", f"{profile.employees:,}" if profile.employees else None],
                ["Market value", f"{short_number(profile.market_cap)} {profile.currency}" if profile.market_cap else None],
                ["Website", profile.website]]
        tables.append(ReportTable(title="Profile", kind="fact", columns=["Item", "Value"],
                                  rows=[[k, str(v)] for k, v in rows if v], sources=ids))
        if profile.description:
            text = profile.description
            if len(text) > 500:
                text = text[:500].rsplit(" ", 1)[0] + " ..."
            claims.append(ReportClaim(text=text, kind="fact", sources=ids))
    if technical and technical.price is not None:
        claims.append(ReportClaim(
            text=f"The last closing price was {technical.price:,.2f} {technical.currency} on {technical.as_of}.",
            kind="fact", sources=src.add_data(technical.sources)))
    return ReportSection(key="overview", title=TITLES["overview"], status="complete" if claims or tables else "unavailable",
                         claims=claims, tables=tables)


def _fundamental(result: FundamentalAnalysis, src: Sources) -> ReportSection:
    ids = src.add_data(result.sources)
    tables = [
        ReportTable(title="Key ratios", kind="calculated", columns=["Measure", "Value", "Assessment", "Year", "Provider's figure"],
                    rows=[[m.label, _number(m.value, m.unit), m.assessment or "-", f"FY{m.fiscal_year}" if m.fiscal_year else "-",
                           "-" if m.provider_value is None else _number(m.provider_value, m.unit)] for m in result.metrics],
                    sources=ids),
        ReportTable(title=f"Reported figures by year ({result.currency})", kind="fact",
                    columns=["Year", "Revenue", "Operating income", "Net income"],
                    rows=[[f"FY{h.fiscal_year}", short_number(h.revenue), short_number(h.operating_income), short_number(h.net_income)]
                          for h in result.history], sources=ids),
    ]
    if result.peers.rows:
        tables.append(ReportTable(
            title=f"Peers: {result.peers.group} (provider's trailing figures)", kind="fact",
            columns=["Company", "P/E", "P/B", "ROE", "Net margin", "Debt / equity"],
            rows=[[p.ticker + (" (this stock)" if p.is_target else ""), times(p.pe), times(p.pb), pct(p.roe), pct(p.net_margin),
                   times(p.debt_to_equity)] for p in result.peers.rows], sources=ids))
    claims = [ReportClaim(text=f"Overall the fundamentals are rated {result.overall.replace('_', ' ')}.", kind="interpretation", sources=ids)]
    return ReportSection(key="fundamental", title=TITLES["fundamental"], status="complete",
                         claims=claims + _claims(result.findings, {"interpretation"}, ids), tables=tables)


def _technical(result: TechnicalAnalysis, src: Sources) -> ReportSection:
    ids = src.add_data(result.sources)
    verdict = {"upward": "an upward trend", "downward": "a downward trend", "mixed": "mixed signals"}.get(result.verdict, "too little data for a trend")
    claims = [ReportClaim(text=f"The technical conditions show {verdict}.", kind="interpretation", sources=ids)]
    claims += _claims(result.findings, {"calculated"}, ids)
    tables = [
        ReportTable(title=f"Indicators on {result.as_of}", kind="calculated", columns=["Indicator", "Value", "Meaning"],
                    rows=[[i.label, "n/a" if i.value is None else pct(i.value) if i.key == "volatility20" else f"{i.value:,.2f}", i.description]
                          for i in result.indicators], sources=ids),
        ReportTable(title="Conditions that are met", kind="interpretation", columns=["Condition", "Signal", "Values"],
                    rows=[[c.name, c.signal, c.detail] for c in result.conditions if c.triggered], sources=ids),
    ]
    return ReportSection(key="technical", title=TITLES["technical"], status="complete", claims=claims, tables=tables)


def _news(result: NewsAnalysis, src: Sources) -> ReportSection:
    feed = src.add_data(result.sources)
    claims = _claims(result.findings, {"calculated"}, feed)
    rows, used = [], []
    for a in result.articles[:MAX_STORIES]:
        source = src.add("filing" if a.kind == "official" else "news", a.title, a.url, result.generated_at, a.published_at)
        used.append(source)
        label = "official filing" if a.kind == "official" else a.sentiment
        rows.append([str(a.published_at.date()), f"{a.title} [{source}]" + (" (unconfirmed)" if a.uncertain else ""), a.publisher, label])
    if rows:
        shown = f"Latest {len(rows)} of {len(result.articles)} stories and filings" if len(result.articles) > len(rows) else "Stories and filings"
        tables = [ReportTable(title=f"{shown} (tone is an interpretation)", kind="fact", columns=["Date", "Headline", "Publisher", "Tone"],
                              rows=rows, sources=used)]
    else:
        tables = []
    return ReportSection(key="news", title=TITLES["news"], status="complete", claims=claims, tables=tables)


def _risk(result: RiskAnalysis, others: dict[str, list[int]], src: Sources) -> ReportSection:
    ids = src.add_data(result.sources)
    # A risk found by another agent cites that agent's sources; the score uses all of them.
    everything = sorted({i for used in others.values() for i in used} | set(ids))
    claims = [ReportClaim(text=f"The risk score is {result.risk_score} of 100 ({result.risk_level}).", kind="calculated", sources=everything)]
    signal = {"high": "negative", "medium": "negative", "low": "neutral"}
    claims += [ReportClaim(text=f"{f.title} ({f.severity}): {f.detail}", kind="interpretation", signal=signal[f.severity],
                           sources=others.get(f.source_agent, ids))
               for f in result.risk_factors if f.category != "data"]
    unit = {"percent": pct, "ratio": lambda v: "n/a" if v is None else f"{v:.2f}"}
    tables = [
        ReportTable(title="Risk measures", kind="calculated", columns=["Measure", "Value", "Meaning"],
                    rows=[[m.label, unit.get(m.unit, unit["ratio"])(m.value), m.explanation] for m in result.metrics], sources=ids),
        ReportTable(title="How the risk score is built", kind="calculated", columns=["Part", "Value", "Points", "Weight"],
                    rows=[[c.label, c.shown_value, str(c.score), f"{c.weight:.0%}"] for c in result.components], sources=everything),
        ReportTable(title=f"Scenarios from {result.price:,.2f} {result.currency}", kind="calculated", columns=["Scenario", "Price", "Change", "Meaning"],
                    rows=[[s.label, f"{s.price:,.2f}", f"{s.change:+.1%}", s.explanation] for s in result.scenarios], sources=ids),
    ]
    return ReportSection(key="risk", title=TITLES["risk"], status="complete", claims=claims, tables=tables)


def _conflicts(risk: RiskAnalysis | None) -> ReportSection:
    if risk is None:
        return ReportSection(key="conflicts", title=TITLES["conflicts"], status="unavailable")
    claims = [ReportClaim(text=f"{c.description} Evidence: {'; '.join(c.evidence)}.", kind="interpretation", signal="negative")
              for c in risk.conflicts]
    if not claims:
        claims = [ReportClaim(text="The available analyses do not contradict each other.", kind="interpretation")]
    return ReportSection(key="conflicts", title=TITLES["conflicts"], status="complete", claims=claims)


# ---------- the report ----------


def _key_findings(name: str, request: ResolvedRequest, results: dict, gaps: list[str]) -> list[str]:
    """The sentences the summary is made of, most important first."""
    lines = []
    fundamental, technical, news, risk = (results.get(k) for k in ("fundamental", "technical", "news", "risk"))
    if technical:
        lines.append(f"{name} closed at {technical.price:,.2f} {technical.currency} on {technical.as_of}, a change of "
                     f"{technical.period_return:+.1%} over {request.period}.")
    if fundamental:
        by_key = {m.key: m.value for m in fundamental.metrics}
        lines.append(f"The fundamentals are rated {fundamental.overall.replace('_', ' ')}: revenue growth {pct(by_key.get('revenue_growth'))}, "
                     f"net margin {pct(by_key.get('net_margin'))}, return on equity {pct(by_key.get('roe'))}.")
    if technical:
        trend = {"upward": "point upward", "downward": "point downward", "mixed": "are mixed"}.get(technical.verdict, "are too few to judge")
        lines.append(f"The technical signals {trend}.")
    if news:
        lines.append(f"Recent news reads {news.overall_sentiment.replace('_', ' ')} ({news.counts['positive']} positive, "
                     f"{news.counts['negative']} negative of {news.articles_used} stories).")
    if risk:
        lines.append(f"The risk score is {risk.risk_score} of 100 ({risk.risk_level}).")
        lines += [f"Disagreement: {c.description}" for c in risk.conflicts[:2]]
    if gaps:
        lines.append("Missing in this report: " + "; ".join(gaps) + ".")
    return lines


def build_report(
    request: ResolvedRequest,
    results: dict[AgentKey, object],
    runs: dict[AgentKey, AgentRun],
    profile: CompanyProfile | None,
    model: LanguageModel | None = None,
) -> ResearchReportDocument:
    good = {k: r for k, r in results.items() if r is not None and r.status == AgentStatus.SUCCESS}
    src = Sources()
    sections = [_overview(request, profile, good.get("technical"), src)]
    for key, build in (("fundamental", _fundamental), ("technical", _technical), ("news", _news), ("risk", None)):
        if key == "risk" and key in good:
            others = {r.agent: src.add_data(r.sources) for k, r in good.items() if k != "risk"}
            sections.append(_risk(good[key], others, src))
        elif key in good:
            sections.append(build(good[key], src))
        else:
            run = runs.get(key)
            reason = (run.error or run.summary) if run else "This analysis was not requested."
            sections.append(ReportSection(key=key, title=TITLES[key], status="unavailable",
                                          claims=[ReportClaim(text=reason or "No result.", kind="fact")]))
    sections.append(_conflicts(good.get("risk")))

    missing = [TITLES[s.key].lower() for s in sections if s.status == "unavailable" and s.key != "conflicts"]
    warnings = [i.message for r in good.values() for i in r.data_issues if i.severity != "info"]
    gaps = [f"{TITLES[s.key]}: {s.claims[0].text}" for s in sections if s.status == "unavailable" and s.claims] + warnings
    limitations = list(dict.fromkeys(text for r in good.values() for text in r.limitations))

    fundamental, technical = good.get("fundamental"), good.get("technical")
    name = (profile.name if profile else None) or request.company_name or request.ticker
    # What a reader must be able to check: facts and calculations, but not the notes on missing sections.
    statements = [x for s in sections if s.status == "complete" for x in [*s.claims, *s.tables] if x.kind != "interpretation"]
    cited = sum(bool(x.sources) for x in statements)
    return ResearchReportDocument(
        title=f"{name} ({request.ticker}, {request.market}): research report",
        company_name=name, ticker=request.ticker, market=request.market, period=request.period,
        currency=technical.currency if technical else fundamental.currency if fundamental else None,
        generated_at=datetime.now(UTC),
        summary=write_summary(_key_findings(name, request, good, missing), model),
        sections=sections,
        chart=None if technical is None else PriceChart(dates=technical.chart.dates, close=technical.chart.close,
                                                       sma50=technical.chart.sma50, sma200=technical.chart.sma200),
        gaps=list(dict.fromkeys(gaps)), limitations=limitations, sources=src.items,
        quality=ReportQuality(sections_required=len(sections), sections_complete=sum(s.status == "complete" for s in sections),
                              statements_to_cite=len(statements), statements_cited=cited,
                              citation_coverage=round(cited / len(statements), 4) if statements else 0.0),
        disclaimer=DISCLAIMER,
    )
