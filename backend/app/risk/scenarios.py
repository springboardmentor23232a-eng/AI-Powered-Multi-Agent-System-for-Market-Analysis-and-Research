"""Feature 6: alternative scenarios built from the stock's own history. These are historical ranges, not forecasts."""

import math
from collections.abc import Sequence

from app.risk.text import plural
from app.risk.types import ScenarioAnalysis, ScenarioBand, StressTest
from app.risk.volatility import percentile

HORIZONS = [("1 month", 21), ("3 months", 63)]  # trading days
BEAR_PCT, BASE_PCT, BULL_PCT = 10, 50, 90  # percentiles of the historical rolling returns
MIN_SAMPLES = 100  # fewer overlapping windows than this and no range is shown
STRESS_SIGMAS = 2.0  # "a 2-sigma move at current volatility"
STRESS_VOL_WINDOW = 20  # current volatility = the last 20 days, annualised
MARKET_FALL = -0.10  # the market-fall stress test
TRADING_DAYS = 252
NOTE = ("These are historical ranges, not forecasts. They show how this stock's own returns were distributed in the past "
        "(10th, 50th and 90th percentile of every rolling window); the future can fall outside them.")


def rolling_returns(closes: Sequence[float], horizon: int) -> list[float]:
    return [closes[i + horizon] / closes[i] - 1 for i in range(len(closes) - horizon) if closes[i] > 0]


def scenario_band(closes: Sequence[float], horizon: int):
    """(bear, base, bull, samples) returns from the closes' rolling `horizon`-day returns, or None if too few windows."""
    rets = rolling_returns(closes, horizon)
    if len(rets) < MIN_SAMPLES:
        return None
    return (percentile(rets, BEAR_PCT), percentile(rets, BASE_PCT), percentile(rets, BULL_PCT), len(rets))


def build_triggers(technical=None, fundamental=None, news=None, conflict_count: int = 0) -> list[str]:
    """'What could change this': each line is tied to something another agent actually found. Nothing else is added."""
    out: list[str] = []
    if news is not None:
        events = {e.event for e in news.event_summaries}
        if "earnings" in events:
            out.append("The news includes earnings coverage: the next results could move the price outside these ranges (from the News Agent).")
        if "regulatory" in events:
            out.append("The news mentions a regulatory matter: a ruling or new rule could change the outlook quickly (from the News Agent).")
        if "acquisition" in events or "deal_partnership" in events:
            out.append("The news mentions an acquisition or deal: its completion, terms or cancellation could change the price (from the News Agent).")
        if "guidance" in events:
            out.append("The news mentions company guidance: a revision could change expectations (from the News Agent).")
        if news.conflicts:
            out.append("Reports about the same news disagree: confirmation or a correction from the company could change how it is read (from the News Agent).")
    if fundamental is not None:
        m = fundamental.metrics
        sm = m.stability_model
        if sm is not None and sm.available and sm.label == "distress_risk":
            out.append("The stability model flags financial-distress risk: a debt refinancing or covenant problem could weigh heavily on the price (from the Fundamental Agent).")
        margins = [y.net_margin for y in m.years if y.net_margin is not None]
        if len(margins) >= 2 and margins[-1] < margins[-2]:
            out.append("Net margin fell in the latest year: the next annual results could confirm or reverse that decline (from the Fundamental Agent).")
        if m.growth.revenue_trend == "declining":
            out.append("Revenue has been declining: a return to growth, or further falls, would change the picture (from the Fundamental Agent).")
    if technical is not None:
        a = technical.analysis
        if a.ml_trend is not None and a.signals.overall_signal in ("upward", "downward") and \
                ((a.ml_trend.label == "rising" and a.signals.overall_signal == "downward") or (a.ml_trend.label == "dropping" and a.signals.overall_signal == "upward")):
            out.append("The short-term trend model and the longer indicators disagree: whichever one proves right over the coming weeks would settle the direction (from the Technical Agent).")
    if conflict_count:
        out.append(f"The agents disagree on {plural(conflict_count, 'point')}: new data resolving any of them would change the overall reading.")
    return out


def analyze_scenarios(dates: Sequence[str], closes: Sequence[float], *, currency: str | None, max_drawdown: float | None,
                      vol_20d: float | None, beta: float | None, triggers: list[str]) -> ScenarioAnalysis:
    if len(closes) < 2:
        return ScenarioAnalysis(available=False, last_close=None, last_date=None, currency=currency, bands=[], stress_tests=[],
                                triggers=triggers, note=NOTE, unavailable_reason="No price history")
    last, last_date = closes[-1], dates[-1]
    bands: list[ScenarioBand] = []
    for label, h in HORIZONS:
        b = scenario_band(closes, h)
        if b is None:
            continue
        bear, base, bull, n = b
        bands.append(ScenarioBand(horizon=label, trading_days=h, samples=n, sample_period=f"{dates[0]} to {dates[-1]}",
                                  bear_return=bear, base_return=base, bull_return=bull,
                                  bear_price=last * (1 + bear), base_price=last * (1 + base), bull_price=last * (1 + bull)))
    stress: list[StressTest] = []
    if max_drawdown is not None:
        stress.append(StressTest(id="worst_drawdown", name="Repeat of its worst drawdown", status="computed", move=max_drawdown,
                                 price=last * (1 + max_drawdown),
                                 explanation=f"If the stock fell by as much as its worst past peak-to-trough fall ({max_drawdown * 100:.1f}%) from today's price."))
    else:
        stress.append(StressTest(id="worst_drawdown", name="Repeat of its worst drawdown", status="not_computed", explanation="No drawdown could be calculated."))
    if vol_20d is not None:
        sigma = vol_20d * math.sqrt(21 / TRADING_DAYS)  # one-month standard deviation from the last 20 days' volatility
        move = math.exp(-STRESS_SIGMAS * sigma) - 1
        stress.append(StressTest(id="two_sigma", name=f"A {STRESS_SIGMAS:g}-sigma fall at current volatility", status="computed", move=move,
                                 price=last * (1 + move),
                                 explanation=f"One month's standard deviation at the last {STRESS_VOL_WINDOW} days' volatility ({vol_20d * 100:.1f}% a year) is {sigma * 100:.1f}%; "
                                             f"a {STRESS_SIGMAS:g}-sigma fall is {move * 100:.1f}%. If returns were normally distributed (real returns are not) about 2% of months would be this bad or worse."))
    else:
        stress.append(StressTest(id="two_sigma", name=f"A {STRESS_SIGMAS:g}-sigma fall at current volatility", status="not_computed", explanation="Current volatility could not be calculated."))
    if beta is not None:
        move = beta * MARKET_FALL
        stress.append(StressTest(id="market_fall", name="Market falls 10% (beta-based)", status="computed", move=move, price=last * (1 + move),
                                 explanation=f"With a beta of {beta:.2f}, a 10% fall in the index would historically go with about a {move * 100:.1f}% move in this stock. Beta is an average of past behaviour, not a guarantee."))
    else:
        stress.append(StressTest(id="market_fall", name="Market falls 10% (beta-based)", status="not_computed", explanation="No beta was available (index data missing or too little overlap)."))
    return ScenarioAnalysis(available=bool(bands), last_close=last, last_date=last_date, currency=currency, bands=bands, stress_tests=stress,
                            triggers=triggers, note=NOTE,
                            unavailable_reason=None if bands else f"Fewer than {MIN_SAMPLES} overlapping windows of history, so no range is shown")
