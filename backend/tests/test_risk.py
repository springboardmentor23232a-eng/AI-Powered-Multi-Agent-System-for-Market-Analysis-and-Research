import json
import math
import statistics
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from app.agents import fundamental as fa
from app.agents import news as nw
from app.agents import risk as rk
from app.agents import technical as ta
from app.services import market_data as md

NOW = datetime(2026, 12, 14, 12, 0, tzinfo=timezone.utc)
PROFILE = {"company_name": "Acme Corp", "currency": "USD", "sector": "Technology"}
D = ["2025-03-31", "2024-03-31", "2023-03-31"]


# ---------- builders: reports made by the real agents ----------
def frame(closes, start="2021-01-04"):
    idx = pd.bdate_range(start, periods=len(closes))
    c = pd.Series(closes, index=idx, dtype=float)
    return pd.DataFrame({"Open": c, "High": c * 1.01, "Low": c * 0.99, "Close": c, "Volume": 1000.0})


def uptrend(n=400):
    t = np.arange(n)
    return 100 * np.exp(0.002 * t) * (1 + 0.004 * np.sin(t / 3))


def downtrend(n=400):
    t = np.arange(n)
    return 200 * np.exp(-0.002 * t) * (1 + 0.004 * np.sin(t / 3))


def tb(rows):
    return {"columns": D, "rows": [{"item": k, "values": v} for k, v in rows.items()]}


def stmts(revenue=(1100, 1000, 800), net_income=(165, 130, 80), debt=(400, 450, 400), equity=(1000, 850, 700),
          cur_assets=(600, 500, 400), cur_liab=(300, 280, 250), op_income=(220, 180, 120), interest=(-20, -20, -20),
          fcf=(150, 110, 70)):
    f = lambda v: [float(x) for x in v]
    inc = {"Total Revenue": f(revenue), "Gross Profit": [r * 0.4 for r in f(revenue)], "Operating Income": f(op_income),
           "Net Income": f(net_income), "Diluted EPS": [n / 10 for n in f(net_income)], "Interest Expense": f(interest)}
    bal = {"Total Assets": f([2000, 1800, 1500]), "Total Liabilities Net Minority Interest": f([1000, 950, 800]),
           "Total Equity Gross Minority Interest": f(equity), "Stockholders Equity": f(equity), "Total Debt": f(debt),
           "Cash And Cash Equivalents": f([150, 100, 90]), "Current Assets": f(cur_assets), "Current Liabilities": f(cur_liab)}
    cf = {"Operating Cash Flow": f([x + 100 for x in fcf]), "Capital Expenditure": f([-100] * 3), "Free Cash Flow": f(fcf)}
    return {"income_statement": tb(inc), "balance_sheet": tb(bal), "cash_flow": tb(cf)}


def fund_report(sector="Technology", price=330.0, profile=None, **kw):
    prof = dict({"company_name": "Acme Corp", "sector": sector, "currency": "USD", "market_cap": 5000.0}, **(profile or {}))
    return fa.build_report("ACME", "NASDAQ", stmts(**kw), prof, price, "2025-06-01", today=datetime(2025, 6, 1).date())


def tech_report(closes=None):
    return ta.build_report("ACME", "NASDAQ", frame(uptrend() if closes is None else closes), PROFILE)


def news_item(title, days, publisher="Reuters", summary=""):
    return {"id": nw._item_id(title, publisher), "title": title, "summary": summary, "publisher": publisher,
            "url": f"https://example.test/{abs(hash(title)) % 10**6}", "published": NOW - timedelta(days=days), "source_type": "news"}


OK_SRC = [{"name": "Yahoo Finance news", "kind": "news", "status": "ok", "count": 0, "detail": ""}]


def news_report(items, filings=()):
    return nw.build_report("ACME", "NASDAQ", "Acme Corp", items, list(filings), OK_SRC, 30, NOW)


GOOD_NEWS = [news_item("Acme profit jumps on strong demand", 1), news_item("Acme beats estimates", 2, "CNBC"),
             news_item("Acme wins new contract", 3, "Mint")]
BAD_NEWS = [news_item("Acme shares plunge after fraud probe", 1), news_item("Acme faces lawsuit and fine", 2, "CNBC"),
            news_item("Acme misses estimates as losses widen", 3, "Mint")]


