"""Feature 6: one short line per step, written from the agent's real output (nothing that is not in it)."""

from typing import Any


def _pct(v: float | None) -> str:
    return "n/a" if v is None else f"{v * 100:.1f}%"


def market_data(out: dict[str, Any]) -> str:
    s = out["summary"]
    cur = s.get("currency") or ""
    return f"{s.get('observations')} daily bars, {s.get('first_date')} to {s.get('last_date')}, last close {s.get('last_close'):,.2f} {cur}".strip()


def technical(out) -> str:
    a = out.analysis
    rsi = a.latest.rsi_14
    parts = [f"RSI {rsi:.1f}" if rsi is not None else "RSI n/a", f"{a.signals.overall_signal} signals"]
    if a.ml_trend is not None:
        parts.append(f"20-day trend {a.ml_trend.display}")
    return ", ".join(parts)


def fundamental(out) -> str:
    m = out.metrics
    parts = [f"overall {out.interpretation.overall_assessment.replace('_', ' ')}", f"revenue {m.growth.revenue_trend.replace('_', ' ')}"]
    sm = m.stability_model
    if sm is not None and sm.available and sm.display:
        parts.append(f"stability model: {sm.display}")
    if out.peer_comparison is not None and out.peer_comparison.peers:
        parts.append(f"{len(out.peer_comparison.peers)} peer(s)")
    return ", ".join(parts)


def news(out) -> str:
    if out.status != "available" or not out.items:
        return "No recent news found"
    ov = out.overall
    label = {"positive": "net positive", "negative": "net negative", "neutral": "net neutral", "mixed": "mixed"}.get(ov.label, ov.label)
    return f"{len(out.items)} news item{'s' if len(out.items) != 1 else ''}, {label}"


def risk(out) -> str:
    n = len(out.conflicts.conflicts)
    return f"Risk: {out.overall_risk.level}, reliability {out.reliability.level}, {n} disagreement{'s' if n != 1 else ''}"


def report(sections: int) -> str:
    return f"Report built with {sections} sections"


def comparison(out) -> str:
    ok = [c.ticker for c in out.companies if c.status == "ok"]
    gone = [c.ticker for c in out.companies if c.status != "ok"]
    return f"Compared {', '.join(ok)}" + (f"; unavailable: {', '.join(gone)}" if gone else "") + f" on {len(out.rows)} measures"
