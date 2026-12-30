"""Comparison Agent (a step the Supervisor adds when a request compares companies).

    gather (per company, in parallel) -> measures -> table -> notes

For every company it reuses the Module 4 multi-stock snapshot (technicals.comparison.compare_stocks: period return, 20-day trend,
RSI, MACD, rule signal, rebased price series), the Module 6 volatility / drawdown functions, and the Module 5 fundamental metrics
(ROE, net margin, debt-to-equity, revenue growth, P/E) where the data source has financial statements. It builds a side-by-side
table from those real outputs only. There is no winner and no advice: a note says which company moved more, never which to buy.
A company whose data could not be fetched is shown as unavailable and the others are still compared.
With a risk focus it also runs the risk agent for each company.
"""

import logging
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Literal

from pydantic import BaseModel

from app.agents.fundamental_agent import FundamentalAnalysisAgent
from app.agents.risk_agent import RiskAnalysisAgent
from app.agents.technical_agent import TechnicalAnalysisAgent
from app.config import get_settings
from app.fundamentals.analysis import metrics_with_fx
from app.market_data.base import MarketDataProvider, ProviderError, SourceInfo
from app.market_data.markets import AnalysisPeriod, InvalidTickerError, Market, normalize_ticker
from app.market_data.usage import map_with_context
from app.market_data.validation import validate_price_history
from app.risk.drawdown import analyze_drawdown
from app.risk.volatility import analyze_volatility
from app.technicals.comparison import StockSnapshot, compare_stocks

log = logging.getLogger(__name__)
AGENT_NAME = "comparison_agent"
DISCLAIMER = "This comparison shows measured differences. It does not say which stock to buy or sell and is not investment advice."
HISTORY_PERIOD = AnalysisPeriod.FIVE_YEARS  # volatility vs the index uses the same long history as the risk agent

# group key -> title, in the default order
GROUPS = [("price", "Price"), ("trend", "Trend and technical signals"), ("risk_measures", "Volatility and drawdown"),
          ("risk_agent", "Risk assessment (risk agent)"), ("fundamental", "Fundamentals")]
LEAD = {"technical": ["trend"], "fundamental": ["fundamental"], "risk": ["risk_agent", "risk_measures"], "news": []}  # focus -> groups shown first
SIMILAR_VOL = 0.005  # annualised volatilities within half a point are described as similar


class ComparisonAgentError(Exception):
    def __init__(self, message: str, not_found: bool = False):
        super().__init__(message)
        self.message, self.not_found = message, not_found


class CompanyColumn(BaseModel):
    ticker: str
    market: str
    name: str
    status: Literal["ok", "unavailable"]
    reason: str | None = None  # why it is unavailable


class ComparisonRow(BaseModel):
    key: str
    label: str
    group: str
    fmt: Literal["pct", "x", "num", "text"]
    basis: str = ""  # the period / window the number is measured over
    values: dict[str, float | str | None]  # ticker -> value (None = not available for that company)


class ComparisonGroup(BaseModel):
    key: str
    title: str


class ComparisonAgentOutput(BaseModel):
    ticker: str  # the first company
    market: str
    period: str
    as_of: str | None
    companies: list[CompanyColumn]
    groups: list[ComparisonGroup]  # display order: the focus's groups first
    rows: list[ComparisonRow]
    notes: list[str]
    focus: list[str]
    stocks: list[StockSnapshot]  # for the Module 4 comparison chart
    risk: dict[str, dict[str, Any]] = {}  # ticker -> risk agent summary (only with a risk focus)
    data_gaps: list[str] = []
    sources: list[SourceInfo] = []
    generated_by: str = "rule-based"
    disclaimer: str = DISCLAIMER


# ------------------------------------------------------------------ text helpers
_SUFFIXES = {"limited", "ltd", "ltd.", "inc", "inc.", "corp", "corp.", "corporation", "plc", "co", "co.", "company", "holdings", "group", "ag", "sa", "nv", "pvt"}


def short_name(name: str | None, ticker: str) -> str:
    words = (name or "").replace(",", " ").split()
    while words and words[-1].lower() in _SUFFIXES:
        words.pop()
    return " ".join(words) or ticker


