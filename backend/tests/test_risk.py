"""Module 6: risk analysis (no network)."""

import math
import re
from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace as NS

import numpy as np
import pytest

from app.agents.fundamental_agent import FundamentalAnalysisAgent
from app.agents.news_agent import NewsAnalysisAgent
from app.agents.risk_agent import RiskAgentError, RiskAnalysisAgent
from app.agents.technical_agent import TechnicalAnalysisAgent
from app.fundamentals.analysis import FundamentalMetrics, GrowthSummary, Valuation, YearMetrics
from app.market_data.base import ProviderError
from app.ml.registry import ModelInfo, StabilityPrediction
from app.market_data.dataset_provider import DatasetProvider
from app.market_data.markets import AnalysisPeriod, Market
from app.risk import assessment
from app.risk.conflicts import extract_signals, find_conflicts
from app.risk.data_quality import business_days_between, check_data_quality
from app.risk.drawdown import analyze_drawdown, drawdown_episodes
from app.risk.financial_risk import check_financial_risks
from app.risk.scenarios import analyze_scenarios, build_triggers, rolling_returns, scenario_band
from app.risk.sector_risk import lookup_sector_risk, peer_relative_checks
from app.risk.types import AgentSignal
from app.risk.volatility import (analyze_volatility, beta_and_correlation, downside_deviation, historical_var, percentile,
                                 volatility_level)
from app.technicals.indicators import annualized_volatility, max_drawdown, rolling_volatility
from tests.conftest import csrf
from tests.fakes import FakeProvider

TODAY = date(2025, 7, 2)  # two days after the fake provider's last price bar (2025-06-30)


def _dates(n, end=date(2025, 6, 30)):
    out, d = [], end
    while len(out) < n:
        if d.weekday() < 5:
            out.append(d.isoformat())
        d -= timedelta(days=1)
    return out[::-1]


def _closes(returns, start=100.0):
    out = [start]
    for r in returns:
        out.append(out[-1] * (1 + r))
    return out


# ================= 1. volatility =================
def test_volatility_matches_independent_calculation():
    rng = np.random.default_rng(1)
    closes = _closes(rng.normal(0.0004, 0.012, 400))
    v = analyze_volatility(_dates(len(closes)), closes)
    logr = np.diff(np.log(closes))
    assert v.vol_1y == pytest.approx(np.std(logr[-252:], ddof=1) * math.sqrt(252))
    assert v.vol_20d == pytest.approx(np.std(logr[-20:], ddof=1) * math.sqrt(252))
    assert v.vol_60d == pytest.approx(np.std(logr[-60:], ddof=1) * math.sqrt(252))
    assert v.vol_1y == pytest.approx(annualized_volatility(closes[-253:]))
    assert v.rolling.stock[-1] == pytest.approx(round(rolling_volatility(closes, 20)[-1], 4))
    assert "401 trading days" in v.period_used and v.benchmark.status == "unavailable"


def test_constant_prices_have_zero_volatility_and_level_low():
    v = analyze_volatility(_dates(300), [50.0] * 300)
    assert v.vol_1y == 0 and v.level == "Low" and v.var_95_1d == 0 and v.downside_deviation_1y == 0


def test_volatility_levels_follow_cutoffs():
    assert [volatility_level(x) for x in (0.10, 0.25, 0.40, 0.60, None)] == ["Low", "Moderate", "High", "Very high", "Unavailable"]


def test_downside_deviation_and_var_on_known_series():
    rets = [0.01, -0.02, 0.03, -0.04] * 10  # 40 daily returns
    expected = math.sqrt(sum(min(r, 0) ** 2 for r in rets) / 40) * math.sqrt(252)
    assert downside_deviation(rets) == pytest.approx(expected)
    assert downside_deviation([0.01] * 40) == 0  # no falls, no downside risk
    assert downside_deviation([0.01] * 5) is None  # too few observations
    steps = [i / 1000 for i in range(-50, 50)]
    assert historical_var(steps) == pytest.approx(np.percentile(steps, 5))
    assert historical_var(steps) < 0 and historical_var([0.1] * 5) is None


def test_percentile_matches_numpy():
    xs = [3, 1, 4, 1, 5, 9, 2, 6, 5, 3, 5]
    for q in (0, 10, 50, 90, 100):
        assert percentile(xs, q) == pytest.approx(np.percentile(xs, q))
    assert percentile([], 50) is None


def test_beta_on_known_series():
    rng = np.random.default_rng(2)
    idx = rng.normal(0.0005, 0.01, 300)
    beta, corr = beta_and_correlation(list(2 * idx), list(idx))
    assert beta == pytest.approx(2.0) and corr == pytest.approx(1.0)
    beta, _ = beta_and_correlation(list(-0.5 * idx), list(idx))
    assert beta == pytest.approx(-0.5)
    assert beta_and_correlation([0.01] * 10, [0.02] * 10) == (None, None)  # too few days
    assert beta_and_correlation([0.01] * 100, [0.0] * 100) == (None, None)  # the index never moved


def test_volatility_vs_benchmark_and_ratio():
    rng = np.random.default_rng(3)
    idx = rng.normal(0.0003, 0.008, 400)
    dates = _dates(401)
    bench = ("Test index", "^T", None, dates, _closes(idx))
    v = analyze_volatility(dates, _closes(1.5 * idx), bench)
    b = v.benchmark
    assert b.status == "available" and b.name == "Test index" and b.aligned_days == 401
    assert b.beta == pytest.approx(1.5, rel=0.05) and b.correlation == pytest.approx(1.0, abs=0.01)  # compounding makes it near, not exact
    assert b.vol_ratio == pytest.approx(1.5, rel=0.05)
    assert any(x is not None for x in v.rolling.benchmark)


