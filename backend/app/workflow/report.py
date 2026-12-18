"""Builds the Markdown research report from the agents' results.

Later modules (technical, news, risk, supervisor) add their own sections here.
The report keeps three kinds of content apart: reported data, calculated
metrics, and generated interpretation.
"""

from datetime import datetime, timezone
from typing import Any

from app.market_data.markets import MARKET_LABELS, PERIOD_LABELS, AnalysisPeriod, Market

METRIC_NAMES = {
    "pe_ratio": "P/E", "pb_ratio": "P/B", "roe": "ROE", "net_margin": "Net margin",
    "debt_to_equity": "Debt-to-equity", "revenue_growth": "Revenue growth",
}


def _pct(v: float | None) -> str:
    return "n/a" if v is None else f"{v * 100:.1f}%"


def _x(v: float | None) -> str:
    return "n/a" if v is None else f"{v:.2f}x"


def _num(v: float | None, digits: int = 2) -> str:
    return "n/a" if v is None else f"{v:,.{digits}f}"


def _big(v: float | None) -> str:
    if v is None:
        return "n/a"
    a, sign = abs(v), "-" if v < 0 else ""
    for scale, suffix in ((1e12, "T"), (1e9, "B"), (1e6, "M")):
        if a >= scale:
            return f"{sign}{a / scale:,.2f}{suffix}"
    return f"{sign}{a:,.0f}"


def _fmt_day(iso: str | None) -> str:
    if not iso:
        return "date not given"
    d = datetime.fromisoformat(iso.replace("Z", "+00:00"))
    return f"{d.day} {d:%b %Y}"


def _link(url: str | None) -> str:
    return f"({url})" if url else "(no link given)"


def _figure_text(figures: dict | None) -> str:
    if not figures:
        return ""
    labels = [f["text"] for k in ("money", "percentages", "eps") for f in figures.get(k, [])] + figures.get("periods", [])
    return ", ".join(labels)


