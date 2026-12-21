from datetime import datetime, timezone

import numpy as np
import pandas as pd

from app.risk.agent import analyze, conflicts, data_gaps, level, reliability, scale, scenarios

NOW = datetime(2026, 12, 15, tzinfo=timezone.utc)


def prices(n=500, vol=0.01, seed=3, end="2026-12-14"):
    c = 100 * np.exp(np.cumsum(np.random.default_rng(seed).normal(0.0005, vol, n)))
    return pd.DataFrame({"date": pd.bdate_range(end=end, periods=n), "open": c, "high": c, "low": c, "close": c, "volume": 1e6})


def series(nm_prev=0.20, nm=0.08, eg=-0.4, years=("2023-12-31", "2024-12-31")):
    return {"net_margin": {years[0]: nm_prev, years[1]: nm}, "debt_to_equity": {years[1]: 2.5}, "current_ratio": {years[1]: 0.9},
                         "interest_coverage": {years[1]: 1.5}, "revenue_growth": {years[1]: -0.05}, "earnings_growth": {years[1]: eg}, "cash_conversion": {years[1]: 0.5},
                         **{k: {years[1]: 1.0} for k in ("revenue", "net_income", "equity", "total_debt", "current_assets", "interest_expense")}}, list(years)


TECH_UP = {"verdict": "Upward trend", "bars_total": 900, "ml": {"available": True, "predictions": {"trend": {"probability": .7, "accuracy": .78, "baseline": .62}, "volatility": {"probability": .4, "accuracy": .64, "baseline": .53}}, "date_range": ["2010-01-01", "2016-12-30"]}}
FUND = {"signals": [{"area": "Growth", "tone": "positive", "text": ""}], "data_issues": [], "ml": {"available": False}}
NEWS = {"overall_label": "positive", "counts": {"positive": 6, "neutral": 2, "negative": 1}, "articles_used": 9, "events_summary": [], "conflicts": [], "uncertain": [], "official_count": 1,
        "as_of": "2026-12-13", "engine": {"engine": "finbert"}}


def test_scale_level():
    assert scale(.6, .15, .6) == 100 and scale(.8, 2.0, .8) == 100 and level(10) == "low" and level(70) == "high"


def test_spec_example_positive_technical_vs_declining_profitability():
    r = analyze(prices(), None, "x", *series(), {"sector": "Technology"}, "Yahoo", FUND, TECH_UP, NEWS, {}, "A", "NYSE", "A", now=NOW)
    top = [c for c in r["conflicts"] if c["severity"] == "high"]
    assert top and set(top[0]["agents"]) == {"Technical", "Fundamental"} and "declining profitability" in top[0]["text"]
    assert any(x["area"] == "Declining profitability" for x in r["financial"]["risks"])
    assert r["sector"]["name"] == "Technology" and len(r["sector"]["risks"]) == 3


def test_missing_and_outdated_information():
    old = prices(end="2016-12-30")
    r = analyze(old, None, "x", None, None, {}, "Kaggle", None, None, None, {"News": "no internet"}, "A", "NYSE", "A", now=NOW)
    kinds = {(g["kind"], g["item"]) for g in r["gaps"]}
    assert ("outdated", "Price data") in kinds and ("missing", "News analysis") in kinds and ("missing", "Sector") in kinds and ("missing", "Market index data") in kinds
    assert r["reliability"]["score"] < 60


def test_reliability_drops_with_disagreement():
    clean = analyze(prices(), prices(seed=4), "Idx", *series(.2, .21, 0.1), {"sector": "Energy"}, "Yahoo", FUND, TECH_UP, NEWS, {}, "A", "NYSE", "A", now=NOW)
    messy = analyze(prices(), prices(seed=4), "Idx", *series(), {"sector": "Energy"}, "Yahoo", FUND, TECH_UP, NEWS, {}, "A", "NYSE", "A", now=NOW)
    assert messy["reliability"]["score"] < clean["reliability"]["score"] and not clean["conflicts"]


def test_scenarios_ordered_and_stress_worse_than_base():
    r = pd.Series(np.random.default_rng(1).normal(0, .01, 500))
    rows, fan = scenarios(r, 100.0, 1.5, -0.4)
    by = {x["name"]: x for x in rows}
    assert by["Optimistic"]["median"] > by["Base case"]["median"] > by["Pessimistic"]["median"] > by["Market stress"]["median"]
    assert by["Market stress"]["p_loss_10"] > by["Base case"]["p_loss_10"] and len(fan["p50"]) == len(fan["days"])