def test_benchmark_with_little_overlap_is_unavailable():
    dates = _dates(300)
    bench = ("Idx", "^I", None, dates[:30], [100.0 + i for i in range(30)])
    v = analyze_volatility(dates, _closes([0.001] * 299), bench)
    assert v.benchmark.status == "unavailable" and v.benchmark.beta is None and "overlap" in v.benchmark.reason


# ================= 2. drawdown =================
def test_drawdown_peak_trough_and_recovery():
    d = [f"2024-01-{i:02d}" for i in range(1, 11)]
    c = [10, 12, 9, 8, 12, 13, 10, 11, 14, 15]
    a = analyze_drawdown(d, c)
    w = a.worst
    assert a.max_drawdown == pytest.approx(-1 / 3) and a.max_drawdown == pytest.approx(max_drawdown(c))
    assert (w.peak_date, w.trough_date, w.recovered, w.recovery_date) == ("2024-01-02", "2024-01-04", True, "2024-01-05")
    assert w.days_peak_to_trough == 2 and w.days_to_recover == 1
    assert [round(e.depth, 3) for e in a.top] == [-0.333, -0.231]
    assert a.current_drawdown_from_1y_high == 0 and a.underwater.drawdown[-1] == 0


def test_drawdown_not_yet_recovered():
    c = [100, 120, 110, 90, 80, 95]
    a = analyze_drawdown(_dates(6), c)
    assert a.worst.recovered is False and a.worst.recovery_date is None and a.worst.days_to_recover is None
    assert a.worst.trough_price == 80 and a.max_drawdown == pytest.approx(80 / 120 - 1)
    assert a.current_drawdown_from_1y_high == pytest.approx(95 / 120 - 1)
    assert a.underwater.drawdown[1] == 0 and a.underwater.drawdown[4] == pytest.approx(-1 / 3, abs=1e-3)


def test_top_three_drawdowns_and_small_dips_ignored():
    c = [100, 90, 100, 100, 80, 100, 70, 100, 99.5, 100, 85, 100]
    eps = drawdown_episodes(_dates(len(c)), c)
    assert [round(e.depth, 2) for e in eps] == [-0.30, -0.20, -0.15, -0.10]  # the 0.5% dip is not an episode
    assert len(analyze_drawdown(_dates(len(c)), c).top) == 3


def test_drawdown_of_rising_prices_is_zero():
    a = analyze_drawdown(_dates(50), [100 + i for i in range(50)])
    assert a.max_drawdown == 0 and a.worst is None and a.top == []


# ================= 3. financial and sector risk =================
def _year(period, **kw):
    return YearMetrics(period_end=period, **kw)


def _metrics(years, sector="Technology", industry=None, stability=None):
    return FundamentalMetrics(ticker="T", market="NASDAQ", company_name="Test Co", sector=sector, industry=industry, currency="USD",
                              latest_period=years[-1].period_end if years else None, years=years,
                              growth=GrowthSummary(years_covered=len(years)), valuation=Valuation(), issues=[], stability_model=stability)


def _by_id(checks):
    return {c.id: c for c in checks}


def test_financial_checks_flag_each_rule():
    y0 = _year("2023-12-31", revenue=1000, net_margin=0.15, operating_margin=0.25, total_debt=100, free_cash_flow=50)
    y1 = _year("2024-12-31", revenue=800, revenue_growth=-0.2, net_margin=0.08, operating_margin=0.15, total_debt=160,
               free_cash_flow=-10, debt_to_equity=2.5, interest_coverage=1.2, current_ratio=0.6)
    c = _by_id(check_financial_risks(_metrics([y0, y1])))
    assert (c["debt_to_equity"].status, c["debt_to_equity"].severity, c["debt_to_equity"].value) == ("flagged", "high", 2.5)
    assert c["interest_coverage"].severity == "high" and c["current_ratio"].severity == "high"
    assert c["revenue_trend"].severity == "high" and c["net_margin_trend"].severity == "high"
    assert c["operating_margin_trend"].severity == "high"
    assert c["free_cash_flow"].severity == "medium" and c["rising_debt"].severity == "high"  # debt up 60%
    assert c["debt_to_equity"].period == "FY 2024" and c["debt_to_equity"].threshold and c["debt_to_equity"].explanation
    assert c["quick_ratio"].status == "not_checked"  # needs inventory, which is not retrieved


def test_financial_checks_ok_and_medium_boundaries():
    y0 = _year("2023-12-31", net_margin=0.10, operating_margin=0.2, total_debt=100, free_cash_flow=100)
    y1 = _year("2024-12-31", revenue_growth=0.05, net_margin=0.096, operating_margin=0.2, total_debt=105, free_cash_flow=90,
               debt_to_equity=1.5, interest_coverage=2.5, current_ratio=0.9)
    c = _by_id(check_financial_risks(_metrics([y0, y1])))
    assert [c[k].severity for k in ("debt_to_equity", "interest_coverage", "current_ratio")] == ["medium"] * 3
    assert c["revenue_trend"].status == "ok" and c["net_margin_trend"].status == "ok"
    assert c["free_cash_flow"].status == "ok" and c["rising_debt"].status == "ok"


def test_negative_fcf_two_years_is_high_and_falling_fcf_medium():
    base = dict(net_margin=0.1, operating_margin=0.2)
    c = _by_id(check_financial_risks(_metrics([_year("2023-12-31", free_cash_flow=-5, **base), _year("2024-12-31", free_cash_flow=-8, **base)])))
    assert c["free_cash_flow"].severity == "high"
    c = _by_id(check_financial_risks(_metrics([_year("2023-12-31", free_cash_flow=100, **base), _year("2024-12-31", free_cash_flow=60, **base)])))
    assert c["free_cash_flow"].severity == "medium" and "fell 40.0%" in c["free_cash_flow"].explanation


