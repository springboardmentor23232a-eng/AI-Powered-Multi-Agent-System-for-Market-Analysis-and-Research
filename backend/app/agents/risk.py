"""Risk Analysis Agent.

Measures how risky a stock has been (volatility, maximum drawdown, historical worst cases), looks for financial,
event and sector risks, and checks how far the combined research can be trusted: it compares the Fundamental,
Technical and News agents with each other, lists missing or outdated information, runs simple what-if scenarios
and explains the uncertainty. When the agents disagree, the disagreement is shown, not hidden.

All numbers come from validated Python functions and fixed rules (no LLM), so the same data gives the same
result. Risk measures describe the past. They are not predictions.
"""
from __future__ import annotations

import math
from datetime import datetime, timezone
from typing import Optional

import numpy as np
import pandas as pd

from ..services import market_data as md
from . import fundamental as fundamental_agent
from . import news as news_agent
from . import technical as technical_agent

# ---------- fixed rules (rules of thumb, shown to the user) ----------
TRADING_DAYS = 252
VOL_BANDS = [(0.20, "low"), (0.35, "moderate"), (0.50, "high")]       # annualised, else "very high"
DD_BANDS = [(0.20, "mild"), (0.35, "significant"), (0.50, "severe")]  # else "extreme"
LEVEL_POINTS = {"low": 0, "moderate": 1, "high": 2, "very high": 3, "mild": 0, "significant": 1, "severe": 2, "extreme": 3}
CURRENT_DD_LIMIT = 0.20
MAX_FINANCIAL_POINTS = 4
MAX_POINTS = 3 + 3 + 1 + MAX_FINANCIAL_POINTS + 1
RISK_LEVELS = [(2, "low", "Low"), (5, "moderate", "Moderate"), (8, "elevated", "Elevated")]      # up to this many points
MARGIN_DROP_PP = 2.0
PE_HIGH, PB_HIGH, PE_VS_PEERS = 40.0, 10.0, 1.5
PRICE_STALE_DAYS, NEWS_STALE_DAYS = 7, 14
CONFLICT_DEDUCT = {"high": 8, "medium": 4, "low": 1}
CONFLICT_DEDUCT_CAP = 25
DISCLAIMER = "This risk analysis is an aid for research. Risk measures describe the past and are not predictions or investment advice."

SECTOR_RISKS = {
    "Technology": ["Fast-changing technology and strong competition can reduce a company's lead.",
                   "Valuations are often high, so prices can fall sharply when growth slows or interest rates rise.",
                   "Revenue can depend on a few large customers, and client spending falls in economic slowdowns."],
    "Financial Services": ["Loan losses can rise in an economic downturn.",
                           "Changes in interest rates affect profit margins.",
                           "Strict regulation and capital requirements can limit growth."],
    "Healthcare": ["Drug approvals can fail and patents can expire.",
                   "Pricing pressure and regulation can reduce earnings.",
                   "Product safety problems can lead to legal claims."],
    "Consumer Cyclical": ["Demand falls when household income or confidence falls.",
                          "Input costs and supply chain problems can reduce margins.",
                          "Consumer tastes can change quickly."],
    "Consumer Defensive": ["Margins are often thin and rising costs are hard to pass on.",
                           "Discounters and private labels increase competition.",
                           "Growth is often slower than the overall market."],
    "Industrials": ["Demand follows the economic cycle and companies' capital spending.",
                    "Long projects can overrun on cost and time.",
                    "Commodity and labour costs can reduce margins."],
    "Energy": ["Earnings depend on oil and gas prices, which are volatile.",
               "Environmental rules and energy policy can change the economics.",
               "Large investments take a long time to pay back."],
    "Utilities": ["Regulated prices limit how much profit the company can earn.",
                  "High debt makes the company sensitive to interest rates.",
                  "Weather and fuel costs can change results."],
    "Real Estate": ["Higher interest rates raise financing costs and lower property values.",
                    "Rents and occupancy can fall in an economic downturn.",
                    "High debt and assets that are hard to sell quickly."],
    "Basic Materials": ["Prices of metals and chemicals move in cycles.",
                        "Energy and environmental compliance costs can be large.",
                        "Demand depends on construction and manufacturing."],
    "Communication Services": ["Competition is intense and user habits change quickly.",
                               "Advertising revenue falls in economic downturns.",
                               "Rules on content, data and competition can change."],
}
SECTOR_NOTE = "General characteristics of the sector from a fixed list. They are not specific to this company and are not live data."