def _news_section(news, failures, limitations, ticker) -> list[str]:
    lines = ["## News and sentiment", ""]
    if news is None:
        lines += [f"News analysis unavailable: {failures.get('news_analysis', 'unknown error')}", ""]
        limitations.append("News analysis could not be completed; no news was used.")
        return lines
    items = news["items"]
    limitations.extend(f"News: {g}" for g in news.get("data_gaps", []))
    if not items:
        lines += [f"No recent news found on Yahoo Finance for {ticker}, so there is no sentiment reading.", ""]
        lines += _also_mentions(news)
        return lines
    lines += [
        # Not italic on purpose: the PDF drops whole-line italics except the final disclaimer
        "**Labels:** **Fact** = taken from the source, with its link and date. **Calculated** = counted or extracted "
        "by code. **Automated interpretation** = sentiment, event tags and explanations produced by rules or a "
        "trained model.",
        "",
    ]
    ov = news["overall"]
    lines += [
        f"**Calculated:** {ov['positive']} positive, {ov['negative']} negative and {ov['neutral']} neutral of "
        f"{ov['total']} items; {ov['date_range']}.",
        "",
        f"**Automated interpretation - overall reading: {ov['label']}** (sentiment method: "
        f"{news.get('sentiment_method', 'lexicon')}; {news.get('sentiment_model', '')}).",
        "",
    ]
    if news["event_summaries"]:
        lines += ["### Key events (automated interpretation of the items below)", ""]
        for e in news["event_summaries"]:
            pub = f" - {e['latest_publisher']}" if e.get("latest_publisher") else ""
            links = "; ".join(f"{_fmt_day(s['published_at'])} {s['url']}" for s in e["sources"] if s.get("url"))
            lines.append(
                f"- **{e['label']}** - {e['item_count']} item{'s' if e['item_count'] != 1 else ''} ({e['date_range']}). "
                f"From the source: {e['key_sentence']}{pub}. "
                f"_Why it may matter to investors: {e['why_it_matters']}_"
                + (f" Sources: {links}" if links else "")
            )
        lines.append("")
    lines += ["### Official announcements (press releases issued by the company)", ""]
    if not news.get("announcements"):
        lines += ["No official company announcements in the retrieved news.", ""]
    else:
        for a in news["announcements"]:
            it = a["item"]
            tags = [a["sentiment"]["label"]] + ([a["event"].replace("_", " ")] if a.get("event") else [])
            figs = _figure_text(a.get("figures"))
            lines.append(
                f"- [{(it['published_at'] or '')[:10] or 'date n/a'}] {it['title']} - {it['publisher'] or 'unknown publisher'} "
                f"{_link(it['url'])} · " + " · ".join(tags)
            )
            lines.append(
                f"  Summary from the release: {a['summary']}"
                + (f" Key figures (calculated): {figs}." if figs else "")
                + f" _Why it may matter: {a['why_it_matters']}_"
            )
        lines.append("")
    lines += ["### Recent news and press releases (headline, publisher, link and date are facts from the source)", ""]
    oldest = "0000"
    for i in sorted(items, key=lambda x: x["published_at"] or oldest, reverse=True):
        tags = [i["sentiment"]["label"], *[e.replace("_", " ") for e in i["events"]]]
        if i["content_type"] == "press_release":
            tags.append("official press release")
        elif i["content_type"] == "third_party_release":
            tags.append("third-party release")
        if i["uncertain"]:
            tags.append("unconfirmed")
        figs = _figure_text(i.get("figures"))
        if figs:
            tags.append(f"figures: {figs}")
        lines.append(
            f"- [{(i['published_at'] or '')[:10] or 'date n/a'}] {i['title']} - {i['publisher'] or 'unknown publisher'} "
            f"{_link(i['url'])} \u00b7 " + " \u00b7 ".join(tags)
        )
    lines.append("")
    if news["conflicts"] or news["uncertain_count"]:
        lines += ["### Conflicting or uncertain reports (automated)", ""]
        for c in news["conflicts"]:
            refs = "; ".join(f"{_fmt_day(x['published_at'])} {x['url'] or 'no link given'}" for x in c.get("items", []))
            lines.append(f"- **Conflict:** {c['description']}" + (f" Sources: {refs}" if refs else ""))
        for u in news.get("uncertain_items", []):
            phrases = next((i["uncertain_phrases"] for i in items if i["id"] == u["id"]), [])
            lines.append(
                f"- **Unconfirmed:** {u['title']} (uses: {', '.join(phrases)}; {_fmt_day(u['published_at'])}, "
                f"{u['publisher'] or 'unknown'}) {_link(u['url'])}"
            )
        lines.append("")
    lines += _also_mentions(news)
    lines += [f"**Note:** {news.get('disclaimer', '')}", ""]
    return lines


def _also_mentions(news) -> list[str]:
    """Items that only mention the stock in passing: listed for transparency, never counted."""
    items = news.get("also_mentions") or []
    if not items:
        return []
    lines = [f"### Also mentions {news.get('subject') or 'the stock'} (not counted in sentiment, events or conflicts)", ""]
    for i in items:
        lines.append(
            f"- [{(i['published_at'] or '')[:10] or 'date n/a'}] {i['title']} - {i['publisher'] or 'unknown publisher'} "
            f"{_link(i['url'])}"
        )
    return lines + [""]


