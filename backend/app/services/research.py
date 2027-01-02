import logging
from datetime import date, datetime, timezone
from io import BytesIO
from typing import TypedDict
from time import perf_counter, sleep

from fpdf import FPDF
from langgraph.graph import END, START, StateGraph

from ..config import settings
from .fundamentals import FundamentalsUnavailable, SOURCE, fundamental_findings, fundamental_report
from .news_sentiment import analyze_news
from .prices import price_history, technical_metrics
from .technical import technical_analysis
from .risk import assess_public_risk
from .reporting import ANALYSIS_FIELDS, report_brief, selected_report
from .report_charts import chart_specs, render_chart
from .llm_supervisor import llm_plan_research, llm_synthesize_report

logger = logging.getLogger(__name__)



class ResearchState(TypedDict, total=False):
    ticker: str
    year: int | None
    period: str
    market: str | None
    source: str | None
    report: dict | None
    technical_output: dict
    news_output: dict
    fundamental_step: dict
    technical_step: dict
    news_step: dict
    risk_step: dict
    plan: dict


def step(name, attempts, status, started):
    return {"agent": name, "attempts": attempts, "status": status,
            "finished_at": datetime.now(timezone.utc).isoformat(),
            "duration_ms": round((perf_counter() - started) * 1000)}


def plan_node(state):
    llm_plan = llm_plan_research(state["ticker"], state.get("year"), state["period"], state.get("market"))
    return {"plan": {
        "started_at": datetime.now(timezone.utc).isoformat(),
        "request": {key: state[key] for key in ("ticker", "year", "period", "market", "source")},
        "steps": llm_plan["steps"],
        "planner_mode": llm_plan["planner_mode"],
        "rationale": llm_plan["rationale"],
        "max_attempts_per_retrieval": settings.research_agent_attempts,
    }}


def fundamental_node(state):
    started = perf_counter()
    for attempt in range(1, settings.research_agent_attempts + 1):
        try:
            report = fundamental_report(state["ticker"], state["year"], state["market"], state["source"])
            if report is not None and (
                not isinstance(report, dict) or not report.get("history")
                or not report.get("company") or not isinstance(report.get("prediction"), dict)
            ):
                raise FundamentalsUnavailable("Annual statement data is incomplete.")
            if report is not None or attempt == settings.research_agent_attempts:
                return {"report": report, "fundamental_step": step(
                    "Fundamental Analysis", attempt, "completed" if report else "unavailable", started)}
        except FundamentalsUnavailable:
            if attempt == settings.research_agent_attempts:
                raise
        # Empty or temporarily unavailable provider responses also receive a bounded retry.
        sleep(0.4 * attempt)


def retrieve_agent(name, fetch, validate, fallback):
    started = perf_counter()
    for attempt in range(1, settings.research_agent_attempts + 1):
        try:
            result = fetch()
            if not isinstance(result, dict) or not validate(result):
                raise ValueError(f"{name} returned incomplete results.")
            if result["status"] != "unavailable":
                return result, step(name, attempt, result["status"], started)
            fallback = result
        except Exception:
            logger.warning("%s attempt %d failed", name, attempt, exc_info=True)
    return fallback, step(name, settings.research_agent_attempts, "unavailable", started)


def technical_node(state):
    company = state["report"]["company"]
    result, progress = retrieve_agent(
        "Technical Analysis", lambda: technical_analysis(company["ticker"], company["market"]),
        lambda data: data.get("status") == "unavailable" or (
            data.get("status") == "ready" and bool(data.get("history")) and isinstance(data.get("latest"), dict)),
        {"status": "unavailable", "reason": "Technical analysis is unavailable after retrying."},
    )
    return {"technical_output": result, "technical_step": progress}


def news_node(state):
    company = state["report"]["company"]
    ticker, market = company["ticker"], state["market"] or company["market"]
    result, progress = retrieve_agent(
        "News and Sentiment Analysis", lambda: analyze_news(ticker, market),
        lambda data: data.get("status") in {"ready", "empty", "partial", "unavailable"}
        and isinstance(data.get("items"), list),
        {"status": "unavailable", "reason": "News retrieval is unavailable after retrying.",
         "ticker": ticker, "source": "Yahoo Finance via yfinance", "items": []},
    )
    return {"news_output": result, "news_step": progress}