# ---------- helpers ----------
def _fin(x):
    return None if x is None or not math.isfinite(x) else float(x)


def _r(x, d=4):
    x = _fin(x)
    return None if x is None else round(x, d)


def _pct(x, d=1):
    return "n/a" if x is None else f"{x * 100:.{d}f}%"


def _num(x, d=2):
    return "n/a" if x is None else f"{x:,.{d}f}"


def _band(value: float, bands, top: str) -> str:
    for limit, name in bands:
        if value < limit:
            return name
    return top


def _day(ts) -> str:
    return ts.strftime("%Y-%m-%d")


def _parse_day(text) -> Optional[datetime]:
    try:
        return datetime.strptime(str(text)[:10], "%Y-%m-%d").replace(tzinfo=timezone.utc)
    except ValueError:
        return None


# ---------- 1. volatility, worst cases and drawdown (pure functions on a close-price Series) ----------
def volatility_stats(close: pd.Series) -> dict:
    close = close.astype(float)
    simple = close.pct_change().dropna()
    logret = np.log(close / close.shift(1)).dropna()
    year = logret.tail(TRADING_DAYS)
    vol_1y = _fin(year.std(ddof=1) * math.sqrt(TRADING_DAYS)) if len(year) >= 30 else None
    vol_all = _fin(logret.std(ddof=1) * math.sqrt(TRADING_DAYS)) if len(logret) >= 60 else None
    hv20 = technical_agent.historical_volatility(close, 20)
    hv60 = technical_agent.historical_volatility(close, 60)
    now20 = _fin(hv20.iloc[-1]) if len(hv20) else None
    past = hv20.dropna().tail(TRADING_DAYS)
    pctile = _fin(float((past <= now20).mean())) if now20 is not None and len(past) >= 60 else None

    worst_day = worst_month = None
    if len(simple):
        worst_day = {"value": _r(simple.min()), "date": _day(simple.idxmin())}
    month = (close / close.shift(21) - 1).dropna()
    if len(month):
        worst_month = {"value": _r(month.min()), "date": _day(month.idxmin())}
    var95 = _fin(-np.percentile(simple.tail(TRADING_DAYS), 5)) if len(simple.tail(TRADING_DAYS)) >= 60 else None
    month_p5 = _fin(np.percentile(month, 5)) if len(month) >= 120 else None
    level = _band(vol_1y, VOL_BANDS, "very high") if vol_1y is not None else None
    return {"vol_1y": _r(vol_1y), "vol_all": _r(vol_all), "vol_20d": _r(now20), "vol_60d": _r(_fin(hv60.iloc[-1]) if len(hv60) else None),
            "vol_20d_percentile": _r(pctile), "level": level, "worst_day": worst_day, "worst_month": worst_month,
            "var_95_1d": _r(var95), "month_p5": _r(month_p5)}


def max_drawdown(close: pd.Series) -> dict:
    """Largest fall from a peak to a later low, with the dates and whether the peak was reached again."""
    close = close.astype(float)
    dd = close / close.cummax() - 1
    out = {"value": 0.0, "current": _r(dd.iloc[-1]), "peak_date": None, "trough_date": None, "recovered_date": None,
           "days_to_trough": None, "days_to_recover": None, "recovered": None}
    if dd.min() >= 0:
        return out
    trough = dd.idxmin()
    peak = close.loc[:trough].idxmax()
    after = close.loc[trough:]
    back = after[after >= close.loc[peak]]
    pos = close.index
    out.update({"value": _r(dd.min()), "peak_date": _day(peak), "trough_date": _day(trough),
                "days_to_trough": int(pos.get_loc(trough) - pos.get_loc(peak)), "recovered": bool(len(back))})
    if len(back):
        out["recovered_date"] = _day(back.index[0])
        out["days_to_recover"] = int(pos.get_loc(back.index[0]) - pos.get_loc(trough))
    return out


def drawdown_series(close: pd.Series, limit: int = 1260) -> dict:
    close = close.astype(float).tail(limit)
    dd = close / close.cummax() - 1
    return {"dates": [_day(d) for d in dd.index], "drawdown": [_r(v) for v in dd]}


