"""Module 6: Risk Analysis Agent. Pure Python (pandas/numpy), no network and no database, so every rule is unit-testable.

It does three things:
  1. measures price risk from the stock's own history (volatility, maximum drawdown, historical VaR, historical what-if scenarios)
  2. reads the Fundamental, Technical and News agents' outputs for financial risks, conflicts between agents, and missing or
     outdated information
  3. rates how reliable the combined findings are (complete? consistent? recent?)
Nothing is trained and nothing is forecast. All thresholds are rule-of-thumb conventions and are labelled that way.
"""
from datetime import datetime, timezone
from math import sqrt
from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd

TRADING_DAYS = 252
MIN_PRICE_ROWS = 60          # sessions needed for volatility / drawdown
MIN_SCENARIO_ROWS = 250      # sessions needed for historical scenarios
SCENARIO_HORIZON = 20        # trading sessions (about one month)
CORE_AGENTS = ("fundamental", "technical", "news")

DISCLAIMER = ("Risk measures describe what happened in the past and how complete and consistent the research findings are. "
              "They are not forecasts, not a guarantee of future behaviour and not investment advice.")

SECTOR_RISKS = {
    "Technology": ["Fast product cycles and technology shifts can make products obsolete.",
                   "Valuations are often high and sensitive to interest rates and growth expectations.",
                   "Export controls, tariffs and supply-chain concentration can hit hardware and semiconductor companies."],
    "Financial Services": ["Earnings depend on interest rates and credit quality.",
                           "Regulation and capital requirements can change quickly.",
                           "Loan losses tend to rise in economic downturns."],
    "Healthcare": ["Drug and device approvals, trial results and patent expiries can move earnings sharply.",
                   "Pricing and reimbursement policy changes can cut revenue.",
                   "Litigation and product-liability exposure."],
    "Consumer Cyclical": ["Demand falls when household incomes or confidence weaken.",
                          "Sensitive to interest rates and credit availability.",
                          "Inventory and discounting pressure in slowdowns."],
    "Consumer Defensive": ["Demand is stable, but input-cost inflation can squeeze margins.",
                           "Brand competition and private-label pressure.",
                           "Slow growth can make shares sensitive to interest-rate changes."],
    "Energy": ["Earnings follow oil and gas prices, which are volatile.",
               "Energy-transition and environmental policy risk.",
               "High capital spending needs."],
    "Industrials": ["Demand follows the economic cycle and capital spending.",
                    "Supply-chain and input-cost pressures.",
                    "Large contracts create concentration and execution risk."],
    "Basic Materials": ["Commodity price swings drive revenue.",
                        "Environmental regulation and compliance cost.",
                        "Demand is tied to construction and manufacturing cycles."],
    "Utilities": ["Regulated returns limit upside and can change with policy.",
                  "Heavy debt makes them sensitive to interest rates.",
                  "Weather and fuel-cost exposure."],
    "Real Estate": ["Property values and financing costs are sensitive to interest rates.",
                    "Occupancy and rent trends drive income.",
                    "Refinancing risk on maturing debt."],
    "Communication Services": ["Advertising and subscription revenue are cyclical and competitive.",
                               "Content and spectrum costs.",
                               "Regulatory and privacy scrutiny."],
}
FINANCIAL_SECTORS = {"Financial Services", "Financials", "Banks", "Insurance"}


def _r(v, d=2):
    return None if v is None or (isinstance(v, float) and (np.isnan(v) or np.isinf(v))) else round(float(v), d)


def _tier(value: Optional[float], cuts, labels):
    if value is None:
        return None
    for c, lab in zip(cuts, labels):
        if value < c:
            return lab
    return labels[-1]


