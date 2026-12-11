from datetime import date
from typing import TypedDict

from fpdf import FPDF
from langgraph.graph import END, START, StateGraph

from .fundamentals import SOURCE, fundamental_findings, fundamental_report
from .news_sentiment import analyze_news
from .prices import price_history, technical_metrics
from .technical import technical_analysis


class ResearchState(TypedDict):
    ticker: str
    year: int | None
    period: str
    market: str | None
    source: str | None
    report: dict | None


def fundamental_node(state):
    return {"report": fundamental_report(state["ticker"], state["year"], state["market"], state["source"])}


def technical_node(state):
    report = state["report"]
    prices = price_history(report["company"]["ticker"], date(report["year"], 12, 31), state["period"])
    company = report["company"]
    technical = technical_analysis(company["ticker"], company["market"])
    return {"report": {**report, "technical": technical, "prices": {**prices, "period": state["period"],
                                           "metrics": technical_metrics(prices["bars"])}}}


def news_node(state):
    report = state["report"]
    company = report["company"]
    news = analyze_news(company["ticker"], state["market"] or company["market"])
    return {"report": {**report, "news_sentiment": news}}


def synthesis_node(state):
    report = state["report"]
    annual = report["history"][0]
    risks = []
    if annual.get("net_income") is not None and annual["net_income"] <= 0:
        risks.append("Zero or negative annual net income.")
    if annual.get("current_ratio") is not None and annual["current_ratio"] < 1:
        risks.append("Reported current liabilities exceed current assets.")
    if annual.get("equity") is not None and annual["equity"] <= 0:
        risks.append("Reported book equity is zero or negative.")
    if annual.get("operating_cash_flow") is not None and annual["operating_cash_flow"] < 0:
        risks.append("Operating cash flow is negative.")
    available = report["prices"]["status"] == "ready"
    if not available:
        risks.append("Price-volatility and drawdown analysis require local daily prices.")
    if report["prediction"]["class_id"] is None:
        risks.append(report["prediction"]["reason"] or "The profitability forecast is unavailable.")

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
    return {"report": {**report, "fundamental": fundamental_findings(report), "risk": risks, "summary": summary}}


graph = StateGraph(ResearchState)
graph.add_node("fundamentals", fundamental_node)
graph.add_node("technical", technical_node)
graph.add_node("news", news_node)
graph.add_node("synthesis", synthesis_node)
graph.add_edge(START, "fundamentals")
graph.add_conditional_edges("fundamentals", lambda state: "technical" if state["report"] else END,
                            {"technical": "technical", END: END})
graph.add_edge("technical", "news")
graph.add_edge("news", "synthesis")
graph.add_edge("synthesis", END)
workflow = graph.compile()


def run_research(ticker, year, period, market=None, source=None):
    return workflow.invoke({
        "ticker": ticker, "year": year, "period": period, "market": market,
        "source": source, "report": None,
    })["report"]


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


def report_pdf(report, title):
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 16)

    def line(text, height=6):
        pdf.multi_cell(0, height, _pdf_safe(text), new_x="LMARGIN", new_y="NEXT")

    def heading(text):
        pdf.ln(2)
        pdf.set_font("Helvetica", "B", 12)
        line(text, 7)
        pdf.set_font("Helvetica", size=10)

    line(title, 10)
    pdf.set_font("Helvetica", size=10)
    if not isinstance(report, dict) or "history" not in report:
        line(report or "No report content available.")
        return bytes(pdf.output())

    company = report.get("company", {})
    currency = company.get("currency") or "reporting currency"
    line(
        f"{company.get('company_name', '')} ({company.get('ticker', '')}) | "
        f"Market: {company.get('market', '')} | Fiscal year: FY{report.get('year', '')}"
    )
    line(
        f"Source: {company.get('data_source', SOURCE)} | Currency: {currency} | "
        f"Units: {currency} millions (Market Cap in billions, EPS in {currency} per share)."
    )
    if company.get("retrieved_at"):
        line(f"Retrieved at: {company['retrieved_at']}")

    heading("Research Brief & Risk Assessment")
    for item in report.get("summary", []) + report.get("risk", []):
        line(item)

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
        f"{prediction.get('model', 'Random Forest')} FY{prediction.get('input_year', 2026)} -> FY{prediction['target_year']}: "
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
    if news:
        heading("Module 5 - News and Sentiment Analysis")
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
    return bytes(pdf.output())