# ---------- 2. financial, event and sector risks ----------
def _risk(id_, sev, title, detail, evidence, source, kind):
    return {"id": id_, "severity": sev, "title": title, "detail": detail, "evidence": evidence, "source": source, "kind": kind}


def financial_risks(f: Optional[dict]) -> list[dict]:
    if not f or not f.get("history"):
        return []
    y, hist = f["history"][0], f["history"]
    lab = y["label"]
    bank = "financial" in (f.get("sector") or "").lower()
    trend = f.get("trend") or {}
    out = []

    def add(id_, sev, title, detail, evidence):
        out.append(_risk(id_, sev, title, detail, evidence, "fundamental", "financial"))

    if not bank:
        de = y.get("debt_to_equity")
        if de is not None and de > 1.0:
            add("leverage", "high" if de > 1.5 else "medium", "Debt is high compared with equity",
                f"Debt is {de:.2f} times shareholders' equity in {lab}. High debt raises the risk when profits or interest rates change.",
                [f"Debt to equity {de:.2f}x"])
        cr = y.get("current_ratio")
        if cr is not None and cr < 1.0:
            add("liquidity", "high" if cr < 0.8 else "medium", "Short-term assets do not cover short-term bills",
                f"The current ratio is {cr:.2f} in {lab}, so the company may need new funding to pay its short-term obligations.",
                [f"Current ratio {cr:.2f}x"])
        ic = y.get("interest_coverage")
        if ic is not None and ic < 3.0:
            add("interest_cover", "high" if ic < 1.5 else "medium", "Profit covers interest payments only thinly",
                f"Operating income is {ic:.1f} times interest expense in {lab}.", [f"Interest coverage {ic:.1f}x"])
    eq = y.get("equity")
    if eq is not None and eq <= 0:
        add("negative_equity", "high", "Shareholders' equity is zero or negative",
            f"Liabilities exceed assets on the balance sheet in {lab}.", ["Equity is not positive"])
    fcf = y.get("free_cash_flow")
    if fcf is not None and fcf < 0:
        prev = hist[1].get("free_cash_flow") if len(hist) > 1 else None
        two = prev is not None and prev < 0
        add("cash_burn", "high" if two else "medium", "The business is using more cash than it earns",
            f"Free cash flow was negative in {lab}" + (" and in the year before." if two else "."), ["Free cash flow below zero"])
    nm = y.get("net_margin")
    if nm is not None and nm < 0:
        add("losses", "high", "The company is loss-making", f"Net margin was {nm * 100:.1f}% in {lab}.", [f"Net margin {nm * 100:.1f}%"])
    ch = trend.get("net_margin_change_pp")
    if ch is not None and ch <= -3.0:
        add("margin_decline", "high" if ch <= -6.0 else "medium", "Profit margin is shrinking",
            f"Net margin fell {abs(ch):.1f} percentage points from {trend.get('from')} to {trend.get('to')}.", [f"Net margin {ch:+.1f} points"])
    g = y.get("net_income_growth")
    if g is not None and g <= -0.20:
        add("profit_fall", "medium", "Net income fell sharply", f"Net income fell {abs(g) * 100:.1f}% in {lab}.", [f"Net income {g * 100:+.1f}%"])
    rg = y.get("revenue_growth")
    if rg is not None and rg < 0:
        prev = hist[1].get("revenue_growth") if len(hist) > 1 else None
        two = prev is not None and prev < 0
        add("revenue_decline", "high" if two else "medium", "Revenue is falling",
            f"Revenue fell {abs(rg) * 100:.1f}% in {lab}" + (" after falling in the year before." if two else "."), [f"Revenue {rg * 100:+.1f}%"])

    val = f.get("valuation") or {}
    pe, pb = val.get("pe"), val.get("pb")
    peer_pe = next((m for m in (f.get("peers") or {}).get("metrics", []) if m.get("key") == "pe"), None)
    rich_vs_peers = bool(peer_pe and peer_pe.get("subject") and peer_pe.get("peer_median") and peer_pe["subject"] > PE_VS_PEERS * peer_pe["peer_median"])
    if pe is not None and (pe > PE_HIGH or rich_vs_peers):
        why = f"P/E is {pe:.1f}" + (f", about {pe / peer_pe['peer_median']:.1f} times the peer median." if rich_vs_peers else ".")
        add("rich_valuation", "medium", "The share price is high compared with earnings",
            why + " A high price leaves less room for disappointment.", [f"P/E {pe:.1f}"])
    elif pb is not None and pb > PB_HIGH and not bank:
        add("rich_valuation", "medium", "The share price is high compared with book value",
            f"P/B is {pb:.1f}.", [f"P/B {pb:.1f}"])
    return out