# ------------------------------------------------------------------ 1. price risk
def price_risk(prices: Optional[pd.DataFrame]) -> Dict[str, Any]:
    if prices is None or len(prices) == 0:
        return {"available": False, "reason": "No price history was available."}
    df = prices[["date", "close"]].dropna().copy()
    df["date"] = pd.to_datetime(df["date"])
    df = df[df["close"] > 0].sort_values("date").drop_duplicates("date").reset_index(drop=True)
    n = len(df)
    if n < MIN_PRICE_ROWS:
        return {"available": False, "reason": f"Only {n} trading sessions of prices; at least {MIN_PRICE_ROWS} are needed for volatility and drawdown."}
    close = df["close"].to_numpy(float)
    dates = df["date"]
    lr = np.diff(np.log(close))
    sr = close[1:] / close[:-1] - 1

    def vol(k):
        return float(np.std(lr[-k:], ddof=1) * sqrt(TRADING_DAYS) * 100) if len(lr) >= k else None

    v20, v60, v252 = vol(20), vol(60), vol(252)
    vfull = float(np.std(lr, ddof=1) * sqrt(TRADING_DAYS) * 100)
    basis, basis_label = (v252, "1-year") if v252 is not None else (vfull, f"{n - 1}-session")
    tier = _tier(basis, (20, 35, 50), ("Low", "Moderate", "High", "Very high"))

    roll = (pd.Series(lr).rolling(20).std(ddof=1) * sqrt(TRADING_DAYS) * 100).dropna()
    regime = None
    if len(roll) >= 60:
        cur = float(roll.iloc[-1])
        rank = float((roll < cur).mean() * 100)
        regime = {"current_20d_pct": _r(cur), "median_20d_pct": _r(float(roll.median())), "percentile_rank": _r(rank, 0),
                  "label": "calmer than usual" if rank < 25 else "more volatile than usual" if rank > 75 else "typical"}

    run_max = np.maximum.accumulate(close)
    dd = close / run_max - 1
    i_tr = int(np.argmin(dd))
    i_pk = int(np.argmax(close[: i_tr + 1]))
    rec_idx = next((j for j in range(i_tr, n) if close[j] >= close[i_pk]), None)
    mdd = float(dd[i_tr] * 100)
    drawdown = {"max_pct": _r(mdd), "peak_date": dates.iloc[i_pk].strftime("%Y-%m-%d"),
                "trough_date": dates.iloc[i_tr].strftime("%Y-%m-%d"), "recovered": rec_idx is not None,
                "recovery_date": dates.iloc[rec_idx].strftime("%Y-%m-%d") if rec_idx is not None else None,
                "current_pct": _r(float(dd[-1] * 100)), "tier": _tier(abs(mdd), (15, 30, 50), ("Low", "Moderate", "High", "Very high"))}
    r20 = close[SCENARIO_HORIZON:] / close[:-SCENARIO_HORIZON] - 1 if n > SCENARIO_HORIZON else np.array([])
    var95 = float(np.percentile(sr, 5))
    return {
        "available": True, "reason": None, "sessions": n, "start_date": dates.iloc[0].strftime("%Y-%m-%d"),
        "end_date": dates.iloc[-1].strftime("%Y-%m-%d"), "latest_close": _r(close[-1], 4),
        "volatility": {"d20_pct": _r(v20), "d60_pct": _r(v60), "y1_pct": _r(v252), "full_pct": _r(vfull), "basis": basis_label,
                       "tier": tier, "regime": regime},
        "drawdown": drawdown,
        "extremes": {"worst_day_pct": _r(sr.min() * 100), "best_day_pct": _r(sr.max() * 100),
                     "worst_20d_pct": _r(r20.min() * 100) if len(r20) else None},
        "var": {"var95_1d_pct": _r(var95 * 100), "es95_1d_pct": _r(float(sr[sr <= var95].mean() * 100)),
                "note": "Historical 1-day value at risk: on the worst 5% of days the stock fell at least this much."},
    }


