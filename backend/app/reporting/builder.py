"""Module 8: AI-powered research report. Combines the validated findings of all agents into one structured report in which every statement
is labelled as one of three kinds, so a reader can always tell where it comes from:

  fact    data as reported by a source (statement figures, prices, headlines, company profile), with source link and timestamp
  metric  a number this system calculated from that data (ratios, indicators, volatility, simulated ranges)
  ai      an interpretation produced by the agents' rules or models (trend verdicts, sentiment labels, risk judgements, conflicts)

Nothing is written that is not taken from an agent output; unavailable analyses are stated as unavailable."""
from datetime import datetime, timezone

LEGEND = {"fact": "Factual data: reported by a source (statements, prices, headlines, company profile), with its source and date.",
          "metric": "Calculated metric: a number computed by this system from that data (ratios, indicators, volatility, simulations).",
          "ai": "AI-generated interpretation: a judgement produced by the agents' rules or machine-learning models. Treat it as an opinion, not a fact."}
DISCLAIMER = ("This report is generated automatically from historical data, company filings and news. It describes conditions and risks, "
              "it is not investment advice, and it does not predict future prices.")
PCT = {"gross_margin", "operating_margin", "net_margin", "roe", "roa", "revenue_growth", "earnings_growth", "cash_conversion", "debt_ratio"}
FACT_KEYS = [("revenue", "Revenue"), ("gross_profit", "Gross profit"), ("operating_income", "Operating income"), ("net_income", "Net income"), ("total_assets", "Total assets"),
             ("total_liabilities", "Total liabilities"), ("equity", "Shareholders' equity"), ("total_debt", "Total debt"), ("cash", "Cash"), ("operating_cash_flow", "Operating cash flow"), ("capex", "Capital expenditure")]
METRIC_KEYS = [("revenue_growth", "Revenue growth"), ("earnings_growth", "Net income growth"), ("gross_margin", "Gross margin"), ("operating_margin", "Operating margin"), ("net_margin", "Net margin"),
               ("roe", "Return on equity"), ("roa", "Return on assets"), ("debt_to_equity", "Debt to equity"), ("current_ratio", "Current ratio"), ("interest_coverage", "Interest coverage"),
               ("cash_conversion", "Cash conversion (operating cash flow / net income)"), ("free_cash_flow", "Free cash flow"), ("net_debt", "Net debt")]


def F(text, source=None): return {"kind": "fact", "text": text, **({"source": source} if source else {})}
def M(text, basis="calculated from the data above"): return {"kind": "metric", "text": text, "basis": basis}
def A(text, basis): return {"kind": "ai", "text": text, "basis": basis}
def N(text): return {"kind": "note", "text": text}


def money(v, cur="USD"):
    if v is None:
        return "n/a"
    a = abs(v)
    s = f"{a / 1e12:.2f}T" if a >= 1e12 else f"{a / 1e9:.2f}B" if a >= 1e9 else f"{a / 1e6:.2f}M" if a >= 1e6 else f"{a:,.0f}"
    return f"{'-' if v < 0 else ''}{s} {cur}"


def pct(v, d=1):
    return "n/a" if v is None else f"{v * 100:.{d}f}%"


def fund_items(r, src, ts):
    cur, y, S = r.get("currency", "USD"), r.get("latest_year"), r.get("series", {})
    at = lambda k: (S.get(k) or {}).get(y)  # noqa: E731
    sc = {"name": f"{src}: annual financial statements", "timestamp": f"fiscal year ending {y}"}
    facts = [F(f"{lab}: {money(at(k), cur)} (fiscal year ending {y})", sc) for k, lab in FACT_KEYS if at(k) is not None]
    if at("eps") is not None:
        facts.append(F(f"Earnings per share: {at('eps'):.2f} {cur} (fiscal year ending {y})", sc))
    mets = []
    for k, lab in METRIC_KEYS:
        v = at(k)
        if v is None:
            v = (r.get("latest") or {}).get(k)
        if v is not None:
            mets.append(M(f"{lab}: " + (pct(v) if k in PCT else money(v, cur) if k in ("free_cash_flow", "net_debt") else f"{v:.2f}")))
    val, g = r.get("valuation") or {}, r.get("growth") or {}
    if val.get("pe"):
        mets.append(M(f"Price to earnings: {val['pe']:.1f}; price to book: {val.get('pb', float('nan')):.1f} (price {val['price']} on {r.get('price_date')})"))
    if g.get("revenue_cagr") is not None:
        mets.append(M(f"Revenue growth rate over {g['intervals']} years: {pct(g['revenue_cagr'])} a year; net income: {pct(g.get('net_income_cagr'))} a year"))
    ai = [A(f"{s['area']} ({s['tone']}): {s['text']}", "rule-based assessment with fixed thresholds") for s in r.get("signals", [])]
    ml = r.get("ml") or {}
    if ml.get("available"):
        ai.append(A(f"AI model: an XGBoost and random-forest ensemble gives {ml['ensemble'] * 100:.0f}% odds that next year's profit margin beats the median company ({ml['label']}). {ml['validation']['summary']}",
                    f"machine-learning model; {ml['test_accuracy'] * 100:.0f}% accurate on unseen data vs {ml['baseline_accuracy'] * 100:.0f}% baseline"))
    return facts + mets + ai


