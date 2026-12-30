"""Risk Analysis Agent (Module 6), built as a LangGraph state graph.

    gather_inputs -> volatility -> drawdown -> financial_risk -> sector_risk -> cross_agent_conflicts
        -> data_quality -> scenarios -> assess -> finalize
      |
      +-- (price history unavailable) --> END

It examines the risks in the research and how far the combined findings can be trusted. Everything is rule-based and
calculated from retrieved data (app.risk); there is no LLM. A missing earlier agent is recorded as a data issue, not a crash.
"""

import logging
from datetime import date
from typing import Literal, TypedDict

from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel

from app.fundamentals.analysis import FundamentalMetrics
from app.market_data.base import (BenchmarkHistory, MarketDataProvider, PriceHistory, ProviderError, SourceInfo,
                                  TickerNotFoundError)
from app.market_data.markets import AnalysisPeriod, Market
from app.market_data.validation import validate_price_history
from app.risk import assessment
from app.risk.conflicts import extract_signals, find_conflicts
from app.risk.data_quality import check_data_quality
from app.risk.drawdown import analyze_drawdown
from app.risk.financial_risk import check_financial_risks, is_financial_company, not_applicable_summary
from app.risk.scenarios import analyze_scenarios, build_triggers
from app.risk.sector_risk import lookup_sector_risk, peer_relative_checks
from app.risk.text import disagreement_text
from app.risk.types import (ConflictReport, DataIssue, DrawdownAnalysis, PeerRiskCheck, Reliability, RiskAssessment, RiskCheck,
                            ScenarioAnalysis, SectorRisk, TopRisk, VolatilityAnalysis)
from app.risk.volatility import analyze_volatility
from app.technicals.indicators import TRADING_DAYS, annualized_volatility

log = logging.getLogger(__name__)

AGENT_NAME = "risk_analysis"
DISCLAIMER = "Risk analysis describes historical and reported data. It is not investment advice."
HISTORY_PERIOD = AnalysisPeriod.FIVE_YEARS  # the longest history the providers offer; the period used is stated in the output
MAX_TOP_RISKS = 3
SEVERITY_RANK = {"high": 0, "medium": 1, "low": 2}


class RiskAgentOutput(BaseModel):
    agent: str = AGENT_NAME
    ticker: str
    market: str
    company_name: str | None = None
    currency: str | None = None
    status: Literal["available"] = "available"
    as_of: str  # date of the last price bar used
    volatility: VolatilityAnalysis
    drawdown: DrawdownAnalysis
    financial_risks: list[RiskCheck]
    financial_not_applicable: list[str] = []
    sector_risks: SectorRisk
    peer_comparison: list[PeerRiskCheck]
    conflicts: ConflictReport
    data_issues: list[DataIssue]
    scenarios: ScenarioAnalysis
    overall_risk: RiskAssessment
    reliability: Reliability
    top_risks: list[TopRisk]
    uncertainty: list[str]
    limitations: list[str]
    sources: list[SourceInfo]
    generated_by: str = "rule-based"
    disclaimer: str = DISCLAIMER


class RiskAgentError(Exception):
    def __init__(self, message: str, not_found: bool = False):
        super().__init__(message)
        self.not_found = not_found


class AgentState(TypedDict, total=False):
    ticker: str
    market: Market
    today: date
    technical: object
    fundamental: object
    news: object
    failures: dict[str, str]
    history: PriceHistory
    dates: list[str]
    closes: list[float]
    bench: object  # (name, symbol, note, dates, closes) or a reason string
    bench_source: SourceInfo | None
    bench_reason: str | None
    profile_sector: tuple[str | None, str | None]
    company_name: str | None
    peer_vols: list[float]
    volatility: VolatilityAnalysis
    drawdown: DrawdownAnalysis
    fin: list[RiskCheck]
    sector: SectorRisk
    peers: list[PeerRiskCheck]
    conflict_report: ConflictReport
    issues: list[DataIssue]
    scenarios: ScenarioAnalysis
    risk: RiskAssessment
    reliability: Reliability
    error: str | None
    not_found: bool
    output: RiskAgentOutput