# ------------------------------------------------------------------ 2. historical what-if scenarios
def scenarios(prices: Optional[pd.DataFrame], price: Dict[str, Any]) -> Dict[str, Any]:
    note = ("Historical what-ifs built from this stock's own past 20-session moves. They are not forecasts: the windows overlap, "
            "the past may not repeat, and one stock's history is a small sample.")
    if not price.get("available"):
        return {"available": False, "reason": price.get("reason"), "horizon_sessions": SCENARIO_HORIZON, "rows": [], "note": note}
    df = prices[["date", "close"]].dropna()
    close = df.sort_values("date").drop_duplicates("date")["close"].to_numpy(float)
    close = close[close > 0]
    if len(close) < MIN_SCENARIO_ROWS:
        return {"available": False, "horizon_sessions": SCENARIO_HORIZON, "rows": [], "note": note,
                "reason": f"Only {len(close)} sessions of prices; at least {MIN_SCENARIO_ROWS} are needed for historical scenarios."}
    r = close[SCENARIO_HORIZON:] / close[:-SCENARIO_HORIZON] - 1
    last = float(close[-1])
    pcts = {p: float(np.percentile(r, p)) for p in (5, 25, 50, 75, 95)}
    names = {5: ("Bear", "Worst 5% of past 20-session moves"), 25: ("Cautious", "Weaker-than-typical past move (25th percentile)"),
             50: ("Base", "Median past 20-session move"), 75: ("Constructive", "Stronger-than-typical past move (75th percentile)"),
             95: ("Bull", "Best 5% of past 20-session moves")}
    rows = [{"name": names[p][0], "basis": names[p][1], "return_pct": _r(v * 100), "implied_price": _r(last * (1 + v), 2)}
            for p, v in pcts.items()]
    mdd = price["drawdown"]["max_pct"]
    rows.append({"name": "Stress", "basis": "A repeat of the worst past peak-to-trough fall, applied from today's price",
                 "return_pct": mdd, "implied_price": _r(last * (1 + mdd / 100), 2)})
    v20 = price["volatility"]["d20_pct"]
    one_sigma = None
    if v20 is not None:
        one_sigma = v20 * sqrt(SCENARIO_HORIZON / TRADING_DAYS)
    return {"available": True, "reason": None, "horizon_sessions": SCENARIO_HORIZON, "latest_close": _r(last, 4), "rows": rows,
            "negative_window_share_pct": _r(float((r < 0).mean() * 100), 1), "windows": int(len(r)),
            "one_sigma_20d_pct": _r(one_sigma), "note": note}


# ------------------------------------------------------------------ 3. financial and sector risks (from the Fundamental agent)
def _periods(fund: Dict[str, Any]) -> List[Dict[str, Any]]:
    return fund.get("annual") or fund.get("quarterly") or []


def _g(p: Optional[Dict[str, Any]], k: str):
    return None if not p else p.get(k)


