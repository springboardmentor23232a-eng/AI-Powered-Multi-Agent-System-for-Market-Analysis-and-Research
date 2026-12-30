"""Feature 7: overall risk level (transparent points table), research reliability, uncertainty and limitations."""

from app.ml.registry import model_metadata
from app.risk.text import disagreement_text, plural
from app.risk.types import (Conflict, DataIssue, DrawdownAnalysis, PeerRiskCheck, PointsRow, Reliability, RiskAssessment,
                            RiskCheck, SectorRisk, VolatilityAnalysis)

# ---- overall risk points (a higher total means higher risk) ----
VOL_POINTS = {"Low": 0, "Moderate": 1, "High": 2, "Very high": 3}
DD_MODERATE = -0.25  # worst fall deeper than this adds 1 point ...
DD_SEVERE = -0.40  # ... deeper than this adds 2
CURRENT_DD_POINT = -0.20  # currently 20% or more below the 1-year high adds 1
FIN_POINTS = {"high": 2, "medium": 1, "low": 0}
FIN_MAX = 4
SECTOR_ELEVATED_POINT = 1  # sector table marks the sector as cyclical / regulated / commodity-linked
SECTOR_PEER_POINT = 1  # two or more peer-relative checks flagged
CONFLICT_POINTS = {"high": 2, "medium": 1, "low": 0}
CONFLICT_MAX = 3
LEVEL_BANDS = [(3, "Low"), (6, "Moderate"), (9, "Elevated")]  # total up to 3 = Low, 6 = Moderate, 9 = Elevated, above = High
LEVEL_TABLE = ["0-3 points: Low", "4-6 points: Moderate", "7-9 points: Elevated", "10-15 points: High"]
MAX_POINTS = 3 + 3 + FIN_MAX + 2 + CONFLICT_MAX

# ---- reliability penalties (a higher total means less reliable) ----
RELIABILITY_BANDS = [(1, "High"), (3, "Medium")]  # penalty up to 1 = High, 3 = Medium, above = Low
RELIABILITY_TABLE = ["0-1 penalty points: High", "2-3 penalty points: Medium", "4 or more penalty points: Low"]
MISSING_AGENT_PENALTY_MAX = 2
FRESHNESS_MAX = 2
AGREEMENT_MAX = 2
COVERAGE_MAX = 1


def assess_risk(vol: VolatilityAnalysis, dd: DrawdownAnalysis, fin: list[RiskCheck], sector: SectorRisk,
                peers: list[PeerRiskCheck], conflicts: list[Conflict]) -> RiskAssessment:
    rows: list[PointsRow] = []
    # volatility
    vp = VOL_POINTS.get(vol.level, 0)
    rows.append(PointsRow(factor="Volatility", points=vp, max_points=3,
                          reason=(f"1-year volatility {vol.vol_1y * 100:.1f}% is {vol.level}" if vol.vol_1y is not None else "Not assessed: volatility unavailable")))
    # drawdown
    mdd, cur = dd.max_drawdown, dd.current_drawdown_from_1y_high
    dp = 0
    parts = []
    if mdd is not None:
        dp += 2 if mdd < DD_SEVERE else 1 if mdd < DD_MODERATE else 0
        parts.append(f"worst fall {mdd * 100:.1f}%" + (f" ({dd.window_label})" if getattr(dd, "window_label", "") else ""))
    if cur is not None and cur <= CURRENT_DD_POINT:
        dp += 1
        parts.append(f"currently {-cur * 100:.1f}% below its 1-year high")
    rows.append(PointsRow(factor="Drawdown", points=dp, max_points=3, reason=", ".join(parts) if parts else "Not assessed: drawdown unavailable"))
    # financial
    flagged = [c for c in fin if c.status == "flagged"]
    checked = [c for c in fin if c.status in ("flagged", "ok")]
    fp = min(FIN_MAX, sum(FIN_POINTS[c.severity or "low"] for c in flagged))
    rows.append(PointsRow(factor="Financial flags", points=fp, max_points=FIN_MAX,
                          reason=(f"{len(flagged)} of {len(checked)} checks flagged ({', '.join(c.name for c in flagged)})" if flagged
                                  else f"No flags in {len(checked)} checks" if checked else "Not assessed: no financial checks could run")))
    # sector
    sp, why = 0, []
    if sector.elevated:
        sp += SECTOR_ELEVATED_POINT
        why.append(f"{sector.sector_label} is typically cyclical, regulated or commodity-linked (background knowledge)")
    pf = [p for p in peers if p.flagged]
    if len(pf) >= 2:
        sp += SECTOR_PEER_POINT
        why.append(f"{len(pf)} peer-relative checks flagged ({', '.join(p.metric for p in pf)})")
    rows.append(PointsRow(factor="Sector", points=sp, max_points=2, reason="; ".join(why) if why else "Sector not marked elevated and fewer than 2 peer flags"))
    # conflicts
    cp = min(CONFLICT_MAX, sum(CONFLICT_POINTS[c.severity] for c in conflicts))
    counts = {s: sum(c.severity == s for c in conflicts) for s in ("high", "medium", "low")}
    rows.append(PointsRow(factor="Conflicting findings", points=cp, max_points=CONFLICT_MAX,
                          reason=(f"{disagreement_text(len(conflicts))}: {counts['high']} high, {counts['medium']} medium, {counts['low']} low" if conflicts
                                  else disagreement_text(0))))
    total = sum(r.points for r in rows)
    level = next((lab for upper, lab in LEVEL_BANDS if total <= upper), "High")
    return RiskAssessment(level=level, total_points=total, max_points=MAX_POINTS, rows=rows, level_table=LEVEL_TABLE)  # type: ignore[arg-type]