def event_risks(n: Optional[dict]) -> list[dict]:
    if not n or n.get("status") in ("unavailable", "empty"):
        return []
    events = n.get("events") or []
    by = {}
    for e in events:
        by.setdefault(e["type"], []).append(e)
    out = []

    def add(id_, sev, title, detail, e=None):
        out.append(_risk(id_, sev, title, detail, [e["headline"]] if e else [], "news", "event"))

    if "regulatory" in by:
        add("regulatory", "medium", "Regulatory or legal developments in the news",
            "The outcome and the cost are uncertain until the matter is settled.", by["regulatory"][0])
    if "leadership" in by:
        add("leadership", "low", "A change in top management was reported",
            "Management changes can affect strategy and investor confidence.", by["leadership"][0])
    if "capital" in by:
        add("capital_raise", "low", "The company is raising capital",
            "New shares can dilute existing owners and new debt must be repaid.", by["capital"][0])
    if "acquisition" in by:
        add("deal_risk", "low", "An acquisition or merger was reported",
            "Deals bring price, financing and integration risk, and may need regulatory approval.", by["acquisition"][0])
    if (n.get("assessment") or {}).get("key") == "negative":
        add("negative_news", "medium", "News coverage is mostly negative", "Most recent stories that name the company have a negative tone.")
    return out


def sector_risks(sector: Optional[str]) -> dict:
    items = SECTOR_RISKS.get(sector or "", [])
    return {"sector": sector, "items": items, "note": SECTOR_NOTE if items else "The sector is not known, so no sector risks are listed."}


# ---------- 3. what each agent says, and where they disagree ----------
def profitability_decline_reasons(f: dict) -> list[str]:
    secs = f["assessment"]["sections"]
    y = (f.get("history") or [{}])[0]
    t = f.get("trend") or {}
    reasons = []
    if secs["profitability"]["rating"] == "negative":
        reasons.append("net margin is thin or negative")
    ch = t.get("net_margin_change_pp")
    if ch is not None and ch <= -MARGIN_DROP_PP:
        reasons.append(f"net margin fell {abs(ch):.1f} percentage points from {t.get('from')} to {t.get('to')}")
    g = y.get("net_income_growth")
    if g is not None and g <= -0.10:
        reasons.append(f"net income fell {abs(g) * 100:.1f}% in {y.get('label')}")
    return reasons


def fundamental_stance(f: dict) -> str:
    secs = f["assessment"]["sections"]
    r = [secs[k]["rating"] for k in ("revenue_earnings", "profitability", "financial_stability")]
    pos, neg = r.count("positive"), r.count("negative")
    if pos >= 2 and neg == 0:
        return "positive"
    if neg >= 2 or (neg >= 1 and pos == 0):
        return "negative"
    return "mixed"


def _rich(f: dict) -> Optional[str]:
    val = f.get("valuation") or {}
    pe = val.get("pe")
    peer = next((m for m in (f.get("peers") or {}).get("metrics", []) if m.get("key") == "pe"), None)
    if pe is not None and peer and peer.get("peer_median") and peer.get("subject") and peer["subject"] > PE_VS_PEERS * peer["peer_median"]:
        return f"P/E {pe:.1f} is about {pe / peer['peer_median']:.1f} times the peer median"
    if pe is not None and pe > PE_HIGH:
        return f"P/E is {pe:.1f}"
    return None


