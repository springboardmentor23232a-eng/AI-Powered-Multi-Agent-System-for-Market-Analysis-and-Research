"""Build a report brief entirely from the saved agent outputs."""
from base64 import b64encode
from collections import Counter
from urllib.parse import urlsplit

from .report_charts import chart_specs, render_chart


ANALYSIS_FIELDS = {
    "fundamental": ("history", "fundamental", "prediction", "peers", "valuation_snapshot", "fiscal_years"),
    "technical": ("technical", "prices"),
    "news": ("news_sentiment", "news"),
    "risk": ("risk_analysis", "risk"),
    "supervisor": ("supervisor",),
}
CHART_SECTIONS = {"fundamental": "Fundamental", "technical": "Technical",
                  "news": "News and sentiment", "risk": "Risk", "supervisor": "Supervisor"}


def selected_report(report, sections=None):
    if sections is None:
        return report
    if not isinstance(report, dict):
        return {"company": {}, "history": [], "export_sections": list(sections)}
    # Retain identifying context and only the selected agent snapshots.
    company = dict(report.get("company") or {})
    if "fundamental" not in sections:
        company = {key: value for key, value in company.items()
                   if key in {"ticker", "company_name", "market", "currency"}}
    result = {"company": company, "year": report.get("year"), "history": [],
              "export_sections": [key for key in ANALYSIS_FIELDS if key in sections]}
    for section in result["export_sections"]:
        for key in ANALYSIS_FIELDS[section]:
            if key in report:
                result[key] = report[key]
    if "risk" in sections and result.get("risk_analysis"):
        # Risk provenance can reference the financial/price inputs it used even if those
        # analyses were not selected. Preserve matching retrieval timestamps when saved.
        source_dates = {item.get("source_url"): item.get("retrieved_at") for item in
                        (report.get("company") or {}, report.get("technical") or {}) if item.get("source_url")}
        risk = result["risk_analysis"]
        result["risk_analysis"] = {**risk, "sources": [
            {**item, "retrieved_at": item.get("retrieved_at") or source_dates.get(item.get("url"))}
            for item in risk.get("sources") or []
        ]}
    return result