def test_small_margin_moves_are_stable_not_flagged():
    ys = [_year(f"202{i}-12-31", net_margin=m, operating_margin=0.2) for i, m in enumerate((0.12, 0.115, 0.11))]  # down 0.5 points, 4% of the margin
    c = _by_id(check_financial_risks(_metrics(ys)))
    assert c["net_margin_trend"].status == "ok"
    assert "stable" in c["net_margin_trend"].explanation and "-0.5 pts" in c["net_margin_trend"].explanation and "not flagged" in c["net_margin_trend"].explanation


def test_margin_materiality_points_or_relative():
    def flagged(v0, v1):
        ys = [_year("2023-12-31", net_margin=v0, operating_margin=0.2), _year("2024-12-31", net_margin=v1, operating_margin=0.2)]
        return _by_id(check_financial_risks(_metrics(ys)))["net_margin_trend"]
    assert flagged(0.20, 0.179).status == "flagged"  # 2.1 points
    assert flagged(0.20, 0.181).status == "ok"  # 1.9 points and 9.5% relative
    assert flagged(0.04, 0.0361).status == "ok"  # under 2 points and 9.75% of the earlier margin
    assert flagged(0.04, 0.0359).status == "flagged"  # more than 10% of the earlier margin although under 2 points
    assert flagged(0.20, 0.14).severity == "high" and flagged(0.20, 0.17).severity == "medium"


def test_revenue_and_debt_materiality():
    def chk(growth=None, debt=None):
        y0 = _year("2023-12-31", total_debt=100, net_margin=0.1, operating_margin=0.2)
        y1 = _year("2024-12-31", revenue_growth=growth, total_debt=debt if debt is not None else 100, net_margin=0.1, operating_margin=0.2)
        return _by_id(check_financial_risks(_metrics([y0, y1])))
    assert chk(growth=-0.029)["revenue_trend"].status == "ok" and "stable" in chk(growth=-0.029)["revenue_trend"].explanation
    assert chk(growth=-0.03)["revenue_trend"].severity == "medium" and chk(growth=-0.11)["revenue_trend"].severity == "high"
    assert chk(debt=109)["rising_debt"].status == "ok" and "stable (change of +9.0%" in chk(debt=109)["rising_debt"].explanation
    assert chk(debt=110)["rising_debt"].severity == "low" and chk(debt=125)["rising_debt"].severity == "medium" and chk(debt=150)["rising_debt"].severity == "high"


def test_risk_list_and_disagreement_box_use_one_definition_of_declining_profitability():
    """For every combination of margins, "Agents disagree" calls profitability declining exactly when the risk list flags a margin."""
    import itertools

    vals = [0.20, 0.19, 0.18, 0.15, 0.10, 0.04, 0.036, -0.02]
    for n0, n1, o0, o1 in itertools.product(vals, vals, (0.25, 0.20, 0.10), (0.25, 0.23, 0.18, 0.09)):
        ys = [_year("2023-12-31", net_margin=n0, operating_margin=o0), _year("2024-12-31", net_margin=n1, operating_margin=o1)]
        flagged = any(c.status == "flagged" for c in check_financial_risks(_metrics(ys)) if c.id in ("net_margin_trend", "operating_margin_trend"))
        fund = NS(metrics=NS(years=ys, growth=NS(revenue_trend="stable", revenue_growth_latest=0.0, earnings_trend="stable"), stability_model=None))
        stance = next(s for s in extract_signals(None, fund, None, None, None) if s.key == "profitability").stance
        assert (stance == "negative") == flagged, (n0, n1, o0, o1)
        if stance == "negative":
            assert "declining" in next(s for s in extract_signals(None, fund, None, None, None) if s.key == "profitability").statement
    # revenue: a fall the risk list does not flag is not negative in the box either
    for g in (-0.2, -0.05, -0.03, -0.029, -0.01, 0.0, 0.02, 0.05):
        y = [_year("2023-12-31", revenue=100, net_margin=0.1, operating_margin=0.2), _year("2024-12-31", revenue_growth=g, net_margin=0.1, operating_margin=0.2)]
        flagged = _by_id(check_financial_risks(_metrics(y)))["revenue_trend"].status == "flagged"
        fund = NS(metrics=NS(years=y, growth=NS(revenue_trend="declining", revenue_growth_latest=g, earnings_trend="stable"), stability_model=None))
        assert (next(s for s in extract_signals(None, fund, None, None, None) if s.key == "revenue_growth").stance == "negative") == flagged, g


def test_bank_checks_not_applicable():
    y0 = _year("2023-03-31", net_margin=0.2, operating_margin=0.3, debt_to_equity=9.0, total_debt=900)
    y1 = _year("2024-03-31", net_margin=0.2, operating_margin=0.3, debt_to_equity=9.5, total_debt=1500, revenue_growth=0.1)
    c = _by_id(check_financial_risks(_metrics([y0, y1], sector="Financial Services", industry="Banks - Regional")))
    for k in ("debt_to_equity", "interest_coverage", "current_ratio", "free_cash_flow", "rising_debt"):
        assert c[k].status == "not_applicable" and c[k].severity is None and "Does not apply" in c[k].explanation
    assert c["revenue_trend"].status == "ok"  # checks that do apply still run


def test_missing_inputs_are_not_checked_never_assumed():
    c = _by_id(check_financial_risks(_metrics([_year("2024-12-31")])))
    assert {x.status for x in c.values()} == {"not_checked"} and all(x.severity is None for x in c.values())
    none = check_financial_risks(None)
    assert len(none) == len(c) and all(x.status == "not_checked" for x in none)


