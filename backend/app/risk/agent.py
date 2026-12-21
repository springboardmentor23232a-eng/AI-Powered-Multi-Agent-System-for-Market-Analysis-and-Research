"""Risk analysis agent (rule based, with statistical scenario simulation).

It does two jobs the specification asks for:
  1. examine the risks of the stock (volatility, drawdown, financial and sector risks, scenarios), and
  2. judge how reliable the combined findings of the Fundamental, Technical and News agents are
     (conflicts between them, missing or outdated data, uncertainty and limitations).
"""
from datetime import datetime, timezone

import numpy as np
import pandas as pd

from .sectors import RISKS, canonical

DISCLAIMER = "Risk measures describe past behaviour and company reports, and scenarios are simulations, not forecasts. This is not investment advice."
BENCH = {"NASDAQ": ("^GSPC", "S&P 500"), "NYSE": ("^GSPC", "S&P 500"), "NSE": ("^NSEI", "Nifty 50"), "BSE": ("^BSESN", "Sensex")}
WEIGHTS = {"Market risk": 0.45, "Financial risk": 0.25, "News and sector risk": 0.15, "Model risk": 0.15}
HORIZON = 63  # trading days, about 3 months


def scale(v, lo, hi):
    """0..100 linear between a comfortable value lo and a dangerous value hi (either direction)."""
    return float(np.clip((v - lo) / (hi - lo), 0, 1) * 100)


def level(score):
    return "low" if score < 33 else "moderate" if score < 66 else "high"


def F(cat, name, value, shown, score, text):
    return {"category": cat, "name": name, "value": value, "shown": shown, "score": round(score), "level": level(score), "text": text}


# ---------------------------------------------------------------- market risk
def market_block(p: pd.DataFrame, bench: pd.DataFrame | None, bench_name: str) -> dict:
    p = p.sort_values("date").reset_index(drop=True)
    c = p["close"].astype(float)
    dates = pd.to_datetime(p["date"])
    r = c.pct_change().dropna()
    w = r.tail(252)
    ann = lambda x: float(x.std() * np.sqrt(252))  # noqa: E731
    roll = r.rolling(21).std() * np.sqrt(252)
    ewma = float(np.sqrt((r.pow(2).ewm(alpha=0.06, adjust=False).mean()).iloc[-1] * 252))
    hist_vol = roll.dropna()
    cum = c / c.cummax() - 1
    trough_i = int(cum.idxmin())
    peak_i = int(c.iloc[: trough_i + 1].idxmax())
    rec = c.iloc[trough_i:][c.iloc[trough_i:] >= c.iloc[peak_i]]
    yr = cum.tail(252)
    s = {"vol_1y": ann(w), "vol_3m": ann(r.tail(63)), "vol_all": ann(r), "ewma_vol": ewma,
         "vol_percentile": float((hist_vol < roll.iloc[-1]).mean()) if len(hist_vol) > 30 and not pd.isna(roll.iloc[-1]) else None,
         "downside_dev": ann(w[w < 0]) if (w < 0).sum() > 2 else None,
         "max_dd_1y": float(yr.min()), "max_dd_all": float(cum.min()), "current_dd": float(cum.iloc[-1]),
         "dd_peak": str(dates[peak_i].date()), "dd_trough": str(dates[trough_i].date()), "dd_recovered": str(dates[rec.index[0]].date()) if len(rec) else None,
         "var95": float(-np.percentile(w, 5)), "cvar95": float(-w[w <= np.percentile(w, 5)].mean()), "worst_day": float(w.min()),
         "sharpe": float(w.mean() / w.std() * np.sqrt(252)) if w.std() else None, "beta": None, "correlation": None, "years": round(len(c) / 252, 1)}
    series = {"dates": [str(d.date()) for d in dates.tail(252)], "drawdown": [round(float(x), 4) for x in yr],
              "roll_vol": [None if pd.isna(x) else round(float(x), 4) for x in roll.tail(252)]}
    hist, edges = np.histogram(w * 100, bins=24)
    series["hist"] = {"counts": hist.tolist(), "edges": [round(float(e), 2) for e in edges], "var95": round(-s["var95"] * 100, 2)}
    if bench is not None and len(bench) > 60:
        b = bench.sort_values("date").copy()
        b["date"] = pd.to_datetime(b["date"])
        b = b.set_index("date")["close"].astype(float).pct_change()
        sr = pd.Series(r.values, index=dates.iloc[1:].values)
        j = pd.concat([sr, b], axis=1, join="inner").dropna().tail(252)
        if len(j) > 60 and j.iloc[:, 1].var() > 0:
            s["beta"], s["correlation"] = float(j.cov().iloc[0, 1] / j.iloc[:, 1].var()), float(j.corr().iloc[0, 1])
            both = (1 + j).cumprod()
            series["rel"] = {"dates": [str(d.date()) for d in both.index], "stock": [round(float(x), 4) for x in both.iloc[:, 0]], "bench": [round(float(x), 4) for x in both.iloc[:, 1]]}
    f = [F("Market risk", "Historical volatility (1 year)", s["vol_1y"], f"{s['vol_1y'] * 100:.0f}%", scale(s["vol_1y"], .15, .60),
           f"The price typically swings about {s['vol_1y'] * 100:.0f}% a year; the last 3 months ran at {s['vol_3m'] * 100:.0f}%"
           + (f", higher than {s['vol_percentile'] * 100:.0f}% of the 21-day readings in the history." if s["vol_percentile"] is not None else ".")),
         F("Market risk", "Maximum drawdown (1 year)", s["max_dd_1y"], f"{s['max_dd_1y'] * 100:.0f}%", scale(-s["max_dd_1y"], .10, .50),
           f"The stock's worst fall from a peak in the last year was {abs(s['max_dd_1y']) * 100:.0f}%. Over {s['years']} years it was {abs(s['max_dd_all']) * 100:.0f}% (peak {s['dd_peak']}, low {s['dd_trough']}, "
           + (f"recovered {s['dd_recovered']})." if s["dd_recovered"] else "not yet recovered).")),
         F("Market risk", "Value at Risk (95%, 1 day)", s["var95"], f"{s['var95'] * 100:.1f}%", scale(s["var95"], .01, .05),
           f"On 1 trading day in 20 the stock lost {s['var95'] * 100:.1f}% or more, and the average loss on those days was {s['cvar95'] * 100:.1f}%.")]
    if s["beta"] is not None:
        f.append(F("Market risk", f"Beta vs {bench_name}", s["beta"], f"{s['beta']:.2f}", scale(s["beta"], .8, 1.8),
                   f"The stock has moved about {s['beta']:.2f} times as much as {bench_name}. Above 1.3 amplifies market falls."))
    return {"stats": s, "series": series, "factors": f, "returns": r}