def risk_node(state):
    started = perf_counter()
    report = state["report"]
    ticker = report["company"]["ticker"]
    prices = price_history(ticker, date(report["year"], 12, 31), state["period"])
    report = {**report, "technical": state["technical_output"], "news_sentiment": state["news_output"],
              "prices": {**prices, "period": state["period"], "metrics": technical_metrics(prices["bars"])}}
    risk = assess_public_risk(report)
    return {"report": {**report, "risk_analysis": risk, "risk": risk["flags"]},
            "risk_step": step("Risk Analysis", 1, "completed", started)}


def synthesis_node(state):
    started = perf_counter()
    report = state["report"]
    available = report["prices"]["status"] == "ready"

    technical = report.get("technical") or {}
    tech_summary = None
    if technical.get("status") == "ready":
        sig = (technical.get("signal_summary") or {}).get("label") or "Technical indicators computed"
        fc = technical.get("forecast")
        if fc:
            regime = "Above SMA50" if fc["next_session"]["above_sma50"] else "At or below SMA50"
            tech_summary = f"Module 4 technical analysis as of {technical.get('as_of')}: {sig}; next-session {regime} ({fc['horizon_days']}-day scenario)."
        else:
            tech_summary = f"Module 4 technical analysis as of {technical.get('as_of')}: {sig}."

    summary = [
        f"{report['company']['company_name']} | FY{report['year']} research",
        f"{len(report['history'])} annual observations. "
        f"{len(report['peers'])} same-category, same-year peers.",
        f"Price analysis covers {len(report['prices']['bars'])} sessions through the selected calendar year."
        if available else "Daily price analysis is unavailable for the selected company and year.",
    ]
    if tech_summary:
        summary.append(tech_summary)
    progress = [state["fundamental_step"], state["technical_step"], state["news_step"],
                state["risk_step"], step("Report synthesis", 1, "completed", started)]
    finished_at = progress[-1]["finished_at"]
    duration = datetime.fromisoformat(finished_at) - datetime.fromisoformat(state["plan"]["started_at"])
    supervisor = {**state["plan"], "progress": progress, "finished_at": finished_at,
                  "duration_ms": round(duration.total_seconds() * 1000), "conflicts": report["risk_analysis"]["conflicts"],
                  "coverage": "partial" if any(item["status"] in {"partial", "unavailable", "empty"} for item in progress) else "complete"}
    consolidated = {**report, "fundamental": fundamental_findings(report),
                    "supervisor": supervisor, "summary": summary}
    consolidated["report_brief"] = report_brief(consolidated)
    ai_synthesis = llm_synthesize_report(consolidated)
    consolidated["ai_synthesis"] = ai_synthesis
    if ai_synthesis.get("narrative"):
        consolidated["summary"] = [*summary, ai_synthesis["narrative"]]
    return {"report": consolidated}


graph = StateGraph(ResearchState)
graph.add_node("plan", plan_node)
graph.add_node("fundamentals", fundamental_node)
graph.add_node("technical", technical_node)
graph.add_node("news", news_node)
graph.add_node("risk", risk_node)
graph.add_node("synthesis", synthesis_node)
graph.add_edge(START, "plan")
graph.add_edge("plan", "fundamentals")
graph.add_conditional_edges("fundamentals", lambda state: ["technical", "news"] if state["report"] else END,
                            ["technical", "news", END])
graph.add_edge(["technical", "news"], "risk")
graph.add_edge("risk", "synthesis")
graph.add_edge("synthesis", END)
workflow = graph.compile()


