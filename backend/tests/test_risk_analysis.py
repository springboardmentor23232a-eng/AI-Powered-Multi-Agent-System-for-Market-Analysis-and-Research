from datetime import datetime, timezone

import numpy as np
import pandas as pd

from app import risk_analysis as ra

NOW = datetime(2026, 11, 19, tzinfo=timezone.utc)


def prices(values, end="2026-11-18"):
    dates = pd.bdate_range(end=end, periods=len(values))
    return pd.DataFrame({"date": dates, "close": values})


def test_volatility_and_drawdown_known_values():
    # a straight-line rise has zero drawdown
    p = ra.price_risk(prices(np.linspace(100, 200, 300)))
    assert p["available"] and p["drawdown"]["max_pct"] == 0 and p["drawdown"]["recovered"]
    # +10% then -50%: peak 110, trough 55 -> -50%
    vals = [100.0] * 70 + [110.0] + [55.0] + [56.0] * 10
    p = ra.price_risk(prices(vals))
    assert p["drawdown"]["max_pct"] == -50.0
    assert not p["drawdown"]["recovered"] and p["drawdown"]["tier"] == "Very high"
    # alternating +1% / -1% closes: daily log-return std ~ 0.01 -> annualised ~ 15.9%
    alt = [100.0]
    for i in range(299):
        alt.append(alt[-1] * (1.01 if i % 2 == 0 else 0.99))
    v = ra.price_risk(prices(alt))["volatility"]
    assert 15 < v["y1_pct"] < 17 and v["tier"] == "Low"


def test_recovered_drawdown_reports_dates():
    vals = list(np.linspace(100, 120, 80)) + list(np.linspace(120, 90, 30)) + list(np.linspace(90, 130, 60))
    p = ra.price_risk(prices(vals))
    d = p["drawdown"]
    assert d["recovered"] and d["recovery_date"] > d["trough_date"] > d["peak_date"]
    assert d["max_pct"] == -25.0


def test_price_risk_unavailable_when_too_short_or_empty():
    assert not ra.price_risk(None)["available"]
    short = ra.price_risk(prices(np.linspace(100, 110, 30)))
    assert not short["available"] and "60" in short["reason"]


def test_var_matches_percentile():
    rng = np.random.default_rng(1)
    close = 100 * np.cumprod(1 + rng.normal(0.0004, 0.012, 400))
    p = ra.price_risk(prices(close))
    sr = close[1:] / close[:-1] - 1
    assert abs(p["var"]["var95_1d_pct"] - np.percentile(sr, 5) * 100) < 0.01
    assert p["var"]["es95_1d_pct"] <= p["var"]["var95_1d_pct"]


def test_scenarios_are_historical_and_ordered():
    rng = np.random.default_rng(2)
    df = prices(100 * np.cumprod(1 + rng.normal(0.0005, 0.013, 500)))
    pr = ra.price_risk(df)
    s = ra.scenarios(df, pr)
    assert s["available"] and "not forecasts" in s["note"]
    rets = [r["return_pct"] for r in s["rows"] if r["name"] != "Stress"]
    assert rets == sorted(rets)
    stress = [r for r in s["rows"] if r["name"] == "Stress"][0]
    assert stress["return_pct"] == pr["drawdown"]["max_pct"]
    base = [r for r in s["rows"] if r["name"] == "Base"][0]
    assert abs(base["implied_price"] - s["latest_close"] * (1 + base["return_pct"] / 100)) < 0.05


def test_scenarios_unavailable_with_less_than_a_year():
    df = prices(np.linspace(100, 120, 120))
    s = ra.scenarios(df, ra.price_risk(df))
    assert not s["available"] and s["rows"] == [] and "250" in s["reason"]


