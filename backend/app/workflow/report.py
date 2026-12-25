"""Formatting helpers for the research report, and `build_report`, a thin wrapper around the Report Generation Agent
(app/agents/report_agent.py, Module 8) for callers that want the Markdown only.

The report keeps three kinds of content apart: facts taken from a source, calculated metrics, and automated interpretation.
"""

from datetime import datetime
from typing import Any

METRIC_NAMES = {
    "pe_ratio": "P/E", "pb_ratio": "P/B", "roe": "ROE", "net_margin": "Net margin",
    "debt_to_equity": "Debt-to-equity", "revenue_growth": "Revenue growth",
}
DIGITS = {"last_close": 2, "rsi": 1, "beta": 2, "risk_points": 0, "risk_conflicts": 0}


def _pct(v: float | None) -> str:
    return "n/a" if v is None else f"{v * 100:.1f}%"


def _x(v: float | None) -> str:
    return "n/a" if v is None else f"{v:.2f}x"


def _num(v: float | None, digits: int = 2) -> str:
    return "n/a" if v is None else f"{v:,.{digits}f}"


def _big(v: float | None) -> str:
    if v is None:
        return "n/a"
    a, sign = abs(v), "-" if v < 0 else ""
    for scale, suffix in ((1e12, "T"), (1e9, "B"), (1e6, "M")):
        if a >= scale:
            return f"{sign}{a / scale:,.2f}{suffix}"
    return f"{sign}{a:,.0f}"


def _fmt_day(iso: str | None) -> str:
    if not iso:
        return "date not given"
    d = datetime.fromisoformat(iso.replace("Z", "+00:00"))
    return f"{d.day} {d:%b %Y}"


def _figure_text(figures: dict | None) -> str:
    if not figures:
        return ""
    labels = [f["text"] for k in ("money", "percentages", "eps") for f in figures.get(k, [])] + figures.get("periods", [])
    return ", ".join(labels)


def build_report(
    ticker: str,
    market: str,
    period: str,
    company_name: str | None,
    market_data: dict[str, Any] | None,
    fundamental: dict[str, Any] | None,
    failures: dict[str, str],
    sources: list[dict[str, Any]],
    technical: dict[str, Any] | None = None,
    news: dict[str, Any] | None = None,
    risk: dict[str, Any] | None = None,
    process: dict[str, Any] | None = None,
    supervisor_conflicts: list[dict[str, Any]] | None = None,
    comparison: dict[str, Any] | None = None,
    company_markets: dict[str, dict[str, Any]] | None = None,
) -> tuple[str, str, str]:
    """Return (markdown, summary, limitations) built by the Report Generation Agent."""
    from app.agents.report_agent import ReportGenerationAgent, ReportInput

    out = ReportGenerationAgent(render_pdf=False).run(ReportInput(
        ticker=ticker, market=market, period=period, company_name=company_name, market_data=market_data, fundamental=fundamental,
        failures=failures, sources=sources, technical=technical, news=news, risk=risk, process=process,
        supervisor_conflicts=supervisor_conflicts or [], comparison=comparison, company_markets=company_markets or {}))
    return out.markdown, out.summary, "\n".join(f"- {x}" for x in out.limitations)
