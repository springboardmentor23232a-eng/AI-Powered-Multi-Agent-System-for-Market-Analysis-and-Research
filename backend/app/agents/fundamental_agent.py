"""Fundamental Analysis Agent (Module 3), built as a LangGraph state graph.

    fetch_company -> compute_metrics -> compare_peers -> interpret -> finalize
          |
          +-- (fetch failed) --> END

Numbers are computed by tested Python functions (app.fundamentals). Gemini only
writes the explanation, from those numbers, as structured JSON. Without an API
key, or if Gemini fails, the agent writes a rule-based explanation instead, so
the workflow never invents data and never stalls.
"""

import json
import logging
from typing import Any, Literal, TypedDict

from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel, Field

from app.agents.grounding import ungrounded_numbers
from app.agents.llm import LLMError, StructuredLLM
from app.fundamentals.analysis import (
    FundamentalMetrics,
    PeerComparison,
    compare_with_peers,
    metrics_with_fx,
    peer_snapshot,
)
from app.fundamentals.peers import default_peers
from app.market_data.base import (
    CompanyProfile,
    FinancialStatements,
    MarketDataProvider,
    ProviderError,
    SourceInfo,
)
from app.market_data.markets import AnalysisPeriod, InvalidTickerError, Market, normalize_ticker

log = logging.getLogger(__name__)

AGENT_NAME = "fundamental_analysis"
DISCLAIMER = (
    "This analysis is generated automatically from third-party data for research and education. "
    "It is not investment advice. Verify figures against the company's filings."
)

Assessment = Literal["strong", "moderate", "weak", "mixed", "insufficient_data"]


class FundamentalInterpretation(BaseModel):
    """What the LLM (or the rule-based fallback) writes. Kept flat so Gemini's schema support handles it."""

    summary: str = Field(description="2-3 sentence overview of the company's financial condition")
    revenue_and_earnings: str = Field(description="Revenue and net income levels and growth")
    profitability: str = Field(description="Gross, operating and net margins, ROE and ROA")
    financial_stability: str = Field(description="Debt-to-equity, current ratio, interest coverage, free cash flow")
    valuation: str = Field(description="P/E and P/B and what they imply, or why unavailable")
    historical_performance: str = Field(description="How the metrics changed across the fiscal years provided")
    peer_comparison: str = Field(description="How the company compares with peer medians, or why unavailable")
    strengths: list[str]
    concerns: list[str]
    data_gaps: list[str] = Field(description="Missing, outdated or inconsistent data that limits the analysis")
    overall_assessment: Assessment
    confidence: Literal["high", "medium", "low"]


class FundamentalAgentOutput(BaseModel):
    agent: str = AGENT_NAME
    ticker: str
    market: str
    company_name: str
    metrics: FundamentalMetrics
    peer_comparison: PeerComparison | None
    interpretation: FundamentalInterpretation
    generated_by: str  # "gemini:<model>" or "rule-based"
    llm_error: str | None = None
    ungrounded_numbers: list[str] = []  # numbers in the LLM text that don't match any computed metric
    sources: list[SourceInfo]
    disclaimer: str = DISCLAIMER


class AgentState(TypedDict, total=False):
    ticker: str
    market: Market
    requested_peers: list[str] | None
    profile: CompanyProfile
    financials: FinancialStatements
    price: float | None
    metrics: FundamentalMetrics
    peer_comparison: PeerComparison | None
    interpretation: FundamentalInterpretation
    generated_by: str
    llm_error: str | None
    sources: list[SourceInfo]
    notes: list[str]
    error: str | None
    output: FundamentalAgentOutput


class FundamentalAgentError(Exception):
    pass


# ---------------------------------------------------------------------------
# Formatting helpers for the rule-based text


def _pct(v: float | None) -> str:
    return "n/a" if v is None else f"{v * 100:.1f}%"


def _x(v: float | None) -> str:
    return "n/a" if v is None else f"{v:.2f}x"


def _money(v: float | None, currency: str | None) -> str:
    if v is None:
        return "n/a"
    sign = "-" if v < 0 else ""
    a = abs(v)
    for scale, suffix in ((1e12, "T"), (1e9, "B"), (1e6, "M")):
        if a >= scale:
            return f"{sign}{a / scale:.2f}{suffix} {currency or ''}".strip()
    return f"{sign}{a:,.0f} {currency or ''}".strip()


# ---------------------------------------------------------------------------
# Rule-based interpretation (fallback and baseline)


def _whole_pct(x: float) -> int:
    return int(x * 100 + 0.5)  # round half up, matching the frontend's Math.round