def find_conflicts(fund: Optional[dict], tech: Optional[dict], news: Optional[dict]) -> list[dict]:
    out = []

    def add(id_, sev, agents, title, message, evidence):
        out.append({"id": id_, "severity": sev, "agents": agents, "title": title, "message": message, "evidence": evidence})

    tv = tech["assessment"]["verdict"] if tech else None
    nk = news["assessment"]["key"] if news and news.get("status") not in ("unavailable", "empty") else None
    up, down = tv == "upward", tv == "downward"

    if fund and up:
        reasons = profitability_decline_reasons(fund)
        if reasons:
            add("trend_vs_profitability", "high", ["technical", "fundamental"], "The price trend is positive, but profitability is declining",
                "The technical indicators point up, while the fundamental analysis shows weakening profits. The price may be moving ahead of the company's earnings.",
                [f"Technical: {tech['assessment']['label']}"] + [f"Fundamental: {x}" for x in reasons])
        if fund["assessment"]["sections"]["financial_stability"]["rating"] == "negative":
            add("trend_vs_stability", "high", ["technical", "fundamental"], "The price trend is positive, but financial stability looks weak",
                "The technical indicators point up, while the fundamental analysis shows strain in debt, liquidity or cash flow.",
                [f"Technical: {tech['assessment']['label']}", f"Fundamental: {fund['assessment']['sections']['financial_stability']['headline']}"])
        if fund["assessment"]["sections"]["revenue_earnings"]["rating"] == "negative":
            add("trend_vs_revenue", "medium", ["technical", "fundamental"], "The price trend is positive, but revenue or earnings are falling",
                "The technical indicators point up, while revenue or earnings are shrinking.",
                [f"Technical: {tech['assessment']['label']}", f"Fundamental: {fund['assessment']['sections']['revenue_earnings']['headline']}"])
        rich = _rich(fund)
        if rich:
            add("trend_vs_valuation", "low", ["technical", "fundamental"], "The trend is positive while the valuation is demanding",
                "A rising price on a high valuation can fall faster if results disappoint.", [f"Technical: {tech['assessment']['label']}", f"Fundamental: {rich}"])
    if fund and down and fundamental_stance(fund) == "positive":
        add("trend_vs_fundamentals", "medium", ["technical", "fundamental"], "The price trend is falling, although the fundamentals look healthy",
            "The market may be pricing in a risk that the financial statements do not yet show, or the price may be reacting to short-term news.",
            [f"Technical: {tech['assessment']['label']}", "Fundamental: revenue, profitability and stability are positive"])
    if tech and nk:
        if up and nk == "negative":
            add("trend_vs_news", "medium", ["technical", "news"], "The price trend is positive, but the news is mostly negative",
                "Recent coverage and the price trend point in opposite directions.", [f"Technical: {tech['assessment']['label']}", f"News: {news['assessment']['label']}"])
        if down and nk == "positive":
            add("trend_vs_news", "medium", ["technical", "news"], "The price trend is falling, but the news is mostly positive",
                "Recent coverage and the price trend point in opposite directions.", [f"Technical: {tech['assessment']['label']}", f"News: {news['assessment']['label']}"])
    if fund and nk:
        stance = fundamental_stance(fund)
        if stance == "positive" and nk == "negative":
            add("fundamentals_vs_news", "medium", ["fundamental", "news"], "The fundamentals look healthy, but the news is mostly negative",
                "The financial statements and recent coverage disagree. The news may describe a risk that is not yet in the numbers.",
                ["Fundamental: positive overall", f"News: {news['assessment']['label']}"])
        if stance == "negative" and nk == "positive":
            add("fundamentals_vs_news", "medium", ["fundamental", "news"], "The fundamentals look weak, but the news is mostly positive",
                "Positive coverage does not change weak financial statements. Check what the news is based on.",
                ["Fundamental: negative overall", f"News: {news['assessment']['label']}"])
    if fund:
        y = (fund.get("history") or [{}])[0]
        ch = (fund.get("trend") or {}).get("net_margin_change_pp")
        if (y.get("revenue_growth") or 0) > 0 and ch is not None and ch <= -MARGIN_DROP_PP:
            add("growth_without_profit", "medium", ["fundamental"], "Revenue is growing, but profit margin is shrinking",
                "Sales are rising faster than profits, which can mean rising costs or price pressure.",
                [f"Revenue {y['revenue_growth'] * 100:+.1f}% in {y.get('label')}", f"Net margin {ch:+.1f} percentage points"])
    if news and news.get("conflicts") and nk is not None:
        k = news["conflicts"][0]
        add("conflicting_news", "medium", ["news"], "News reports disagree with each other",
            "Reports about the same event have opposite tones. Read both before drawing a conclusion.", [f"News: {k['label']}"])
    return out