def _technical_section(technical, failures, limitations) -> list[str]:
    lines: list[str] = []
    lines += ["## Technical analysis", ""]
    if technical:
        a, ti = technical["analysis"], technical["interpretation"]
        L, T = a["latest"], a["trend"]
        lines += [
            f"Window: {a['analysis_start']} to {a['analysis_end']} ({a['bars_in_window']} trading days; "
            f"indicators warmed up on {a['bars_total']} days of history).",
            "",
            "### Calculated indicators (latest)",
            "",
            "| Indicator | Value |",
            "|---|---|",
            f"| Close | {_num(L['close'])} |",
            f"| SMA 20 / 50 / 200 | {_num(L['sma_20'])} / {_num(L['sma_50'])} / {_num(L['sma_200'])} |",
            f"| EMA 12 / 26 | {_num(L['ema_12'])} / {_num(L['ema_26'])} |",
            f"| RSI (14) | {_num(L['rsi_14'], 1)} |",
            f"| MACD / signal / histogram | {_num(L['macd'], 3)} / {_num(L['macd_signal'], 3)} / {_num(L['macd_hist'], 3)} |",
            f"| Volatility, 20-day (annualised) | {_pct(L['volatility_20d'])} |",
            f"| Volatility, period (annualised) | {_pct(T['period_volatility'])} |",
            f"| Period return | {_pct(T['period_return'])} |",
            f"| Trend line (annualised) / R² | {_pct(T['annualized_trend'])} / {_num(T['trend_r2'])} |",
            f"| Max drawdown | {_pct(T['max_drawdown'])} |",
            f"| 52-week high / low | {_num(T['high_52w'])} / {_num(T['low_52w'])} |",
            "",
        ]
        ml = a.get("ml_trend")
        if ml:
            lines += [
                f"**Trend model (machine learning):** {ml['display']} over the last {ml['window_days']} trading days "
                f"({ml['confidence'] * 100:.0f}% confidence). Model: {ml['model']['algorithm']}, "
                f"test accuracy {ml['model']['test_accuracy'] * 100:.1f}% on 2017-2021 data.",
                "",
            ]
        lines += [
            "### Predefined conditions",
            "",
            "| Condition | Status | Suggests |",
            "|---|---|---|",
        ]
        for c in a["conditions"]:
            lines.append(f"| {c['name']} | {c['status'].replace('_', ' ')} | {c['signal']} |")
        lines += [
            "",
            f"### Interpretation (generated by {technical.get('generated_by', 'rule-based')})",
            "",
        ]
        for title, key in (("Summary", "summary"), ("Trend", "trend"), ("Moving averages", "moving_averages"),
                           ("Momentum", "momentum"), ("Volatility", "volatility"), ("Conditions", "conditions_summary")):
            lines += [f"**{title}.** {ti[key]}", ""]
        lines += [
            f"**Overall technical signal:** {ti['overall_signal'].replace('_', ' ')} (confidence: {ti['confidence']})",
            "",
            f"_{technical.get('disclaimer', '')}_",
            "",
        ]
        limitations.extend(f"Technical: {g}" for g in ti.get("data_gaps", []))
        if technical.get("ungrounded_numbers"):
            limitations.append(
                "The technical explanation contains numbers that do not match any calculated value: "
                + ", ".join(technical["ungrounded_numbers"]) + ". Rely on the tables above."
            )
        if technical.get("llm_error"):
            limitations.append("The LLM technical interpretation failed, so a rule-based explanation was used.")
    else:
        lines += [f"Technical analysis unavailable: {failures.get('technical_analysis', 'unknown error')}", ""]
        limitations.append("Technical analysis could not be completed.")

    return lines