def _p(v: float, digits: int = 1) -> str:
    return f"{v * 100:.{digits}f}%"


def _signed(v: float) -> str:
    return f"{v * 100:+.1f}%"


# ------------------------------------------------------------------ the table
def build_rows(cols: list[CompanyColumn], data: dict[str, dict[str, Any]], with_risk: bool) -> list[ComparisonRow]:
    """One row per measure; a company without the number shows None. `data[ticker]` holds that company's measures."""
    ok = [c.ticker for c in cols]

    def row(key, label, group, fmt, basis, getter):
        return ComparisonRow(key=key, label=label, group=group, fmt=fmt, basis=basis,
                             values={t: (getter(data[t]) if t in data and data[t] else None) for t in ok})

    g = lambda k: (lambda d: d.get(k))  # noqa: E731
    rows = [
        row("period_return", "Price change over the period", "price", "pct", "first to last close of the period", g("period_return")),
        row("last_close", "Last close", "price", "num", "latest trading day", g("last_close")),
        row("trend_20d", "20-day trend (trend model)", "trend", "text", "last 20 trading days", g("trend_20d")),
        row("rule_signal", "Overall technical signal", "trend", "text", "indicators over the requested period", g("rule_signal")),
        row("rsi", "RSI (14)", "trend", "num", "latest", g("rsi")),
        row("macd", "MACD vs its signal line", "trend", "text", "latest", g("macd")),
        row("vol_1y", "Volatility (annualised)", "risk_measures", "pct", "1 year", g("vol_1y")),
        row("vol_ratio", "Volatility vs the market index", "risk_measures", "x", "1 year; 1.00x = same as the index", g("vol_ratio")),
        row("max_drawdown", "Maximum drawdown", "risk_measures", "pct", "requested period", g("max_drawdown")),
    ]
    if with_risk:
        rows += [
            row("var_95", "1-day historical VaR (95%)", "risk_measures", "pct", "last year of daily returns", g("var_95")),
            row("beta", "Beta vs the market index", "risk_measures", "num", "aligned daily returns", g("beta")),
            row("risk_level", "Overall risk level", "risk_agent", "text", "risk agent", g("risk_level")),
            row("risk_points", "Risk points", "risk_agent", "num", "risk agent; more points = more risk", g("risk_points")),
            row("reliability", "Research reliability", "risk_agent", "text", "risk agent", g("reliability")),
            row("risk_conflicts", "Disagreements between findings", "risk_agent", "num", "risk agent", g("risk_conflicts")),
        ]
    rows += [
        row("roe", "Return on equity (ROE)", "fundamental", "pct", "latest fiscal year", g("roe")),
        row("net_margin", "Net margin", "fundamental", "pct", "latest fiscal year", g("net_margin")),
        row("debt_to_equity", "Debt-to-equity", "fundamental", "x", "latest fiscal year", g("debt_to_equity")),
        row("revenue_growth", "Revenue growth", "fundamental", "pct", "latest fiscal year", g("revenue_growth")),
        row("pe_ratio", "P/E", "fundamental", "x", "; ".join(["current price / latest EPS"] + [
            f"{t}: {data[t]['pe_note']}" for t in ok if data.get(t) and data[t].get("pe_note")]), g("pe_ratio")),
    ]
    return rows


def order_groups(focus: list[str], with_risk: bool) -> list[ComparisonGroup]:
    keys = [k for k, _ in GROUPS if with_risk or k != "risk_agent"]
    lead: list[str] = []
    for f in focus:
        lead += [k for k in LEAD.get(f, []) if k in keys and k not in lead]
    titles = dict(GROUPS)
    return [ComparisonGroup(key=k, title=titles[k]) for k in lead + [k for k in keys if k not in lead]]