def _stability_sentence(m: FundamentalMetrics) -> str:
    s = m.stability_model
    if s is None:
        return ""
    if not s.available:
        return f" The financial-stability model could not be applied: {s.reason}."
    return (
        f" The financial-stability model rates the balance sheet as {s.display.lower()} "
        f"(distress-risk score {_whole_pct(s.risk_probability)}%, flagged above {_whole_pct(s.threshold)}%)."
    )


def rule_based_interpretation(m: FundamentalMetrics, peers: PeerComparison | None) -> FundamentalInterpretation:
    latest = m.latest
    cur = m.currency
    gaps = [i.message for i in m.issues if i.severity == "warning"]

    if latest is None or latest.revenue is None or latest.net_income is None:
        return FundamentalInterpretation(
            summary=f"Not enough financial statement data was available to analyse {m.company_name}.",
            revenue_and_earnings="Revenue or net income was not reported by the data provider.",
            profitability="Unavailable.",
            financial_stability="Unavailable.",
            valuation="Unavailable.",
            historical_performance="Unavailable.",
            peer_comparison="Unavailable.",
            strengths=[],
            concerns=[],
            data_gaps=gaps or ["Financial statements unavailable"],
            overall_assessment="insufficient_data",
            confidence="low",
        )

    g = m.growth
    score = 0
    strengths: list[str] = []
    concerns: list[str] = []

    def judge(value: float | None, good: float, bad: float, higher_is_better: bool, label: str, fmt) -> None:
        nonlocal score
        if value is None:
            return
        if (value >= good) if higher_is_better else (value <= good):
            score += 1
            strengths.append(f"{label} of {fmt(value)}")
        elif (value < bad) if higher_is_better else (value > bad):
            score -= 1
            concerns.append(f"{label} of {fmt(value)}")

    judge(latest.net_margin, 0.15, 0.05, True, "Net margin", _pct)
    judge(latest.roe, 0.15, 0.08, True, "Return on equity", _pct)
    judge(latest.debt_to_equity, 1.0, 2.0, False, "Debt-to-equity", _x)
    judge(latest.current_ratio, 1.5, 1.0, True, "Current ratio", _x)
    judge(latest.interest_coverage, 5.0, 2.0, True, "Interest coverage", _x)
    for trend, label in ((g.revenue_trend, "Revenue"), (g.earnings_trend, "Net income")):
        if trend == "growing":
            score += 1
            strengths.append(f"{label} grew in every year covered")
        elif trend == "declining":
            score -= 1
            concerns.append(f"{label} declined in every year covered")

    assessment: Assessment = (
        "strong" if score >= 3 else "moderate" if score >= 1 else "mixed" if score >= -1 else "weak"
    )
    confidence = "high" if g.years_covered >= 3 and len(gaps) <= 1 else "low" if g.years_covered < 2 or len(gaps) >= 4 else "medium"

    v = m.valuation
    valuation_text = (
        f"At a price of {v.price:.2f} {v.price_currency or ''}, the stock trades at {_x(v.pe_ratio)} earnings "
        f"(EPS {v.eps:.2f}; {v.eps_basis}) and {_x(v.pb_ratio)} book value."
        if v.price is not None and v.eps is not None
        else f"P/E and P/B are not available: {v.unavailable_reason}." if v.unavailable_reason
        else "Valuation ratios could not be computed from the available data."
    )
    if v.eps is not None and v.eps <= 0:
        valuation_text += " P/E is not meaningful because earnings are zero or negative."

    hist_lines = [
        f"FY {y.period_end}: revenue {_money(y.revenue, cur)}, net margin {_pct(y.net_margin)}, ROE {_pct(y.roe)}"
        for y in m.years
    ]

    if peers and peers.peers:
        names = {"pe_ratio": "P/E", "pb_ratio": "P/B", "roe": "ROE", "net_margin": "net margin",
                 "debt_to_equity": "debt-to-equity", "revenue_growth": "revenue growth"}
        where = {"above": "above", "below": "below", "in_line": "in line with"}
        parts = [
            f"{names[c.metric]} {where[c.position]} the peer median"
            for c in peers.comparisons
            if c.position != "unavailable"
        ]
        peer_text = (
            f"Compared with {', '.join(p.ticker for p in peers.peers)}: " + "; ".join(parts) + "."
            if parts
            else "Peer data was too incomplete to compare."
        )
    else:
        peer_text = "No comparable peer data was available."

    return FundamentalInterpretation(
        summary=(
            f"{m.company_name} reported revenue of {_money(latest.revenue, cur)} and net income of "
            f"{_money(latest.net_income, cur)} for the fiscal year ending {latest.period_end}. "
            f"Rule-based assessment: {assessment.replace('_', ' ')}."
        ),
        revenue_and_earnings=(
            f"Revenue changed {_pct(g.revenue_growth_latest)} year over year (trend: {g.revenue_trend}); "
            f"net income changed {_pct(g.net_income_growth_latest)} (trend: {g.earnings_trend}). "
            f"Revenue CAGR over the period covered: {_pct(g.revenue_cagr)}."
        ),
        profitability=(
            f"Gross margin {_pct(latest.gross_margin)}, operating margin {_pct(latest.operating_margin)}, "
            f"net margin {_pct(latest.net_margin)}, ROE {_pct(latest.roe)}, ROA {_pct(latest.roa)}."
        ),
        financial_stability=(
            f"Debt-to-equity {_x(latest.debt_to_equity)}, current ratio {_x(latest.current_ratio)}, "
            f"interest coverage {_x(latest.interest_coverage)}, free cash flow {_money(latest.free_cash_flow, cur)}."
            + _stability_sentence(m)
        ),
        valuation=valuation_text,
        historical_performance="; ".join(hist_lines) if hist_lines else "Unavailable.",
        peer_comparison=peer_text,
        strengths=strengths,
        concerns=concerns,
        data_gaps=gaps,
        overall_assessment=assessment,
        confidence=confidence,
    )