def test_stability_model_distress_check():
    y = [_year("2024-12-31", net_margin=0.1, operating_margin=0.2)]
    model = ModelInfo(name="m", algorithm="a", test_accuracy=0.96, dataset="d")

    def sm(p):
        return StabilityPrediction(available=True, risk_probability=p, threshold=0.6, model=model)

    assert _by_id(check_financial_risks(_metrics(y, stability=sm(0.7))))["distress_model"].severity == "high"
    assert _by_id(check_financial_risks(_metrics(y, stability=sm(0.45))))["distress_model"].severity == "medium"
    assert _by_id(check_financial_risks(_metrics(y, stability=sm(0.1))))["distress_model"].status == "ok"
    na = StabilityPrediction(available=False, reason="banks excluded")
    d = _by_id(check_financial_risks(_metrics(y, stability=na)))["distress_model"]
    assert d.status == "not_checked" and "banks excluded" in d.explanation


def test_sector_lookup_and_fallback():
    cases = {("Technology", "Information Technology Services"): "it_services", ("Technology", "IT"): "it_services",
             ("Financial Services", "Banks - Regional"): "banks_financials", ("Energy", "Oil & Gas Integrated"): "energy",
             ("Healthcare", "Drug Manufacturers - General"): "pharma_healthcare", ("Consumer Cyclical", "Auto Manufacturers"): "auto",
             ("Consumer Defensive", "Household & Personal Products"): "fmcg_consumer", ("Basic Materials", "Steel"): "metals",
             ("Communication Services", "Telecom Services"): "telecom", ("Technology", "Consumer Electronics"): "tech_hardware",
             ("Real Estate", "REIT"): "generic", (None, None): "generic"}
    for (sector, industry), key in cases.items():
        r = lookup_sector_risk(sector, industry)
        assert r.key == key and r.risks and "background knowledge" in r.label
    assert lookup_sector_risk("Energy", None).elevated and not lookup_sector_risk("Technology", "IT").elevated


def test_peer_relative_checks():
    res = {p.id: p for p in peer_relative_checks(2.4, 0.04, 0.40, [1.0, 1.1, 0.9], [0.12, 0.10, 0.14], [0.22, 0.25, 0.20])}
    assert all(p.flagged for p in res.values()) and res["peer_debt_to_equity"].peer_median == 1.0
    res = {p.id: p for p in peer_relative_checks(1.0, 0.12, 0.22, [1.0, 1.1, 0.9], [0.12, 0.10, 0.14], [0.22, 0.25, 0.20])}
    assert not any(p.flagged for p in res.values())
    res = {p.id: p for p in peer_relative_checks(None, 0.1, None, [], [0.1], [])}
    assert not any(p.flagged for p in res.values())
    assert "Not checked" in res["peer_debt_to_equity"].note and res["peer_volatility"].peers_with_data == 0


# ================= 4. conflicts =================
def _tech(overall="upward", ml=None, period="1Y", ret=0.2):
    sig = NS(overall_signal=overall, bullish=["a", "b", "c"], bearish=["d"])
    mlt = None if ml is None else NS(label=ml, display=ml.title(), confidence=0.8, window_days=20)
    return NS(analysis=NS(signals=sig, ml_trend=mlt, period=period, trend=NS(period_return=ret)))


def _fund(margins=(0.15, 0.08), rev="growing", stability=None):
    years = [NS(period_end=f"{2023 + i}-12-31", net_margin=m) for i, m in enumerate(margins)]
    growth = NS(revenue_trend=rev, revenue_growth_latest=0.1, earnings_trend="declining")
    return NS(metrics=NS(years=years, growth=growth, stability_model=stability))


def _news(label="neutral", conflicts=()):
    return NS(status="available", overall=NS(label=label, positive=3, negative=1, neutral=2, total=6), conflicts=list(conflicts))


def _vol(level="Moderate", v=0.25):
    return NS(level=level, vol_1y=v)


def _dd(cur=-0.05):
    return NS(current_drawdown_from_1y_high=cur)


def test_document_example_positive_technicals_vs_declining_profitability():
    rep = find_conflicts(extract_signals(_tech("upward"), _fund(margins=(0.15, 0.08)), _news("neutral"), _vol(), _dd()))
    c = next(x for x in rep.conflicts if {x.first.key, x.second.key} == {"technical_indicators", "profitability"})
    assert c.severity == "high" and c.kind == "cross_agent"
    assert c.first.agent == "Technical" and c.second.agent == "Fundamental"
    assert "15.0%" in c.second.statement and "8.0%" in c.second.statement and "declining" in c.second.statement
    assert "3 bullish vs 1 bearish" in c.first.statement and c.why_it_matters
    assert not rep.all_agree and "disagreement" in rep.summary


def test_conflict_severity_and_stability_mapping():
    healthy = NS(available=True, label="stable", display="Stable", risk_probability=0.05)
    borderline = NS(available=True, label="stable", display="Stable", risk_probability=0.56)
    distress = NS(available=True, label="distress_risk", display="Distress risk", risk_probability=0.8)
    stance = lambda st: next(s for s in extract_signals(None, _fund(stability=st), None, None, None) if s.key == "stability").stance  # noqa: E731
    assert (stance(healthy), stance(borderline), stance(distress)) == ("positive", "neutral", "negative")
    # fundamentals fine but price falling: a medium note; price fine but fundamentals weak: high
    rep = find_conflicts(extract_signals(_tech("downward"), _fund(margins=(0.1, 0.1), rev="stable", stability=healthy), None, None, None))
    assert [c.severity for c in rep.conflicts] == ["medium"]
    rep = find_conflicts(extract_signals(_tech("upward"), _fund(margins=(0.1, 0.1), rev="stable", stability=distress), None, None, None))
    assert [c.severity for c in rep.conflicts] == ["high"]
    # market risk is not directional, so it only ever gives a low-severity conflict
    rep = find_conflicts(extract_signals(_tech("upward"), None, None, _vol("Very high", 0.6), _dd()))
    assert [c.severity for c in rep.conflicts] == ["low"]