# ---------- drawdown ----------
def test_max_drawdown_with_recovery():
    close = pd.Series([100, 120, 60, 90, 130.0], index=pd.bdate_range("2026-01-05", periods=5))
    dd = rk.max_drawdown(close)
    assert dd["value"] == -0.5 and dd["peak_date"] == "2026-01-06" and dd["trough_date"] == "2026-01-07"
    assert dd["recovered"] is True and dd["recovered_date"] == "2026-01-09"
    assert dd["days_to_trough"] == 1 and dd["days_to_recover"] == 2 and dd["current"] == 0.0


def test_max_drawdown_without_recovery_and_without_fall():
    idx = pd.bdate_range("2026-01-05", periods=5)
    dd = rk.max_drawdown(pd.Series([100, 150, 90, 100, 110.0], index=idx))
    assert dd["value"] == -0.4 and dd["recovered"] is False and dd["recovered_date"] is None
    assert dd["current"] == pytest.approx(110 / 150 - 1, abs=1e-4)
    up = rk.max_drawdown(pd.Series([1, 2, 3, 4, 5.0], index=idx))
    assert up["value"] == 0.0 and up["peak_date"] is None


# ---------- volatility and worst cases ----------
def test_volatility_matches_the_textbook_formula():
    rets = [0.012 if i % 3 else -0.02 for i in range(300)]
    close = pd.Series(100 * np.exp(np.concatenate([[0], np.cumsum(rets)])), index=pd.bdate_range("2025-01-01", periods=301))
    logs = [math.log(close.iloc[i] / close.iloc[i - 1]) for i in range(1, len(close))][-252:]
    expected = statistics.stdev(logs) * math.sqrt(252)
    v = rk.volatility_stats(close)
    assert v["vol_1y"] == pytest.approx(expected, abs=1e-4)
    assert v["level"] in ("low", "moderate", "high", "very high")


def test_var_and_worst_cases():
    rets = [(i - 50) / 1000 for i in range(100)]                       # -5.0% ... +4.9%
    close = pd.Series(100 * np.cumprod([1] + [1 + r for r in rets]), index=pd.bdate_range("2025-01-01", periods=101))
    v = rk.volatility_stats(close)
    assert v["worst_day"]["value"] == -0.05 and v["worst_day"]["date"] == "2025-01-02"
    assert v["var_95_1d"] == pytest.approx(0.04505, abs=1e-4)          # 5th percentile of the daily returns
    assert v["worst_month"]["value"] < 0


def test_volatility_bands():
    assert rk._band(0.10, rk.VOL_BANDS, "very high") == "low"
    assert rk._band(0.30, rk.VOL_BANDS, "very high") == "moderate"
    assert rk._band(0.45, rk.VOL_BANDS, "very high") == "high"
    assert rk._band(0.80, rk.VOL_BANDS, "very high") == "very high"


# ---------- financial, event and sector risks ----------
def test_healthy_company_has_no_financial_risks():
    assert rk.financial_risks(fund_report()) == []
    assert rk.financial_risks(None) == []


def test_financial_risk_rules():
    f = fund_report(debt=(2400, 450, 400), cur_assets=(250, 500, 400), cur_liab=(300, 280, 250),
                    op_income=(25, 180, 120), fcf=(-50, -10, 70))
    ids = {r["id"]: r["severity"] for r in rk.financial_risks(f)}
    assert ids["leverage"] == "high" and ids["liquidity"] == "medium" and ids["interest_cover"] == "high"
    assert ids["cash_burn"] == "high"                                                # negative two years in a row


def test_margin_and_revenue_decline_are_flagged():
    f = fund_report(revenue=(900, 1000, 1100), net_income=(45, 100, 140))
    ids = {r["id"] for r in rk.financial_risks(f)}
    assert {"margin_decline", "revenue_decline", "profit_fall"} <= ids


def test_banks_do_not_get_debt_or_liquidity_rules():
    f = fund_report(sector="Financial Services", debt=(5000, 450, 400), cur_assets=(100, 500, 400))
    ids = {r["id"] for r in rk.financial_risks(f)}
    assert "leverage" not in ids and "liquidity" not in ids and "interest_cover" not in ids


def test_rich_valuation_is_flagged():
    f = fund_report(price=1000.0)                                                    # P/E 60 on EPS 16.5
    assert any(r["id"] == "rich_valuation" for r in rk.financial_risks(f))