def run_research(ticker, year, period, market=None, source=None, *, on_progress=None):
    initial = {"ticker": ticker, "year": year, "period": period, "market": market,
               "source": source, "report": None}
    if on_progress is None:
        return workflow.invoke(initial)["report"]
    report = None
    plan, completed = {}, {}
    for updates in workflow.stream(initial, stream_mode="updates"):
        for node, values in updates.items():
            if node == "plan":
                plan = values["plan"]
            elif node == "synthesis":
                report = values["report"]
                continue
            else:
                for key, value in values.items():
                    if key.endswith("_step"):
                        completed[value["agent"]] = value
            active = (
                {"Fundamental Analysis"} if "Fundamental Analysis" not in completed else
                {"Technical Analysis", "News and Sentiment Analysis"} if
                {"Technical Analysis", "News and Sentiment Analysis"} - completed.keys() else
                {"Risk Analysis"} if "Risk Analysis" not in completed else {"Report synthesis"}
            )
            if (completed.get("Fundamental Analysis") or {}).get("status") == "unavailable":
                active = set()
            progress = [completed.get(agent, {"agent": agent, "status": "running" if agent in active else "pending",
                                              "attempts": 0})
                        for agent in plan.get("steps", [])]
            on_progress({**plan, "progress": progress, "coverage": "in progress"})
    return report


def _pdf_safe(text):
    replacements = {
        "\u2192": "->",
        "\u2264": "<=",
        "\u2265": ">=",
        "\u2014": "-",
        "\u2013": "-",
        "\u00b7": "|",
        "\u20b9": "INR ",
    }
    out = str(text)
    for src, dst in replacements.items():
        out = out.replace(src, dst)
    return out.encode("latin-1", "replace").decode("latin-1")