def test_twenty_day_trend_vs_longer_indicators():
    rep = find_conflicts(extract_signals(_tech("upward", ml="dropping"), _fund(margins=(0.1, 0.1), rev="stable"), _news("neutral"), _vol(), _dd()))
    c = [x for x in rep.conflicts if x.kind == "horizon"]
    assert len(c) == 1 and c[0].first.key == "technical_indicators" and c[0].second.key == "ml_trend"
    assert "horizon" in c[0].why_it_matters and "last 20 trading days" in c[0].second.statement


def test_all_agents_agree():
    stable = NS(available=True, label="stable", display="Stable", risk_probability=0.05)
    sigs = extract_signals(_tech("upward", ml="rising"), _fund(margins=(0.10, 0.12), stability=stable), _news("positive"), _vol("Low", 0.15), _dd())
    rep = find_conflicts(sigs)
    assert rep.conflicts == [] and rep.all_agree and rep.summary.startswith("All agents point the same way")


def test_negative_news_vs_positive_technicals_and_high_volatility():
    rep = find_conflicts(extract_signals(_tech("upward"), None, _news("negative"), _vol("Very high", 0.6), _dd(-0.3)))
    pairs = {frozenset((c.first.key, c.second.key)) for c in rep.conflicts}
    assert frozenset({"technical_indicators", "news_sentiment"}) in pairs and frozenset({"technical_indicators", "market_risk"}) in pairs
    assert any("30.0% below its 1-year high" in s.statement for s in rep.signals if s.key == "market_risk")


def test_missing_agents_are_unavailable_not_conflicts():
    rep = find_conflicts(extract_signals(None, None, None, None, None))
    assert {s.stance for s in rep.signals} == {"unavailable"} and rep.conflicts == []
    assert not rep.all_agree and "weak check" in rep.summary


def test_news_conflicts_are_carried_over():
    nc = NS(kind="opposite_sentiment", item_ids=["a", "b"], description="Reports on earnings disagree")
    rep = find_conflicts([AgentSignal(key="news_sentiment", agent="News", stance="neutral", statement="x")], _news(conflicts=[nc]))
    assert len(rep.conflicts) == 1 and rep.conflicts[0].first.agent == "News" and "earnings disagree" in rep.conflicts[0].summary


# ================= 5. data quality =================
def _dq(**kw):
    base = dict(today=TODAY, last_bar_date="2025-07-01", n_bars=1200, first_bar_date="2020-07-01",
                provider_name="Yahoo Finance (yfinance)", technical=object(), fundamental=None,
                news=NS(status="available", items=[NS(published_at=datetime(2025, 6, 28, tzinfo=timezone.utc))]))
    base.update(kw)
    return {i.id: i for i in check_data_quality(**base)}


def test_business_days_between():
    assert business_days_between(date(2025, 6, 27), date(2025, 6, 30)) == 1  # Friday to Monday
    assert business_days_between(date(2025, 7, 1), date(2025, 7, 1)) == 0


def test_stale_prices_and_short_history():
    assert "stale_prices" not in _dq()
    i = _dq(last_bar_date="2025-06-20")["stale_prices"]
    assert i.severity == "medium" and "2025-06-20" in i.detail and i.effect
    assert _dq(last_bar_date="2021-04-30")["stale_prices"].severity == "high"
    s = _dq(n_bars=100, first_bar_date="2025-02-01")["short_history"]
    assert s.severity == "high" and "100 trading days" in s.detail
    assert "no_prices" in _dq(last_bar_date=None, first_bar_date=None, n_bars=0)


def _fnd(latest="2024-12-31", **kw):
    year = NS(period_end=latest, revenue=1, net_income=1, shareholders_equity=1, total_debt=1, free_cash_flow=1,
              interest_coverage=1, current_ratio=1, operating_margin=1)
    for k, v in kw.items():
        setattr(year, k, v)
    return NS(metrics=NS(latest_period=latest, latest=year, stability_model=None, issues=[], sector="Technology", industry=None))


def test_old_statements_missing_fields_and_imputed_inputs():
    assert "old_statements" not in _dq(fundamental=_fnd("2025-03-31"))
    old = _dq(fundamental=_fnd("2023-12-31"))["old_statements"]
    assert old.severity == "medium" and "2023-12-31" in old.detail
    assert _dq(fundamental=_fnd("2022-03-31"))["old_statements"].severity == "high"
    mf = _dq(fundamental=_fnd(total_debt=None, free_cash_flow=None, current_ratio=None))["missing_fields"]
    assert "total debt" in mf.detail and "free cash flow" in mf.detail and mf.severity == "medium"
    f = _fnd()
    f.metrics.stability_model = NS(available=True, imputed=["debt ratio", "roa"])
    assert "debt ratio" in _dq(fundamental=f)["imputed_inputs"].detail