def _fundamental_section(fundamental, failures, limitations) -> tuple[list[str], str]:
    lines: list[str] = []
    summary = ""
    lines += ["## Fundamental analysis", ""]
    if fundamental:
        m, i, val = fundamental["metrics"], fundamental["interpretation"], fundamental["metrics"]["valuation"]
        years = m["years"]
        lines += ["### Calculated metrics (latest fiscal years)", ""]
        if years:
            shown = years[-4:]
            lines.append("| Metric | " + " | ".join(f"FY {y['period_end']}" for y in shown) + " |")
            lines.append("|---|" + "---|" * len(shown))
            rows = [
                ("Revenue", "revenue", _big),
                ("Net income", "net_income", _big),
                ("Revenue growth", "revenue_growth", _pct),
                ("Gross margin", "gross_margin", _pct),
                ("Operating margin", "operating_margin", _pct),
                ("Net margin", "net_margin", _pct),
                ("ROE", "roe", _pct),
                ("ROA", "roa", _pct),
                ("Debt-to-equity", "debt_to_equity", _x),
                ("Current ratio", "current_ratio", _x),
                ("Interest coverage", "interest_coverage", _x),
                ("EPS", "eps", _num),
                ("Free cash flow", "free_cash_flow", _big),
            ]
            for label, key, fmt in rows:
                lines.append(f"| {label} | " + " | ".join(fmt(y.get(key)) for y in shown) + " |")
            lines.append("")
        sm = m.get("stability_model")
        if sm and sm.get("available"):
            lines += [
                f"**Financial stability model (machine learning):** {sm['display']} - distress-risk score "
                f"{sm['risk_probability'] * 100:.0f}% (flagged at {sm['threshold'] * 100:.0f}%). "
                f"Model: {sm['model']['algorithm']}, test accuracy {sm['model']['test_accuracy'] * 100:.1f}%. "
                "Trained on Taiwanese companies (1999-2009); indicative only.",
                "",
            ]
        elif sm:
            lines += [f"**Financial stability model:** not applied - {sm.get('reason')}.", ""]
        lines += [
            f"- **P/E:** {_x(val.get('pe_ratio'))}  ",
            f"- **P/B:** {_x(val.get('pb_ratio'))}  ",
            f"- **EPS basis:** {val.get('eps_basis') or 'n/a'}",
            "",
        ]

        pc = fundamental.get("peer_comparison")
        if pc and pc.get("peers"):
            lines += ["### Peer comparison (calculated)", ""]
            lines.append("| Metric | Company | Peer median | Position |")
            lines.append("|---|---|---|---|")
            for c in pc["comparisons"]:
                fmt = _x if c["metric"] in ("pe_ratio", "pb_ratio", "debt_to_equity") else _pct
                lines.append(
                    f"| {METRIC_NAMES.get(c['metric'], c['metric'])} | {fmt(c['company_value'])} | {fmt(c['peer_median'])} | "
                    f"{c['position'].replace('_', ' ')} |"
                )
            lines += ["", f"Peers: {', '.join(p['ticker'] for p in pc['peers'])}. {pc['note']}", ""]

        by = fundamental.get("generated_by", "rule-based")
        lines += [f"### Interpretation (generated by {by})", ""]
        for title, key in (
            ("Summary", "summary"),
            ("Revenue and earnings", "revenue_and_earnings"),
            ("Profitability", "profitability"),
            ("Financial stability", "financial_stability"),
            ("Valuation", "valuation"),
            ("Historical performance", "historical_performance"),
            ("Peer comparison", "peer_comparison"),
        ):
            lines += [f"**{title}.** {i[key]}", ""]
        if i.get("strengths"):
            lines += ["**Strengths**", ""] + [f"- {s}" for s in i["strengths"]] + [""]
        if i.get("concerns"):
            lines += ["**Concerns**", ""] + [f"- {s}" for s in i["concerns"]] + [""]
        lines += [
            f"**Overall assessment:** {i['overall_assessment'].replace('_', ' ')} (confidence: {i['confidence']})",
            "",
        ]
        summary = i["summary"]
        limitations.extend(i.get("data_gaps", []))
        if fundamental.get("ungrounded_numbers"):
            limitations.append(
                "The generated text contains numbers that do not match any calculated metric: "
                + ", ".join(fundamental["ungrounded_numbers"])
                + ". Rely on the tables above."
            )
        if fundamental.get("llm_error"):
            limitations.append("The LLM interpretation failed, so a rule-based explanation was used.")
    else:
        lines += [f"Fundamental analysis unavailable: {failures.get('fundamental_analysis', 'unknown error')}", ""]
        limitations.append("Fundamental analysis could not be completed.")

    return lines, summary


SUPPORTING_TITLE = "Supporting analyses (used by risk)"
STEP_WORDS = {"technical": "technical", "fundamental": "fundamental", "news": "news", "risk": "risk"}
DIGITS = {"last_close": 2, "rsi": 1, "beta": 2, "risk_points": 0, "risk_conflicts": 0}


def _roles(process: dict | None) -> dict[str, str]:
    """step -> role (always | requested | supporting | not_needed). Without a recorded process every analysis counts as requested."""
    return {s["step"]: s.get("role") or "requested" for s in (process or {}).get("steps", [])}