# ---------------------------------------------------------------- financial and sector risk
def financial_block(series, years, profile, news):
    out = {"factors": [], "risks": [], "sector": None, "sector_risks": []}
    if series and years:
        y, py = years[-1], (years[-2] if len(years) > 1 else None)
        g = lambda k, yy=y: (series.get(k) or {}).get(yy)  # noqa: E731
        de, cr, ic, nm, rg, eg, cc = g("debt_to_equity"), g("current_ratio"), g("interest_coverage"), g("net_margin"), g("revenue_growth"), g("earnings_growth"), g("cash_conversion")
        nm_prev = g("net_margin", py) if py else None
        add = lambda sev, area, text: out["risks"].append({"area": area, "severity": sev, "text": text})  # noqa: E731
        if de is not None:
            out["factors"].append(F("Financial risk", "Debt to equity", de, f"{de:.2f}", scale(de, .5, 3.0), f"The company carries {de:.2f} of debt per 1 of shareholder equity ({y})."))
            if de > 2: add("high", "Leverage", f"Debt is {de:.1f} times equity, which leaves little room if earnings fall.")
            elif de > 1: add("moderate", "Leverage", f"Debt is {de:.1f} times equity, above a comfortable level for many businesses.")
        if cr is not None:
            out["factors"].append(F("Financial risk", "Current ratio", cr, f"{cr:.2f}", scale(cr, 2.0, .8), f"Short-term assets cover short-term bills {cr:.2f} times."))
            if cr < 1: add("high", "Liquidity", f"Current ratio is {cr:.2f}; short-term bills exceed short-term assets.")
            elif cr < 1.3: add("moderate", "Liquidity", f"Current ratio is {cr:.2f}, a thin liquidity cushion.")
        if ic is not None:
            out["factors"].append(F("Financial risk", "Interest coverage", ic, f"{ic:.1f}x", 100 if ic < 0 else scale(ic, 8, 1.5), f"Operating profit covers interest costs {ic:.1f} times."))
            if ic < 2: add("high", "Debt service", f"Operating profit covers interest only {ic:.1f} times.")
            elif ic < 4: add("moderate", "Debt service", f"Interest cover of {ic:.1f} times is adequate but not strong.")
        if nm is not None:
            out["factors"].append(F("Financial risk", "Net profit margin", nm, f"{nm * 100:.1f}%", scale(nm, .15, -.05), f"The company keeps {nm * 100:.1f}% of revenue as profit."))
            if nm < 0: add("high", "Profitability", f"The company made a net loss in {y} (margin {nm * 100:.1f}%).")
            if nm_prev is not None and nm - nm_prev < -0.02:
                add("high" if nm - nm_prev < -0.05 else "moderate", "Declining profitability", f"Net margin fell from {nm_prev * 100:.1f}% to {nm * 100:.1f}% in the latest year.")
        if rg is not None and rg < 0: add("moderate", "Growth", f"Revenue fell {abs(rg) * 100:.1f}% in the latest year.")
        if eg is not None and eg < -0.10: add("moderate", "Earnings", f"Net income fell {abs(eg) * 100:.0f}% in the latest year.")
        if cc is not None and cc < 0.7 and (nm or 0) > 0: add("moderate", "Earnings quality", f"Operating cash flow is only {cc * 100:.0f}% of reported profit, so profit is not turning into cash.")
        out["latest_year"] = y
        out["declining_profitability"] = any(r["area"] == "Declining profitability" or (r["area"] == "Earnings") for r in out["risks"]) or (nm is not None and nm < 0)
    sec = canonical((profile or {}).get("sector"))
    out["sector"] = sec or (profile or {}).get("sector")
    if sec:
        out["sector_risks"] = [{"risk": a, "text": b} for a, b in RISKS[sec]]
    return out