def tech_items(r, src):
    L, ml = r.get("latest", {}), (r.get("ml") or {})
    sc = {"name": f"{src}: daily prices", "timestamp": r["as_of"]}
    out = [F(f"Last close: {L.get('close')} {r.get('currency', '')} on {r['as_of']} ({r['bars_total']} daily bars analysed)", sc)]
    if r.get("live"):
        out.append(F(f"Live quote: {r['live']['price']:.2f} {r['live'].get('currency') or ''} at {r['live']['fetched_at']}", {"name": r["live"]["source"], "timestamp": r["live"]["fetched_at"]}))
    m = [("SMA 20/50/200", f"{L.get('sma20')} / {L.get('sma50')} / {L.get('sma200')}"), ("EMA 12/26", f"{L.get('ema12')} / {L.get('ema26')}"), ("RSI (14)", L.get("rsi14")),
         ("MACD / signal / histogram", f"{L.get('macd')} / {L.get('macd_signal')} / {L.get('macd_hist')}"), ("Average true range (14)", L.get("atr14")),
         ("Volatility (annualised, 20 days)", pct(L.get("vol_ann20"), 0)), ("Return 1 month / 3 months / 1 year", f"{pct(L.get('ret_1m'))} / {pct(L.get('ret_3m'))} / {pct(L.get('ret_1y'))}"),
         ("52-week high / low", f"{L.get('high_52w')} / {L.get('low_52w')}")]
    out += [M(f"{k}: {v}") for k, v in m if v not in (None, "None / None / None", "None / None")]
    out.append(A(f"Trend verdict: {r['verdict']} (indicator score {r['score']:+d})", "rule-based reading of the indicators below"))
    out += [A(f"{c['name']} ({c['tone']}): {c['text']}", "rule-based indicator condition") for c in r.get("conditions", [])]
    for k, p in (ml.get("predictions") or {}).items():
        out.append(A(f"Model view, {p['target'].lower()}: {p['probability'] * 100:.0f}%", f"machine-learning model; {p['accuracy'] * 100:.0f}% accurate on unseen data vs {p['baseline'] * 100:.0f}% baseline"))
    return out


def news_items(r):
    out = [M(f"{r['articles_used']} distinct stories from the last {r['lookback_days']} days ({r['articles_found'] - r['articles_used']} duplicates merged); {r['counts'].get('positive', 0)} positive, {r['counts'].get('neutral', 0)} neutral, {r['counts'].get('negative', 0)} negative; {r['official_count']} official filing(s)"),
           M(f"Average sentiment score (recent and official stories weigh more): {r['overall_score']:+.2f} on a scale of -1 to +1")]
    out += [M(f"{e['event']}: {e['count']} stor{'y' if e['count'] == 1 else 'ies'}, average score {e['avg_score']:+.2f}") for e in r["events_summary"][:6]]
    out.append(A(f"Overall news sentiment: {r['overall_label']}", f"sentiment engine: {r['engine']['engine']}"))
    shown = set()
    for e in r["key_events"]:
        shown.add(e["title"])
        out.append(F(f"{e['date']} · {e['source']}: {e['title']}", {"name": e["source"], "url": e["url"], "timestamp": e["date"]}))
        out.append(A(f"{e['event']} ({e['sentiment']} {e['score']:+.2f}, {e['certainty']}): {e['why_it_matters']}", f"event and sentiment rules, engine {r['engine']['engine']}"))
    for a in r["articles"]:
        if len(shown) >= 10:
            break
        if a["title"] not in shown:
            shown.add(a["title"])
            out.append(F(f"{a['date']} · {a['source']}: {a['title']} [{a['sentiment']} {a['score']:+.2f}]", {"name": a["source"], "url": a["url"], "timestamp": a["date"]}))
    out += [A(c["explanation"], f"conflict rule: {c['type'].lower()}") for c in r.get("conflicts", [])]
    if r.get("uncertain"):
        out.append(A(f"{len(r['uncertain'])} stor{'y uses' if len(r['uncertain']) == 1 else 'ies use'} hedged wording such as 'reportedly' or 'could' and {'is' if len(r['uncertain']) == 1 else 'are'} not confirmed.", "wording rules"))
    return out