def test_event_risks_from_news():
    n = news_report([news_item("SEC opens probe into Acme accounting", 1), news_item("Acme CEO resigns after ten years", 2, "CNBC"),
                     news_item("Acme to acquire Beta Corp for $2 billion", 3, "Mint")])
    ids = {r["id"]: r["severity"] for r in rk.event_risks(n)}
    assert ids["regulatory"] == "medium" and ids["leadership"] == "low" and ids["deal_risk"] == "low"
    assert all(r["source"] == "news" for r in rk.event_risks(n))
    assert rk.event_risks(news_report([])) == [] and rk.event_risks(None) == []


def test_sector_risks():
    s = rk.sector_risks("Technology")
    assert len(s["items"]) == 3 and "not specific to this company" in s["note"]
    none = rk.sector_risks("Space Mining")
    assert none["items"] == [] and "not known" in none["note"]


# ---------- conflicts between agents ----------
def test_spec_example_positive_technical_but_declining_profitability():
    c = rk.find_conflicts(fund_report(revenue=(1100, 1000, 800), net_income=(60, 130, 160)), tech_report(), None)
    hit = next(x for x in c if x["id"] == "trend_vs_profitability")
    assert hit["severity"] == "high" and hit["agents"] == ["technical", "fundamental"]
    assert any("Upward" in e for e in hit["evidence"]) and any("net margin" in e or "net income" in e for e in hit["evidence"])


def test_falling_price_with_healthy_fundamentals_is_a_conflict():
    c = rk.find_conflicts(fund_report(), tech_report(downtrend()), None)
    assert [x["id"] for x in c] == ["trend_vs_fundamentals"] and c[0]["severity"] == "medium"


def test_news_against_trend_and_against_fundamentals():
    up, bad = tech_report(), news_report(BAD_NEWS)
    assert bad["assessment"]["key"] == "negative"
    ids = {x["id"] for x in rk.find_conflicts(fund_report(), up, bad)}
    assert {"trend_vs_news", "fundamentals_vs_news"} <= ids
    good = news_report(GOOD_NEWS)
    assert good["assessment"]["key"] == "positive"
    assert [x["id"] for x in rk.find_conflicts(None, tech_report(downtrend()), good)] == ["trend_vs_news"]


def test_agreeing_agents_give_no_conflicts():
    assert rk.find_conflicts(fund_report(), tech_report(), news_report(GOOD_NEWS)) == []


def test_growth_without_profit_and_conflicting_news():
    c = rk.find_conflicts(fund_report(revenue=(1200, 1000, 800), net_income=(100, 130, 140)), None, None)
    assert [x["id"] for x in c] == ["growth_without_profit"]
    clash = news_report([news_item("Acme earnings beat estimates and profit jumps", 2, "Reuters"),
                         news_item("Acme earnings miss estimates as losses widen", 3, "Bloomberg"), news_item("Acme profit surges", 1, "CNBC")])
    assert any(x["id"] == "conflicting_news" for x in rk.find_conflicts(None, None, clash))


# ---------- missing or outdated information ----------
def gap_ids(**kw):
    return {g["id"] for g in rk.find_data_gaps(kw.get("fund"), kw.get("tech"), kw.get("news"), kw.get("errors", {}), NOW)}


def test_missing_agents_are_listed():
    g = rk.find_data_gaps(None, tech_report(), None, {"fundamental": "no statements", "news": "timeout"}, NOW)
    pts = {x["id"]: x["points"] for x in g}
    assert pts["fundamental_missing"] == 20 and pts["news_missing"] == 10


def test_fundamental_data_quality_flows_into_gaps():
    f = fund_report()
    f["data_quality"] = {"confidence": "low", "issues": [{"severity": "warning", "code": "stale_statements", "message": "Latest annual statements are over 15 months old.", "year": None}]}
    g = {x["id"]: x for x in rk.find_data_gaps(f, None, None, {}, NOW)}
    assert g["fundamental_confidence"]["points"] == 20 and g["fundamental_stale_statements"]["points"] == 0