# ---------------------------------------------------------------- stances and conflicts
def stances(fund, tech, news, fin):
    st = {}
    if tech:
        st["Technical"] = {"Upward trend": "positive", "Downward trend": "negative"}.get(tech["verdict"], "neutral")
    if news:
        st["News"] = {"positive": "positive", "negative": "negative"}.get(news["overall_label"], "neutral")
    if fund:
        sc = sum({"positive": 1, "caution": -1}.get(s["tone"], 0) for s in fund["signals"] if s["area"] in ("Growth", "Profitability", "Financial stability"))
        if fin.get("declining_profitability"):
            sc -= 1
        st["Fundamental"] = "positive" if sc >= 1 else "negative" if sc <= -1 else "neutral"
    return st


def conflicts(fund, tech, news, fin, vol_score):
    st, out = stances(fund, tech, news, fin), []
    add = lambda sev, agents, title, text, check: out.append({"severity": sev, "agents": agents, "title": title, "text": text, "check": check})  # noqa: E731
    t, f, n = st.get("Technical"), st.get("Fundamental"), st.get("News")
    decl = fin.get("declining_profitability")
    if t == "positive" and (f == "negative" or decl):
        add("high", ["Technical", "Fundamental"], "Price trend is positive but the business is weakening",
            f"Technical analysis shows {tech['verdict'].lower()}, but the fundamental analysis finds " + ("declining profitability" if decl else "weak fundamentals") + ". The price may be running ahead of the company's results.",
            "Check whether earnings are recovering and what is driving the price (sentiment, buying pressure) before trusting the trend.")
    if t == "negative" and f == "positive":
        add("moderate", ["Technical", "Fundamental"], "Weak price trend despite solid fundamentals",
            "Indicators show a downward trend while the financial statements look healthy. Either the market sees a risk the statements do not show yet, or the stock is oversold.",
            "Look for news or sector events behind the fall, and compare the valuation with peers.")
    if n == "positive" and t == "negative" or n == "negative" and t == "positive":
        add("moderate", ["News", "Technical"], "News tone and price trend disagree",
            f"News sentiment is {news['overall_label']} while the price trend is {tech['verdict'].lower()}. News may not be priced in yet, or the price is reacting to something the headlines miss.",
            "Open the key events on the News page and check their dates against the price moves.")
    if n == "negative" and f == "positive":
        add("moderate", ["News", "Fundamental"], "Negative news around a financially solid company",
            "Recent coverage is negative although the statements look healthy. The risk may be regulatory, legal or operational rather than financial.",
            "Read the regulatory and incident stories; check whether they threaten future results.")
    if n == "positive" and f == "negative":
        add("moderate", ["News", "Fundamental"], "Positive news but weak fundamentals",
            "Headlines are upbeat while the financial analysis is cautious. Announcements are not the same as results.", "Check whether the good news has reached revenue and profit yet.")
    if fund and fund.get("ml", {}).get("available") and fund["ml"]["validation"]["status"] == "conflict":
        add("moderate", ["Fundamental rules", "Fundamental model"], "Rules and AI model disagree", fund["ml"]["validation"]["summary"], "Rely on the rule-based reading and the numbers behind it, not on the model score.")
    if tech and tech.get("ml", {}).get("available"):
        p = tech["ml"]["predictions"].get("trend")
        if p and tech["verdict"] == "Upward trend" and p["probability"] < 0.35:
            add("moderate", ["Technical rules", "Technical model"], "Indicators say upward, model expects the trend to fade",
                f"The model gives only {p['probability'] * 100:.0f}% odds that the upward trend is still in place in 10 days.", "Treat the trend as weak and watch for a break below the 50-day average.")
        if p and tech["verdict"] == "Downward trend" and p["probability"] > 0.65:
            add("moderate", ["Technical rules", "Technical model"], "Indicators say downward, model expects an upward trend",
                f"The model gives {p['probability'] * 100:.0f}% odds of an upward trend in 10 days.", "Wait for the indicators to confirm a turn.")
    if news and news.get("conflicts"):
        add("low", ["News"], "News reports contradict each other", f"{len(news['conflicts'])} conflicting item(s) were found inside the news itself, for example: {news['conflicts'][0]['explanation'][:170]}", "Read the conflicts tab of the News analysis and go to the original sources.")
    if vol_score >= 66 and st and all(v == "positive" for v in st.values()):
        add("low", list(st), "All agents are positive, yet volatility is high", "Agreement does not remove risk: this stock swings a lot, so a positive reading can reverse quickly.", "Size positions for the volatility, not just the signal.")
    return out, st