def _supporting_section(technical, fundamental, news, failures, limitations, ticker, steps: list[str]) -> list[str]:
    """The analyses that ran only because the risk analysis reads them: headline results only, never the full sections."""
    lines = [f"## {SUPPORTING_TITLE}", "",
             "These ran because the risk analysis evaluates the combined findings of the other agents. You did not ask for them, "
             "so only their headline results are shown here.", ""]
    if "technical" in steps:
        if technical:
            ti, a = technical["interpretation"], technical["analysis"]
            ml = a.get("ml_trend")
            lines.append(f"- **Technical analysis:** overall signal {ti['overall_signal'].replace('_', ' ')} (confidence {ti['confidence']}); RSI (14) "
                         f"{_num(a['latest']['rsi_14'], 1)}" + (f"; 20-day trend {ml['display']}" if ml else "") + f". {ti['summary']}")
            limitations.extend(f"Technical: {g}" for g in ti.get("data_gaps", []))
        else:
            lines.append(f"- **Technical analysis:** not available - {failures.get('technical_analysis', 'unknown error')}.")
            limitations.append("Technical analysis could not be completed; the risk analysis ran without it.")
    if "fundamental" in steps:
        if fundamental:
            i, sm = fundamental["interpretation"], fundamental["metrics"].get("stability_model")
            lines.append(f"- **Fundamental analysis:** overall {i['overall_assessment'].replace('_', ' ')} (confidence {i['confidence']})"
                         + (f"; stability model {sm['display']}" if sm and sm.get("available") else "") + f". {i['summary']}")
            limitations.extend(i.get("data_gaps", []))
        else:
            lines.append(f"- **Fundamental analysis:** not available - {failures.get('fundamental_analysis', 'unknown error')}.")
            limitations.append("Fundamental analysis could not be completed; the risk analysis ran without it.")
    if "news" in steps:
        if news is None:
            lines.append(f"- **News and sentiment:** not available - {failures.get('news_analysis', 'unknown error')}.")
            limitations.append("News analysis could not be completed; the risk analysis ran without it.")
        elif not news["items"]:
            lines.append(f"- **News and sentiment:** no recent news found for {ticker}, so there is no sentiment reading.")
            limitations.extend(f"News: {g}" for g in news.get("data_gaps", []))
        else:
            ov = news["overall"]
            lines.append(f"- **News and sentiment:** overall {ov['label']} - {ov['positive']} positive, {ov['negative']} negative and {ov['neutral']} neutral "
                         f"of {ov['total']} items ({ov['date_range']}).")
            limitations.extend(f"News: {g}" for g in news.get("data_gaps", []))
    return lines + [""]


def _cell(row: dict, v) -> str:
    if v is None:
        return "n/a"
    if row["fmt"] == "text":
        return str(v)
    if row["fmt"] == "pct":
        return _pct(v)
    if row["fmt"] == "x":
        return _x(v)
    return _num(v, DIGITS.get(row["key"], 0 if float(v).is_integer() else 2))


def _comparison_section(cmp: dict | None, failures: dict, limitations: list[str]) -> tuple[list[str], str]:
    lines = ["## Comparison", ""]
    if cmp is None:
        lines += [f"The comparison is unavailable: {failures.get('comparison_agent', 'it did not run')}", ""]
        limitations.append("The comparison could not be completed.")
        return lines, ""
    cols = cmp["companies"]
    heads = [c["ticker"] + ("" if c["status"] == "ok" else " (unavailable)") for c in cols]
    lines += [f"**Calculated:** measured over {cmp['period']} (volatility over 1 year), as of {cmp['as_of'] or 'the latest trading day'}; every number comes from "
              "each company's own retrieved data. Nothing is ranked and nothing here is advice.", ""]
    for g in cmp["groups"]:
        rows = [r for r in cmp["rows"] if r["group"] == g["key"] and any(v is not None for v in r["values"].values())]
        if not rows:
            continue
        lines += [f"### {g['title']}", "", "| Measure | " + " | ".join(heads) + " | Basis |", "|---|" + "---|" * (len(cols) + 1)]
        for r in rows:
            lines.append(f"| {r['label']} | " + " | ".join(_cell(r, r['values'].get(c['ticker'])) for c in cols) + f" | {r['basis']} |")
        lines.append("")
    if cmp["notes"]:
        lines += ["### What the numbers say (calculated, not advice)", ""] + [f"- {n}" for n in cmp["notes"]] + [""]
    if cmp.get("risk"):
        for t, r in cmp["risk"].items():
            if r.get("top_risks"):
                lines.append(f"- **{t} - main risks (risk agent):** " + "; ".join(r["top_risks"]))
        lines.append("")
    for c in cols:
        if c["status"] != "ok":
            lines.append(f"- **{c['ticker']}** is unavailable: {c['reason']}")
    if any(c["status"] != "ok" for c in cols):
        lines.append("")
    limitations.extend(cmp.get("data_gaps", []))
    lines += [f"_{cmp.get('disclaimer', '')}_", ""]
    names = [c["ticker"] for c in cols if c["status"] == "ok"]
    summary = (f"{', '.join(names)} were compared on {len(cmp['rows'])} measures over {cmp['period']}. " + " ".join(cmp["notes"][:2])).strip()
    return lines, summary