# ------------------------------------------------------------------ plain notes (real numbers only, no winner)
def build_notes(cols: list[CompanyColumn], data: dict[str, dict[str, Any]], focus: list[str]) -> list[str]:
    names = {c.ticker: short_name(c.name, c.ticker) for c in cols}

    def vals(key):
        return [(t, data[t][key]) for t in names if data.get(t) and data[t].get(key) is not None]

    notes: list[str] = []
    if len(names) < 2:
        return ["Only one company had data, so there is nothing to compare."] if names else []

    def vol_note():
        v = vals("vol_1y")
        if len(v) < 2:
            return
        v.sort(key=lambda x: x[1])
        (lo_t, lo), (hi_t, hi) = v[0], v[-1]
        if hi - lo < SIMILAR_VOL:
            notes.append(f"{' and '.join(names[t] for t, _ in v)} had similar volatility ({_p(lo, 0)} to {_p(hi, 0)} a year).")
        elif len(v) == 2:
            notes.append(f"{names[lo_t]} was less volatile than {names[hi_t]} ({_p(lo, 0)} vs {_p(hi, 0)} a year).")
        else:
            notes.append(f"{names[lo_t]} was the least volatile ({_p(lo, 0)} a year) and {names[hi_t]} the most ({_p(hi, 0)} a year) of the {len(v)}.")

    def price_note():
        v = vals("period_return")
        if len(v) >= 2:
            notes.append("Price change over the period: " + "; ".join(f"{names[t]} {_signed(x)}" for t, x in v) + ".")

    def drawdown_note():
        v = vals("max_drawdown")
        if len(v) >= 2:
            notes.append("Deepest fall from a peak during the period: " + "; ".join(f"{names[t]} {_p(x)}" for t, x in v) + ".")

    def trend_note():
        v = vals("trend_20d")
        if len(v) >= 2:
            notes.append("20-day trend (trend model): " + "; ".join(f"{names[t]} {str(x).lower()}" for t, x in v) + ".")

    def risk_note():
        v = vals("risk_level")
        if len(v) >= 2:
            notes.append("Overall risk level (risk agent, not a recommendation): " + "; ".join(f"{names[t]} {x}" for t, x in v) + ".")

    def fund_note():
        v = vals("net_margin")
        if len(v) >= 2:
            notes.append("Net margin in the latest fiscal year: " + "; ".join(f"{names[t]} {_p(x)}" for t, x in v) + ".")
        v = vals("debt_to_equity")
        if len(v) >= 2:
            notes.append("Debt-to-equity: " + "; ".join(f"{names[t]} {x:.2f}x" for t, x in v) + ".")

    order = {"risk": [risk_note, vol_note, drawdown_note, price_note], "technical": [trend_note, price_note, vol_note, drawdown_note],
             "fundamental": [fund_note, price_note, vol_note], "news": []}
    chosen: list = []
    for f in focus:
        chosen += [fn for fn in order.get(f, []) if fn not in chosen]
    for fn in (price_note, vol_note, drawdown_note, trend_note, fund_note):
        if fn not in chosen:
            chosen.append(fn)
    for fn in chosen:
        fn()
    if "news" in focus:
        notes.append("News is not part of the side-by-side table; run a single-company news analysis for each company to read their news.")
    return notes