# ---------------------------------------------------------------- missing and outdated information
def data_gaps(now, last_bar, source, series, years, profile, bench_ok, fund, tech, news, errors, n_bars):
    gaps = []
    add = lambda sev, kind, item, text, impact: gaps.append({"severity": sev, "kind": kind, "item": item, "text": text, "impact": impact})  # noqa: E731
    age = (now.date() - last_bar).days
    if age > 5:
        add("high" if age > 30 else "moderate", "outdated", "Price data", f"The latest price is dated {last_bar} ({age} days old; source: {source}).", "Volatility, drawdown and the technical trend describe a past period, not today.")
    if n_bars < 252:
        add("moderate", "limited", "Price history", f"Only {n_bars} trading days of prices are available.", "One-year volatility and drawdown are less reliable.")
    if errors:
        for k, e in errors.items():
            add("high", "missing", f"{k} analysis", f"The {k.lower()} agent could not run: {e}", f"The risk view has no {k.lower()} evidence and cross-checks involving it were skipped.")
    if series and years:
        end = pd.Timestamp(years[-1])
        fage = (pd.Timestamp(now.date()) - end).days
        if fage > 455:
            add("high" if fage > 730 else "moderate", "outdated", "Financial statements", f"The latest annual statements are for fiscal year ending {end.date()} ({fage // 30} months old).", "Debt, margins and profitability may have changed since.")
        if len(years) < 3:
            add("moderate", "limited", "Financial history", f"Only {len(years)} years of statements are available.", "Trends in margins and growth cannot be judged well.")
        miss = [k for k in ("revenue", "net_income", "equity", "total_debt", "current_assets", "interest_expense") if (series.get(k) or {}).get(years[-1]) is None]
        if miss:
            add("moderate", "missing", "Statement items", f"Missing in the latest year: {', '.join(m.replace('_', ' ') for m in miss)}.", "Some financial risk ratios could not be calculated.")
    elif "Fundamental" not in (errors or {}):
        add("high", "missing", "Financial statements", "No annual statements were available.", "Financial risk could not be assessed.")
    if not (profile or {}).get("sector"):
        add("moderate", "missing", "Sector", "The company's sector is not available.", "Sector-related risks could not be listed.")
    if not bench_ok:
        add("moderate", "missing", "Market index data", "The benchmark index could not be loaded.", "Beta and market-stress scenarios assume a beta of 1.")
    if fund:
        issues = [i for i in fund.get("data_issues", []) if i.get("kind") != "note"]
        if issues:
            add("low", "limited", "Statement quality checks", f"The fundamental agent flagged {len(issues)} data issue(s).", "Some ratios may be distorted.")
        if not fund.get("ml", {}).get("available"):
            add("low", "missing", "Fundamental AI model", "The model could not be applied to this company.", "Only the rule-based fundamental reading is available.")
    if news:
        if news["articles_used"] < 5:
            add("moderate", "limited", "News coverage", f"Only {news['articles_used']} distinct stories were found.", "Sentiment from so few stories is unstable.")
        newest = (now.date() - datetime.fromisoformat(news["as_of"]).date()).days
        if newest > 7:
            add("moderate", "outdated", "News", f"The newest story is {newest} days old.", "Recent developments may not be reflected.")
        if news["official_count"] == 0:
            add("low", "limited", "Official announcements", "No official filings were found, so facts rest on press coverage.", "Reports are harder to confirm.")
        if news["engine"]["engine"] == "lexicon":
            add("low", "limited", "Sentiment model", "Sentiment uses the rule-based lexicon, whose accuracy has not been measured on labelled data.", "Individual story labels may be wrong.")
    if tech and tech["bars_total"] < 252:
        add("low", "limited", "Technical history", f"Only {tech['bars_total']} bars were available for the indicators.", "The 200-day average is missing or unstable.")
    return gaps