def financial_risks(fund: Optional[Dict[str, Any]], sector: Optional[str]) -> Dict[str, Any]:
    if not fund:
        return {"available": False, "reason": "The Fundamental Analysis agent produced no result.", "flags": [],
                "profitability_direction": None, "growth_direction": None, "fundamental_view": None}
    per = _periods(fund)
    if not per:
        return {"available": False, "reason": "No financial statement periods were available.", "flags": [],
                "profitability_direction": None, "growth_direction": None, "fundamental_view": None}
    cur, prev = per[-1], (per[-2] if len(per) > 1 else None)
    is_fin = (sector or fund.get("sector")) in FINANCIAL_SECTORS
    flags: List[Dict[str, Any]] = []

    def flag(fid, sev, title, detail, evidence):
        flags.append({"id": fid, "severity": sev, "title": title, "detail": detail, "evidence": evidence})

    de, ic, nd, cr = (_g(cur, k) for k in ("debt_to_equity", "interest_coverage", "net_debt_to_ebitda", "current_ratio"))
    if not is_fin:       # leverage ratios are not comparable for banks and insurers
        if de is not None and de >= 1.0:
            flag("leverage", "high" if de >= 2.0 else "medium", "High debt relative to equity",
                 f"Debt-to-equity is {de:.2f}x ({'at least 2x' if de >= 2 else 'at least 1x'}).", {"debt_to_equity": _r(de)})
        if ic is not None and ic < 3:
            flag("interest_cover", "high" if ic < 1.5 else "medium", "Thin interest coverage",
                 f"Operating profit covers interest expense only {ic:.1f} times.", {"interest_coverage": _r(ic, 1)})
        if nd is not None and nd >= 3:
            flag("net_debt", "high" if nd >= 4 else "medium", "Net debt is large compared with earnings",
                 f"Net debt is {nd:.1f}x EBITDA.", {"net_debt_to_ebitda": _r(nd, 1)})
        if cr is not None and cr < 1:
            flag("liquidity", "high" if cr < 0.8 else "medium", "Short-term liquidity is tight",
                 f"Current ratio is {cr:.2f}, so current liabilities exceed current assets.", {"current_ratio": _r(cr)})

    ni = _g(cur, "net_income")
    nm, nm_prev = _g(cur, "net_margin"), _g(prev, "net_margin")
    prof_dir = None
    if ni is not None and ni < 0:
        prof_dir = "declining"
        flag("loss", "high", "The company reported a net loss", f"Net income for the period ending {cur['period_end']} is negative.",
             {"net_income": _r(ni, 0), "period_end": cur["period_end"]})
    elif nm is not None and nm_prev is not None:
        delta = nm - nm_prev
        prof_dir = "declining" if delta <= -2 else "improving" if delta >= 2 else "stable"
        if delta <= -2:
            flag("margin_decline", "high" if delta <= -5 else "medium", "Profit margin is falling",
                 f"Net margin fell from {nm_prev:.1f}% to {nm:.1f}% ({delta:+.1f} percentage points).",
                 {"net_margin": _r(nm, 1), "previous_net_margin": _r(nm_prev, 1)})
    nig = _g(cur, "net_income_growth")
    if prof_dir is None and nig is not None:
        prof_dir = "declining" if nig <= -10 else "improving" if nig >= 10 else "stable"
    if nig is not None and nig <= -20 and not any(f["id"] in ("loss",) for f in flags):
        flag("earnings_drop", "medium", "Net income fell sharply", f"Net income changed {nig:+.1f}% versus the prior comparable period.",
             {"net_income_growth": _r(nig, 1)})

    rg = _g(cur, "revenue_growth")
    growth_dir = None if rg is None else "shrinking" if rg < 0 else "growing" if rg >= 5 else "flat"
    if rg is not None and rg < 0:
        flag("revenue_decline", "high" if rg <= -10 else "medium", "Revenue is shrinking", f"Revenue changed {rg:+.1f}% versus the prior comparable period.",
             {"revenue_growth": _r(rg, 1)})

    ocf, fcf = _g(cur, "operating_cash_flow"), _g(cur, "free_cash_flow")
    if ocf is not None and ocf < 0:
        flag("cash_burn", "high", "Operations are using cash", "Operating cash flow is negative.", {"operating_cash_flow": _r(ocf, 0)})
    elif fcf is not None and fcf < 0:
        flag("negative_fcf", "medium", "Free cash flow is negative", "Spending on investment exceeds cash from operations.", {"free_cash_flow": _r(fcf, 0)})

    pe = next((v for v in fund.get("valuation", []) if v.get("key") == "pe" and v.get("available")), None)
    if pe and pe.get("value") is not None and pe["value"] > 40:
        flag("valuation", "medium", "Valuation is high", f"P/E is {pe['value']:.1f}x, so the share price assumes strong future earnings and can fall sharply on disappointment.",
             {"pe": _r(pe["value"], 1)})

    highs = sum(1 for f in flags if f["severity"] == "high")
    weak = sum([prof_dir == "declining", growth_dir == "shrinking", highs >= 1])
    strong = sum([prof_dir == "improving", growth_dir == "growing"])
    view = "weak" if weak >= 1 and strong == 0 else "strong" if strong >= 2 and weak == 0 else "mixed"
    return {"available": True, "reason": None, "period_end": cur["period_end"], "basis": "annual" if fund.get("annual") else "quarterly",
            "flags": flags, "profitability_direction": prof_dir, "growth_direction": growth_dir, "fundamental_view": view,
            "leverage_note": "Debt ratios are not assessed for banks and insurers because they are not comparable." if is_fin else None}


