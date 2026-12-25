"""AI-Powered Structured Research Report Generator (Feature 8).

Aggregates validated outputs from the Supervisor Agent into a comprehensive
10-section equity research report with explicit information classification:
  - Factual Data
  - Calculated Metric
  - AI-Generated Interpretation
"""

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

AGENT_LABELS: Dict[str, str] = {
    "fundamental": "Fundamental Analysis Agent",
    "technical": "Technical Analysis Agent",
    "news_sentiment": "News & Sentiment Agent",
    "risk": "Risk Analysis Agent",
}


def _fmt_num(value: Any, suffix: str = "") -> str:
    if value is None or value == "":
        return "Unavailable"
    return f"{value}{suffix}"


def _fmt_compact(value: Any, currency: str = "") -> str:
    if value is None:
        return "Unavailable"
    try:
        num = float(value)
    except Exception:
        return str(value)
    prefix = f"{currency} " if currency else ""
    abs_val = abs(num)
    if abs_val >= 1e12:
        return f"{prefix}{num / 1e12:.2f}T"
    if abs_val >= 1e9:
        return f"{prefix}{num / 1e9:.2f}B"
    if abs_val >= 1e6:
        return f"{prefix}{num / 1e6:.2f}M"
    return f"{prefix}{num:,.2f}"


