"""Feature 4: find disagreements between the agents' conclusions instead of ignoring them.

Each conclusion is mapped to positive / negative / neutral / unavailable; every positive-vs-negative pair is reported with
what each side said (with numbers), why it matters and a severity. Nothing is averaged away.
"""

from app.risk import materiality as mat
from app.risk.text import disagreement_text
from app.risk.types import AgentSignal, Conflict, ConflictReport, Stance

HIGH_VOL_LEVELS = {"High", "Very high"}  # volatility levels that make the market-risk signal negative
MIN_DIRECTIONAL_SIGNALS = 2  # "all agents point the same way" needs at least this many signals with a direction

_PRICE = {"technical_indicators", "ml_trend"}
_FUNDAMENTAL = {"revenue_growth", "profitability", "stability"}
# The most important disagreement: price action or news is positive while the company's own reported health is negative
# (the project's example: technical analysis positive, fundamentals showing declining profitability).
_HIGH_POSITIVE = {"technical_indicators", "ml_trend", "news_sentiment"}
_HIGH_NEGATIVE = {"profitability", "stability"}
STABLE_POSITIVE_MAX_RISK = 0.25  # a "stable" reading counts as positive only if the distress probability is below this


def _pct(x: float) -> str:
    return f"{x * 100:.1f}%"


def extract_signals(technical=None, fundamental=None, news=None, volatility=None, drawdown=None) -> list[AgentSignal]:
    """Map the three agents' outputs and the market-risk numbers to signals. Missing agents give 'unavailable' signals."""
    sig: list[AgentSignal] = []

    # ---- technical ----
    if technical is None:
        sig.append(AgentSignal(key="technical_indicators", agent="Technical", stance="unavailable", statement="Technical analysis was not available"))
        sig.append(AgentSignal(key="ml_trend", agent="Technical", stance="unavailable", statement="Trend model was not available"))
    else:
        a = technical.analysis
        s = a.signals
        stance: Stance = {"upward": "positive", "downward": "negative", "mixed": "neutral"}.get(s.overall_signal, "unavailable")
        ret = f", {a.period} return {_pct(a.trend.period_return)}" if a.trend.period_return is not None else ""
        sig.append(AgentSignal(key="technical_indicators", agent="Technical", stance=stance,
                               statement=f"Technical indicators over {a.period} read {s.overall_signal} ({len(s.bullish)} bullish vs {len(s.bearish)} bearish signals{ret})"))
        ml = a.ml_trend
        if ml is None:
            sig.append(AgentSignal(key="ml_trend", agent="Technical", stance="unavailable", statement="The trend model did not give a reading"))
        else:
            st: Stance = {"rising": "positive", "dropping": "negative", "stable": "neutral"}.get(ml.label, "unavailable")
            sig.append(AgentSignal(key="ml_trend", agent="Technical", stance=st,
                                   statement=f"The trend model describes the last {ml.window_days} trading days as {ml.display} (confidence {ml.confidence:.0%})"))

    # ---- fundamental ----
    if fundamental is None:
        for k, t in (("revenue_growth", "Revenue growth"), ("profitability", "Profitability trend"), ("stability", "Financial stability model")):
            sig.append(AgentSignal(key=k, agent="Fundamental", stance="unavailable", statement=f"{t} was not available"))
    else:
        m = fundamental.metrics
        g = m.growth
        # Revenue and profitability use the same materiality rules as the financial-risk list (risk/materiality.py)
        lg_val = g.revenue_growth_latest
        rmove = mat.revenue_move(lg_val) if lg_val is not None else None
        if rmove == "falling":  # the same test as the "Falling revenue" check in the risk list
            rs: Stance = "negative"
        elif g.revenue_trend == "growing":
            rs = "positive"
        elif g.revenue_trend in ("stable", "mixed", "declining") or rmove is not None:
            rs = "neutral"
        else:
            rs = "unavailable"
        lg = f" (latest year {_pct(lg_val)})" if lg_val is not None else ""
        word = "falling" if rs == "negative" else g.revenue_trend.replace("_", " ")
        sig.append(AgentSignal(key="revenue_growth", agent="Fundamental", stance=rs,
                               statement=f"Revenue trend is {word}{lg}" if rs != "unavailable" else "Revenue trend could not be assessed"))
        state, moves = mat.profitability_state(m.years)
        if state == "unavailable":
            sig.append(AgentSignal(key="profitability", agent="Fundamental", stance="unavailable", statement="Profitability trend needs two years of margins"))
        else:
            ps: Stance = {"declining": "negative", "improving": "positive", "steady": "neutral"}[state]
            parts = []
            for attr, label in (("net_margin", "net margin"), ("operating_margin", "operating margin")):
                two = [(y.period_end, getattr(y, attr, None)) for y in m.years if getattr(y, attr, None) is not None][-2:]
                if attr in moves:
                    mv = moves[attr]
                    word = {"falling": "falling", "improving": "improving", "stable": f"stable (change of {mv.points_text})"}[mv.direction]
                    parts.append(f"{label} {word}: {_pct(two[0][1])} (FY{two[0][0][:4]}) -> {_pct(two[1][1])} (FY{two[1][0][:4]})")
            sig.append(AgentSignal(key="profitability", agent="Fundamental", stance=ps,
                                   statement=f"Profitability is {state}: " + "; ".join(parts) + f"; earnings trend {g.earnings_trend.replace('_', ' ')}"))
        sm = m.stability_model
        if sm is not None and sm.available and sm.label:
            healthy = sm.label == "stable" and (sm.risk_probability is None or sm.risk_probability < STABLE_POSITIVE_MAX_RISK)
            sig.append(AgentSignal(key="stability", agent="Fundamental", stance="negative" if sm.label != "stable" else "positive" if healthy else "neutral",
                                   statement=f"The financial stability model reads {sm.display or sm.label} (distress probability {sm.risk_probability:.0%})"))
        else:
            sig.append(AgentSignal(key="stability", agent="Fundamental", stance="unavailable", statement="The financial stability model did not give a reading"))

    # ---- news ----
    if news is None or news.status != "available":
        sig.append(AgentSignal(key="news_sentiment", agent="News", stance="unavailable", statement="No usable recent news was retrieved"))
    else:
        o = news.overall
        ns: Stance = {"positive": "positive", "negative": "negative", "neutral": "neutral", "mixed": "neutral"}.get(o.label, "unavailable")
        sig.append(AgentSignal(key="news_sentiment", agent="News", stance=ns,
                               statement=f"News sentiment is {o.label} ({o.positive} positive, {o.negative} negative, {o.neutral} neutral of {o.total} items)"))

    # ---- market risk (this agent's own calculation) ----
    if volatility is None or volatility.vol_1y is None:
        sig.append(AgentSignal(key="market_risk", agent="Risk", stance="unavailable", statement="Price volatility could not be calculated"))
    else:
        lvl = volatility.level
        ms: Stance = "negative" if lvl in HIGH_VOL_LEVELS else "positive" if lvl == "Low" else "neutral"
        cd = drawdown.current_drawdown_from_1y_high if drawdown else None
        extra = f"; price is {_pct(-cd)} below its 1-year high" if cd is not None and cd < 0 else ""
        sig.append(AgentSignal(key="market_risk", agent="Risk", stance=ms,
                               statement=f"Price swings are {lvl.lower()} ({_pct(volatility.vol_1y)} annualised 1-year volatility{extra})"))
    return sig