def sector_risks(sector: Optional[str], industry: Optional[str]) -> Dict[str, Any]:
    if not sector:
        return {"available": False, "reason": "The data source did not report a sector for this company.", "sector": None, "industry": industry, "considerations": []}
    items = SECTOR_RISKS.get(sector)
    if not items:
        return {"available": False, "reason": f"No general risk notes are defined for the sector '{sector}'.", "sector": sector, "industry": industry, "considerations": []}
    return {"available": True, "reason": None, "sector": sector, "industry": industry, "considerations": items,
            "note": "General considerations for this sector, not findings about this specific company."}


# ------------------------------------------------------------------ 4. conflicts between agents
def _tech_view(tech: Optional[Dict[str, Any]]) -> Optional[str]:
    if not tech:
        return None
    return {"Upward trend": "bullish", "Downward trend": "bearish", "Mixed signals": "mixed"}.get((tech.get("verdict") or {}).get("label"))


def _news_view(news: Optional[Dict[str, Any]]) -> Optional[str]:
    if not news:
        return None
    ov = news.get("overall") or {}
    if ov.get("limited_data"):
        return None
    return {"Positive": "positive", "Negative": "negative", "Mixed": "mixed", "Neutral": "neutral"}.get(ov.get("label"))


def detect_conflicts(tech: Optional[Dict], fin: Dict[str, Any], news: Optional[Dict]) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    tv, nv = _tech_view(tech), _news_view(news)
    fv = fin.get("fundamental_view") if fin.get("available") else None
    prof, growth = fin.get("profitability_direction"), fin.get("growth_direction")
    tl = (tech or {}).get("verdict", {}).get("label")
    nl = (news or {}).get("overall", {}).get("label")

    def add(cid, sev, agents, title, desc, evidence):
        out.append({"id": cid, "severity": sev, "agents": agents, "title": title, "description": desc, "evidence": evidence,
                    "guidance": "These findings disagree. Do not read the combined result as one clear signal; check the underlying agent pages."})

    t_ev = {"agent": "technical", "statement": f"Technical verdict: {tl}."}
    f_ev = lambda s: {"agent": "fundamental", "statement": s}
    n_ev = {"agent": "news", "statement": f"News sentiment: {nl}."}
    if tv == "bullish" and prof == "declining":
        add("tech_up_profit_down", "high", ["technical", "fundamental"], "Price trend is up but profitability is declining",
            "The technical indicators point upward while the company's profitability is falling. The price may be moving ahead of, or against, the fundamentals.",
            [t_ev, f_ev(f"Profitability is declining (period ending {fin.get('period_end')}).")])
    elif tv == "bullish" and fv == "weak":
        add("tech_up_fund_weak", "medium", ["technical", "fundamental"], "Price trend is up but the fundamentals look weak",
            "The technical indicators point upward while the fundamental analysis shows weakness.", [t_ev, f_ev("Fundamental view: weak (declining, shrinking or high-severity financial risks).")])
    if tv == "bearish" and fv == "strong":
        add("tech_down_fund_strong", "medium", ["technical", "fundamental"], "Price trend is down but the fundamentals look strong",
            "The technical indicators point downward while profitability and growth look healthy.", [t_ev, f_ev("Fundamental view: strong (improving profitability, growing revenue).")])
    if nv == "positive" and tv == "bearish":
        add("news_pos_tech_down", "medium", ["news", "technical"], "News is positive but the price trend is down",
            "Recent coverage is positive while the price indicators point downward.", [n_ev, t_ev])
    if nv == "negative" and tv == "bullish":
        add("news_neg_tech_up", "medium", ["news", "technical"], "News is negative but the price trend is up",
            "Recent coverage is negative while the price indicators point upward.", [n_ev, t_ev])
    if nv == "positive" and prof == "declining":
        add("news_pos_profit_down", "medium", ["news", "fundamental"], "News is positive but profitability is declining",
            "Recent coverage is positive while the financial statements show falling profitability.", [n_ev, f_ev("Profitability is declining.")])
    if nv == "negative" and fv == "strong":
        add("news_neg_fund_strong", "low", ["news", "fundamental"], "News is negative but the fundamentals look strong",
            "Recent coverage is negative while the financial statements look healthy; the news may concern events not yet visible in the statements.",
            [n_ev, f_ev("Fundamental view: strong.")])
    nc = (news or {}).get("conflicts") or {}
    if nc.get("level") == "High":
        add("news_internal", "medium", ["news"], "News reports disagree with each other", nc.get("message") or "Reports show a high level of conflict.",
            [{"agent": "news", "statement": f"Conflict level: {nc.get('level')} ({nc.get('positive')} positive vs {nc.get('negative')} negative reports)."}])
    return out