def generate_structured_report(
    *,
    ticker: str,
    period: str,
    user_query: str,
    research_intent: str,
    research_plan: List[str],
    selected_agents: List[str],
    agent_statuses: Dict[str, str],
    retry_counts: Dict[str, int],
    validation_results: Dict[str, Dict[str, Any]],
    agent_outputs: Dict[str, Optional[Dict[str, Any]]],
    conflicting_findings: List[Dict[str, Any]],
    error_messages: List[str],
) -> Dict[str, Any]:
    """Generate the 10-section structured report, classified statements, and Markdown text."""
    now = datetime.now(timezone.utc)
    now_iso = now.isoformat()

    fund_env = agent_outputs.get("fundamental") or {}
    tech_env = agent_outputs.get("technical") or {}
    news_env = agent_outputs.get("news_sentiment") or {}
    risk_env = agent_outputs.get("risk") or {}

    fund = fund_env.get("output", {}) if agent_statuses.get("fundamental") == "Completed" else {}
    tech = tech_env.get("output", {}) if agent_statuses.get("technical") == "Completed" else {}
    news = news_env.get("output", {}) if agent_statuses.get("news_sentiment") == "Completed" else {}
    risk = risk_env.get("output", {}) if agent_statuses.get("risk") == "Completed" else {}

    company_name = fund.get("company_name") or news.get("company_name") or ticker
    exchange = fund.get("exchange") or "Exchange Unavailable"
    currency = fund.get("currency") or tech.get("currency") or ""
    sector = fund.get("sector") or risk.get("sector") or "Unavailable"
    industry = fund.get("industry") or "Unavailable"
    current_price = fund.get("current_price") or tech.get("latest_price")
    reporting_period = fund.get("reporting_period") or period.upper()

    val = fund.get("valuation_ratios") or {}
    prof = fund.get("profitability") or {}
    debt = fund.get("debt_stability") or {}
    rev = fund.get("revenue_earnings") or {}
    ind = tech.get("indicators") or {}
    vol = tech.get("volatility") or {}
    risk_metrics = risk.get("metrics") or {}
    reliability = risk.get("data_reliability") or {}

    fund_rating = (fund.get("assessment") or {}).get("health_rating") or (
        "Unavailable" if agent_statuses.get("fundamental") == "Unavailable" else "Not Run"
    )
    tech_trend = tech.get("trend") or (
        "Unavailable" if agent_statuses.get("technical") == "Unavailable" else "Not Run"
    )
    news_sent = news.get("overall_sentiment") or (
        "Unavailable" if agent_statuses.get("news_sentiment") == "Unavailable" else "Not Run"
    )
    risk_level = risk.get("risk_level") or (
        "Unavailable" if agent_statuses.get("risk") == "Unavailable" else "Not Run"
    )
    risk_score = risk.get("risk_score")

    unavailable_agents = [
        AGENT_LABELS[ag] for ag, st in agent_statuses.items() if st in ("Unavailable", "Failed")
    ]
    final_status = "Completed with Warnings" if (unavailable_agents or error_messages) else "Completed"

    # --- Information Classification Registry (Section 4) ---
    classified_statements: List[Dict[str, Any]] = []

    def add_stmt(
        section: str,
        category: str,
        statement: str,
        agent: str,
        source: str,
        timestamp: str = now_iso,
    ) -> None:
        classified_statements.append(
            {
                "id": f"STMT-{len(classified_statements) + 1:03d}",
                "section": section,
                "category": category,  # Factual Data | Calculated Metric | AI-Generated Interpretation
                "statement": statement,
                "agent": agent,
                "source": source,
                "timestamp": timestamp,
            }
        )

    if current_price is not None:
        add_stmt(
            "Executive Summary",
            "Factual Data",
            f"{company_name} ({ticker}) latest price is {currency} {current_price} on {exchange}.",
            "Market Data / Technical",
            "Yahoo Finance",
        )
    if val.get("market_cap") is not None:
        add_stmt(
            "Company Overview",
            "Factual Data",
            f"Reported market capitalization is {_fmt_compact(val.get('market_cap'), currency)} in {sector} / {industry}.",
            "Fundamental Analysis Agent",
            "Yahoo Finance",
        )
    if fund:
        add_stmt(
            "Fundamental Analysis",
            "Calculated Metric",
            f"Trailing P/E={_fmt_num(val.get('pe_ratio'))}, ROE={_fmt_num(val.get('roe_pct'), '%')}, "
            f"ROA={_fmt_num(val.get('roa_pct'), '%')}, Debt/Equity={_fmt_num(debt.get('debt_to_equity'))}, "
            f"Current Ratio={_fmt_num(debt.get('current_ratio'))}, Profit Margin={_fmt_num(prof.get('profit_margin_pct'), '%')}.",
            "Fundamental Analysis Agent",
            "Yahoo Finance Financials",
        )
        add_stmt(
            "Fundamental Analysis",
            "AI-Generated Interpretation",
            f"Fundamental health is assessed as {fund_rating} based on profitability, leverage, and valuation ratios.",
            "Fundamental Analysis Agent",
            "Rule-based Financial Synthesis",
        )
    if tech:
        add_stmt(
            "Technical Analysis",
            "Calculated Metric",
            f"RSI(14)={_fmt_num(ind.get('rsi_14'))}, SMA20={_fmt_num(ind.get('sma_20'))}, "
            f"SMA50={_fmt_num(ind.get('sma_50'))}, MACD={_fmt_num(ind.get('macd'))}, "
            f"Bollinger Bands=[{_fmt_num(ind.get('bb_lower'))}, {_fmt_num(ind.get('bb_upper'))}].",
            "Technical Analysis Agent",
            "Historical OHLCV Calculations",
        )
        add_stmt(
            "Technical Analysis",
            "AI-Generated Interpretation",
            f"Short-term technical momentum over {period} reads as {tech_trend}; historical indicators do not guarantee future moves.",
            "Technical Analysis Agent",
            "Technical Rules Synthesis",
        )
    if news:
        add_stmt(
            "News and Sentiment Analysis",
            "Factual Data",
            f"Retrieved {news.get('article_count', 0)} unique news item(s) ({news.get('duplicates_removed', 0)} duplicate(s) filtered).",
            "News & Sentiment Agent",
            "Yahoo Finance / Google News RSS / SEC Filings",
        )
        add_stmt(
            "News and Sentiment Analysis",
            "Calculated Metric",
            f"Average sentiment score is {news.get('average_sentiment_score', 0.0)} "
            f"(Positive {(news.get('sentiment_percentages') or {}).get('Positive', 0)}%, "
            f"Neutral {(news.get('sentiment_percentages') or {}).get('Neutral', 0)}%, "
            f"Negative {(news.get('sentiment_percentages') or {}).get('Negative', 0)}%).",
            "News & Sentiment Agent",
            "Financial Lexicon Scoring",
        )
    if risk:
        add_stmt(
            "Risk Assessment",
            "Calculated Metric",
            f"Annualized volatility={_fmt_num(risk_metrics.get('annualized_volatility_pct'), '%')}, "
            f"Max Drawdown=-{_fmt_num(risk_metrics.get('max_drawdown_pct'), '%')}, "
            f"Daily 95% VaR=-{_fmt_num(risk_metrics.get('var_95_daily_pct'), '%')}.",
            "Risk Analysis Agent",
            "Historical Price & Cross-Agent Metrics",
        )
        add_stmt(
            "Risk Assessment",
            "AI-Generated Interpretation",
            f"Overall risk profile is classified as {risk_level} (score {risk_score}/100) with {reliability.get('confidence_level', 'Moderate')} data confidence.",
            "Risk Analysis Agent",
            "Multi-Agent Risk Synthesis",
        )

    # --- Section 3.2 Company Overview ---
    desc = fund.get("description") or ""
    operations_summary = desc[:360] + ("..." if len(desc) > 360 else "") if desc else "Company operations summary unavailable from provider."
    company_overview = {
        "company_name": company_name,
        "ticker": ticker,
        "exchange": exchange,
        "sector": sector,
        "industry": industry,
        "country": fund.get("country") or "Unavailable",
        "website": fund.get("website"),
        "market_cap": val.get("market_cap"),
        "market_cap_formatted": _fmt_compact(val.get("market_cap"), currency),
        "current_price": current_price,
        "currency": currency,
        "description": desc or "Business description unavailable.",
        "operations_and_products_summary": operations_summary,
    }

    # --- Section 3.3 Fundamental Metrics Table ---
    fundamental_rows = [
        {"metric": "P/E Ratio (Trailing)", "value": _fmt_num(val.get("pe_ratio")), "classification": "Calculated Metric"},
        {"metric": "EPS (Trailing)", "value": _fmt_num(rev.get("eps_trailing")), "classification": "Factual Data"},
        {"metric": "Return on Equity (ROE)", "value": _fmt_num(val.get("roe_pct"), "%"), "classification": "Calculated Metric"},
        {"metric": "Return on Assets (ROA)", "value": _fmt_num(val.get("roa_pct"), "%"), "classification": "Calculated Metric"},
        {"metric": "Debt-to-Equity Ratio", "value": _fmt_num(debt.get("debt_to_equity")), "classification": "Calculated Metric"},
        {"metric": "Revenue Growth", "value": _fmt_num(rev.get("revenue_growth_pct"), "%"), "classification": "Calculated Metric"},
        {"metric": "Net Profit Margin", "value": _fmt_num(prof.get("profit_margin_pct"), "%"), "classification": "Calculated Metric"},
        {"metric": "Current Ratio", "value": _fmt_num(debt.get("current_ratio")), "classification": "Calculated Metric"},
    ]

    fundamental_analysis = {
        "status": agent_statuses.get("fundamental", "Skipped"),
        "health_rating": fund_rating,
        "reporting_period": reporting_period,
        "metrics_table": fundamental_rows,
        "annual_trends": fund.get("historical_comparison") or [],
        "quarterly_trends": fund.get("quarterly_comparison") or [],
        "peer_comparison": fund.get("peer_comparison") or [],
        "highlights": (fund.get("assessment") or {}).get("highlights") or [],
        "concerns": (fund.get("assessment") or {}).get("concerns") or [],
    }

    # --- Section 3.4 Technical Analysis ---
    technical_analysis = {
        "status": agent_statuses.get("technical", "Skipped"),
        "trend": tech_trend,
        "latest_date": tech.get("latest_date"),
        "latest_price": tech.get("latest_price"),
        "latest_volume": tech.get("latest_volume"),
        "indicators": {
            "sma_20": ind.get("sma_20"),
            "sma_50": ind.get("sma_50"),
            "sma_200": ind.get("sma_200"),
            "ema_12": ind.get("ema_12"),
            "ema_26": ind.get("ema_26"),
            "rsi_14": ind.get("rsi_14"),
            "macd": ind.get("macd"),
            "macd_signal": ind.get("macd_signal"),
            "bb_upper": ind.get("bb_upper"),
            "bb_middle": ind.get("bb_middle"),
            "bb_lower": ind.get("bb_lower"),
        },
        "volatility": vol,
        "predefined_conditions": tech.get("predefined_conditions") or [],
        "chart_series_count": len(tech.get("chart_series") or []),
        "chart_series": tech.get("chart_series") or [],
    }

    # --- Section 3.5 News & Sentiment ---
    news_sentiment = {
        "status": agent_statuses.get("news_sentiment", "Skipped"),
        "overall_sentiment": news_sent,
        "average_sentiment_score": news.get("average_sentiment_score"),
        "article_count": news.get("article_count", 0),
        "duplicates_removed": news.get("duplicates_removed", 0),
        "sentiment_distribution": news.get("sentiment_distribution") or {},
        "sentiment_percentages": news.get("sentiment_percentages") or {},
        "corporate_events_summary": news.get("corporate_events_summary") or {},
        "official_announcements": news.get("official_announcements") or [],
        "articles": news.get("articles") or [],
        "conflicting_reports": news.get("conflicting_reports") or [],
    }

    # --- Section 3.6 Risk Assessment ---
    risk_assessment = {
        "status": agent_statuses.get("risk", "Skipped"),
        "risk_level": risk_level,
        "risk_score": risk_score,
        "historical_volatility_pct": risk_metrics.get("annualized_volatility_pct"),
        "max_drawdown_pct": risk_metrics.get("max_drawdown_pct"),
        "downside_deviation_pct": risk_metrics.get("downside_deviation_pct"),
        "var_95_daily_pct": risk_metrics.get("var_95_daily_pct"),
        "significant_decline_periods": risk.get("significant_decline_periods") or [],
        "financial_risks": risk.get("financial_risk_observations") or [],
        "sector_risks": risk.get("sector_risks") or [],
        "market_risks": risk.get("market_risks") or [],
        "identified_risks": risk.get("identified_risks") or [],
        "scenarios": risk.get("scenarios") or [],
        "data_reliability": reliability,
    }

    # --- Section 3.8 Supporting Sources & Timestamps ---
    supporting_sources: List[Dict[str, Any]] = []
    seen_source_urls = set()
    for ag_key in selected_agents:
        env = agent_outputs.get(ag_key) or {}
        fetched_ts = env.get("timestamp")
        fetched_str = fetched_ts.isoformat() if hasattr(fetched_ts, "isoformat") else str(fetched_ts or now_iso)
        for src in env.get("sources") or []:
            url = src.get("url")
            if not url or url in seen_source_urls:
                continue
            seen_source_urls.add(url)
            supporting_sources.append(
                {
                    "source_name": src.get("label", url),
                    "url": url,
                    "retrieved_at": fetched_str,
                    "published_at": None,
                    "reporting_period": reporting_period if ag_key == "fundamental" else period.upper(),
                    "agent": AGENT_LABELS.get(ag_key, ag_key),
                }
            )
    for art in (news.get("articles") or [])[:8]:
        url = art.get("url")
        if url and url not in seen_source_urls:
            seen_source_urls.add(url)
            supporting_sources.append(
                {
                    "source_name": f"{art.get('publisher', 'News')}: {art.get('title', '')[:60]}",
                    "url": url,
                    "retrieved_at": now_iso,
                    "published_at": art.get("published_at"),
                    "reporting_period": "Recent News",
                    "agent": AGENT_LABELS["news_sentiment"],
                }
            )

    # --- Section 3.9 Data Limitations & Uncertainty ---
    limitations: List[str] = []
    for ag_key in selected_agents:
        st = agent_statuses.get(ag_key)
        if st in ("Unavailable", "Failed"):
            reason = ((agent_outputs.get(ag_key) or {}).get("output") or {}).get("reason", "Data retrieval failed.")
            limitations.append(f"{AGENT_LABELS[ag_key]} was {st}: {reason}")
    if fund.get("missing_fields"):
        limitations.append(
            f"Missing fundamental fields from Yahoo Finance: {', '.join(fund['missing_fields'][:6])}"
            + ("..." if len(fund["missing_fields"]) > 6 else "")
        )
    if tech and len(tech.get("chart_series") or []) < 30:
        limitations.append("Limited historical OHLCV bars may reduce long-window moving average stability.")
    for nw in news.get("uncertainty_warnings") or []:
        limitations.append(f"News uncertainty: {nw}")
    for md in risk.get("missing_or_outdated_data") or []:
        if md not in limitations:
            limitations.append(md)
    if reliability.get("confidence_level") == "Low":
        limitations.append("Overall data reliability confidence is Low due to incomplete or stale inputs.")

    # --- Section 3.1 & 3.10 Executive Summary + Overall Insights ---
    price_text = f"{currency} {current_price}" if current_price is not None else "Price Unavailable"
    exec_parts = [f"{company_name} ({ticker}, {exchange}) — Latest Price: {price_text}."]
    if fund:
        exec_parts.append(f"Fundamental health is {fund_rating}.")
    if tech:
        exec_parts.append(f"Technical trend over {period} is {tech_trend}.")
    if news:
        exec_parts.append(f"Recent news sentiment is {news_sent} across {news.get('article_count', 0)} article(s).")
    if risk:
        exec_parts.append(f"Overall risk is {risk_level} ({risk_score}/100).")
    if unavailable_agents:
        exec_parts.append(f"Unavailable modules: {', '.join(unavailable_agents)}.")
    executive_summary = " ".join(exec_parts)

    overall_insights = (
        f"Long-Term Fundamental View ({reporting_period}): {company_name} exhibits {fund_rating} fundamental characteristics "
        f"(ROE: {_fmt_num(val.get('roe_pct'), '%')}, Profit Margin: {_fmt_num(prof.get('profit_margin_pct'), '%')}). "
        f"Short-Term Technical & Sentiment View ({period}): Price trend is {tech_trend} (RSI: {_fmt_num(ind.get('rsi_14'))}) "
        f"with {news_sent} news sentiment and {risk_level} risk profile. "
        "These AI-generated interpretations synthesize observed data and calculated metrics—they are not guaranteed predictions "
        "or personalized investment advice."
    )

    add_stmt(
        "Overall Research Insights",
        "AI-Generated Interpretation",
        overall_insights,
        "Supervisor Agent",
        "Cross-Agent Synthesis",
    )

    # --- Build Clean Comprehensive Markdown (Sections 3.1 - 3.10) ---
    md_lines: List[str] = [
        f"# AI Equity Research Report: {company_name} ({ticker})",
        f"**Generated (UTC):** {now.strftime('%Y-%m-%d %H:%M:%S UTC')}  ",
        f"**Research Query:** {user_query}  ",
        f"**Orchestration Status:** {final_status} | **Intent:** {research_intent.title()}  ",
        "",
        "## 3.1 Executive Summary",
        f"- **[Factual Data]** Ticker: `{ticker}` | Exchange: `{exchange}` | Latest Price: `{price_text}`",
        f"- **[AI-Generated Interpretation]** {executive_summary}",
        "",
        *(
            ["### Unavailable Data Notice", *[f"- **{ag}:** Data unavailable after retries (not fabricated)." for ag in unavailable_agents], ""]
            if unavailable_agents
            else []
        ),
        "## 3.2 Company Overview",
        f"| Field | Value | Classification |",
        f"|---|---|---|",
        f"| Company Name | {company_name} | Factual Data |",
        f"| Ticker & Exchange | {ticker} ({exchange}) | Factual Data |",
        f"| Sector & Industry | {sector} / {industry} | Factual Data |",
        f"| Market Capitalization | {company_overview['market_cap_formatted']} | Factual Data |",
        "",
        f"**Business Operations:** {operations_summary}",
        "",
        "## 3.3 Fundamental Analysis",
    ]
    if fund:
        md_lines.extend(
            [
                f"**Reporting Period:** {reporting_period} | **Health Rating [AI-Generated Interpretation]:** {fund_rating}",
                "",
                "| Metric | Value | Classification |",
                "|---|---|---|",
            ]
        )
        for row in fundamental_rows:
            md_lines.append(f"| {row['metric']} | {row['value']} | {row['classification']} |")
    else:
        md_lines.append(f"*Fundamental data status: {agent_statuses.get('fundamental', 'Unavailable')} (not fabricated).*")

    md_lines.extend(["", "## 3.4 Technical Analysis"])
    if tech:
        md_lines.extend(
            [
                f"- **[AI-Generated Interpretation]** Trend ({period}): **{tech_trend}**",
                f"- **[Factual Data]** Latest Close ({tech.get('latest_date')}): {currency} {tech.get('latest_price')} | Volume: {tech.get('latest_volume', 'N/A')}",
                f"- **[Calculated Metric]** SMA20={_fmt_num(ind.get('sma_20'))} | SMA50={_fmt_num(ind.get('sma_50'))} | EMA12={_fmt_num(ind.get('ema_12'))} | EMA26={_fmt_num(ind.get('ema_26'))} | RSI(14)={_fmt_num(ind.get('rsi_14'))} | MACD={_fmt_num(ind.get('macd'))}",
                f"- **[Calculated Metric]** Bollinger Bands (20,2): Lower={_fmt_num(ind.get('bb_lower'))}, Middle={_fmt_num(ind.get('bb_middle'))}, Upper={_fmt_num(ind.get('bb_upper'))}",
            ]
        )
    else:
        md_lines.append(f"*Technical data status: {agent_statuses.get('technical', 'Unavailable')} (not fabricated).*")

    md_lines.extend(["", "## 3.5 News and Sentiment Analysis"])
    if news:
        md_lines.extend(
            [
                f"- **[Calculated Metric]** Overall Sentiment: **{news_sent}** (Score: {news.get('average_sentiment_score', 0.0)} | "
                f"Pos: {(news.get('sentiment_percentages') or {}).get('Positive', 0)}%, "
                f"Neu: {(news.get('sentiment_percentages') or {}).get('Neutral', 0)}%, "
                f"Neg: {(news.get('sentiment_percentages') or {}).get('Negative', 0)}%)",
                f"- **[Factual Data]** Articles Analyzed: {news.get('article_count', 0)} (Duplicates Removed: {news.get('duplicates_removed', 0)})",
            ]
        )
        for art in (news.get("articles") or [])[:5]:
            md_lines.append(
                f"  - [{art.get('sentiment_label')} | {art.get('event_category', 'News')}] "
                f"[{art.get('title')}]({art.get('url') or '#'}) — *{art.get('publisher')}* ({art.get('published_at')})"
            )
    else:
        md_lines.append(f"*News & Sentiment status: {agent_statuses.get('news_sentiment', 'Unavailable')} (not fabricated).*")

    md_lines.extend(["", "## 3.6 Risk Assessment"])
    if risk:
        md_lines.extend(
            [
                f"- **[AI-Generated Interpretation]** Overall Risk: **{risk_level} ({risk_score}/100)** | Confidence: **{reliability.get('confidence_level', 'N/A')}**",
                f"- **[Calculated Metric]** Volatility: {_fmt_num(risk_metrics.get('annualized_volatility_pct'), '%')} | Max Drawdown: -{_fmt_num(risk_metrics.get('max_drawdown_pct'), '%')} | Downside Dev: {_fmt_num(risk_metrics.get('downside_deviation_pct'), '%')} | Daily 95% VaR: -{_fmt_num(risk_metrics.get('var_95_daily_pct'), '%')}",
            ]
        )
        for r in (risk.get("identified_risks") or [])[:6]:
            md_lines.append(f"  - **[{r.get('severity')}] {r.get('title')}:** {r.get('detail')}")
        for sc in risk.get("scenarios") or []:
            md_lines.append(f"  - **[AI-Generated Interpretation] {sc.get('scenario')} Scenario:** {sc.get('summary')}")
    else:
        md_lines.append(f"*Risk assessment status: {agent_statuses.get('risk', 'Unavailable')} (not fabricated).*")

    md_lines.extend(["", "## 3.7 Conflicting Findings"])
    if conflicting_findings:
        for cf in conflicting_findings:
            md_lines.append(f"- **{cf.get('agents')}:** {cf.get('conflict')} — {cf.get('detail')}")
    else:
        md_lines.append("- No major cross-agent conflicts detected.")

    md_lines.extend(["", "## 3.8 Supporting Sources and Timestamps"])
    for src in supporting_sources[:15]:
        pub = f" | Published: {src['published_at']}" if src.get("published_at") else ""
        md_lines.append(
            f"- [{src['source_name']}]({src['url']}) — *{src['agent']}* (Retrieved: {src['retrieved_at']}{pub} | Period: {src['reporting_period']})"
        )

    md_lines.extend(["", "## 3.9 Data Limitations and Uncertainty"])
    if limitations:
        for lim in limitations:
            md_lines.append(f"- {lim}")
    else:
        md_lines.append("- No material missing-data limitations detected for the selected period.")

    md_lines.extend(
        [
            "",
            "## 3.10 Overall Research Insights & Disclaimer",
            overall_insights,
        ]
    )

    report_markdown = "\n".join(md_lines)

    sections = [
        {"id": "3.1", "title": "Executive Summary", "content": executive_summary},
        {"id": "3.2", "title": "Company Overview", "data": company_overview},
        {"id": "3.3", "title": "Fundamental Analysis", "data": fundamental_analysis},
        {"id": "3.4", "title": "Technical Analysis", "data": technical_analysis},
        {"id": "3.5", "title": "News and Sentiment Analysis", "data": news_sentiment},
        {"id": "3.6", "title": "Risk Assessment", "data": risk_assessment},
        {"id": "3.7", "title": "Conflicting Findings", "data": conflicting_findings},
        {"id": "3.8", "title": "Supporting Sources and Timestamps", "data": supporting_sources},
        {"id": "3.9", "title": "Data Limitations and Uncertainty", "data": limitations},
        {"id": "3.10", "title": "Overall Research Insights", "content": overall_insights},
    ]

    return {
        "stock_symbol": ticker,
        "company_name": company_name,
        "status": final_status,
        "executive_summary": executive_summary,
        "company_overview": company_overview,
        "fundamental_analysis": fundamental_analysis,
        "technical_analysis": technical_analysis,
        "news_sentiment": news_sentiment,
        "risk_assessment": risk_assessment,
        "conflicting_findings": conflicting_findings,
        "limitations": limitations,
        "sources": supporting_sources,
        "classified_statements": classified_statements,
        "overall_insights": overall_insights,
        "sections": sections,
        "report": {
            "markdown": report_markdown,
            "pdf_path": None,
            "markdown_path": None,
        },
        "agent_statuses": agent_statuses,
        "retry_counts": retry_counts,
        "validation_results": validation_results,
        "research_plan": research_plan,
        "generated_at": now_iso,
    }