# ---------- 4. missing or outdated information ----------
def find_data_gaps(fund, tech, news, errors: dict, now: datetime) -> list[dict]:
    gaps = []

    def add(id_, agent, message, points):
        gaps.append({"id": id_, "agent": agent, "message": message, "points": points,
                     "severity": "high" if points >= 15 else "medium" if points >= 5 else "low" if points > 0 else "info"})

    for name, pts in (("fundamental", 20), ("technical", 20), ("news", 10)):
        if name in errors:
            add(f"{name}_missing", name, f"The {name} analysis is not available ({errors[name]}).", pts)
    if fund:
        dq = fund.get("data_quality") or {}
        conf = dq.get("confidence")
        if conf in ("low", "medium"):
            add("fundamental_confidence", "fundamental", f"Confidence in the financial data is {conf}.", 20 if conf == "low" else 8)
        for issue in (dq.get("issues") or [])[:4]:
            if issue["severity"] in ("error", "warning"):
                add(f"fundamental_{issue['code']}", "fundamental", issue["message"], 0)
    if tech:
        if (tech.get("rows_used") or 0) < TRADING_DAYS:
            add("short_price_history", "technical", f"Only {tech.get('rows_used')} days of prices are available, less than a year.", 8)
        asof = _parse_day(tech.get("as_of"))
        if asof and (now - asof).days > PRICE_STALE_DAYS:
            add("stale_prices", "technical", f"The latest price is from {tech['as_of']}, which is {(now - asof).days} days old.", 8)
        for note in tech.get("data_notes") or []:
            add("technical_note", "technical", note, 0)
    if news:
        st = news.get("status")
        counts = (news.get("assessment") or {}).get("counts") or {}
        if st == "unavailable":
            add("news_unavailable", "news", "News could not be retrieved.", 10)
        elif st == "empty":
            add("news_empty", "news", "No recent news was found for this stock.", 5)
        else:
            if counts.get("total_relevant", 0) < news_agent.MIN_ITEMS_FOR_LABEL:
                add("news_thin", "news", f"Only {counts.get('total_relevant', 0)} recent stories name the company, too few for an overall sentiment.", 5)
            if not news.get("announcements"):
                add("no_official_announcements", "news", "No official announcement was available to confirm the news.", 3)
            newest = max((_parse_day(i["published_at"]) for i in news.get("items", []) if i.get("published_at")), default=None)
            if newest and (now - newest).days > NEWS_STALE_DAYS:
                add("stale_news", "news", f"The newest story is {(now - newest).days} days old.", 4)
    if len([x for x in (fund, tech, news) if x]) < 2:
        add("conflicts_unchecked", "risk", "Conflicts between agents could not be checked because fewer than two agents returned a report.", 10)
    return gaps


def reliability(gaps: list[dict], conflicts: list[dict]) -> dict:
    deductions = [{"reason": g["message"], "points": g["points"]} for g in gaps if g["points"] > 0]
    conflict_pts = 0
    for c in conflicts:
        pts = CONFLICT_DEDUCT[c["severity"]]
        take = min(pts, CONFLICT_DEDUCT_CAP - conflict_pts)
        if take > 0:
            conflict_pts += take
            deductions.append({"reason": f"Conflicting findings: {c['title']}", "points": take})
    score = max(0, 100 - sum(d["points"] for d in deductions))
    level = "high" if score >= 75 else "medium" if score >= 50 else "low"
    return {"score": score, "level": level, "label": level.capitalize(), "deductions": deductions}


# ---------- 5. risk level ----------
def risk_level(vol: dict, dd: dict, fin: list[dict], events: list[dict]) -> dict:
    rows = []
    if vol["vol_1y"] is not None:
        rows.append({"factor": "Volatility (1 year)", "value": f"{_pct(vol['vol_1y'])} a year, {vol['level']}", "points": LEVEL_POINTS[vol["level"]]})
    dd_band = _band(abs(dd["value"]), DD_BANDS, "extreme")
    rows.append({"factor": "Maximum drawdown", "value": f"{_pct(dd['value'])}, {dd_band}", "points": LEVEL_POINTS[dd_band]})
    if dd["current"] is not None and dd["current"] <= -CURRENT_DD_LIMIT:
        rows.append({"factor": "Still below the last peak", "value": f"{_pct(dd['current'])} from the peak", "points": 1})
    fpts = min(MAX_FINANCIAL_POINTS, sum(2 if r["severity"] == "high" else 1 for r in fin))
    if fin:
        rows.append({"factor": "Financial risks", "value": f"{sum(r['severity'] == 'high' for r in fin)} high, {sum(r['severity'] == 'medium' for r in fin)} medium", "points": fpts})
    if any(e["severity"] == "medium" for e in events):
        rows.append({"factor": "Event risks in the news", "value": ", ".join(e["title"] for e in events if e["severity"] == "medium")[:90], "points": 1})
    total = sum(r["points"] for r in rows)
    key, label = next(((k, l) for lim, k, l in RISK_LEVELS if total <= lim), ("high", "High"))
    return {"points": total, "max_points": MAX_POINTS, "key": key, "label": label, "breakdown": rows}