def risk_items(r):
    s, cur = r["stats"], r.get("currency", "USD")
    out = [M(f"Volatility (annualised): {pct(s['vol_1y'], 0)} over 1 year, {pct(s['vol_3m'], 0)} over 3 months, {pct(s['vol_all'], 0)} over {s['years']} years"),
           M(f"Maximum drawdown: {pct(s['max_dd_1y'], 0)} in the last year; {pct(s['max_dd_all'], 0)} over {s['years']} years (peak {s['dd_peak']}, low {s['dd_trough']}, " + (f"recovered {s['dd_recovered']})" if s["dd_recovered"] else "not yet recovered)")),
           M(f"Current drawdown from the peak: {pct(s['current_dd'], 1)}"), M(f"95% Value at Risk (1 day): {pct(s['var95'], 2)}; average loss on the worst 5% of days: {pct(s['cvar95'], 2)}")]
    if s.get("beta") is not None:
        out.append(M(f"Beta against {r['benchmark']}: {s['beta']:.2f} (correlation {s['correlation']:.2f})"))
    if s.get("sharpe") is not None:
        out.append(M(f"Sharpe ratio (1 year, risk-free rate 0): {s['sharpe']:.2f}"))
    out.append(M("Risk score {} of 100 ({}); by area: {}".format(r["risk"]["score"], r["risk"]["verdict"].lower(), ", ".join(f"{k.lower()} {v}" for k, v in r["risk"]["categories"].items())), "scored 0-100 by fixed thresholds"))
    out.append(A(f"{r['risk']['verdict']}. Reliability of the combined research is {r['reliability']['level'].lower()} ({r['reliability']['score']} of 100).", "rule-based scoring"))
    out += [A(f"{f['name']} ({f['shown']}, {f['level']} risk): {f['text']}", "fixed-threshold rule") for f in sorted(r["factors"], key=lambda f: -f["score"])[:5]]
    out += [A(f"Financial risk, {x['area']} ({x['severity']}): {x['text']}", "rule-based reading of the statements") for x in r["financial"]["risks"]]
    out += [A(f"Sector risk ({r['sector']['name']}), {x['risk']}: {x['text']}", "general sector knowledge, not measured for this company") for x in r["sector"]["risks"]]
    for sc in r["scenarios"]:
        out.append(M(f"Scenario, {sc['name'].lower()} (next {r['horizon_days']} trading days): median {sc['median']:.2f} {cur} ({sc['median_pct'] * 100:+.1f}%), 5-95% range {sc['low']:.2f} to {sc['high']:.2f}, chance of losing over 10%: {sc['p_loss_10'] * 100:.0f}%. {sc['assumption']}", "simulation, not a forecast"))
    return out