def period(end, **kw):
    base = {"period_end": end, "net_income": 100.0, "net_margin": 10.0, "revenue_growth": 8.0, "net_income_growth": 5.0,
            "debt_to_equity": 0.5, "interest_coverage": 10.0, "net_debt_to_ebitda": 1.0, "current_ratio": 1.5,
            "operating_cash_flow": 120.0, "free_cash_flow": 80.0}
    base.update(kw)
    return base


def fund(*periods, sector="Technology"):
    return {"sector": sector, "industry": "Software", "annual": list(periods), "quarterly": [], "valuation": [], "issues": []}


def test_financial_risk_flags_and_direction_use_latest_period():
    f = fund(period("2022-12-31", net_margin=20.0), period("2023-12-31", net_margin=12.0, debt_to_equity=2.4, interest_coverage=1.2))
    r = ra.financial_risks(f, "Technology")
    ids = {x["id"]: x["severity"] for x in r["flags"]}
    assert ids["leverage"] == "high" and ids["interest_cover"] == "high" and ids["margin_decline"] == "high"
    assert r["profitability_direction"] == "declining" and r["fundamental_view"] == "mixed"   # revenue still grows
    assert r["period_end"] == "2023-12-31"
    shrinking = ra.financial_risks(fund(period("2022-12-31", net_margin=20.0), period("2023-12-31", net_margin=12.0, revenue_growth=-4.0)), "Technology")
    assert shrinking["fundamental_view"] == "weak"


def test_banks_are_not_flagged_for_leverage():
    f = fund(period("2023-12-31", debt_to_equity=9.0, interest_coverage=0.9), sector="Financial Services")
    r = ra.financial_risks(f, "Financial Services")
    assert not any(x["id"] in ("leverage", "interest_cover") for x in r["flags"]) and r["leverage_note"]


def test_loss_and_cash_burn_are_high():
    r = ra.financial_risks(fund(period("2023-12-31", net_income=-50.0, operating_cash_flow=-10.0, revenue_growth=-12.0)), "Technology")
    ids = {x["id"] for x in r["flags"]}
    assert {"loss", "cash_burn", "revenue_decline"} <= ids and r["growth_direction"] == "shrinking"


def test_missing_fundamentals_are_unavailable_not_guessed():
    assert not ra.financial_risks(None, None)["available"]
    assert not ra.financial_risks({"annual": [], "quarterly": []}, None)["available"]


def test_sector_notes_are_generic_and_honest():
    assert ra.sector_risks("Energy", None)["available"]
    assert not ra.sector_risks(None, None)["available"]
    assert not ra.sector_risks("Space Mining", None)["available"]


def tech(label):
    return {"verdict": {"label": label}, "warnings": []}


def news(label, **kw):
    return {"overall": {"label": label, "limited_data": kw.get("limited", False)}, "items": kw.get("items", []),
            "conflicts": kw.get("conflicts", {"level": "Low"}), "sources": kw.get("sources", [])}


def test_spec_example_technical_positive_but_profitability_declining():
    fin = ra.financial_risks(fund(period("2022-12-31", net_margin=20.0), period("2023-12-31", net_margin=11.0)), "Technology")
    c = ra.detect_conflicts(tech("Upward trend"), fin, None)
    assert [x["id"] for x in c] == ["tech_up_profit_down"]
    assert c[0]["severity"] == "high" and {e["agent"] for e in c[0]["evidence"]} == {"technical", "fundamental"}


def test_other_conflict_pairs_and_no_false_conflicts():
    strong = ra.financial_risks(fund(period("2022-12-31", net_margin=10.0), period("2023-12-31", net_margin=14.0)), "Technology")
    assert strong["fundamental_view"] == "strong"
    assert [x["id"] for x in ra.detect_conflicts(tech("Downward trend"), strong, None)] == ["tech_down_fund_strong"]
    assert [x["id"] for x in ra.detect_conflicts(tech("Upward trend"), strong, news("Negative"))] == ["news_neg_tech_up", "news_neg_fund_strong"]
    # agreement produces no conflict, and "Mixed signals" never conflicts
    assert ra.detect_conflicts(tech("Upward trend"), strong, news("Positive")) == []
    assert ra.detect_conflicts(tech("Mixed signals"), strong, news("Positive")) == []
    # limited news is not used for conflict detection
    assert ra.detect_conflicts(tech("Upward trend"), strong, news("Negative", limited=True)) == []