def test_news_quality_issues():
    assert "no_news" in _dq(news=NS(status="unavailable", items=[]))
    now = datetime(2025, 6, 28, tzinfo=timezone.utc)
    ok = NS(status="available", items=[NS(published_at=now)])
    assert not {"no_news", "old_news", "undated_news"} & set(_dq(news=ok))
    old = NS(status="available", items=[NS(published_at=datetime(2025, 4, 1, tzinfo=timezone.utc))])
    assert "92 days" in _dq(news=old)["old_news"].detail
    undated = NS(status="available", items=[NS(published_at=now), NS(published_at=None)])
    assert "1 of 2" in _dq(news=undated)["undated_news"].detail


def test_failed_and_missing_agents_and_source_limits():
    q = _dq(technical=None, fundamental=None, news=None, failures={"fundamental_analysis": "No statements"})
    assert q["agent_failed_fundamental_analysis"].detail == "No statements" and q["agent_failed_fundamental_analysis"].severity == "high"
    assert "agent_missing_technical_analysis" in q and "agent_missing_news_analysis" in q
    d = _dq(provider_name="NIFTY-50 dataset (Kaggle, cleaned)")["dataset_provider"]
    assert "no financial statements and no news" in d.detail
    assert "no_benchmark" in _dq(benchmark_reason="index unavailable")


# ================= 6. scenarios =================
def test_scenario_percentiles_match_numpy():
    rng = np.random.default_rng(5)
    closes = _closes(rng.normal(0.0004, 0.012, 600))
    bear, base, bull, n = scenario_band(closes, 21)
    r = np.array(rolling_returns(closes, 21))
    assert n == len(r) == len(closes) - 21
    assert (bear, base, bull) == pytest.approx((np.percentile(r, 10), np.percentile(r, 50), np.percentile(r, 90)))
    assert bear < base < bull
    assert scenario_band(closes[:80], 63) is None  # too few windows


def test_scenarios_and_stress_tests():
    rng = np.random.default_rng(6)
    closes = _closes(rng.normal(0.0004, 0.012, 600), start=50)
    sc = analyze_scenarios(_dates(len(closes)), closes, currency="USD", max_drawdown=-0.4, vol_20d=0.3, beta=1.2, triggers=["t"])
    assert sc.available and [b.horizon for b in sc.bands] == ["1 month", "3 months"] and "not forecasts" in sc.note
    b = sc.bands[0]
    assert b.bear_price == pytest.approx(closes[-1] * (1 + b.bear_return)) and b.bear_price < b.base_price < b.bull_price
    st = {s.id: s for s in sc.stress_tests}
    assert st["worst_drawdown"].move == -0.4 and st["worst_drawdown"].price == pytest.approx(closes[-1] * 0.6)
    sigma = 0.3 * math.sqrt(21 / 252)
    assert st["two_sigma"].move == pytest.approx(math.exp(-2 * sigma) - 1)
    assert st["market_fall"].move == pytest.approx(-0.12)
    sc2 = analyze_scenarios(_dates(len(closes)), closes, currency="USD", max_drawdown=None, vol_20d=None, beta=None, triggers=[])
    assert {s.status for s in sc2.stress_tests} == {"not_computed"}


def test_scenarios_unavailable_for_short_history():
    c = _closes([0.01] * 60)
    sc = analyze_scenarios(_dates(len(c)), c, currency=None, max_drawdown=None, vol_20d=None, beta=None, triggers=[])
    assert not sc.available and sc.bands == [] and "Fewer than" in sc.unavailable_reason


def test_triggers_come_only_from_other_agents():
    assert build_triggers() == []
    news = NS(event_summaries=[NS(event="earnings"), NS(event="regulatory")], conflicts=[])
    t = build_triggers(None, None, news, 0)
    assert any("next results could move the price outside these ranges" in x for x in t) and any("regulatory" in x for x in t)
    f = _fund(margins=(0.15, 0.08), rev="declining")
    f.metrics.stability_model = NS(available=True, label="distress_risk")
    t = build_triggers(None, f, None, 2)
    assert any("distress" in x for x in t) and any("Net margin fell" in x for x in t) and any("2 points" in x for x in t)


# ================= 7. assessment =================
def _score(vol_level="Low", mdd=-0.1, cur=0.0, fin=(), elevated=False, peers_flagged=0, conflicts=()):
    vol = NS(level=vol_level, vol_1y=0.2)
    dd = NS(max_drawdown=mdd, current_drawdown_from_1y_high=cur)
    checks = [NS(status="flagged", severity=s, name=f"c{i}") for i, s in enumerate(fin)] + [NS(status="ok", severity="low", name="ok")]
    sector = NS(elevated=elevated, sector_label="X")
    peers = [NS(flagged=True, metric=f"m{i}") for i in range(peers_flagged)]
    return assessment.assess_risk(vol, dd, checks, sector, peers, [NS(severity=s) for s in conflicts])


def test_risk_level_points_table():
    low = _score()
    assert (low.level, low.total_points) == ("Low", 0)
    assert [r.factor for r in low.rows] == ["Volatility", "Drawdown", "Financial flags", "Sector", "Conflicting findings"]
    moderate = _score("High", mdd=-0.3, cur=-0.25, fin=("medium",))  # 2 + (1+1) + 1 = 5
    assert (moderate.total_points, moderate.level) == (5, "Moderate")
    elevated = _score("Very high", mdd=-0.5, cur=-0.3, fin=("medium",))  # 3 + 3 + 1 = 7
    assert (elevated.total_points, elevated.level) == (7, "Elevated")
    top = _score("Very high", mdd=-0.6, cur=-0.3, fin=("high", "high", "high"), elevated=True, peers_flagged=2, conflicts=("high", "high"))
    assert top.total_points == top.max_points == 15 and top.level == "High"
    assert "7-9 points: Elevated" in top.level_table