# ---------------------------------------------------------------------------
# LLM prompt and grounding check

SYSTEM_PROMPT = """You are the Fundamental Analysis Agent in a stock research system.
You explain a company's financial performance using ONLY the computed metrics you are given.

Rules:
- Never invent, estimate or recalculate numbers. Quote values exactly as provided (ratios are fractions:
  0.253 means 25.3%; write percentages with one decimal place and multiples like 1.85x).
- If a value is null, say it is unavailable and why (see the data issues). Do not guess.
- Separate facts (reported figures) from interpretation, and keep interpretation cautious.
- Mention every data issue that limits the analysis in data_gaps.
- Do not give buy/sell/hold recommendations or price targets.
- overall_assessment must be "insufficient_data" if revenue or net income is unavailable.
- stability_model is a trained classifier comparing the balance sheet with companies that later went bankrupt;
  mention its verdict and score in financial_stability, or why it was not applicable."""


def _round_floats(obj: Any) -> Any:
    if isinstance(obj, float):
        return round(obj, 4)
    if isinstance(obj, dict):
        return {k: _round_floats(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_round_floats(v) for v in obj]
    return obj


def build_prompt(m: FundamentalMetrics, peers: PeerComparison | None) -> str:
    payload = {
        "company": {"ticker": m.ticker, "market": m.market, "name": m.company_name, "sector": m.sector,
                    "industry": m.industry, "statement_currency": m.currency},
        "fiscal_years_oldest_to_newest": [y.model_dump() for y in m.years],
        "growth": m.growth.model_dump(),
        "valuation": m.valuation.model_dump(),
        "peer_comparison": peers.model_dump() if peers else None,
        "data_issues": [i.model_dump() for i in m.issues],
        "stability_model": None if m.stability_model is None else m.stability_model.model_dump(
            include={"available", "display", "risk_probability", "threshold", "reason"}),
    }
    return (
        "Analyse this company's fundamentals from the computed metrics below.\n\n"
        + json.dumps(_round_floats(payload), indent=1)
    )


def find_ungrounded_numbers(text: str, m: FundamentalMetrics, peers: PeerComparison | None) -> list[str]:
    """Numbers in the LLM's text that don't match any computed fundamental metric."""
    return ungrounded_numbers(text, m.model_dump(), peers.model_dump() if peers else None)


# ---------------------------------------------------------------------------
# Graph


class FundamentalAnalysisAgent:
    def __init__(self, provider: MarketDataProvider, llm: StructuredLLM | None = None, max_peers: int = 3):
        self.provider = provider
        self.llm = llm
        self.max_peers = max_peers
        self.graph = self._build_graph()

    def _build_graph(self):
        g = StateGraph(AgentState)
        g.add_node("fetch_company", self._fetch_company)
        g.add_node("compute_metrics", self._compute_metrics)
        g.add_node("compare_peers", self._compare_peers)
        g.add_node("interpret", self._interpret)
        g.add_node("finalize", self._finalize)
        g.add_edge(START, "fetch_company")
        g.add_conditional_edges(
            "fetch_company", lambda s: "stop" if s.get("error") else "continue", {"stop": END, "continue": "compute_metrics"}
        )
        g.add_edge("compute_metrics", "compare_peers")
        g.add_edge("compare_peers", "interpret")
        g.add_edge("interpret", "finalize")
        g.add_edge("finalize", END)
        return g.compile()

    # --- nodes ---
    def _fetch_company(self, state: AgentState) -> dict:
        ticker, market = state["ticker"], state["market"]
        try:
            profile = self.provider.get_profile(ticker, market)
            financials = self.provider.get_financials(ticker, market)
        except ProviderError as exc:
            return {"error": f"Could not retrieve fundamentals for {ticker} ({market.value}): {exc}"}
        sources = [profile.source, financials.source]
        price = profile.current_price
        if price is None:  # fall back to the latest close
            try:
                hist = self.provider.get_price_history(ticker, market, AnalysisPeriod.ONE_MONTH)
                closes = [b.close for b in hist.bars if b.close is not None]
                price = closes[-1] if closes else None
                sources.append(hist.source)
            except ProviderError:
                price = None
        return {"profile": profile, "financials": financials, "price": price, "sources": sources, "notes": []}

    def _compute_metrics(self, state: AgentState) -> dict:
        # a different statement currency (ADR / cross-listing): EPS and book value are converted at the exchange rate, cited
        metrics, fx_sources = metrics_with_fx(self.provider, state["profile"], state["financials"], price=state.get("price"))
        return {"metrics": metrics, "sources": list(state["sources"]) + fx_sources}

    def _compare_peers(self, state: AgentState) -> dict:
        metrics, market = state["metrics"], state["market"]
        requested = state.get("requested_peers")
        snapshots, sources, notes = [], list(state["sources"]), list(state.get("notes", []))
        if requested:
            peer_list = []
            for p in requested[: self.max_peers]:
                try:
                    peer_list.append((normalize_ticker(p, market), market))
                except InvalidTickerError:
                    notes.append(f"Ignored invalid peer ticker '{p}'")
        else:
            peer_list = default_peers(metrics.sector, metrics.ticker, market, self.max_peers)

        for peer_ticker, peer_market in peer_list:
            if peer_ticker == metrics.ticker:
                continue
            try:
                profile = self.provider.get_profile(peer_ticker, peer_market)
                fin = self.provider.get_financials(peer_ticker, peer_market)
            except ProviderError as exc:
                notes.append(f"Peer {peer_ticker} skipped: {exc}")
                continue
            peer_metrics, fx_sources = metrics_with_fx(self.provider, profile, fin)
            snapshots.append(peer_snapshot(peer_metrics))
            sources.extend([profile.source, fin.source, *fx_sources])

        comparison = compare_with_peers(peer_snapshot(metrics), snapshots) if peer_list else None
        return {"peer_comparison": comparison, "sources": sources, "notes": notes}

    def _interpret(self, state: AgentState) -> dict:
        metrics, peers = state["metrics"], state.get("peer_comparison")
        if self.llm is None:
            return {"interpretation": rule_based_interpretation(metrics, peers), "generated_by": "rule-based", "llm_error": None}
        try:
            interpretation = self.llm.generate(SYSTEM_PROMPT, build_prompt(metrics, peers), FundamentalInterpretation)
            return {"interpretation": interpretation, "generated_by": f"gemini:{self.llm.model_name}", "llm_error": None}
        except LLMError as exc:
            log.warning("LLM interpretation failed, using rule-based text: %s", exc)
            return {
                "interpretation": rule_based_interpretation(metrics, peers),
                "generated_by": "rule-based",
                "llm_error": str(exc),
            }

    def _finalize(self, state: AgentState) -> dict:
        metrics, peers = state["metrics"], state.get("peer_comparison")
        interp = state["interpretation"].model_copy(deep=True)

        # Every warning-level data issue and peer note must reach the reader
        for msg in [i.message for i in metrics.issues if i.severity == "warning"] + state.get("notes", []):
            if msg not in interp.data_gaps:
                interp.data_gaps.append(msg)
        latest = metrics.latest
        if latest is None or latest.revenue is None or latest.net_income is None:
            interp.overall_assessment = "insufficient_data"
            interp.confidence = "low"

        ungrounded: list[str] = []
        if state.get("generated_by", "").startswith("gemini"):
            text = " ".join(
                [interp.summary, interp.revenue_and_earnings, interp.profitability, interp.financial_stability,
                 interp.valuation, interp.historical_performance, interp.peer_comparison, *interp.strengths,
                 *interp.concerns]
            )
            ungrounded = find_ungrounded_numbers(text, metrics, peers)

        output = FundamentalAgentOutput(
            ticker=metrics.ticker,
            market=metrics.market,
            company_name=metrics.company_name,
            metrics=metrics,
            peer_comparison=peers,
            interpretation=interp,
            generated_by=state.get("generated_by", "rule-based"),
            llm_error=state.get("llm_error"),
            ungrounded_numbers=ungrounded,
            sources=state.get("sources", []),
        )
        return {"output": output}

    # --- public ---
    def run(self, ticker: str, market: Market, peers: list[str] | None = None) -> FundamentalAgentOutput:
        final = self.graph.invoke({"ticker": ticker, "market": market, "requested_peers": peers})
        if final.get("error"):
            raise FundamentalAgentError(final["error"])
        return final["output"]


__all__ = ["FundamentalAnalysisAgent", "FundamentalAgentOutput", "FundamentalAgentError", "AGENT_NAME"]