def report_pdf(report, title, saved_at=None, sections=None):
    report = selected_report(report, sections)
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 16)

    def line(text, height=6, link=None):
        pdf.multi_cell(0, height, _pdf_safe(text), new_x="LMARGIN", new_y="NEXT", link=link)

    def heading(text):
        pdf.ln(2)
        pdf.set_font("Helvetica", "B", 12)
        line(text, 7)
        pdf.set_font("Helvetica", size=10)

    line(title, 10)
    pdf.set_font("Helvetica", size=10)
    if saved_at:
        line(f"Report saved: {saved_at.isoformat()}")
    if not isinstance(report, dict) or "history" not in report:
        heading("Legacy report content")
        line(report or "No report content available.")
        report = report if isinstance(report, dict) else {}
        report = {**report, "history": []}

    selected = set(report.get("export_sections", ANALYSIS_FIELDS))
    company = report.get("company", {})
    currency = company.get("currency") or "reporting currency"
    line(
        f"{company.get('company_name', '')} ({company.get('ticker', '')}) | "
        f"Market: {company.get('market', '')} | Fiscal year: FY{report.get('year', '')}"
    )
    if "fundamental" in selected:
        line(
            f"Source: {company.get('data_source', SOURCE)} | Currency: {currency} | "
            f"Units: {currency} millions (Market Cap in billions, EPS in {currency} per share)."
        )
    if company.get("retrieved_at"):
        line(f"Retrieved at: {company['retrieved_at']}")

    brief = report_brief(report)
    heading("Analysis readiness checklist")
    for item in brief["checklist"]:
        line(f"{item['title']} | {item['status']}: {item['detail']}")
    for label, key in (("Reported factual data", "facts"), ("Calculated metrics", "calculated_metrics"),
                       ("Agent interpretations", "interpretations"), ("Conflicting findings", "conflicts"),
                       ("Data limitations and uncertainty", "limitations")):
        if key == "conflicts" and not {"risk", "supervisor"} & selected:
            continue
        heading(label)
        for item in brief[key]:
            line(item)
        if not brief[key]:
            line("No findings recorded." if key == "conflicts" and brief["conflict_check_available"] else "Unavailable.")
    heading("Supporting sources and timestamps")
    for item in brief["sources"]:
        line(f"{item['section']} | {item['name']}")
        line(item["url"] or "Local dataset / link unavailable", link=item["url"])
        line(f"Retrieved: {item['retrieved_at'] or 'Unavailable'} | Published: {item['published_at'] or 'Unavailable'}")

    if not brief["sources"]:
        line("No supporting source records were saved.")

    if sections is None:
        heading("Research Brief & Risk Assessment")
        for item in report.get("summary", []) + report.get("risk", []):
            line(item)

    if "fundamental" in selected:
        heading("Module 3 - Fundamental Analysis")
        fundamental = report.get("fundamental") or {}
        for item in fundamental.get("findings", []) + fundamental.get("limitations", []):
            line(item)

        snapshot = report.get("valuation_snapshot") or {}
        if snapshot.get("pe") is not None or snapshot.get("pb") is not None:
            line(
                f"Live valuation snapshot (retrieved {snapshot.get('retrieved_at', 'N/A')}): "
                f"Trailing P/E = {snapshot.get('pe')}, P/B = {snapshot.get('pb')}."
            )

        peers = report.get("peers") or []
        if peers:
            peer_names = ", ".join(f"{p.get('ticker')} (ROE {p.get('roe')}, Net Margin {p.get('net_margin')})" for p in peers[:5])
            line(f"Peers (FY{report.get('year')}): {peer_names}")

        prediction = report.get("prediction") or {"input_year": 2026, "target_year": 2027, "class_id": None}
        classes = {0: "Zero or negative net income", 1: "Positive net income"}
        line(
            f"{prediction.get('model', 'Random Forest')} FY{prediction.get('input_year', 2026)} -> FY{prediction.get('target_year', 2027)}: "
            f"{classes.get(prediction.get('class_id'), 'Unavailable')}"
        )
        if prediction.get("reason"):
            line(f"Forecast note: {prediction['reason']}")
        if prediction.get("votes"):
            vote_text = ", ".join(f"{classes.get(v['class_id'], v['class_id'])}: {v['score'] * 100:.1f}%" for v in prediction["votes"])
            line(f"Class scores: {vote_text}")
        if prediction.get("source"):
            source = prediction["source"]
            line(f"Forecast statements: {source['name']} | Period: {source.get('period', 'N/A')} | Retrieved: {source.get('retrieved_at', 'N/A')}")
            if source.get("url"):
                line(source["url"])

        for row in report["history"]:
            line(
                f"FY{row['year']} | Revenue: {row.get('revenue')} | Net income: {row.get('net_income')} | "
                f"Operating cash flow: {row.get('operating_cash_flow')} | ROE: {row.get('roe')} | D/E: {row.get('debt_equity')}"
            )

    if "technical" in selected:
        technical = report.get("technical") or {}
        heading("Module 4 - Technical Analysis")
        if technical.get("as_of"):
            line(
                f"Daily price source: {technical.get('source', 'N/A')} | "
                f"Last completed session: {technical['as_of']} | Currency: {technical.get('currency', currency)}"
            )
            if technical.get("retrieved_at"):
                line(f"Technical retrieval timestamp: {technical['retrieved_at']}")
        latest = technical.get("latest") or {}
        if latest:
            line(
                f"Latest values: Close {latest.get('close')} | SMA20 {latest.get('sma20')} | "
                f"SMA50 {latest.get('sma50')} | SMA200 {latest.get('sma200')} | "
                f"EMA12 {latest.get('ema12')} | EMA26 {latest.get('ema26')}"
            )
            vol_pct = latest["volatility20"] * 100 if latest.get("volatility20") is not None else None
            line(
                f"Momentum & volatility: RSI14 {latest.get('rsi14')} | MACD {latest.get('macd_value')} | "
                f"Signal {latest.get('macd_signal')} | 20d Annualized Volatility: {f'{vol_pct:.2f}%' if vol_pct is not None else 'N/A'}"
            )
        if technical.get("conditions"):
            for cond in technical["conditions"]:
                line(f"- {cond}")
        if technical.get("signal_summary"):
            sig = technical["signal_summary"]
            line(f"Signal summary: {sig.get('label', '')} - {sig.get('explanation', '')}")
        technical_forecast = technical.get("forecast")
        if technical_forecast:
            next_session = technical_forecast["next_session"]
            regime = "Above SMA50" if next_session["above_sma50"] else "At or below SMA50"
            line(
                f"Next-session classification ({technical_forecast.get('model', 'Decision tree')}, target {next_session['date']}): "
                f"{regime} (Above SMA50 score: {next_session['score_above'] * 100:.2f}%)."
            )
            line(
                f"Conditional scenario horizon: {technical_forecast['horizon_days']} calendar days "
                f"(20d volatility {technical_forecast['volatility_pct']:.2f}% vs {technical_forecast['volatility_threshold_pct']}% threshold). "
                f"{technical_forecast.get('assumption', '')}"
            )
        elif technical.get("reason"):
            line(technical["reason"])

        if report.get("prices", {}).get("metrics"):
            line("Local price history metrics (prices.csv)")
            for label, value in report["prices"]["metrics"].items():
                if value is not None and label not in {"target_5d", "trend_r2"}:
                    line(f"{label.replace('_', ' ')}: {value:,.2f}")
            for bar in report.get("prices", {}).get("bars", [])[-10:]:
                line(f"{bar['date']} | O {bar['open']} H {bar['high']} L {bar['low']} C {bar['close']} V {bar['volume']}")
    news = report.get("news_sentiment")
    if "news" in selected:
        heading("Module 5 - News and Sentiment Analysis")
        if not news:
            line("No saved news analysis is available.")
    if news:
        line(f"Source: {news['source']} | Retrieved: {news.get('retrieved_at', 'Unavailable')}")
        if news.get("reason"):
            line(news["reason"])
        official = news.get("official_announcements") or {}
        for item in official.get("items", []):
            line(f"Official filing | {item['published_at']} | {item['title']}")
            line(item["summary"])
            line(item["url"])
        if official.get("reason"):
            line(official["reason"])
        event_types = {event["url"]: ", ".join(event["categories"]) for event in news.get("events", [])}
        for item in news["items"]:
            label = item["sentiment"] or "Unclassified"
            line(f"{item['published_at']} | {item['publisher'] or 'Publisher unavailable'} | {label}")
            line(item["title"])
            if item["url"] in event_types:
                line(f"Headline event: {event_types[item['url']]}")
            line(item["url"])
    risk = report.get("risk_analysis")
    if "risk" in selected:
        heading("Module 6 - Risk Analysis")
        if not risk:
            line("No saved risk analysis is available.")
    if risk:
        metrics = risk["metrics"]
        for key, label in (("volatility_pct", "Annualized volatility"), ("max_drawdown_pct", "Maximum drawdown")):
            value = metrics[key]
            if value is not None:
                line(f"{label}: {value:.2f}%")
        line(f"Source: {metrics.get('source') or 'Unavailable'} | Through: {metrics.get('as_of') or 'Unavailable'}")
        for source in risk.get("sources", []):
            line(source["label"])
            line(source["url"])
        quality = risk.get("data_quality") or {}
        if quality.get("missing"):
            line("Missing inputs: " + ", ".join(quality["missing"]))
        for item in [risk["sector_risk"], *risk["flags"], *risk["conflicts"], *risk["limitations"],
                     *quality.get("outdated", [])]:
            line(item)
        if risk["scenarios"]:
            line(risk["scenario_basis"])
            for scenario in risk["scenarios"]:
                line(f"{scenario['label']}: {scenario['change_pct']:+.2f}% | {scenario['price']:.2f} {risk.get('currency') or ''}")
    supervisor = report.get("supervisor")
    if "supervisor" in selected:
        heading("Module 7 - Research workflow")
        if not supervisor:
            line("No saved supervisor workflow is available.")
    if supervisor:
        line(f"Data coverage: {supervisor['coverage']}")
        for item in supervisor["progress"]:
            line(f"{item['agent']} | {item['status']} | {item['attempts']} attempt(s)")
    charts = chart_specs(report)
    heading("Embedded agent charts")
    if not charts:
        line("No chartable agent observations were saved.")
    for spec in charts:
        if pdf.get_y() + 110 > pdf.page_break_trigger:
            pdf.add_page()
        heading(f"{spec[0]} - {spec[1]}")
        pdf.image(BytesIO(render_chart(spec)), w=pdf.epw)
        pdf.ln(3)
    return bytes(pdf.output())