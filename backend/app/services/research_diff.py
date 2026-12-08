"""Deterministic Temporal Intelligence & Research Evolution engine.

Compares two immutable ResearchTask snapshots for the same (user, ticker, market)
without inventing causal links or conflating missing/unavailable data with resolved findings.
"""
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import AgentResult, Claim, Contradiction, ResearchTask, SourceDocument
from app.schemas.agents import AgentStatus

STATUS_NEW = "NEW"
STATUS_RESOLVED = "RESOLVED"
STATUS_PERSISTENT = "PERSISTENT"
STATUS_WORSENING = "WORSENING"
STATUS_IMPROVING = "IMPROVING"
STATUS_CHANGED = "CHANGED"
STATUS_INCOMPARABLE = "INCOMPARABLE"

_VOL_RANK = {"low": 0, "normal": 1, "elevated": 2, "high": 3}
_SIG_RANK = {"bearish": -1, "neutral": 0, "bullish": 1}


def _agent_map(db: Session, task_id) -> dict[str, AgentResult]:
    rows = db.scalars(select(AgentResult).where(AgentResult.task_id == task_id)).all()
    return {r.agent_name: r for r in rows}


def _is_ok(ar: AgentResult | None) -> bool:
    return ar is not None and ar.status == AgentStatus.success and isinstance(ar.output_json, dict)


def _claim_stats(db: Session, task_id) -> dict:
    claims = db.scalars(select(Claim).where(Claim.task_id == task_id)).all()
    total = len(claims)
    verified = sum(1 for c in claims if c.verified)
    sources = db.scalars(select(SourceDocument).where(SourceDocument.task_id == task_id)).all()
    latest_retrieved = max((s.retrieved_at for s in sources if s.retrieved_at), default=None)
    return {
        "total_claims": total,
        "verified_claims": verified,
        "evidence_percent": round(100.0 * verified / total, 1) if total else 0.0,
        "source_count": len(sources),
        "latest_retrieved_at": latest_retrieved.isoformat() if latest_retrieved else None,
    }


def _extract_currency(db: Session, task_id) -> str | None:
    claims = db.scalars(
        select(Claim).where(Claim.task_id == task_id, Claim.agent_name == "fundamental")
    ).all()
    for c in claims:
        if c.text.startswith("Currency: "):
            return c.text.removeprefix("Currency: ").strip().upper()
    return None


def _item(dimension: str, name: str, status: str, before=None, after=None, detail: str = "") -> dict:
    return {
        "dimension": dimension,
        "name": name,
        "status": status,
        "before": before,
        "after": after,
        "detail": detail,
    }