# ---------------------------------------------------------------- scenarios
def scenarios(r: pd.Series, price: float, beta: float | None, max_dd_all: float, seed=7):
    rng = np.random.default_rng(seed)
    x = r.tail(504).values
    x = x - x.mean()  # remove past drift: scenarios add their own, so the past does not leak into the future
    sig_h = float(x.std() * np.sqrt(HORIZON))
    n = 5000
    draws = rng.choice(x, size=(n, HORIZON))

    def sim(drift_total=0.0, vol_mult=1.0):
        paths = np.cumprod(1 + draws * vol_mult + drift_total / HORIZON, axis=1)
        end = paths[:, -1]
        return paths, end

    rows = []

    def row(name, desc, assume, end, paths=None):
        rows.append({"name": name, "description": desc, "assumption": assume, "median": round(float(price * np.median(end)), 2), "low": round(float(price * np.percentile(end, 5)), 2),
                     "high": round(float(price * np.percentile(end, 95)), 2), "median_pct": round(float(np.median(end) - 1), 4), "low_pct": round(float(np.percentile(end, 5) - 1), 4),
                     "high_pct": round(float(np.percentile(end, 95) - 1), 4), "p_loss_10": round(float((end < 0.9).mean()), 3), "p_loss_20": round(float((end < 0.8).mean()), 3)})
    pb, eb = sim()
    row("Base case", "Prices keep behaving as in the last two years, with no expected drift.", "Zero drift, historical daily moves resampled", eb)
    _, e = sim(+0.5 * sig_h)
    row("Optimistic", "Trend, news and fundamentals turn out supportive.", "Return shifted up by half a 3-month standard deviation", e)
    _, e = sim(-0.5 * sig_h, 1.25)
    row("Pessimistic", "Weak results or negative news weigh on the shares and volatility rises.", "Return shifted down by half a standard deviation, volatility +25%", e)
    b = beta if beta is not None else 1.0
    _, e = sim(-0.20 * b, 1.5)
    row("Market stress", f"The wider market falls 20% and the stock follows with a beta of {b:.2f}.", "Return of -20% x beta, volatility +50%", e)
    _, e = sim(0.0, 2.0)
    row("Volatility spike", "A shock doubles daily price swings without a clear direction.", "Zero drift, volatility x2", e)
    rows.append({"name": "Repeat of worst past fall", "description": f"The stock repeats its worst historical drawdown ({max_dd_all * 100:.0f}%) from today's price.", "assumption": "Single deterministic outcome",
                 "median": round(price * (1 + max_dd_all), 2), "low": round(price * (1 + max_dd_all), 2), "high": round(price * (1 + max_dd_all), 2), "median_pct": round(max_dd_all, 4),
                 "low_pct": round(max_dd_all, 4), "high_pct": round(max_dd_all, 4), "p_loss_10": 1.0 if max_dd_all < -0.1 else 0.0, "p_loss_20": 1.0 if max_dd_all < -0.2 else 0.0})
    fan = {"days": list(range(0, HORIZON + 1, 3)), "price": price}
    for q in (5, 25, 50, 75, 95):
        fan[f"p{q}"] = [round(float(price * v), 2) for v in [1.0] + list(np.percentile(pb, q, axis=0))][::3][: len(fan["days"])]
    return rows, fan