def test_news_internal_conflict_reported():
    c = ra.detect_conflicts(None, {"available": False}, news("Mixed", conflicts={"level": "High", "message": "split", "positive": 4, "negative": 4}))
    assert c and c[0]["id"] == "news_internal"


def completed(output):
    return {"status": "completed", "output": output, "reason": None}


def test_data_gaps_flag_unavailable_outdated_and_stored():
    old_news = news("Positive", items=[{"published_at_iso": "2026-10-01T00:00:00Z"}])
    agents = {"fundamental": {"status": "unavailable", "output": None, "reason": "502 from source"},
              "technical": completed({**tech("Upward trend"), "from_cache": True}),
              "news": completed(old_news)}
    price = {"available": True, "end_date": "2026-11-01"}
    g = ra.data_gaps(agents, price, NOW)
    msgs = " | ".join(x["message"] for x in g)
    assert "fundamental analysis is unavailable: 502" in msgs
    assert "18 days old (outdated)" in msgs and "stored data" in msgs and "49 days old (outdated)" in msgs


def test_stale_statements_flagged():
    f = fund(period("2021-12-31"))
    f["completeness_pct"] = 55
    g = ra.data_gaps({"fundamental": completed(f)}, {"available": False, "reason": "none"}, NOW)
    m = " | ".join(x["message"] for x in g)
    assert "outdated" in m and "55%" in m


def test_reliability_deducts_and_lists_reasons():
    agents = {"fundamental": {"status": "unavailable", "output": None, "reason": "x"}, "technical": completed(tech("Upward trend")), "news": completed(news("Positive"))}
    price = {"available": True}
    r = ra.reliability(agents, price, [{"title": "t", "severity": "high"}], [{"severity": "warning"}])
    assert r["score"] == 100 - 25 - 10 - 5 and r["level"] == "Medium"
    assert [d["points"] for d in r["deductions"]] == [25, 10, 5]
    clean = ra.reliability({n: completed({}) for n in ra.CORE_AGENTS}, price, [], [])
    assert clean["score"] == 100 and clean["level"] == "High"
    broken = ra.reliability({}, {"available": False}, [], [])
    assert broken["score"] == 10 and broken["level"] == "Low"


def test_overall_risk_not_assessed_without_data():
    o = ra.overall_risk({"available": False}, {"available": False}, [])
    assert o["level"] == "Not assessed"


def test_full_agent_runs_with_everything_missing():
    out = ra.analyse_risk(None, {}, symbol="XYZ", now=NOW)
    assert out["overall"]["level"] == "Not assessed" and out["reliability"]["level"] == "Low"
    assert all(a["status"] == "not_run" for a in out["agents"])
    assert out["limitations"] and out["disclaimer"]
    assert not out["price_risk"]["available"] and not out["scenarios"]["available"]


def test_full_agent_end_to_end():
    rng = np.random.default_rng(3)
    df = prices(100 * np.cumprod(1 + rng.normal(0.0006, 0.014, 520)))
    f = fund(period("2022-12-31", net_margin=20.0), period("2023-12-31", net_margin=10.0))
    agents = {"fundamental": completed(f), "technical": completed(tech("Upward trend")), "news": completed(news("Positive"))}
    out = ra.analyse_risk(df, agents, symbol="ABC", company="ABC Ltd", now=NOW)
    assert out["sector_risks"]["sector"] == "Technology"
    assert any(c["id"] == "tech_up_profit_down" for c in out["conflicts"])
    assert out["overall"]["level"] in ("Low", "Moderate", "Elevated", "High")
    assert out["reliability"]["score"] < 100
    assert out["scenarios"]["available"]