def test_reliability_table():
    ok = assessment.assess_reliability([], [], {"Technical": True, "Fundamental": True, "News": True})
    assert (ok.level, ok.penalty) == ("High", 0) and ok.reasons

    def iss(*ids):
        return [NS(id=i) for i in ids]

    mid = assessment.assess_reliability(iss("stale_prices"), [NS(severity="medium")], {"Technical": True, "Fundamental": True, "News": True})
    assert (mid.level, mid.penalty) == ("Medium", 2)
    low = assessment.assess_reliability(iss("stale_prices", "old_statements", "short_history"), [NS(severity="high")],
                                        {"Technical": True, "Fundamental": False, "News": False})
    assert (low.level, low.penalty) == ("Low", 2 + 2 + 2 + 1) and any("Fundamental" in r for r in low.reasons)


def test_limitations_read_model_accuracy_from_json_files():
    import json

    from app.ml.registry import MODEL_DIR

    trend_acc = json.loads((MODEL_DIR / "trend_model.json").read_text())["test_accuracy"]
    stab = json.loads((MODEL_DIR / "stability_model.json").read_text())["test_metrics"]
    tech = NS(analysis=NS(ml_trend=object()))
    fund = NS(metrics=NS(stability_model=NS(available=True)))
    text = " ".join(assessment.build_limitations(technical=tech, fundamental=fund, news=NS(status="available", sentiment_method="lexicon")))
    assert f"{trend_acc * 100:.1f}%" in text and f"{stab['accuracy'] * 100:.1f}%" in text and f"{stab['balanced_accuracy'] * 100:.0f}%" in text
    assert "Past data does not guarantee the future" in text and "lexicon" in text


# ================= agent =================
def _run(provider, ticker="ACME", market=Market.NASDAQ, **kw):
    p = AnalysisPeriod.ONE_YEAR
    tech = TechnicalAnalysisAgent(provider, None).run(ticker, market, p)
    fund = FundamentalAnalysisAgent(provider, None).run(ticker, market)
    news = NewsAnalysisAgent(provider).run(ticker, market)
    return RiskAnalysisAgent(provider).run(ticker, market, technical=tech, fundamental=fund, news=news, today=TODAY, **kw)


def test_risk_agent_end_to_end():
    r = _run(FakeProvider())
    assert r.agent == "risk_analysis" and r.generated_by == "rule-based" and "not investment advice" in r.disclaimer
    assert r.volatility.benchmark.status == "available" and r.volatility.benchmark.beta is not None and r.volatility.benchmark.vol_ratio
    assert r.drawdown.worst is not None and r.overall_risk.level in ("Low", "Moderate", "Elevated", "High")
    assert r.reliability.level in ("High", "Medium", "Low") and len(r.financial_risks) == 10
    assert r.scenarios.available and r.scenarios.bands and r.limitations and r.uncertainty
    assert {s.source_type for s in r.sources} == {"price_history", "benchmark_history"}
    assert r.sector_risks.key == "tech_hardware" and r.conflicts.signals
    assert r.model_dump(mode="json")["overall_risk"]["rows"]


def test_risk_agent_records_missing_agents_as_data_issues():
    r = RiskAnalysisAgent(FakeProvider()).run("ACME", Market.NASDAQ, failures={"fundamental_analysis": "boom"}, today=TODAY)
    ids = {i.id for i in r.data_issues}
    assert "agent_failed_fundamental_analysis" in ids and "agent_missing_technical_analysis" in ids and "agent_missing_news_analysis" in ids
    assert r.reliability.level in ("Medium", "Low") and all(c.status == "not_checked" for c in r.financial_risks)
    assert r.sector_risks.key == "tech_hardware"  # the sector came from the provider profile


def test_risk_agent_stale_prices_are_reported():
    r = RiskAnalysisAgent(FakeProvider()).run("ACME", Market.NASDAQ, today=date(2026, 12, 10))
    assert any(i.id == "stale_prices" for i in r.data_issues)


def test_risk_agent_survives_missing_benchmark():
    p = FakeProvider()
    p.get_benchmark_history = lambda *a, **k: (_ for _ in ()).throw(ProviderError("index offline"))
    r = RiskAnalysisAgent(p).run("ACME", Market.NASDAQ, today=TODAY)
    assert r.volatility.benchmark.status == "unavailable" and r.volatility.benchmark.beta is None
    assert any(i.id == "no_benchmark" for i in r.data_issues)
    assert next(s for s in r.scenarios.stress_tests if s.id == "market_fall").status == "not_computed"


def test_risk_agent_errors():
    with pytest.raises(RiskAgentError) as e:
        RiskAnalysisAgent(FakeProvider()).run("NOPE", Market.NASDAQ)
    assert e.value.not_found

    class Down(FakeProvider):
        def get_price_history(self, *a, **k):
            raise ProviderError("offline")

    with pytest.raises(RiskAgentError) as e2:
        RiskAnalysisAgent(Down()).run("ACME", Market.NASDAQ)
    assert not e2.value.not_found


def test_dataset_provider_benchmark_is_labelled_equal_weight(tmp_path):
    import gzip

    rows = ["symbol,company,industry,date,open,high,low,close,volume"]
    for sym in ("AAA", "BBB"):
        for i in range(30):
            d = (date(2021, 3, 1) + timedelta(days=i)).isoformat()
            px = 100 + i * (1 if sym == "AAA" else 2)
            rows.append(f"{sym},{sym} Ltd,IT,{d},{px},{px},{px},{px},1000")
    path = tmp_path / "d.csv.gz"
    path.write_bytes(gzip.compress("\n".join(rows).encode()))
    prov = DatasetProvider(path)
    bh = prov.get_benchmark_history(Market.NSE, AnalysisPeriod.THREE_MONTHS)
    assert "equal-weight" in bh.note.lower() and "not the official" in bh.note and bh.bars[0].close == 100.0
    assert bh.source.source_type == "benchmark_history" and bh.bars[-1].close > bh.bars[0].close
    with pytest.raises(Exception):
        prov.get_benchmark_history(Market.NASDAQ, AnalysisPeriod.THREE_MONTHS)