def test_technical_history_and_stale_prices():
    t = tech_report(uptrend(120))
    assert "short_price_history" in gap_ids(tech=t)
    t2 = tech_report()
    t2["as_of"] = "2026-11-20"
    assert "stale_prices" in gap_ids(tech=t2)
    assert "stale_prices" not in gap_ids(tech=dict(t2, as_of="2026-12-12"))


def test_news_gaps():
    assert "news_empty" in gap_ids(news=news_report([]))
    assert {"news_thin", "no_official_announcements"} <= gap_ids(news=news_report([news_item("Acme profit jumps", 1)]))
    assert "stale_news" in gap_ids(news=news_report([news_item("Acme profit jumps", 25), news_item("Acme beats estimates", 26, "CNBC"), news_item("Acme wins contract", 27, "Mint")], ))
    unavailable = {"status": "unavailable", "assessment": {"counts": {}}, "items": [], "announcements": []}
    assert "news_unavailable" in gap_ids(news=unavailable)


def test_fewer_than_two_agents_means_conflicts_cannot_be_checked():
    assert "conflicts_unchecked" in gap_ids(tech=tech_report(), errors={"fundamental": "x", "news": "y"})
    assert "conflicts_unchecked" not in gap_ids(tech=tech_report(), fund=fund_report())


# ---------- reliability and risk level ----------
def test_reliability_scores():
    assert rk.reliability([], []) == {"score": 100, "level": "high", "label": "High", "deductions": []}
    gaps = [{"message": "Fundamental missing", "points": 20}, {"message": "News missing", "points": 10}]
    r = rk.reliability(gaps, [])
    assert r["score"] == 70 and r["level"] == "medium"
    low = rk.reliability([{"message": "a", "points": 40}, {"message": "b", "points": 20}], [])
    assert low["score"] == 40 and low["level"] == "low"


def test_conflict_deduction_is_capped_and_listed():
    conflicts = [{"severity": "high", "title": f"c{i}"} for i in range(5)]
    r = rk.reliability([], conflicts)
    assert r["score"] == 75 and sum(d["points"] for d in r["deductions"]) == 25
    assert r["deductions"][0]["reason"].startswith("Conflicting findings")


def test_risk_level_points_and_labels():
    calm = {"vol_1y": 0.15, "level": "low"}
    assert rk.risk_level(calm, {"value": -0.10, "current": -0.02}, [], [])["key"] == "low"
    wild = {"vol_1y": 0.60, "level": "very high"}
    fin = [{"severity": "high"}] * 3
    top = rk.risk_level(wild, {"value": -0.60, "current": -0.30}, fin, [{"severity": "medium", "title": "x"}])
    assert top["points"] == 3 + 3 + 1 + 4 + 1 == 12 and top["key"] == "high"
    mid = rk.risk_level({"vol_1y": 0.30, "level": "moderate"}, {"value": -0.40, "current": -0.05}, [], [])
    assert mid["points"] == 3 and mid["key"] == "moderate"                                       # 1 + 2
    assert [r["factor"] for r in mid["breakdown"]] == ["Volatility (1 year)", "Maximum drawdown"]


# ---------- scenarios ----------
def test_scenario_arithmetic():
    vol = {"vol_1y": 0.30, "month_p5": -0.12}
    dd = {"value": -0.40, "peak_date": "2025-01-02", "trough_date": "2025-06-02"}
    tech = {"trend": {"pct_from_high": -0.20}}
    fund = {"valuation": {"pe": 20.0}, "peers": {"metrics": [{"key": "pe", "subject": 20.0, "peer_median": 15.0}]}}
    s = {x["id"]: x for x in rk.build_scenarios(100.0, vol, dd, tech, fund)}
    sm = 0.30 / math.sqrt(12)
    assert s["month_down"]["change"] == pytest.approx(-sm, abs=1e-4) and s["month_down"]["price"] == pytest.approx(100 * (1 - sm), abs=0.01)
    assert s["bad_month"]["price"] == 88.0 and s["repeat_drawdown"]["price"] == 60.0
    assert s["back_to_high"]["change"] == pytest.approx(0.25, abs=1e-4)                           # 1 / 0.8 - 1
    assert s["earnings_down"]["price"] == 80.0 and s["pe_to_peers"]["change"] == pytest.approx(-0.25, abs=1e-4)
    assert all(x["how"] for x in s.values())