# ------------------------------------------------------------------ 5. missing or outdated information
def _age_days(iso_text: Optional[str], now: datetime) -> Optional[int]:
    if not iso_text:
        return None
    try:
        d = pd.Timestamp(iso_text)
        d = d.tz_convert("UTC").tz_localize(None) if d.tzinfo else d
        return int((now.replace(tzinfo=None) - d.to_pydatetime()).days)
    except Exception:
        return None


def data_gaps(agents: Dict[str, Dict[str, Any]], price: Dict[str, Any], now: datetime) -> List[Dict[str, Any]]:
    gaps: List[Dict[str, Any]] = []
    add = lambda agent, sev, msg: gaps.append({"agent": agent, "severity": sev, "message": msg})
    for name in CORE_AGENTS:
        a = agents.get(name) or {"status": "not_run"}
        if a["status"] != "completed":
            add(name, "error", f"The {name} analysis is unavailable: {a.get('reason') or 'it was not run.'}")
    for name in CORE_AGENTS:                      # a stored (earlier) result is shown as such, and flagged when it is old
        a = agents.get(name) or {}
        age = _age_days(a.get("run_at"), now) if a.get("status") == "completed" else None
        if age is not None and age > 7:
            add(name, "warning", f"The {name} result used here was produced {age} days ago (stored result). Re-run it for current findings.")
    if price.get("available"):
        age = _age_days(price["end_date"], now)
        if age is not None and age > 7:
            add("technical", "warning", f"The latest price is dated {price['end_date']}, {age} days old (outdated).")
    else:
        add("risk", "error", f"Price risk could not be measured: {price.get('reason')}")

    tech = (agents.get("technical") or {}).get("output") or {}
    if tech.get("from_cache"):
        add("technical", "warning", "Prices came from stored data because the live source was unreachable.")
    for w in tech.get("warnings", [])[:2]:
        add("technical", "info", w)

    fund = (agents.get("fundamental") or {}).get("output")
    if fund:
        if fund.get("from_cache"):
            add("fundamental", "warning", "Financial statements are a stored snapshot because the live source returned nothing.")
        per = fund.get("annual") or []
        if per:
            age = _age_days(per[-1]["period_end"], now)
            if age is not None and age > 456:
                add("fundamental", "warning", f"The latest annual statements are for the period ending {per[-1]['period_end']} ({age // 30} months ago, outdated).")
        comp = fund.get("completeness_pct")
        if comp is not None and comp < 70:
            add("fundamental", "warning", f"Only {comp:.0f}% of the expected statement line items were available.")
        for i in [i for i in fund.get("issues", []) if i.get("severity") in ("error", "warning")][:3]:
            add("fundamental", "warning" if i["severity"] == "warning" else "error", f"{i['area']}: {i['message']}")

    news = (agents.get("news") or {}).get("output")
    if news:
        items = news.get("items") or []
        if not items:
            add("news", "warning", "No recent news or announcements were found.")
        else:
            newest = max((i.get("published_at_iso") for i in items if i.get("published_at_iso")), default=None)
            age = _age_days(newest, now)
            if newest is None:
                add("news", "warning", "None of the news items carried a publication date.")
            elif age is not None and age > 14:
                add("news", "warning", f"The newest news item is {age} days old (outdated).")
            if (news.get("overall") or {}).get("limited_data"):
                add("news", "warning", "Fewer than 5 company-specific news items were found, so the sentiment rests on very little evidence.")
        for s in news.get("sources", []):
            if s.get("status") == "failed":
                add("news", "warning", f"{s['name']} could not be reached.")
            elif s.get("status") == "not_applicable":
                add("news", "info", s.get("note") or f"{s['name']} is not available for this market.")
        if (news.get("conflicts") or {}).get("unmatched_count"):
            add("news", "info", f"{news['conflicts']['unmatched_count']} corporate-event report(s) had no matching official filing.")
    return gaps