def report_brief(report):
    selected = set(report.get("export_sections", ANALYSIS_FIELDS))
    company = report.get("company") or {}
    fundamental = report.get("fundamental") or {}
    technical = report.get("technical") or {}
    news = report.get("news_sentiment") or {}
    official = news.get("official_announcements") or {}
    risk = report.get("risk_analysis") or {}
    annual = next(iter(report.get("history") or []), {})
    metrics = risk.get("metrics") or {}
    quality = risk.get("data_quality") or {}
    sources = []

    def source(section, name, url=None, retrieved=None, published=None):
        if not name:
            return
        try:
            parsed = urlsplit(url or "")
            url = url if parsed.scheme in {"https", "http"} and parsed.hostname and not parsed.username else None
        except ValueError:
            url = None
        item = dict(section=section, name=name, url=url, retrieved_at=retrieved, published_at=published)
        if item not in sources:
            sources.append(item)

    source("Fundamental", company.get("data_source"), company.get("source_url"), company.get("retrieved_at"))
    forecast = (report.get("prediction") or {}).get("source") or {}
    source("Profitability forecast", forecast.get("name"), forecast.get("url"), forecast.get("retrieved_at"))
    quote = report.get("prices") or {}
    if quote.get("bars"):
        source("Historical prices", quote.get("source"), retrieved=quote.get("retrieved_at"))
    source("Technical", technical.get("source"), technical.get("source_url"), technical.get("retrieved_at"))
    items = news.get("items") or []
    for item in items:
        source("News", item.get("publisher") or news.get("source"), item.get("url"),
               news.get("retrieved_at"), item.get("published_at"))
    if official.get("source_url") and not official.get("items"):
        source("Official disclosure portal", "Official company disclosures", official["source_url"])
    for item in official.get("items") or []:
        source("Official announcement", item.get("publisher"), item.get("url"),
               official.get("retrieved_at"), item.get("published_at"))
    for item in risk.get("sources") or []:
        source("Risk", item.get("label"), item.get("url"), item.get("retrieved_at"))

    facts = []
    currency = company.get("currency") or "reporting currency"
    for key, label in (("revenue", "Annual revenue"), ("net_income", "Annual net income"), ("total_debt", "Total debt")):
        if annual.get(key) is not None:
            facts.append(f"{label}: {annual[key]:,.2f} million {currency} (FY{annual.get('year', report.get('year'))})")
    calculated = []
    for key, label in (("volatility_pct", "Historical annualized volatility"), ("max_drawdown_pct", "Maximum drawdown")):
        if metrics.get(key) is not None:
            calculated.append(f"{label}: {metrics[key]:.2f}%")
    latest = technical.get("latest") or {}
    for key, label in (("rsi14", "RSI (14)"), ("macd_value", "MACD"), ("sma50", "SMA (50)"), ("ema12", "EMA (12)"), ("ema26", "EMA (26)")):
        if latest.get(key) is not None:
            calculated.append(f"{label}: {latest[key]:.2f}")
    interpretations = list(fundamental.get("findings") or [])
    signal = (technical.get("signal_summary") or {}).get("label")
    if signal:
        interpretations.append(f"Technical conditions: {signal} (as of {technical.get('as_of') or 'unavailable'}).")
    counts = Counter(str(item.get("sentiment") or "unclassified").lower() for item in items)
    if items:
        interpretations.append("Headline sentiment: " + ", ".join(f"{n} {label}" for label, n in sorted(counts.items())) + ".")
    interpretations.extend(risk.get("flags") or [])
    if risk.get("sector_risk"):
        interpretations.append(risk["sector_risk"])
    limitations = [*(fundamental.get("limitations") or []), *(risk.get("limitations") or []),
                   *(quality.get("outdated") or [])]
    for key, label, output in (("technical", "Technical analysis", technical), ("news", "News analysis", news), ("news", "Official announcements", official)):
        if key in selected and output.get("status") not in {"ready", "completed"}:
            limitations.append(f"{label}: {output.get('reason') or 'No complete saved result.'}")
    if "technical" in selected and technical.get("forecast"):
        assumption = technical["forecast"].get("assumption")
        if assumption:
            limitations.append(str(assumption))
    if "risk" in selected and quality.get("missing"):
        limitations.append("Missing risk inputs: " + ", ".join(quality["missing"]))
    if "fundamental" in selected and (report.get("prediction") or {}).get("reason"):
        limitations.append(str(report["prediction"]["reason"]))
    if "fundamental" in selected and not annual:
        limitations.append("No saved annual statements are available.")
    if "risk" in selected and not risk:
        limitations.append("No saved risk assessment is available.")
    if "supervisor" in selected and not report.get("supervisor"):
        limitations.append("No saved supervisor workflow is available.")
    if not sources:
        limitations.append("No supporting source metadata was recorded.")
    elif any(not item["url"] or not item["retrieved_at"] for item in sources):
        limitations.append("Some source links or retrieval timestamps were unavailable in the saved data; see the source register.")
    charts = chart_specs(report)
    sections = {chart[0] for chart in charts}
    for key, section in CHART_SECTIONS.items():
        if key in selected and section not in sections:
            limitations.append(f"{section}: no eligible saved observations for an embedded chart.")
    limitations.append("Agent interpretations and model outputs are uncertain. Historical conditions and scenarios do not guarantee future results.")
    supervisor = report.get("supervisor") or {}
    def item(key, title, status, detail):
        return {"key": key, "title": title, "status": status, "detail": detail}
    def availability(output):
        status = output.get("status")
        return "Ready" if status in {"ready", "completed"} else "Partial" if status in {"partial", "empty"} else "Unavailable"
    risk_status = ("Ready" if all(metrics.get(key) is not None for key in ("volatility_pct", "max_drawdown_pct"))
                   else "Partial") if risk else "Unavailable"
    checklist = [
        item("fundamental", "Fundamental analysis", "Ready" if annual and fundamental.get("findings") else "Partial" if annual else "Unavailable",
             f"{len(report.get('history') or [])} annual observations; profitability forecast {'available' if (report.get('prediction') or {}).get('class_id') is not None else 'unavailable'}."),
        item("technical", "Technical analysis", availability(technical),
             technical.get("reason") or f"{len(technical.get('history') or [])} indicator observations; next-session model {'available' if technical.get('forecast') else 'unavailable'}."),
        item("news", "News and sentiment analysis", availability(news),
             news.get("reason") or f"{len(items)} saved headlines; {len(official.get('items') or [])} official announcements."),
        item("risk", "Risk analysis", risk_status,
             f"{metrics.get('sessions', 0)} price observations; {len(risk.get('conflicts') or [])} conflicting findings recorded." if risk else "No risk output saved."),
        item("supervisor", "LangGraph supervisor", "Ready" if supervisor.get("coverage") == "complete" else "Partial" if supervisor else "Unavailable",
             f"{len(supervisor.get('progress') or [])} recorded workflow stages."),
        item("charts", "Embedded agent charts", "Ready" if len(sections) == len(selected) else "Partial" if sections else "Unavailable",
             f"{len(charts)} charts from {len(sections)} of {len(selected)} agent sections."),
        item("sources", "Supporting sources and timestamps", "Ready" if sources and all(i["url"] and i["retrieved_at"] for i in sources) else "Partial" if sources else "Unavailable",
             f"{len(sources)} source records; missing links and timestamps are explicitly marked."),
        item("limitations", "Data limitations and uncertainty", "Ready", "Limitations, unavailable information, and conditional model interpretations are documented."),
    ]
    return {
        "checklist": [item for item in checklist if item["key"] in selected or item["key"] not in ANALYSIS_FIELDS], "facts": facts, "calculated_metrics": calculated, "interpretations": interpretations,
        "conflicts": risk.get("conflicts") or (report.get("supervisor") or {}).get("conflicts") or [],
        "conflict_check_available": bool(risk),
        "limitations": list(dict.fromkeys(limitations)), "sources": sources,
    }