# ---------------------------------------------------------------- limitations and reliability
def limitations(fund, tech, news, gaps, st):
    L = []
    if tech and tech.get("ml", {}).get("available"):
        for k, p in tech["ml"]["predictions"].items():
            L.append(f"The technical {k} model was right {p['accuracy'] * 100:.0f}% of the time on unseen data, against {p['baseline'] * 100:.0f}% for a naive guess" + (" (a real but modest edge)." if p["accuracy"] - p["baseline"] > .03 else " (no clear edge)."))
        L.append(f"Technical models were trained on S&P 500 prices from {tech['ml']['date_range'][0][:4]} to {tech['ml']['date_range'][1][:4]}; markets since then may behave differently.")
    if fund and fund.get("ml", {}).get("available"):
        m = fund["ml"]
        L.append(f"The fundamental model was trained on {m['trained_rows']:,} company-years and scored {m['test_accuracy'] * 100:.0f}% on unseen data (baseline {m['baseline_accuracy'] * 100:.0f}%). It predicts next-year profitability only, not share prices.")
    if news:
        L.append(f"News sentiment is scored automatically from headlines and short summaries ({news['engine']['engine']} engine), so it can miss sarcasm, context and facts inside full articles.")
    L += ["Volatility, drawdown and scenarios assume the next months resemble the last two years; regime changes break that assumption.",
          "Annual statements arrive months after the period they describe, so they lag current conditions.",
          "The agents all rely on the same price history, so their agreement is weaker evidence than independent confirmation.",
          "Rule thresholds (for example debt to equity above 2 being high) are general guides; each industry has its own norms.",
          "Live data comes from Yahoo Finance and can be delayed, revised or incomplete."]
    return L


def reliability(gaps, confs, st, fund, tech, news, n_agents):
    pen_gap = min(45, sum({"high": 15, "moderate": 8, "low": 3}[g["severity"]] for g in gaps))
    pen_conf = min(30, sum({"high": 12, "moderate": 6, "low": 2}[c["severity"]] for c in confs))
    pen_model = 0
    if fund and fund.get("ml", {}).get("available") and fund["ml"]["validation"]["status"] in ("conflict", "low_confidence"):
        pen_model += 5
    if tech and tech.get("ml", {}).get("available"):
        pen_model += 5 * sum(1 for p in tech["ml"]["predictions"].values() if p["accuracy"] - p["baseline"] <= 0.0)
    score = max(0, 100 - pen_gap - pen_conf - pen_model - (3 - n_agents) * 8)
    lvl = "High" if score >= 75 else "Moderate" if score >= 50 else "Low"
    agree = len(set(st.values())) == 1 and len(st) >= 2
    return {"score": int(score), "level": lvl, "penalties": {"Missing or outdated data": pen_gap, "Disagreement between agents": pen_conf, "Weak model evidence": pen_model, "Agents unavailable": (3 - n_agents) * 8},
            "agreement": agree, "agents_used": n_agents}