def assess_reliability(issues: list[DataIssue], conflicts: list[Conflict], agents_available: dict[str, bool]) -> Reliability:
    ids = {i.id for i in issues}
    rows: list[PointsRow] = []
    missing = [k for k, ok in agents_available.items() if not ok]
    cp = min(MISSING_AGENT_PENALTY_MAX, len(missing))
    rows.append(PointsRow(factor="Completeness (agents)", points=cp, max_points=MISSING_AGENT_PENALTY_MAX,
                          reason=f"{len(missing)} of {len(agents_available)} agents missing: {', '.join(missing)}" if missing else "All agents returned results"))
    fresh = [("stale_prices", "price data out of date"), ("old_statements", "financial statements old"), ("old_news", "news old")]
    hit = [t for k, t in fresh if k in ids]
    rows.append(PointsRow(factor="Freshness", points=min(FRESHNESS_MAX, len(hit)), max_points=FRESHNESS_MAX,
                          reason="; ".join(hit) if hit else "Prices, statements and news are recent enough"))
    ap = 2 if any(c.severity == "high" for c in conflicts) else 1 if any(c.severity == "medium" for c in conflicts) else 0
    rows.append(PointsRow(factor="Agreement between agents", points=ap, max_points=AGREEMENT_MAX,
                          reason=disagreement_text(len(conflicts))))
    gaps = [t for k, t in (("short_history", "short price history"), ("missing_fields", "missing statement fields"), ("imputed_inputs", "filled-in model inputs"),
                           ("no_benchmark", "no market index data"), ("dataset_provider", "offline dataset (prices only)")) if k in ids]
    rows.append(PointsRow(factor="Data coverage", points=min(COVERAGE_MAX, len(gaps)), max_points=COVERAGE_MAX,
                          reason="; ".join(gaps) if gaps else "No coverage gaps found"))
    pen = sum(r.points for r in rows)
    level = next((lab for upper, lab in RELIABILITY_BANDS if pen <= upper), "Low")
    reasons = [f"{r.factor}: {r.reason}" for r in rows]
    return Reliability(level=level, penalty=pen, rows=rows, reasons=reasons, level_table=RELIABILITY_TABLE)  # type: ignore[arg-type]


def build_uncertainty(reliability: Reliability, conflicts: list[Conflict], issues: list[DataIssue], vol: VolatilityAnalysis) -> list[str]:
    out = [f"Research reliability is {reliability.level.lower()} ({plural(reliability.penalty, 'penalty point')}); see the reasons listed with it."]
    if conflicts:
        out.append(f"The findings disagree on {plural(len(conflicts), 'point')}. The agents were not forced to agree, so the overall reading is less certain than any single finding.")
    else:
        out.append("No disagreement between findings was detected, but agreement between rule-based readings is not proof that they are right.")
    hi = [i for i in issues if i.severity == "high"]
    if hi:
        out.append(f"{len(hi)} high-severity data problem(s) (" + "; ".join(i.what for i in hi) + ") limit how far the numbers can be trusted.")
    if vol.trading_days and vol.trading_days < 750:
        out.append(f"Only {vol.trading_days} trading days of prices were used, so the measured risk may not include rarer, larger events.")
    out.append("Risk figures describe the past. Markets can move beyond any historical range, and events that never happened in the sample cannot appear in it.")
    return out


def build_limitations(*, news=None, fundamental=None, technical=None, provider_name: str = "") -> list[str]:
    out = ["Past data does not guarantee the future: volatility, drawdown, VaR and scenario ranges are calculated from historical prices only.",
           "Scenario ranges are historical percentiles of this stock's own returns, not forecasts; stress tests are illustrations of past or assumed moves.",
           "Thresholds for volatility levels, financial flags and the points tables are rules of thumb chosen for this tool (all are shown); other thresholds would give different results.",
           "Sector risks are general background knowledge, not data about this company.",
           "A disagreement between findings is a prompt to look closer, not a verdict about which one is right.",
           "Yahoo Finance data can be delayed, revised or incomplete: annual statements arrive months after year-end, news is a sample of headlines, and some fields are missing for some companies."]
    if "dataset" in provider_name.lower():
        out.append("The offline NIFTY-50 dataset contains prices only (to April 2021); financial and news findings are unavailable with it.")
    trend = model_metadata("trend_model")
    if trend and technical is not None and getattr(technical.analysis, "ml_trend", None) is not None:
        out.append(f"The trend model ({trend['algorithm']}) scored {trend['test_accuracy'] * 100:.1f}% on held-out NIFTY-50 data; it describes the last "
                   f"{trend.get('window_days', 20)} trading days and does not predict prices.")
    stab = model_metadata("stability_model")
    if stab and fundamental is not None and fundamental.metrics.stability_model is not None and fundamental.metrics.stability_model.available:
        tm = stab.get("test_metrics", {})
        out.append(f"The financial stability model ({stab['algorithm']}) scored {tm.get('accuracy', 0) * 100:.1f}% accuracy, but its balanced accuracy was only "
                   f"{tm.get('balanced_accuracy', 0) * 100:.0f}% because distressed companies are rare; it was trained on Taiwanese companies from 1999-2009.")
    if news is not None and news.status == "available":
        sm = model_metadata("news_sentiment")
        if news.sentiment_method == "trained model" and sm:
            out.append(f"News sentiment uses a trained model ({sm['algorithm']}, {sm['test_accuracy'] * 100:.1f}% test accuracy) trained on Finnish company news sentences; accuracy on current headlines is likely lower.")
        else:
            out.append("News sentiment uses a word-list (lexicon) reading of headlines, which cannot understand context or sarcasm.")
    return out