def report_markdown(report, saved_at=None, sections=None):
    report = selected_report(report, sections)
    legacy = report if not isinstance(report, dict) else None
    report = report if isinstance(report, dict) else {}
    selected = set(report.get("export_sections", ANALYSIS_FIELDS))
    brief = report_brief(report)
    company = report.get("company") or {}
    lines = ["# Stock Research Report", "", f"## Company overview",
             f"{company.get('company_name', 'Unavailable')} ({company.get('ticker', 'Unavailable')})",
             f"Market: {company.get('market', 'Unavailable')} | Fiscal year: {report.get('year', 'Unavailable')}", ""]
    if saved_at:
        lines.extend([f"Report saved: {saved_at.isoformat()}", ""])
    def section(title, values, empty="Unavailable in this saved report."):
        lines.extend(["## " + title, "", *[f"- {v}" for v in values or [empty]], ""])
    if legacy:
        section("Legacy report content", [str(legacy)])
    section("Analysis readiness checklist", [
        f"{i['title']} — {i['status']}: {i['detail']}" for i in brief["checklist"]])
    section("Reported factual data", brief["facts"])
    section("Calculated metrics", brief["calculated_metrics"])
    section("Agent interpretations", brief["interpretations"])
    if "fundamental" in selected:
        section("Fundamental analysis", (report.get("fundamental") or {}).get("findings"))
        forecast = report.get("prediction") or {}
        section("Profitability model", [
            f"Input FY{forecast.get('input_year', 'Unavailable')} | Target FY{forecast.get('target_year', 'Unavailable')}",
            ("Predicted positive net income" if forecast.get("class_id") == 1 else
             "Predicted zero or negative net income" if forecast.get("class_id") == 0 else
             forecast.get("reason") or "Model classification unavailable."),
        ])
    if "technical" in selected:
        technical = report.get("technical") or {}
        section("Technical analysis", [
            *[f"{k}: {v}" for k, v in (technical.get("latest") or {}).items() if v is not None],
            *(technical.get("conditions") or []),
        ])
        forecast = technical.get("forecast") or {}
        next_session = forecast.get("next_session") or {}
        if next_session:
            section("Next-session model", [f"Conditional horizon: {forecast.get('horizon_days')} days",
                                            f"Above SMA50: {next_session.get('above_sma50')} | Score: {next_session.get('score_above')}"])
    if "news" in selected:
        news = report.get("news_sentiment") or {}
        section("News and sentiment", [f"{i.get('title')} | {i.get('sentiment') or 'Unclassified'} | {i.get('published_at')} | {i.get('url')}" for i in news.get("items", [])])
        section("Official announcements", [f"{i.get('title')} | {i.get('published_at')} | {i.get('summary')} | {i.get('url')}" for i in (news.get("official_announcements") or {}).get("items", [])])
    if "risk" in selected:
        risk = report.get("risk_analysis") or {}
        section("Risk assessment", [*(risk.get("flags") or []), *([risk["sector_risk"]] if risk.get("sector_risk") else []),
                                    *[f"{i['label']}: {i['change_pct']:+.2f}% | {i['price']:.2f} {risk.get('currency') or ''}" for i in risk.get("scenarios", [])]])
    if {"risk", "supervisor"} & selected:
        section("Conflicting findings", brief["conflicts"], "No conflicts flagged in the available assessment." if brief["conflict_check_available"] else "Conflict assessment unavailable.")
    section("Data limitations and uncertainty", brief["limitations"])
    section("Supporting sources and timestamps", [
        f"{i['section']} — {i['name']} | {'<' + i['url'] + '>' if i['url'] else 'Local dataset / link unavailable'} | Retrieved: {i['retrieved_at'] or 'Unavailable'} | Published: {i['published_at'] or 'Unavailable'}"
        for i in brief["sources"]])
    if "supervisor" in selected:
        section("Supervisor workflow", [f"{i['agent']}: {i['status']} | {i.get('attempts', 0)} attempt(s)" for i in (report.get("supervisor") or {}).get("progress", [])])
    lines.extend(["## Embedded agent charts", "", "Charts are embedded as PNG data URLs and use saved observations. Some Markdown viewers disable inline data images.", ""])
    charts = chart_specs(report)
    for spec in charts:
        encoded = b64encode(render_chart(spec)).decode("ascii")
        lines.extend([f"### {spec[0]} — {spec[1]}", "", f"![{spec[1]}](data:image/png;base64,{encoded})", ""])
        lines.extend(["| Observation | " + " | ".join(label for label, _ in spec[3]) + " |",
                      "| --- | " + " | ".join("---" for _ in spec[3]) + " |"])
        for index, label in enumerate(spec[2]):
            lines.append("| " + label.replace("|", r"\|") + " | " + " | ".join(
                f"{values[index]:.6g}" if values[index] is not None else "Unavailable" for _, values in spec[3]) + " |")
        lines.append("")
    if not charts:
        lines.append("No chartable agent observations were saved.")
    return "\n".join(lines)