# ---------- 6. what-if scenarios (simple arithmetic on past data, not forecasts) ----------
def build_scenarios(price: float, vol: dict, dd: dict, tech: Optional[dict], fund: Optional[dict]) -> list[dict]:
    out = []

    def add(id_, kind, name, assumption, change, how):
        out.append({"id": id_, "kind": kind, "name": name, "assumption": assumption, "change": _r(change),
                    "price": _r(price * (1 + change), 2), "how": how})

    if vol["vol_1y"] is not None:
        sm = vol["vol_1y"] / math.sqrt(12)
        add("month_down", "downside", "A normal bad month", f"The price falls by one monthly standard deviation ({_pct(sm)}).", -sm,
            "Yearly volatility divided by the square root of 12.")
        add("month_up", "upside", "A normal good month", f"The price rises by one monthly standard deviation ({_pct(sm)}).", sm,
            "Yearly volatility divided by the square root of 12.")
    if vol["month_p5"] is not None:
        add("bad_month", "downside", "One of the worst months", f"A fall equal to the 5th worst percentile of past 21-day returns ({_pct(vol['month_p5'])}).",
            vol["month_p5"], "In about 1 of 20 past months, the fall was at least this large.")
    if dd["value"] < 0:
        add("repeat_drawdown", "downside", "The worst past fall repeats", f"The price falls as much as in its largest past drawdown ({_pct(dd['value'])}).",
            dd["value"], f"From the peak on {dd['peak_date']} to the low on {dd['trough_date']}.")
    high = (tech or {}).get("trend", {}).get("pct_from_high")
    if high is not None and high < 0:
        add("back_to_high", "upside", "The price returns to its 52-week high", "The price rises back to the highest level of the past year.",
            1 / (1 + high) - 1, "52-week high divided by the current price.")
    val = (fund or {}).get("valuation") or {}
    if val.get("pe") is not None:
        add("earnings_down", "downside", "Earnings fall 20%", "Earnings per share fall 20% and the P/E stays the same.", -0.20,
            "Price = earnings x P/E, so the price falls by the same share.")
        peer = next((m for m in ((fund or {}).get("peers") or {}).get("metrics", []) if m.get("key") == "pe"), None)
        if peer and peer.get("peer_median"):
            add("pe_to_peers", "range", "The P/E moves to the peer median", f"The P/E changes from {val['pe']:.1f} to the peer median of {peer['peer_median']:.1f}.",
                peer["peer_median"] / val["pe"] - 1, "Current P/E compared with the peer median on the Fundamental card.")
    return out