def build(state: dict, col, status: str) -> dict:
    u, res, tasks, errors = state["understanding"], state["results"], state["tasks"], state["errors"]
    conf = state.get("conflicts") or {"items": [], "stances": {}, "checked": []}
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    any_res = next(iter(res.values()))
    prof = dict(getattr(col, "profile", None) or {})
    src = getattr(col, "source", None) or (res.get("Technical") or {}).get("source") or "market data provider"
    name = getattr(col, "company_name", None) or prof.get("name") or any_res.get("company") or u["ticker"]
    fund, tech, news, risk = (res.get(k) for k in ("Fundamental", "Technical", "News", "Risk"))
    sc = {"name": src, "timestamp": now}
    ov = [F(f"Company: {name}; ticker {u['ticker']} on {u['market']}", sc)]
    for lab, k in (("Sector", "sector"), ("Industry", "industry"), ("Country", "country"), ("Exchange", "exchange"), ("Reporting currency", "currency"), ("Employees", "employees")):
        if prof.get(k):
            ov.append(F(f"{lab}: {prof[k]:,}" if isinstance(prof[k], int) else f"{lab}: {prof[k]}", sc))
    if prof.get("website"):
        ov.append(F(f"Website: {prof['website']}", {"name": src, "url": prof["website"]}))
    if prof.get("summary"):
        ov.append(F("Business description (as published by the data provider): " + prof["summary"][:600].rstrip() + ("…" if len(prof["summary"]) > 600 else ""), sc))
    px = (tech or {}).get("latest", {}).get("close") if tech else None
    if px is not None:
        ov.append(F(f"Latest close: {px} on {tech['as_of']}", {"name": src, "timestamp": tech["as_of"]}))
    elif fund and fund.get("price"):
        ov.append(F(f"Latest close: {fund['price']} on {fund['price_date']}", {"name": src, "timestamp": fund["price_date"]}))
    if prof.get("market_cap"):
        ov.append(F(f"Market capitalisation: {money(prof['market_cap'], prof.get('currency', 'USD'))}", sc))
    elif fund and (fund.get("valuation") or {}).get("market_cap"):
        ov.append(M(f"Market capitalisation (estimated from price and shares implied by the statements): {money(fund['valuation']['market_cap'], fund.get('currency', 'USD'))}"))
    if tech:
        ov.append(M(f"52-week range: {tech['latest']['low_52w']} to {tech['latest']['high_52w']}"))
    sections = [{"id": "overview", "title": "Company overview", "items": ov}]

    def add(sid, title, items, why):
        sections.append({"id": sid, "title": title, "items": items or [N(why)]})
    add("fundamental", "Fundamental analysis", fund_items(fund, src, now) if fund else [], "Fundamental analysis is unavailable" + (f": {errors['Fundamental']}" if "Fundamental" in errors else " (not requested)") + ". Nothing was estimated in its place.")
    add("technical", "Technical analysis", tech_items(tech, src) if tech else [], "Technical analysis is unavailable" + (f": {errors['Technical']}" if "Technical" in errors else " (not requested)") + ". Nothing was estimated in its place.")
    add("news", "News and sentiment summary", news_items(news) if news else [], "News analysis is unavailable" + (f": {errors['News']}" if "News" in errors else " (not requested)") + ". No news was substituted.")
    add("risk", "Risk assessment", risk_items(risk) if risk else [], "Risk assessment is unavailable" + (f": {errors['Risk']}" if "Risk" in errors else " (not requested)") + ".")

    cf = [A(f"[{c['severity'].upper()}] {c['title']}. {c['text']} What to check: {c['check']}", f"cross-agent rule between {' and '.join(c['agents'])}") for c in conf.get("items", [])]
    for a, v in (conf.get("stances") or {}).items():
        cf.append(A(f"The {a.lower()} analysis {'leans positive' if v == 'positive' else 'leans negative' if v == 'negative' else 'is neutral or mixed'}.", "rule-based stance"))
    if not conf.get("items"):
        cf.append(A("The compared analyses do not contradict each other. They share the same price history, so agreement is weaker evidence than independent confirmation." if len(conf.get("checked", [])) >= 2
                    else "Fewer than two analyses are available, so findings could not be compared.", "cross-agent rules"))
    sections.append({"id": "conflicts", "title": "Conflicting findings", "items": cf})

    sources = [{"group": "Market data", "name": src, "detail": "daily prices, company profile and annual statements" + (f"; latest price {(tech or {}).get('as_of') or (fund or {}).get('price_date')}" if (tech or fund) else ""), "url": None, "timestamp": (tech or {}).get("as_of") or now}]
    if fund:
        sources.append({"group": "Financial statements", "name": src, "detail": f"annual statements, fiscal year ending {fund['latest_year']}", "url": None, "timestamp": fund["latest_year"]})
    for e in (news or {}).get("articles", [])[:15]:
        sources.append({"group": "Official filing" if e["kind"] == "official" else "News", "name": e["source"], "detail": e["title"], "url": e["url"] or None, "timestamp": e["published"]})
    if tech and (tech.get("ml") or {}).get("available"):
        sources.append({"group": "Model training data", "name": tech["ml"]["trained_on"], "detail": f"technical models, {tech['ml']['date_range'][0]} to {tech['ml']['date_range'][1]}", "url": None, "timestamp": tech["ml"]["date_range"][1]})
    sections.append({"id": "sources", "title": "Supporting sources and timestamps", "items": [F(f"{s['group']}: {s['name']}: {s['detail']}", {"name": s["name"], "url": s["url"], "timestamp": s["timestamp"]}) for s in sources]
                     + [N(f"This report was generated at {now}. Each analysis was run during the same supervised run.")]})

    lim = []
    for k, why in errors.items():
        if k in tasks:
            lim.append(F(f"{k} analysis unavailable: {why}. No substitute was generated."))
    lim += [F(f"Incomplete part, {n}: {w}") for n, t in tasks.items() if n != "Market data" for w in t.get("warnings", [])]
    lim += [F(f"[{g['severity']}] {g['item']} ({g['kind']}): {g['text']} Effect: {g['impact']}") for g in (risk or {}).get("gaps", [])]
    lim += [F(f"{n} needed {t['attempts']} attempts before it {'succeeded' if t['status'].startswith('done') else 'was marked unavailable'}.") for n, t in tasks.items() if t["attempts"] > 1]
    lim += [A(x, "explanation of uncertainty") for x in ((risk or {}).get("limitations") or ["Past behaviour does not predict future results.", "Annual statements lag current conditions.", "Live data can be delayed or incomplete."])]
    sections.append({"id": "limitations", "title": "Data limitations and uncertainty", "items": lim})
    sections.append({"id": "method", "title": "How to read this report", "items": [N(f"{k.capitalize()}: {v}") for k, v in LEGEND.items()] + [N(DISCLAIMER)]})

    charts = {}
    if tech: charts["technical"] = tech["chart"]
    if risk: charts["risk"] = {"dates": risk["series"]["dates"], "drawdown": risk["series"]["drawdown"]}; charts["fan"] = risk["fan"]
    if news: charts["sentiment"] = news["timeline"]
    title = f"Research report: {name} ({u['ticker']}, {u['market']})"
    parts = [f"{name} ({u['ticker']}): "]
    if tech: parts.append(f"{tech['verdict'].lower()}; ")
    if news: parts.append(f"{news['overall_label']} news sentiment; ")
    if risk: parts.append(f"{risk['risk']['verdict'].lower()}, research reliability {risk['reliability']['level'].lower()}; ")
    if conf.get("items"): parts.append(f"{len(conf['items'])} conflicting finding(s); ")
    if errors: parts.append("unavailable: " + ", ".join(k for k in errors if k in tasks) + ".")
    rep = {"version": 2, "summary": "".join(parts).rstrip("; ") + ("" if parts[-1].endswith(".") else "."), "limitations": [i["text"] for i in lim], "title": title, "status": status, "generated_at": now, "data_as_of": max(str(r.get("as_of") or r.get("price_date") or "")[:10] for r in res.values()),
           "request": u["request"], "legend": LEGEND, "sections": sections, "charts": charts, "sources": sources, "unavailable": [{"agent": k, "reason": v} for k, v in errors.items() if k in tasks]}
    rep["markdown"] = to_markdown(rep)
    return rep


TAG = {"fact": "Fact", "metric": "Calculated", "ai": "AI interpretation"}


def to_markdown(rep: dict) -> str:
    md = [f"# {rep['title']}", f"*Status: {rep['status']} · generated {rep['generated_at']} · data up to {rep['data_as_of']}*", "", f"> Request: {rep['request']}", "",
          "**Legend:** " + " · ".join(f"**{TAG[k]}** = {v}" for k, v in rep["legend"].items()), ""]
    for s in rep["sections"]:
        md += [f"## {s['title']}", ""]
        for it in s["items"]:
            if it["kind"] == "note":
                md.append(f"- {it['text']}")
                continue
            line = f"- **[{TAG[it['kind']]}]** {it['text']}"
            if it.get("basis") and it["kind"] != "metric":
                line += f" *(basis: {it['basis']})*"
            elif it.get("basis") and it["kind"] == "metric" and it["basis"] != "calculated from the data above":
                line += f" *({it['basis']})*"
            src = it.get("source")
            if src:
                bits = [f"[{src['name']}]({src['url']})" if src.get("url") else src.get("name"), src.get("timestamp")]
                line += f" — source: {', '.join(str(b) for b in bits if b)}"
            md.append(line)
        md.append("")
    return "\n".join(md)