# ================= endpoint, workflow, report =================
def test_risk_endpoint_requires_auth(client):
    assert client.get("/api/market/ACME/risk", params={"market": "NASDAQ"}).status_code == 401


def test_risk_endpoint(auth_client):
    r = auth_client.get("/api/market/acme/risk", params={"market": "NASDAQ"})
    assert r.status_code == 200
    body = r.json()
    assert body["agent"] == "risk_analysis" and body["ticker"] == "ACME" and body["overall_risk"]["level"] and body["reliability"]["level"]
    assert auth_client.get("/api/research").json() == []  # nothing stored
    assert auth_client.get("/api/market/NOPE/risk", params={"market": "NASDAQ"}).status_code == 404
    assert auth_client.get("/api/market/bad ticker!/risk", params={"market": "NASDAQ"}).status_code == 422


def test_risk_endpoint_survives_missing_news(auth_client):
    r = auth_client.get("/api/market/RELIANCE/risk", params={"market": "NSE"})  # one fake year of statements, no news
    assert r.status_code == 200
    assert any(i["id"] == "no_news" for i in r.json()["data_issues"])


def test_risk_endpoint_provider_failure_is_502(auth_client, provider):
    provider.get_price_history = lambda *a, **k: (_ for _ in ()).throw(ProviderError("offline"))
    assert auth_client.get("/api/market/ACME/risk", params={"market": "NASDAQ"}).status_code == 502


def _pdf_text(data: bytes) -> str:
    fitz = pytest.importorskip("fitz")
    return " ".join(p.get_text() for p in fitz.open(stream=data, filetype="pdf"))


def test_research_task_has_completed_risk_result_and_report_sections(auth_client):
    task = auth_client.post("/api/research", json={"ticker": "ACME", "market": "NASDAQ"}, headers=csrf(auth_client)).json()
    detail = auth_client.get(f"/api/research/{task['task_id']}").json()
    assert detail["status"] == "Completed", detail["error_message"]
    agents = {a["agent_name"]: a for a in detail["agent_results"]}
    assert agents["risk_analysis"]["status"] == "completed" and agents["risk_analysis"]["output_json"]["overall_risk"]["level"]
    assert [a["agent_name"] for a in detail["agent_results"]][-2:] == ["risk_analysis", "report_agent"]  # the report agent runs last
    assert any(s["source_type"] == "benchmark_history" for s in detail["source_documents"])

    md = detail["report"]["report_content"]
    assert "## Conflicting findings" in md and "## Risk assessment" in md
    assert md.index("## Company overview") < md.index("## Risk assessment") < md.index("## Conflicting findings") < md.index("## Data limitations and uncertainty")
    assert "overall risk level:" in md and "research reliability:" in md and "### Drawdown" in md and "### Volatility" in md
    assert "Scenarios (historical ranges, not forecasts)" in md and "**Calculated" in md and "**Automated interpretation" in md and "**Fact" in md
    limits = md.split("## Data limitations and uncertainty")[1].split("## Sources")[0]
    assert "Risk data" in limits and "Limitation: Past data does not guarantee the future" in limits and "Uncertainty:" in limits
    assert "## Research process" in md and "The Supervisor Agent (Module 7) is not" not in md and "Risk analysis (Module 6)" not in md

    pdf = auth_client.get(f"/api/research/{task['task_id']}/report.pdf")
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")
    text = re.sub(r"\s+", " ", _pdf_text(pdf.content))
    assert "Risk assessment" in text and "Conflicting findings" in text and "maximum drawdown" in text.lower()
    assert "historical ranges, not forecasts" in text and "not investment advice" in text.lower()


def test_research_risk_failure_does_not_fail_the_task(auth_client, monkeypatch):
    def boom(self, *a, **k):
        raise RiskAgentError("risk offline")

    monkeypatch.setattr(RiskAnalysisAgent, "run", boom)
    task = auth_client.post("/api/research", json={"ticker": "ACME", "market": "NASDAQ"}, headers=csrf(auth_client)).json()
    detail = auth_client.get(f"/api/research/{task['task_id']}").json()
    assert detail["status"] == "Completed"
    assert next(a for a in detail["agent_results"] if a["agent_name"] == "risk_analysis")["status"] == "failed"
    md = detail["report"]["report_content"]
    assert "Risk analysis unavailable: risk offline" in md and "## Conflicting findings" in md


def test_report_builds_without_risk():
    from app.workflow.report import build_report

    md, _summary, _limits = build_report("ACME", "NASDAQ", "1Y", "Acme", None, None, {"risk_analysis": "x"}, [])
    assert "## Conflicting findings" in md and "## Risk assessment" in md


def test_penalty_points_grammar():
    from app.risk.assessment import build_uncertainty
    from app.risk.text import plural
    from app.risk.types import Reliability

    assert plural(1, "penalty point") == "1 penalty point" and plural(2, "penalty point") == "2 penalty points" and plural(0, "penalty point") == "0 penalty points"
    text = lambda n: build_uncertainty(Reliability(level="Medium", penalty=n, rows=[], reasons=[], level_table=[]), [], [], NS(level="Low", vol_1y=0.1, trading_days=1300))[0]  # noqa: E731
    assert "(1 penalty point)" in text(1) and "(2 penalty points)" in text(2) and "point(s)" not in text(1)