class RiskAnalysisAgent:
    def __init__(self, provider: MarketDataProvider):
        self.provider = provider
        self.graph = self._build_graph()

    def _build_graph(self):
        g = StateGraph(AgentState)
        steps = [("gather_inputs", self._gather), ("volatility", self._volatility), ("drawdown", self._drawdown),
                 ("financial_risk", self._financial), ("sector_risk", self._sector), ("cross_agent_conflicts", self._conflicts),
                 ("data_quality", self._data_quality), ("scenarios", self._scenarios), ("assess", self._assess),
                 ("finalize", self._finalize)]
        for name, fn in steps:
            g.add_node(name, fn)
        g.add_edge(START, "gather_inputs")
        g.add_conditional_edges("gather_inputs", lambda s: "stop" if s.get("error") else "go", {"stop": END, "go": "volatility"})
        for (a, _), (b, _) in zip(steps[1:], steps[2:]):
            g.add_edge(a, b)
        g.add_edge("finalize", END)
        return g.compile()

    # ----- nodes -----
    def _gather(self, state: AgentState) -> dict:
        ticker, market = state["ticker"], state["market"]
        try:
            history = self.provider.get_price_history(ticker, market, HISTORY_PERIOD)
        except ProviderError as exc:
            return {"error": f"Could not retrieve price history for {ticker} ({market.value}): {exc}", "not_found": isinstance(exc, TickerNotFoundError)}
        cleaned, _ = validate_price_history(history)
        bars = [b for b in cleaned.bars if b.close is not None]
        if len(bars) < 2:
            return {"error": f"Not enough price history for {ticker} ({market.value}) to analyse risk", "not_found": False}
        out: dict = {"history": cleaned, "dates": [b.date for b in bars], "closes": [float(b.close) for b in bars], "bench_source": None, "bench_reason": None}
        try:
            bh: BenchmarkHistory = self.provider.get_benchmark_history(market, HISTORY_PERIOD)
            bb = [b for b in bh.bars if b.close is not None]
            out["bench"] = (bh.name, bh.symbol, bh.note, [b.date for b in bb], [float(b.close) for b in bb])
            out["bench_source"] = bh.source
        except Exception as exc:  # a missing index must not stop the analysis
            reason = f"The market index could not be retrieved ({exc})"
            out["bench"], out["bench_reason"] = reason, reason
        fundamental = state.get("fundamental")
        sector_pair: tuple[str | None, str | None] = (None, None)
        name = None
        if fundamental is not None:
            sector_pair = (fundamental.metrics.sector, fundamental.metrics.industry)
            name = fundamental.company_name
        else:
            try:
                prof = self.provider.get_profile(ticker, market)
                sector_pair, name = (prof.sector, prof.industry), prof.name
            except ProviderError:
                pass
        out["profile_sector"], out["company_name"] = sector_pair, name
        peer_vols: list[float] = []
        pc = fundamental.peer_comparison if fundamental is not None else None
        for p in (pc.peers if pc else []):
            try:
                ph = self.provider.get_price_history(p.ticker, Market(p.market), AnalysisPeriod.ONE_YEAR)
                v = annualized_volatility([b.close for b in ph.bars if b.close is not None][-(TRADING_DAYS + 1):])
                if v is not None:
                    peer_vols.append(v)
            except (ProviderError, ValueError):
                continue
        out["peer_vols"] = peer_vols
        return out

    def _volatility(self, state: AgentState) -> dict:
        return {"volatility": analyze_volatility(state["dates"], state["closes"], state.get("bench"))}

    def _drawdown(self, state: AgentState) -> dict:
        return {"drawdown": analyze_drawdown(state["dates"], state["closes"])}

    def _financial(self, state: AgentState) -> dict:
        f = state.get("fundamental")
        return {"fin": check_financial_risks(f.metrics if f is not None else None)}

    def _sector(self, state: AgentState) -> dict:
        sector, industry = state["profile_sector"]
        f = state.get("fundamental")
        peers: list[PeerRiskCheck] = []
        if f is not None:
            m: FundamentalMetrics = f.metrics
            latest = m.latest
            pc = f.peer_comparison
            fin_co = is_financial_company(m.sector, m.industry)
            peers = peer_relative_checks(
                None if fin_co or latest is None else latest.debt_to_equity, latest.net_margin if latest else None, state["volatility"].vol_1y,
                [] if fin_co else [p.debt_to_equity for p in (pc.peers if pc else []) if p.debt_to_equity is not None],
                [p.net_margin for p in (pc.peers if pc else []) if p.net_margin is not None], state.get("peer_vols", []))
        else:  # without fundamentals only the volatility comparison is possible
            peers = [p for p in peer_relative_checks(None, None, state["volatility"].vol_1y, [], [], state.get("peer_vols", [])) if p.id == "peer_volatility"]
        return {"sector": lookup_sector_risk(sector, industry), "peers": peers}

    def _conflicts(self, state: AgentState) -> dict:
        signals = extract_signals(state.get("technical"), state.get("fundamental"), state.get("news"), state["volatility"], state["drawdown"])
        return {"conflict_report": find_conflicts(signals, state.get("news"))}

    def _data_quality(self, state: AgentState) -> dict:
        f = state.get("fundamental")
        dates = state["dates"]
        issues = check_data_quality(
            today=state["today"], last_bar_date=dates[-1], n_bars=len(dates), first_bar_date=dates[0], provider_name=getattr(self.provider, "name", ""),
            technical=state.get("technical"), fundamental=f, news=state.get("news"), failures=state.get("failures"),
            benchmark_reason=state.get("bench_reason") or (state["volatility"].benchmark.reason if state["volatility"].benchmark.status == "unavailable" else None),
            financial_company=bool(f is not None and is_financial_company(f.metrics.sector, f.metrics.industry)))
        return {"issues": issues}

    def _scenarios(self, state: AgentState) -> dict:
        vol, dd = state["volatility"], state["drawdown"]
        triggers = build_triggers(state.get("technical"), state.get("fundamental"), state.get("news"), len(state["conflict_report"].conflicts))
        return {"scenarios": analyze_scenarios(state["dates"], state["closes"], currency=state["history"].currency, max_drawdown=dd.max_drawdown,
                                               vol_20d=vol.vol_20d, beta=vol.benchmark.beta, triggers=triggers)}

    def _assess(self, state: AgentState) -> dict:
        conflicts = state["conflict_report"].conflicts
        risk = assessment.assess_risk(state["volatility"], state["drawdown"], state["fin"], state["sector"], state["peers"], conflicts)
        agents = {"Technical": state.get("technical") is not None, "Fundamental": state.get("fundamental") is not None, "News": state.get("news") is not None}
        news = state.get("news")
        if news is not None and news.status != "available":
            agents["News"] = False  # the agent ran but found nothing to analyse
        return {"risk": risk, "reliability": assessment.assess_reliability(state["issues"], conflicts, agents)}

    def _finalize(self, state: AgentState) -> dict:
        vol, dd, fin = state["volatility"], state["drawdown"], state["fin"]
        conflicts = state["conflict_report"].conflicts
        tops: list[TopRisk] = []
        for c in fin:
            if c.status == "flagged":
                tops.append(TopRisk(title=c.name, detail=c.explanation, severity=c.severity or "low", source="Financial checks"))
        if vol.level in ("High", "Very high"):
            tops.append(TopRisk(title=f"{vol.level} volatility", detail=f"1-year volatility is {vol.vol_1y * 100:.1f}% a year"
                                + (f", {vol.benchmark.vol_ratio:.1f} times the {vol.benchmark.name}" if vol.benchmark.vol_ratio else ""),
                                severity="high" if vol.level == "Very high" else "medium", source="Volatility"))
        if dd.max_drawdown is not None and dd.max_drawdown < assessment.DD_MODERATE:
            tops.append(TopRisk(title="Deep past drawdown", detail=f"The price once fell {-dd.max_drawdown * 100:.1f}% from a peak"
                                + (f" ({dd.window_label})" if dd.window_label else "")
                                + ("" if dd.worst and dd.worst.recovered else " and has not yet recovered"),
                                severity="high" if dd.max_drawdown < assessment.DD_SEVERE else "medium", source="Drawdown"))
        serious = [c for c in conflicts if c.severity != "low"]
        if serious:  # one entry with the total count (the same number as everywhere else); all are listed in the conflicts section
            tops.append(TopRisk(title=disagreement_text(len(conflicts)), detail=serious[0].summary, severity=serious[0].severity, source="Conflicts"))
        if state["sector"].elevated:
            tops.append(TopRisk(title=f"Sector: {state['sector'].sector_label}", detail=state["sector"].risks[0], severity="low", source="Sector (background knowledge)"))
        tops.sort(key=lambda t: SEVERITY_RANK[t.severity])
        news, fundamental, technical = state.get("news"), state.get("fundamental"), state.get("technical")
        sources = [state["history"].source] + ([state["bench_source"]] if state.get("bench_source") else [])
        output = RiskAgentOutput(
            ticker=state["ticker"], market=state["market"].value, company_name=state.get("company_name"), currency=state["history"].currency,
            as_of=state["dates"][-1], volatility=vol, drawdown=dd, financial_risks=fin, financial_not_applicable=not_applicable_summary(fin),
            sector_risks=state["sector"], peer_comparison=state["peers"], conflicts=state["conflict_report"], data_issues=state["issues"],
            scenarios=state["scenarios"], overall_risk=state["risk"], reliability=state["reliability"], top_risks=tops[:MAX_TOP_RISKS + 3],
            uncertainty=assessment.build_uncertainty(state["reliability"], conflicts, state["issues"], vol),
            limitations=assessment.build_limitations(news=news, fundamental=fundamental, technical=technical, provider_name=getattr(self.provider, "name", "")),
            sources=sources)
        return {"output": output}

    def run(self, ticker: str, market: Market, technical=None, fundamental=None, news=None, failures: dict[str, str] | None = None,
            today: date | None = None) -> RiskAgentOutput:
        final = self.graph.invoke({"ticker": ticker, "market": market, "technical": technical, "fundamental": fundamental, "news": news,
                                   "failures": failures or {}, "today": today or date.today()})
        if final.get("error"):
            raise RiskAgentError(final["error"], not_found=bool(final.get("not_found")))
        return final["output"]