def compare_research_runs(db: Session, baseline: ResearchTask, current: ResearchTask) -> dict:
    if baseline.ticker != current.ticker or baseline.market != current.market:
        raise ValueError("Cannot compare research runs across different tickers or markets")

    b_agents = _agent_map(db, baseline.task_id)
    c_agents = _agent_map(db, current.task_id)
    b_stats = _claim_stats(db, baseline.task_id)
    c_stats = _claim_stats(db, current.task_id)

    b_cur = _extract_currency(db, baseline.task_id)
    c_cur = _extract_currency(db, current.task_id)
    currency_mismatch = bool(b_cur and c_cur and b_cur != c_cur)
    period_mismatch = baseline.requested_period != current.requested_period

    b_fund, c_fund = b_agents.get("fundamental"), c_agents.get("fundamental")
    b_fy = b_fund.output_json.get("fiscal_year") if _is_ok(b_fund) else None
    c_fy = c_fund.output_json.get("fiscal_year") if _is_ok(c_fund) else None
    fy_changed = bool(b_fy and c_fy and b_fy != c_fy)

    findings: list[dict] = []

    # 1. Agent signals
    for agent_name in ("fundamental", "technical", "news"):
        ba, ca = b_agents.get(agent_name), c_agents.get(agent_name)
        if not _is_ok(ba) or not _is_ok(ca):
            findings.append(_item(
                "signal",
                f"{agent_name}_signal",
                STATUS_INCOMPARABLE,
                ba.status.value if ba else "missing",
                ca.status.value if ca else "missing",
                f"{agent_name.capitalize()} agent was unavailable/failed in one of the runs",
            ))
            continue
        if agent_name == "fundamental" and currency_mismatch:
            findings.append(_item(
                "signal", "fundamental_signal", STATUS_INCOMPARABLE, b_cur, c_cur,
                f"Currency mismatch ({b_cur} vs {c_cur})",
            ))
            continue
        if agent_name == "technical" and period_mismatch:
            findings.append(_item(
                "signal", "technical_signal", STATUS_INCOMPARABLE,
                baseline.requested_period, current.requested_period,
                f"Analysis period mismatch ({baseline.requested_period} vs {current.requested_period})",
            ))
            continue
        bs = ba.output_json.get("signal")
        cs = ca.output_json.get("signal")
        if bs == cs:
            st = STATUS_PERSISTENT
        elif _SIG_RANK.get(cs, 0) > _SIG_RANK.get(bs, 0):
            st = STATUS_IMPROVING
        elif _SIG_RANK.get(cs, 0) < _SIG_RANK.get(bs, 0):
            st = STATUS_WORSENING
        else:
            st = STATUS_CHANGED
        findings.append(_item("signal", f"{agent_name}_signal", st, bs, cs, f"{agent_name}: {bs} -> {cs}"))

    # 2. Financial Health Intelligence
    if not _is_ok(b_fund) or not _is_ok(c_fund) or currency_mismatch:
        reason = f"Currency mismatch ({b_cur} vs {c_cur})" if currency_mismatch else "Fundamental analysis unavailable in one of the runs"
        findings.append(_item("financial_health", "health_signals", STATUS_INCOMPARABLE, None, None, reason))
    else:
        b_hs = {s.get("category"): s for s in (b_fund.output_json.get("health_signals") or []) if s.get("category")}
        c_hs = {s.get("category"): s for s in (c_fund.output_json.get("health_signals") or []) if s.get("category")}
        for cat in sorted(set(b_hs) | set(c_hs)):
            if cat in c_hs and cat not in b_hs:
                findings.append(_item("financial_health", cat, STATUS_NEW, None, c_hs[cat].get("severity"), c_hs[cat].get("description", "")))
            elif cat in b_hs and cat not in c_hs:
                findings.append(_item("financial_health", cat, STATUS_RESOLVED, b_hs[cat].get("severity"), None, f"{cat} no longer triggered in FY{c_fy}"))
            else:
                findings.append(_item("financial_health", cat, STATUS_PERSISTENT, b_hs[cat].get("severity"), c_hs[cat].get("severity"), c_hs[cat].get("description", "")))

    # 3. Market Behaviour Intelligence
    b_tech, c_tech = b_agents.get("technical"), c_agents.get("technical")
    if not _is_ok(b_tech) or not _is_ok(c_tech) or period_mismatch:
        reason = f"Analysis period mismatch ({baseline.requested_period} vs {current.requested_period})" if period_mismatch else "Technical analysis unavailable in one of the runs"
        findings.append(_item("market_behaviour", "volatility_regime", STATUS_INCOMPARABLE, None, None, reason))
    else:
        b_reg = (b_tech.output_json.get("market_behaviour") or {}).get("volatility_regime", {}).get("regime")
        c_reg = (c_tech.output_json.get("market_behaviour") or {}).get("volatility_regime", {}).get("regime")
        if b_reg is None or c_reg is None:
            findings.append(_item("market_behaviour", "volatility_regime", STATUS_INCOMPARABLE, b_reg, c_reg, "Volatility regime missing in one run"))
        elif b_reg == c_reg:
            findings.append(_item("market_behaviour", "volatility_regime", STATUS_PERSISTENT, b_reg, c_reg, f"Volatility regime remains {c_reg}"))
        elif _VOL_RANK.get(c_reg, 1) > _VOL_RANK.get(b_reg, 1):
            findings.append(_item("market_behaviour", "volatility_regime", STATUS_WORSENING, b_reg, c_reg, f"Volatility shifted {b_reg} -> {c_reg}"))
        else:
            findings.append(_item("market_behaviour", "volatility_regime", STATUS_IMPROVING, b_reg, c_reg, f"Volatility shifted {b_reg} -> {c_reg}"))

    # 4. Corporate Event Intelligence
    b_news, c_news = b_agents.get("news"), c_agents.get("news")
    if not _is_ok(b_news) or not _is_ok(c_news):
        findings.append(_item("corporate_events", "events", STATUS_INCOMPARABLE, None, None, "News agent unavailable in one of the runs"))
    else:
        b_ev = {(e.get("event_type"), e.get("title")): e for e in (b_news.output_json.get("corporate_events") or [])}
        c_ev = {(e.get("event_type"), e.get("title")): e for e in (c_news.output_json.get("corporate_events") or [])}
        for key in sorted(set(b_ev) | set(c_ev)):
            etype, title = key
            if key in c_ev and key not in b_ev:
                findings.append(_item("corporate_events", f"{etype}: {title}", STATUS_NEW, None, c_ev[key].get("event_date"), f"New {etype} event"))
            elif key in b_ev and key not in c_ev:
                findings.append(_item("corporate_events", f"{etype}: {title}", STATUS_RESOLVED, b_ev[key].get("event_date"), None, "Event no longer in active 30-day window"))
            else:
                findings.append(_item("corporate_events", f"{etype}: {title}", STATUS_PERSISTENT, b_ev[key].get("event_date"), c_ev[key].get("event_date"), "Event still within active window"))

    # 5. Hidden Risk & Disagreements
    b_risk, c_risk = b_agents.get("risk"), c_agents.get("risk")
    if not _is_ok(b_risk) or not _is_ok(c_risk) or period_mismatch:
        reason = f"Analysis period mismatch ({baseline.requested_period} vs {current.requested_period})" if period_mismatch else "Risk agent unavailable in one of the runs"
        findings.append(_item("hidden_risks", "risk_assessment", STATUS_INCOMPARABLE, None, None, reason))
    else:
        b_hr = {r.get("category"): r for r in (b_risk.output_json.get("hidden_risks") or []) if r.get("category")}
        c_hr = {r.get("category"): r for r in (c_risk.output_json.get("hidden_risks") or []) if r.get("category")}
        for cat in sorted(set(b_hr) | set(c_hr)):
            if cat in c_hr and cat not in b_hr:
                findings.append(_item("hidden_risks", cat, STATUS_NEW, None, c_hr[cat].get("severity"), c_hr[cat].get("description", "")))
            elif cat in b_hr and cat not in c_hr:
                findings.append(_item("hidden_risks", cat, STATUS_RESOLVED, b_hr[cat].get("severity"), None, f"Hidden risk '{cat}' no longer triggered"))
            else:
                findings.append(_item("hidden_risks", cat, STATUS_PERSISTENT, b_hr[cat].get("severity"), c_hr[cat].get("severity"), c_hr[cat].get("description", "")))

        b_con = {(x.agent_a, x.agent_b, x.description): x for x in db.scalars(select(Contradiction).where(Contradiction.task_id == baseline.task_id)).all()}
        c_con = {(x.agent_a, x.agent_b, x.description): x for x in db.scalars(select(Contradiction).where(Contradiction.task_id == current.task_id)).all()}
        for key in sorted(set(b_con) | set(c_con)):
            if key in c_con and key not in b_con:
                findings.append(_item("disagreements", f"{key[0]} vs {key[1]}", STATUS_NEW, None, c_con[key].severity, key[2]))
            elif key in b_con and key not in c_con:
                findings.append(_item("disagreements", f"{key[0]} vs {key[1]}", STATUS_RESOLVED, b_con[key].severity, None, f"Disagreement resolved: {key[2]}"))
            else:
                findings.append(_item("disagreements", f"{key[0]} vs {key[1]}", STATUS_PERSISTENT, b_con[key].severity, c_con[key].severity, key[2]))

    counts = {
        s: sum(1 for f in findings if f["status"] == s)
        for s in (STATUS_NEW, STATUS_RESOLVED, STATUS_PERSISTENT, STATUS_IMPROVING, STATUS_WORSENING, STATUS_CHANGED, STATUS_INCOMPARABLE)
    }
    incomparability_notes = []
    if currency_mismatch:
        incomparability_notes.append(f"Currency changed ({b_cur} vs {c_cur})")
    if period_mismatch:
        incomparability_notes.append(f"Analysis period changed ({baseline.requested_period} vs {current.requested_period})")
    if fy_changed:
        incomparability_notes.append(f"Fiscal year shifted (FY{b_fy} -> FY{c_fy})")

    return {
        "has_prior": True,
        "ticker": current.ticker,
        "market": current.market,
        "baseline_task": {
            "task_id": str(baseline.task_id),
            "created_at": baseline.created_at.isoformat(),
            "completed_at": baseline.completed_at.isoformat() if baseline.completed_at else None,
            "status": baseline.status.value if hasattr(baseline.status, "value") else str(baseline.status),
            "requested_period": baseline.requested_period,
            "fiscal_year": b_fy,
            **b_stats,
        },
        "current_task": {
            "task_id": str(current.task_id),
            "created_at": current.created_at.isoformat(),
            "completed_at": current.completed_at.isoformat() if current.completed_at else None,
            "status": current.status.value if hasattr(current.status, "value") else str(current.status),
            "requested_period": current.requested_period,
            "fiscal_year": c_fy,
            **c_stats,
        },
        "counts": counts,
        "incomparability_notes": incomparability_notes,
        "findings": findings,
    }