def _prices_table(company_markets: dict[str, dict], failures: dict, limitations: list[str]) -> list[str]:
    lines = ["## Price data (reported)", "", "| Company | Range | Last close | Period return (calculated) | Data checks |", "|---|---|---|---|---|"]
    for st, md in company_markets.items():
        t = st.split(":", 1)[1] if ":" in st else None
        s, v = md["summary"], md["validation"]
        lines.append(f"| {t or md['ticker']} | {s.get('first_date')} to {s.get('last_date')} | {_num(s.get('last_close'))} {s.get('currency') or ''} | "
                     f"{_pct(s.get('period_return'))} | {v['output_rows']} of {v['input_rows']} rows kept |")
        for issue in v["issues"]:
            if issue["severity"] == "error" or issue["check"] == "coverage":
                limitations.append(f"Price data ({md['ticker']}): {issue['message']}")
    return lines + [""]


def _consistency_only(supervisor_found: list[dict]) -> list[str]:
    """The risk analysis was not requested, but the Supervisor's own consistency checks may still have found something."""
    lines = ["## Consistency checks", ""]
    for c in supervisor_found:
        lines.append(f"- **{c['severity'].upper()} - {c['kind'].replace('_', ' ')}** (found by: Supervisor). {c['summary']} Why it matters: {c['why_it_matters']}")
    return lines + [""]