def test_scenarios_skip_what_cannot_be_calculated():
    ids = {x["id"] for x in rk.build_scenarios(100.0, {"vol_1y": None, "month_p5": None}, {"value": 0.0}, None, None)}
    assert ids == set()


# ---------- the whole report ----------
def full_reports():
    return {"fundamental": fund_report(), "technical": tech_report(), "news": news_report(GOOD_NEWS)}


def test_full_report_from_the_real_agents():
    r = rk.build_report("ACME", "NASDAQ", frame(uptrend(1000)), PROFILE, full_reports(), {}, NOW)
    json.dumps(r)
    assert r["status"] == "ok" and r["assessment"]["risk_level"] in ("low", "moderate", "elevated", "high")
    assert r["reliability"]["level"] in ("high", "medium", "low") and r["inputs"]["fundamental"]["status"] == "ok"
    assert len(r["series"]["dates"]) == len(r["series"]["drawdown"]) == 1000 - 0 and min(r["series"]["drawdown"]) <= 0
    assert r["drawdown"]["years_covered"] == pytest.approx(3.97, abs=0.05) and r["sector_risks"]["items"]
    assert "Overall risk level" in r["assessment"]["summary"] and r["disclaimer"] in r["limitations"]
    assert r["as_of"] == frame(uptrend(1000)).index[-1].strftime("%Y-%m-%d")


def test_report_with_a_missing_agent_is_partial_and_less_reliable():
    full = rk.build_report("ACME", "NASDAQ", frame(uptrend(1000)), PROFILE, full_reports(), {}, NOW)
    reports = {"technical": tech_report(), "news": news_report(GOOD_NEWS)}
    r = rk.build_report("ACME", "NASDAQ", frame(uptrend(1000)), PROFILE, reports, {"fundamental": "no statements found"}, NOW)
    assert r["status"] == "partial" and r["inputs"]["fundamental"] == {"status": "missing", "detail": "no statements found"}
    assert r["financial_risks"] == [] and "could not be assessed" in r["assessment"]["summary"]
    assert r["reliability"]["score"] <= full["reliability"]["score"] - 20


def test_the_example_from_the_brief_shows_up_in_the_report():
    reports = {"fundamental": fund_report(net_income=(60, 130, 160)), "technical": tech_report(), "news": news_report(GOOD_NEWS)}
    r = rk.build_report("ACME", "NASDAQ", frame(uptrend(1000)), PROFILE, reports, {}, NOW)
    assert any(c["id"] == "trend_vs_profitability" for c in r["conflicts"])
    assert "conflicting finding" in r["assessment"]["summary"] and r["reliability"]["score"] < 100


def test_too_little_price_history_raises():
    with pytest.raises(md.DataUnavailable):
        rk.build_report("ACME", "NASDAQ", frame(uptrend(30)), PROFILE, {}, {}, NOW)


# ---------- entry point (network pieces replaced) ----------
def test_analyze_runs_all_agents_and_survives_a_failure(monkeypatch):
    calls = []
    monkeypatch.setattr(md, "get_history", lambda t, p: calls.append(p) or SimpleNamespace(df=frame(uptrend(800)), meta={}))
    monkeypatch.setattr(md, "get_profile", lambda t: {"profile": PROFILE})
    monkeypatch.setattr(rk.fundamental_agent, "analyze", lambda t, m: fund_report())
    monkeypatch.setattr(rk.technical_agent, "analyze", lambda t, m, p: tech_report())
    monkeypatch.setattr(rk.news_agent, "analyze", lambda t, m, d: news_report(GOOD_NEWS))
    r = rk.analyze("ACME", "NASDAQ")
    assert r["status"] == "ok" and calls == ["5y"]

    def boom(*a, **k):
        raise md.DataUnavailable("No usable annual financial statements for 'ACME'.")
    monkeypatch.setattr(rk.fundamental_agent, "analyze", boom)
    r = rk.analyze("ACME", "NASDAQ")
    assert r["status"] == "partial" and r["inputs"]["fundamental"]["status"] == "missing"


def test_analyze_needs_price_history(monkeypatch):
    seen = []

    def none(t, p):
        seen.append(p)
        raise md.DataUnavailable("no prices")
    monkeypatch.setattr(md, "get_history", none)
    with pytest.raises(md.DataUnavailable):
        rk.analyze("ACME", "NASDAQ")
    assert seen == ["5y", "1y"]