# ------------------------------------------------------------------ 6. overall risk level and reliability of the findings
def overall_risk(price: Dict[str, Any], fin: Dict[str, Any], conflicts: List[Dict[str, Any]]) -> Dict[str, Any]:
    comps = []
    tiers = {"Low": 0, "Moderate": 1, "High": 2, "Very high": 3}
    if price.get("available"):
        v = price["volatility"]["tier"]
        d = price["drawdown"]["tier"]
        comps.append({"name": "Volatility", "points": tiers[v], "max": 3, "detail": f"{v} ({price['volatility']['basis']} annualised volatility {price['volatility']['y1_pct'] or price['volatility']['full_pct']}%)"})
        comps.append({"name": "Maximum drawdown", "points": tiers[d], "max": 3, "detail": f"{d} (worst fall {price['drawdown']['max_pct']}%)"})
    if fin.get("available"):
        hi = sum(1 for f in fin["flags"] if f["severity"] == "high")
        me = sum(1 for f in fin["flags"] if f["severity"] == "medium")
        comps.append({"name": "Financial risks", "points": min(3, 2 * hi + me), "max": 3, "detail": f"{hi} high and {me} medium financial risk flag(s)"})
    hc = sum(1 for c in conflicts if c["severity"] == "high")
    mc = sum(1 for c in conflicts if c["severity"] == "medium")
    comps.append({"name": "Conflicting findings", "points": min(2, 2 * hc + mc), "max": 2, "detail": f"{hc} high and {mc} medium conflict(s) between agents"})
    if not price.get("available") and not fin.get("available"):
        return {"level": "Not assessed", "points": None, "max_points": None, "components": comps,
                "note": "Neither price history nor financial statements were available, so the overall risk level could not be rated."}
    pts, mx = sum(c["points"] for c in comps), sum(c["max"] for c in comps)
    share = pts / mx if mx else 0
    level = "Low" if share <= 0.2 else "Moderate" if share <= 0.45 else "Elevated" if share <= 0.75 else "High"
    return {"level": level, "points": pts, "max_points": mx, "components": comps,
            "note": "Rule-based score from rule-of-thumb thresholds (they are conventions, not a standard). It rates risk, not expected return."}


def reliability(agents: Dict[str, Dict[str, Any]], price: Dict[str, Any], conflicts: List[Dict[str, Any]], gaps: List[Dict[str, Any]]) -> Dict[str, Any]:
    ded: List[Dict[str, Any]] = []
    for name in CORE_AGENTS:
        if (agents.get(name) or {}).get("status") != "completed":
            ded.append({"reason": f"{name.capitalize()} analysis unavailable", "points": 25})
    if not price.get("available"):
        ded.append({"reason": "Price risk could not be measured", "points": 15})
    for c in conflicts:
        ded.append({"reason": f"Conflict: {c['title']}", "points": {"high": 10, "medium": 5, "low": 2}[c["severity"]]})
    warns = [g for g in gaps if g["severity"] == "warning"]
    if warns:
        ded.append({"reason": f"{len(warns)} data-quality warning(s) (missing, stored or outdated data)", "points": min(20, 5 * len(warns))})
    score = max(0, 100 - sum(d["points"] for d in ded))
    level = "High" if score >= 75 else "Medium" if score >= 50 else "Low"
    return {"level": level, "score": score, "deductions": ded,
            "note": "Reliability describes how complete, recent and consistent the combined findings are. It does not say whether the stock will perform well."}