def _why(a: AgentSignal, b: AgentSignal) -> str:
    keys = {a.key, b.key}
    if keys == {"technical_indicators", "ml_trend"}:
        return ("The longer-period indicators and the 20-day trend model look at different time horizons. A short-term move "
                "against the longer trend can be an early turn or just noise; the two should not be read as one signal.")
    if keys & _PRICE and keys & _FUNDAMENTAL:
        return ("Price action and the company's reported results point in different directions. Prices can run ahead of, or lag, "
                "reported fundamentals, so either the market is seeing something the statements do not yet show or the price "
                "may not be supported by the business. The disagreement is shown rather than averaged away.")
    if "news_sentiment" in keys and keys & _FUNDAMENTAL:
        return "Headlines and reported financials disagree. Headlines are quick and can be one-off; financial statements are slower but audited."
    if "news_sentiment" in keys and keys & _PRICE:
        return "The tone of recent news and the price trend disagree, so the market may not be reacting to the news, or the news is not what is driving the price."
    if "market_risk" in keys:
        return "A directional reading looks positive while price swings or falls are large (or the reverse), so even a correct direction can come with large temporary losses."
    return "Two findings from the same research disagree, so the overall picture is less certain than either one alone."


def find_conflicts(signals: list[AgentSignal], news=None) -> ConflictReport:
    conflicts: list[Conflict] = []
    for i, a in enumerate(signals):
        for b in signals[i + 1:]:
            if {a.stance, b.stance} != {"positive", "negative"}:
                continue
            keys = {a.key, b.key}
            kind = "horizon" if keys == {"technical_indicators", "ml_trend"} else "cross_agent" if a.agent != b.agent else "within_agent"
            pos, neg = (a, b) if a.stance == "positive" else (b, a)
            # market risk (volatility, drawdown) is not a directional claim, so disagreeing with it is only a low-severity note
            severity = "high" if pos.key in _HIGH_POSITIVE and neg.key in _HIGH_NEGATIVE else "low" if "market_risk" in keys else "medium"
            conflicts.append(Conflict(
                id=f"{a.key}__{b.key}", kind=kind, first=pos, second=neg, severity=severity,
                summary=f"{pos.agent} is positive but {neg.agent} is negative: {pos.statement}; {neg.statement}." if pos.agent != neg.agent
                else f"{pos.statement}; but {neg.statement}.",
                why_it_matters=_why(pos, neg),
            ))
    if news is not None:  # conflicts the News Agent already found between reports
        for nc in news.conflicts:
            conflicts.append(Conflict(
                id=f"news_{nc.kind}_{'_'.join(nc.item_ids)}", kind="within_agent",
                first=AgentSignal(key="news_reports", agent="News", stance="neutral", statement=nc.description),
                summary=f"News reports disagree: {nc.description}",
                why_it_matters="Reports on the same event differ, so the facts of the event are less certain until the company confirms them.",
                severity="medium" if nc.kind == "opposite_sentiment" else "low",
            ))
    rank = {"high": 0, "medium": 1, "low": 2}
    conflicts.sort(key=lambda c: rank[c.severity])
    directional = sum(s.stance in ("positive", "negative") for s in signals)
    if conflicts:
        summary = f"{disagreement_text(len(conflicts))}; each is listed with both sides."
    elif directional >= MIN_DIRECTIONAL_SIGNALS:
        summary = "All agents point the same way: no positive finding is contradicted by a negative one."
    else:
        summary = f"No disagreement found, but only {directional} of {len(signals)} findings gave a clear direction, so this is a weak check."
    return ConflictReport(signals=signals, conflicts=conflicts, all_agree=not conflicts and directional >= MIN_DIRECTIONAL_SIGNALS, summary=summary)