def build_report(
    ticker: str,
    market: str,
    period: str,
    company_name: str | None,
    market_data: dict[str, Any] | None,
    fundamental: dict[str, Any] | None,
    failures: dict[str, str],
    sources: list[dict[str, Any]],
    technical: dict[str, Any] | None = None,
    news: dict[str, Any] | None = None,
    risk: dict[str, Any] | None = None,
    process: dict[str, Any] | None = None,
    supervisor_conflicts: list[dict[str, Any]] | None = None,
    comparison: dict[str, Any] | None = None,
    company_markets: dict[str, dict[str, Any]] | None = None,
) -> tuple[str, str, str]:
    """Return (markdown, summary, limitations). The plan decides what is shown: requested sections in full, supporting ones (they
    ran only because the risk analysis reads them) as headline results, and sections that were not needed are left out with one line."""
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    name = company_name or ticker
    roles = _roles(process)
    comparing = (process or {}).get("mode") == "comparison" or comparison is not None

    def role(step: str) -> str:
        return roles.get(step, "requested")

    shown = {st: role(st) in ("requested", "always") for st in STEP_WORDS}
    supporting = [st for st in STEP_WORDS if role(st) == "supporting"]
    scope = (process or {}).get("scope")
    title = (f"{' vs '.join(c['ticker'] for c in process['companies'])} - Comparison Report" if comparing and process and process.get("companies")
             else f"{name} ({ticker}) - Stock Research Report")
    lines: list[str] = [
        f"# {title}",
        "",
        f"- **Market:** {MARKET_LABELS.get(Market(market), market)}",
        f"- **Analysis period:** {PERIOD_LABELS.get(AnalysisPeriod(period), period)}",
    ]
    if scope:
        lines.append(f"- **Scope:** {scope}")
    lines += [f"- **Generated:** {now}", ""]
    limitations: list[str] = []

    from app.workflow.process_report import process_section
    from app.workflow.risk_report import conflicts_section, risk_section  # local import: risk_report uses this module's formatters

    # --- Research process (Module 7): the request, what was understood, the plan and each step's outcome ---
    if process is not None:
        lines += process_section(process)
        skipped = [STEP_WORDS[st] for st in STEP_WORDS if role(st) == "not_needed"]
        if skipped and not comparing:
            lines += [f"Not requested: {', '.join(skipped)}.", ""]

    if comparing:
        cmp_lines, summary = _comparison_section(comparison, failures, limitations)
        lines += cmp_lines
        markets = company_markets or ({"market_data": market_data} if market_data else {})
        if markets:
            lines += _prices_table(markets, failures, limitations)
        else:
            lines += ["## Price data (reported)", "", f"Price data unavailable: {failures.get('market_data', 'unknown error')}", ""]
            limitations.append("Price data could not be retrieved.")
        if not summary:
            summary = f"The comparison of {name} with the other companies could not be completed."
        return _finish(lines, limitations, sources, summary)

    # --- Conflicting findings (near the top: disagreements are shown, not hidden) ---
    if shown["risk"]:
        lines += conflicts_section(risk, failures, limitations, supervisor_conflicts or [])
    elif supervisor_conflicts:
        lines += _consistency_only(supervisor_conflicts)

    # --- Company overview ---
    if fundamental and shown["fundamental"]:
        m = fundamental["metrics"]
        lines += ["## Company overview", ""]
        lines.append(f"- **Sector / industry:** {m.get('sector') or 'n/a'} / {m.get('industry') or 'n/a'}")
        lines.append(f"- **Statement currency:** {m.get('currency') or 'n/a'}")
        lines.append(f"- **Latest fiscal year:** {m.get('latest_period') or 'n/a'}")
        lines.append("")

    # --- Price data ---
    lines += ["## Price data (reported)", ""]
    if market_data:
        s, v = market_data["summary"], market_data["validation"]
        cur = s.get("currency") or ""
        lines += [
            f"- **Range:** {s.get('first_date')} to {s.get('last_date')} ({s.get('observations')} trading days)",
            f"- **Last close:** {_num(s.get('last_close'))} {cur}",
            f"- **Period return (calculated):** {_pct(s.get('period_return'))}",
            f"- **Period high / low:** {_num(s.get('period_high'))} / {_num(s.get('period_low'))} {cur}",
            f"- **Data checks:** {v['output_rows']} of {v['input_rows']} rows kept; {len(v['issues'])} issue(s) found",
            "",
        ]
        for issue in v["issues"]:
            if issue["severity"] == "error" or issue["check"] == "coverage":
                limitations.append(f"Price data: {issue['message']}" + (f" ({issue['date']})" if issue.get("date") else ""))
    else:
        lines += [f"Price data unavailable: {failures.get('market_data', 'unknown error')}", ""]
        limitations.append("Price data could not be retrieved.")

    # --- Requested analyses, in full ---
    if shown["technical"]:
        lines += _technical_section(technical, failures, limitations)
    summary = ""
    if shown["fundamental"]:
        f_lines, summary = _fundamental_section(fundamental, failures, limitations)
        lines += f_lines
    if technical and shown["technical"]:
        summary = f"{summary} {technical['interpretation']['summary']}".strip()
    if shown["news"] and news and news.get("items") and not summary:
        ov = news["overall"]
        summary = f"News sentiment for {name} reads {ov['label']}: {ov['positive']} positive, {ov['negative']} negative and {ov['neutral']} neutral of {ov['total']} items."
    if not summary and market_data:
        s = market_data["summary"]
        summary = (
            f"{name} closed at {_num(s.get('last_close'))} on {s.get('last_date')}, "
            f"a {_pct(s.get('period_return'))} change over the analysis period."
        )
    if risk and shown["risk"]:
        summary = (f"{summary} Overall risk is {risk['overall_risk']['level'].lower()} and research reliability is "
                   f"{risk['reliability']['level'].lower()}, with {len(risk['conflicts']['conflicts'])} disagreement(s) between findings.").strip()
    if shown["news"]:
        lines += _news_section(news, failures, limitations, ticker)
    if shown["risk"]:
        lines += risk_section(risk, failures, limitations)
    if supporting:
        lines += _supporting_section(technical, fundamental, news, failures, limitations, ticker, supporting)
    return _finish(lines, limitations, sources, summary)


def _finish(lines: list[str], limitations: list[str], sources: list[dict[str, Any]], summary: str) -> tuple[str, str, str]:
    lines += ["## Data limitations and uncertainty", ""] + [f"- {item}" for item in limitations] + [""]

    lines += ["## Sources", ""]
    for src in sources:
        url = f" - {src['source_url']}" if src.get("source_url") else ""
        lines.append(f"- {src['title']}{url} (retrieved {src['retrieved_at']})")
    lines += [
        "",
        "---",
        "_Generated automatically for research and education. Not investment advice. "
        "Calculated metrics come from provider data; interpretations are model-generated._",
    ]
    return "\n".join(lines), summary, "\n".join(f"- {item}" for item in limitations)