# ------------------------------------------------------------------ 7. uncertainty and limitations
def limitations(price: Dict[str, Any], fin: Dict[str, Any], agents: Dict[str, Dict[str, Any]], scen: Dict[str, Any]) -> List[str]:
    out = []
    if price.get("available"):
        out.append(f"Volatility and drawdown use {price['sessions']} trading sessions ({price['start_date']} to {price['end_date']}). Past volatility does not predict future volatility, and a calm period can end quickly.")
    if scen.get("available"):
        out.append(f"Scenarios use {scen['windows']} overlapping 20-session windows from this stock's own history. Overlapping windows are not independent, and the past may not repeat.")
    if fin.get("available"):
        out.append(f"Financial risks come from statements for the period ending {fin['period_end']} ({fin['basis']}). Statements are reported after the period ends and can be restated.")
    news = (agents.get("news") or {}).get("output")
    if news:
        eng = (news.get("engine") or {}).get("label", "an automatic sentiment engine")
        out.append(f"News sentiment comes from {len(news.get('items', []))} retrieved items using {eng}; it can miss sarcasm and context, and it reflects only the sources that responded.")
    out.append("Conflicts are detected by simple rules comparing each agent's headline result. They show where findings disagree; they do not say which agent is right.")
    out.append("Sector considerations are general notes for the sector, not findings about this company.")
    out.append("The overall risk level and reliability score use rule-of-thumb thresholds. Different reasonable thresholds would give different labels.")
    out.append("This analysis is not investment advice and does not predict future prices.")
    return out


# ------------------------------------------------------------------ the agent
def analyse_risk(prices: Optional[pd.DataFrame], agents: Dict[str, Dict[str, Any]], *, symbol: str, company: Optional[str] = None,
                 sector: Optional[str] = None, industry: Optional[str] = None, now: Optional[datetime] = None) -> Dict[str, Any]:
    """agents: {"fundamental"|"technical"|"news": {"status": "completed"|"unavailable"|"not_run", "output": dict|None, "reason": str|None}}"""
    now = now or datetime.now(timezone.utc)
    fund = (agents.get("fundamental") or {}).get("output") if (agents.get("fundamental") or {}).get("status") == "completed" else None
    tech = (agents.get("technical") or {}).get("output") if (agents.get("technical") or {}).get("status") == "completed" else None
    news = (agents.get("news") or {}).get("output") if (agents.get("news") or {}).get("status") == "completed" else None
    sector = sector or (fund or {}).get("sector")
    industry = industry or (fund or {}).get("industry")

    price = price_risk(prices)
    scen = scenarios(prices, price)
    fin = financial_risks(fund, sector)
    sec = sector_risks(sector, industry)
    conflicts = detect_conflicts(tech, fin, news)
    gaps = data_gaps(agents, price, now)
    overall = overall_risk(price, fin, conflicts)
    rel = reliability(agents, price, conflicts, gaps)
    return {
        "symbol": symbol, "company": company, "as_of": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "overall": overall, "reliability": rel,
        "price_risk": price, "financial_risks": fin, "sector_risks": sec, "conflicts": conflicts, "data_gaps": gaps,
        "scenarios": scen,
        "agents": [{"agent": n, "status": (agents.get(n) or {}).get("status", "not_run"), "reason": (agents.get(n) or {}).get("reason")}
                   for n in CORE_AGENTS],
        "limitations": limitations(price, fin, agents, scen), "disclaimer": DISCLAIMER,
    }