# ------------------------------------------------------------------ the agent
class ComparisonAgent:
    def __init__(self, provider: MarketDataProvider):
        self.provider = provider

    def _fundamentals(self, ticker: str, market: Market, price: float | None) -> tuple[dict[str, Any], list[SourceInfo], str | None]:
        """ROE, net margin, debt-to-equity, revenue growth and P/E from the financial statements, or why they are missing."""
        try:
            profile = self.provider.get_profile(ticker, market)
            fin = self.provider.get_financials(ticker, market)
            m, fx_sources = metrics_with_fx(self.provider, profile, fin, price=profile.current_price or price)
        except ProviderError as exc:
            return {}, [], f"fundamentals not available ({exc})"
        L = m.latest
        v = m.valuation
        out = {"roe": L.roe if L else None, "net_margin": L.net_margin if L else None, "debt_to_equity": L.debt_to_equity if L else None,
               "revenue_growth": L.revenue_growth if L else None, "pe_ratio": v.pe_ratio,
               # an ADR / cross-listing: how its P/E was made comparable, or why it is missing
               "pe_note": (v.basis.replace("Calculated - ", "EPS ") if v.fx_rate is not None else v.unavailable_reason)}
        return out, [profile.source, fin.source, *fx_sources], None

    def _risk_measures(self, ticker: str, market: Market, bench) -> tuple[dict[str, Any], list[SourceInfo], str | None]:
        try:
            history = self.provider.get_price_history(ticker, market, HISTORY_PERIOD)
        except ProviderError as exc:
            return {}, [], f"volatility vs the index not available ({exc})"
        cleaned, _ = validate_price_history(history)
        bars = [b for b in cleaned.bars if b.close is not None]
        if len(bars) < 30:
            return {}, [cleaned.source], "not enough price history for volatility vs the index"
        v = analyze_volatility([b.date for b in bars], [float(b.close) for b in bars], bench)
        b = v.benchmark
        return {"vol_1y": v.vol_1y, "vol_ratio": b.vol_ratio if b.status == "available" else None, "var_95": v.var_95_1d,
                "beta": b.beta if b.status == "available" else None}, [cleaned.source], (None if b.status == "available" else b.reason)

    def _risk_agent(self, ticker: str, market: Market, period: AnalysisPeriod) -> dict[str, Any]:
        """Risk agent for one company (risk focus only): the technical and fundamental agents feed it; news is not part of a comparison."""
        failures: dict[str, str] = {"news_analysis": "News is not part of a comparison"}
        tech = fund = None
        try:
            tech = TechnicalAnalysisAgent(self.provider, None).run(ticker, market, period)
        except Exception as exc:
            failures["technical_analysis"] = str(exc)
        try:
            fund = FundamentalAnalysisAgent(self.provider, None, max_peers=get_settings().max_peers).run(ticker, market, None)
        except Exception as exc:
            failures["fundamental_analysis"] = str(exc)
        out = RiskAnalysisAgent(self.provider).run(ticker, market, technical=tech, fundamental=fund, news=None, failures=failures)
        o = out.overall_risk
        return {"risk_level": o.level, "risk_points": o.total_points, "reliability": out.reliability.level, "risk_conflicts": len(out.conflicts.conflicts),
                "var_95": out.volatility.var_95_1d, "beta": out.volatility.benchmark.beta if out.volatility.benchmark.status == "available" else None,
                "top_risks": [t.title for t in out.top_risks[:3]], "sources": out.sources}

    def run(self, companies: list[dict[str, str | None]], market: Market, period: AnalysisPeriod, focus: list[str] | None = None,
            market_failures: dict[str, str] | None = None, price_summaries: dict[str, dict] | None = None) -> ComparisonAgentOutput:
        """companies: [{"ticker", "name"}], the first is the subject. market_failures: ticker -> why its market data step failed.
        price_summaries: ticker -> the market data step's summary; the price change and last close come from it, so the table agrees
        with the "Price data" section of the same report."""
        price_summaries = price_summaries or {}
        focus = focus or []
        with_risk = "risk" in focus
        market_failures = market_failures or {}
        cols: list[CompanyColumn] = []
        symbols: dict[str, str] = {}
        for c in companies:
            t = str(c["ticker"])
            try:
                symbols[t] = normalize_ticker(t, market)
            except InvalidTickerError as exc:
                cols.append(CompanyColumn(ticker=t, market=market.value, name=str(c.get("name") or t), status="unavailable", reason=str(exc)))
                continue
            if t in market_failures:
                cols.append(CompanyColumn(ticker=t, market=market.value, name=str(c.get("name") or t), status="unavailable",
                                          reason=f"Market data unavailable: {market_failures[t]}"))
                continue
            cols.append(CompanyColumn(ticker=t, market=market.value, name=str(c.get("name") or t), status="ok"))
        todo = [c.ticker for c in cols if c.status == "ok"]
        if not todo:
            raise ComparisonAgentError("No company had price data, so nothing could be compared")

        snaps = compare_stocks(self.provider, [symbols[t] for t in todo], market, period)
        snap_by = dict(zip(todo, snaps))
        try:
            bh = self.provider.get_benchmark_history(market, HISTORY_PERIOD)
            bb = [b for b in bh.bars if b.close is not None]
            bench: Any = (bh.name, bh.symbol, bh.note, [b.date for b in bb], [float(b.close) for b in bb])
            bench_source = [bh.source]
        except Exception as exc:  # no index: volatility vs the index is shown as not available, the rest still works
            bench, bench_source = f"The market index could not be retrieved ({exc})", []

        data: dict[str, dict[str, Any]] = {}
        gaps: list[str] = []
        sources: list[SourceInfo] = list(bench_source)
        risk_out: dict[str, dict[str, Any]] = {}
        for col in cols:
            if col.status == "ok" and snap_by[col.ticker].status != "ok":
                col.status, col.reason = "unavailable", snap_by[col.ticker].error or "price analysis failed"

        def work(t: str) -> tuple[str, dict[str, Any], list[SourceInfo], list[str], dict[str, Any] | None]:
            s, sym = snap_by[t], symbols[t]
            ps = price_summaries.get(t) or {}
            d: dict[str, Any] = {"period_return": ps.get("period_return", s.period_return), "last_close": ps.get("last_close", s.last_close), "trend_20d": s.ml_trend.display if s.ml_trend else None,
                                 "rule_signal": (s.rule_signal or "").replace("_", " ") or None, "rsi": s.rsi_14,
                                 "macd": {"above_signal": "above signal line", "below_signal": "below signal line"}.get(s.macd_state or "")}
            if s.series:
                dd = analyze_drawdown([p.date for p in s.series], [p.close for p in s.series])
                d["max_drawdown"] = dd.max_drawdown
            notes: list[str] = []
            r, src, why = self._risk_measures(sym, market, bench)
            d.update(r)
            if why:
                notes.append(f"{t}: {why}")
            f, fsrc, fwhy = self._fundamentals(sym, market, s.last_close)
            d.update(f)
            if fwhy:
                notes.append(f"{t}: {fwhy}")
            risk = None
            if with_risk:
                try:
                    risk = self._risk_agent(sym, market, period)
                    d.update({k: risk[k] for k in ("risk_level", "risk_points", "reliability", "risk_conflicts")})
                    d["var_95"], d["beta"] = risk["var_95"], risk["beta"] if risk["beta"] is not None else d.get("beta")
                except Exception as exc:
                    notes.append(f"{t}: risk analysis not available ({exc})")
            return t, d, src + fsrc + (risk or {}).get("sources", []), notes, risk

        ok_cols = [c for c in cols if c.status == "ok"]
        with ThreadPoolExecutor(max_workers=max(1, len(ok_cols))) as pool:
            for t, d, src, notes, risk in map_with_context(pool, lambda c: work(c.ticker), ok_cols):
                data[t] = d
                sources += src
                gaps += notes
                if risk:
                    risk_out[t] = {k: v for k, v in risk.items() if k != "sources"}
        for c in cols:
            if c.status == "unavailable":
                gaps.append(f"{c.ticker} is unavailable in the comparison: {c.reason}")
        if with_risk and risk_out:
            gaps.append("The risk assessment of each company ran without news (news is not part of a comparison), so its research reliability is lower than in a full analysis.")
        if len([c for c in cols if c.status == "ok"]) < 2:
            gaps.append("Fewer than two companies had data, so there is nothing to put side by side.")

        shown = [c for c in cols]  # unavailable companies keep their column, with empty values
        rows = build_rows(shown, data, with_risk)
        ok_only = [c for c in cols if c.status == "ok"]
        notes = build_notes(ok_only, data, focus)
        seen, uniq = set(), []
        for s in sources:
            k = (s.source_type, s.url, s.title)
            if k not in seen:
                seen.add(k)
                uniq.append(s)
        stocks = [s for s in snaps if s.status == "ok"]
        as_of = max((s.last_date for s in stocks if s.last_date), default=None)
        return ComparisonAgentOutput(
            ticker=str(companies[0]["ticker"]), market=market.value, period=period.value, as_of=as_of, companies=cols,
            groups=order_groups(focus, with_risk), rows=rows, notes=notes, focus=focus, stocks=stocks, risk=risk_out, data_gaps=gaps, sources=uniq)