# ---------- 7. the report (pure, no network) ----------
def build_report(ticker, market, df: pd.DataFrame, profile: dict, reports: dict, errors: dict, now: Optional[datetime] = None) -> dict:
    now = now or datetime.now(timezone.utc)
    df = df.dropna(subset=["Close"])
    if len(df) < 60:
        raise md.DataUnavailable(f"Only {len(df)} days of price history for '{ticker}'. At least 60 are needed for risk measures.")
    close = df["Close"].astype(float)
    price = float(close.iloc[-1])
    fund, tech, news = reports.get("fundamental"), reports.get("technical"), reports.get("news")
    cur = profile.get("currency")
    sector = profile.get("sector") or (fund or {}).get("sector")

    vol = volatility_stats(close)
    dd_all = max_drawdown(close)
    dd_1y = max_drawdown(close.tail(TRADING_DAYS))
    fin = financial_risks(fund)
    evt = event_risks(news)
    conflicts = find_conflicts(fund, tech, news)
    gaps = find_data_gaps(fund, tech, news, errors, now)
    rel = reliability(gaps, conflicts)
    lvl = risk_level(vol, dd_all, fin, evt)
    scen = build_scenarios(price, vol, dd_all, tech, fund)

    parts = [f"Overall risk level: {lvl['label'].lower()} ({lvl['points']} of {lvl['max_points']} points)."]
    if vol["vol_1y"] is not None:
        parts.append(f"Volatility is {vol['level']} at {_pct(vol['vol_1y'])} a year.")
    if dd_all["value"] == 0:
        parts.append("The price did not fall from a peak in the period measured.")
    else:
        parts.append(f"The largest fall from a peak was {_pct(dd_all['value'])}"
                     + (", and the price has since recovered." if dd_all["recovered"] else ", and the price has not yet returned to that peak."))
    if fund:
        hi = sum(r["severity"] == "high" for r in fin)
        parts.append(f"{len(fin)} financial risk(s) were found ({hi} high)." if fin else "No major financial risks were found in the available data.")
    else:
        parts.append("Financial risks could not be assessed because the fundamental analysis is not available.")
    parts.append(f"{len(conflicts)} conflicting finding(s) across the agents." if conflicts else "No conflicting findings were detected between the agents.")
    parts.append(f"Reliability of the combined research: {rel['level']} ({rel['score']} of 100).")

    status = "ok" if not errors else "partial"
    return {
        "agent": "risk", "ticker": ticker, "market": market, "company_name": profile.get("company_name") or (fund or {}).get("company_name"),
        "currency": cur, "sector": sector, "as_of": _day(df.index[-1]), "price": _r(price, 4), "status": status,
        "assessment": {"risk_level": lvl["key"], "label": lvl["label"], "summary": " ".join(parts), "points": lvl["points"],
                       "max_points": lvl["max_points"], "breakdown": lvl["breakdown"]},
        "reliability": rel,
        "volatility": vol, "drawdown": {"all": dd_all, "one_year": dd_1y, "years_covered": round(len(close) / TRADING_DAYS, 1)},
        "financial_risks": fin + evt, "sector_risks": sector_risks(sector), "conflicts": conflicts, "data_gaps": gaps,
        "scenarios": scen,
        "scenario_note": "What-if illustrations calculated from past data. They are not forecasts and have no probabilities.",
        "series": drawdown_series(close),
        "inputs": {n: {"status": "missing" if n in errors else "ok", "detail": errors.get(n, "")} for n in ("fundamental", "technical", "news")},
        "limitations": [
            "Every measure here is calculated from past prices and the latest annual statements. They describe history and do not predict future losses.",
            "Volatility and drawdown depend on the period measured. A calm period can hide risks.",
            "Sector risks are general characteristics from a fixed list. They are not specific to this company.",
            "Scenarios are what-if illustrations with simple arithmetic. They are not forecasts.",
            "The risk level and the reliability score use fixed rules of thumb, shown in the breakdown. They are not a credit or investment rating.",
            "Conflicts are checked only between the agents that returned a report.",
            DISCLAIMER,
        ],
        "disclaimer": DISCLAIMER,
        "meta": {"provider": md.PROVIDER, "retrieved_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "rows_used": int(len(close)),
                 "content_hash": md.sha256_of({"price": _r(price, 4), "asof": _day(df.index[-1]), "vol": vol["vol_1y"], "dd": dd_all["value"]})},
    }


# ---------- 8. entry point (network only through the other agents and the market data service) ----------
def analyze(ticker: str, market: str) -> dict:
    """Needs the price history. A failing Fundamental, Technical or News agent does not stop the report:
    it is listed as missing and lowers the reliability score."""
    history, last = None, None
    for period in ("5y", "1y"):
        try:
            history = md.get_history(ticker, period)
            break
        except md.DataUnavailable as e:
            last = e
    if history is None:
        raise last  # type: ignore[misc]
    try:
        profile = md.get_profile(ticker)["profile"]
    except md.MarketDataError:
        profile = {}
    reports, errors = {}, {}
    for name, run in (("fundamental", lambda: fundamental_agent.analyze(ticker, market)),
                      ("technical", lambda: technical_agent.analyze(ticker, market, "1y")),
                      ("news", lambda: news_agent.analyze(ticker, market, 30))):
        try:
            reports[name] = run()
        except Exception as e:                               # one agent failing must not stop the risk report
            errors[name] = str(e)[:160]
    return build_report(ticker, market, history.df, profile, reports, errors)