# ---------------------------------------------------------------- main entry
def analyze(prices, bench, bench_name, series, years, profile, source, fund, tech, news, errors, ticker, market, company, links=None, now=None) -> dict:
    now = now or datetime.now(timezone.utc)
    m = market_block(prices, bench, bench_name)
    s = m["stats"]
    fin = financial_block(series, years, profile, news)
    f = m["factors"] + fin["factors"]
    if news:
        n = max(1, news["articles_used"])
        neg = news["counts"].get("negative", 0) / n
        ev = {e["event"]: e for e in news["events_summary"]}
        bad = [e for e in ("Regulatory / legal", "Operations / incident", "Restructuring / layoffs") if e in ev and ev[e]["avg_score"] < 0]
        f.append(F("News and sector risk", "Negative news share", neg, f"{neg * 100:.0f}%", min(100, scale(neg, .10, .60) + 15 * len(bad)),
                   f"{neg * 100:.0f}% of recent stories are negative" + (f", including {', '.join(b.lower() for b in bad)}." if bad else ".")))
    if tech and tech.get("ml", {}).get("available"):
        pv = tech["ml"]["predictions"]["volatility"]["probability"]
        f.append(F("Model risk", "Chance of a more volatile next 10 days", pv, f"{pv * 100:.0f}%", scale(pv, .3, .8), f"The volatility model gives {pv * 100:.0f}% odds that the next 10 days are more volatile than this stock's norm."))
    cats = {}
    for x in f:
        cats.setdefault(x["category"], []).append(x["score"])
    cat_scores = {k: round(sum(v) / len(v)) for k, v in cats.items()}
    risk = round(sum(cat_scores[k] * WEIGHTS[k] for k in cat_scores) / sum(WEIGHTS[k] for k in cat_scores))
    vol_score = next(x["score"] for x in f if x["name"].startswith("Historical volatility"))
    confs, st = conflicts(fund, tech, news, fin, vol_score)
    last_bar = pd.to_datetime(prices["date"]).max().date()
    gaps = data_gaps(now, last_bar, source, series, years, profile, bench is not None, fund, tech, news, errors, len(prices))
    price = float(prices.sort_values("date")["close"].iloc[-1])
    scen, fan = scenarios(m["returns"], price, s["beta"], s["max_dd_all"])
    rel = reliability(gaps, confs, st, fund, tech, news, 3 - len(errors or {}))
    lim = limitations(fund, tech, news, gaps, st)
    verdict = {"low": "Low risk", "moderate": "Moderate risk", "high": "High risk"}[level(risk)]
    top = sorted(f, key=lambda x: -x["score"])[:3]
    sections = {
        "Overall": [f"{verdict} (score {risk} of 100). Reliability of the combined research is {rel['level'].lower()} ({rel['score']} of 100)."
                    + (f" The agents agree with each other." if rel["agreement"] else f" {len(confs)} disagreement(s) between findings were found and are shown rather than ignored." if confs else "")],
        "Main risks": [f"{x['name']} ({x['shown']}, {x['level']}): {x['text']}" for x in top if x["score"] >= 33] or ["No factor is in the moderate or high range."],
        "Disagreements between agents": [f"{c['title']}: {c['text']}" for c in confs] or ["The agents' findings do not contradict each other."],
        "Missing or outdated information": [f"{g['item']}: {g['text']}" for g in gaps if g["severity"] != "low"] or ["No important gaps were found."],
    }
    return {"ticker": ticker, "market": market, "company": company, "currency": (profile or {}).get("currency", "USD"), "source": source, "as_of": str(last_bar),
            "risk": {"score": risk, "level": level(risk), "verdict": verdict, "categories": cat_scores}, "reliability": rel, "factors": f,
            "stats": {k: (None if v is None else round(v, 4) if isinstance(v, float) else v) for k, v in s.items()}, "series": m["series"], "benchmark": bench_name if s["beta"] is not None else None,
            "financial": {"risks": fin["risks"], "latest_year": fin.get("latest_year")}, "sector": {"name": fin["sector"], "risks": fin["sector_risks"]},
            "stances": st, "conflicts": confs, "gaps": gaps, "scenarios": scen, "fan": fan, "horizon_days": HORIZON, "limitations": lim, "sections": sections,
            "links": links or {}, "errors": errors or {}, "disclaimer": DISCLAIMER,
            "method": "Each factor is scored 0 to 100 by a fixed threshold; category score = average; overall risk = weighted average (market 45%, financial 25%, news and sector 15%, model 15%), re-weighted when a category has no data. Reliability starts at 100 and loses points for missing or outdated data, disagreements between agents, weak model evidence and unavailable agents."}
