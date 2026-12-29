from __future__ import annotations

import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any

_AGENT_RAW_CACHE: dict[str, tuple[float, dict[str, Any]]] = {}
_REPORT_CACHE_TTL_SEC = 300

from app.services.fundamental_agent import run_fundamental_analysis
from app.services.market_data import utc_iso_now
from app.services.risk_agent import run_risk_analysis
from app.services.sentiment_agent import run_sentiment_analysis
from app.services.technical_agent import run_technical_analysis


def _safe_ascii(text: str) -> str:
    return (
        (text or "")
        .replace("—", "-")
        .replace("–", "-")
        .replace("²", "^2")
        .replace("·", "|")
        .replace("→", "->")
        .replace("•", "-")
        .replace("’", "'")
        .replace("‘", "'")
        .replace("“", '"')
        .replace("”", '"')
        .encode("latin-1", "replace")
        .decode("latin-1")
    )


def _wrap_long_tokens(text: str, max_len: int = 62) -> str:
    parts: list[str] = []
    for word in (text or "").split(" "):
        if len(word) > max_len:
            parts.extend(word[i : i + max_len] for i in range(0, len(word), max_len))
        else:
            parts.append(word)
    return " ".join(parts)


def _fmt(val: Any, suffix: str = "") -> str:
    if val is None or val == "":
        return "Unavailable"
    return f"{val}{suffix}"


def _build_section(
    key: str,
    title: str,
    factual_data: list[str],
    calculated_metrics: list[str],
    ai_interpretations: list[str],
) -> dict[str, Any]:
    return {
        "key": key,
        "title": title,
        "factual_data": factual_data or ["No factual records retrieved for this section."],
        "calculated_metrics": calculated_metrics or ["No calculated metrics available for this section."],
        "ai_interpretations": ai_interpretations or ["No AI-generated interpretation available for this section."],
    }


ALL_REPORT_SECTIONS = [
    "company_overview",
    "fundamental_analysis",
    "technical_analysis",
    "news_and_sentiment",
    "risk_assessment",
    "conflicting_findings",
]


def generate_ai_research_report(
    ticker: str,
    market: str = "NSE",
    analysis_period: str = "1Y",
    fundamental_output: dict[str, Any] | None = None,
    technical_output: dict[str, Any] | None = None,
    sentiment_output: dict[str, Any] | None = None,
    risk_output: dict[str, Any] | None = None,
    selected_sections: list[str] | None = None,
) -> dict[str, Any]:
    """Combine selected specialized agents into one structured, source-backed report."""
    started = time.time()
    clean_ticker = ticker.strip().upper()
    clean_market = (market or "NSE").upper()
    clean_period = (analysis_period or "1Y").upper()

    if selected_sections is None:
        active_keys = set(ALL_REPORT_SECTIONS)
    else:
        active_keys = {k for k in selected_sections if k in ALL_REPORT_SECTIONS}

    need_fund = bool(active_keys & {"fundamental_analysis", "company_overview", "conflicting_findings"})
    need_tech = bool(active_keys & {"technical_analysis", "company_overview", "conflicting_findings"})
    need_sent = bool(active_keys & {"news_and_sentiment", "company_overview", "conflicting_findings"})
    need_risk = bool(active_keys & {"risk_assessment", "conflicting_findings", "company_overview"})

    errors: list[str] = []
    now = time.time()
    cache_prefix = f"{clean_ticker}|{clean_market}|{clean_period}"

    def _get_cached_or_run(name: str, fn):
        key = f"{cache_prefix}|{name}"
        hit = _AGENT_RAW_CACHE.get(key)
        if hit and (now - hit[0]) < _REPORT_CACHE_TTL_SEC:
            return hit[1]
        data = fn()
        if data:
            _AGENT_RAW_CACHE[key] = (time.time(), data)
        return data

    f_out = fundamental_output or {}
    t_out = technical_output or {}
    s_out = sentiment_output or {}
    r_out = risk_output or {}

    tasks = {}
    with ThreadPoolExecutor(max_workers=4) as pool:
        if not f_out and need_fund:
            tasks[pool.submit(_get_cached_or_run, "fundamental", lambda: run_fundamental_analysis(ticker=clean_ticker, market=clean_market))] = "fundamental"
        if not t_out and need_tech:
            tasks[pool.submit(_get_cached_or_run, "technical", lambda: run_technical_analysis(ticker=clean_ticker, market=clean_market, analysis_period=clean_period, watchlist_items=[]))] = "technical"
        if not s_out and need_sent:
            tasks[pool.submit(_get_cached_or_run, "sentiment", lambda: run_sentiment_analysis(ticker=clean_ticker, market=clean_market))] = "sentiment"
        if not r_out and need_risk:
            tasks[pool.submit(_get_cached_or_run, "risk", lambda: run_risk_analysis(ticker=clean_ticker, market=clean_market, analysis_period=clean_period))] = "risk"

        for fut in as_completed(tasks):
            label = tasks[fut]
            try:
                res = fut.result() or {}
                if label == "fundamental":
                    f_out = res
                elif label == "technical":
                    t_out = res
                elif label == "sentiment":
                    s_out = res
                elif label == "risk":
                    r_out = res
            except Exception as exc:
                errors.append(f"{label.title()} Analysis Agent unavailable: {exc}")

    generated_at = utc_iso_now()
    company_name = (
        f_out.get("company_name")
        or t_out.get("company_name")
        or r_out.get("company_name")
        or s_out.get("company_name")
        or clean_ticker
    )
    yf_symbol = (
        t_out.get("yf_symbol")
        or r_out.get("yf_symbol")
        or s_out.get("yf_symbol")
        or f_out.get("yf_symbol")
        or clean_ticker
    )
    currency = t_out.get("currency") or r_out.get("currency") or f_out.get("currency") or "INR"

    # 1. Company Overview
    tr = t_out.get("trend_analysis") or {}
    dd = r_out.get("drawdown_analysis") or {}
    latest_price = tr.get("latest_close") or dd.get("latest_price")
    company_overview = _build_section(
        key="company_overview",
        title="Company Overview",
        factual_data=[
            f"Company Name: {company_name}",
            f"Ticker / Exchange Symbol: {clean_ticker} ({yf_symbol}) · Market: {clean_market}",
            f"Analysis Window: {clean_period} · Reporting Currency: {currency}",
            f"Latest Observed Close Price: {_fmt(latest_price, f' {currency}')}",
            f"Trading Days Analyzed: {_fmt(tr.get('trading_days'))}",
        ],
        calculated_metrics=[
            f"Period Return ({clean_period}): {_fmt(tr.get('period_return_pct'), '%')}",
            f"Period High / Low: {_fmt(tr.get('period_high'))} / {_fmt(tr.get('period_low'))} {currency}",
        ],
        ai_interpretations=[
            f"This report synthesizes Fundamental ({f_out.get('condition_rating', 'Unavailable')}), "
            f"Technical ({t_out.get('overall_trend', 'Unavailable')}), "
            f"Sentiment ({s_out.get('overall_sentiment', 'Unavailable')}), and "
            f"Risk ({r_out.get('overall_risk_rating', 'Unavailable')}) assessments into a single research brief."
        ],
    )

    # 2. Fundamental Analysis
    rev = f_out.get("revenue_and_earnings") or {}
    prof = f_out.get("profitability") or {}
    debt = f_out.get("debt_and_stability") or {}
    val = f_out.get("valuation_ratios") or {}
    fundamental_section = _build_section(
        key="fundamental_analysis",
        title="Fundamental Analysis",
        factual_data=[
            f"Latest Fiscal Year: {_fmt(rev.get('latest_year'))}",
            f"Latest Revenue: {_fmt(rev.get('latest_revenue'))} (Previous: {_fmt(rev.get('previous_revenue'))})",
            f"Latest Net Income: {_fmt(rev.get('latest_net_income'))} (Previous: {_fmt(rev.get('previous_net_income'))})",
            f"EBITDA: {_fmt(rev.get('ebitda'))} · Latest EPS: {_fmt(rev.get('latest_eps'))}",
        ],
        calculated_metrics=[
            f"Revenue YoY Growth: {_fmt(rev.get('revenue_yoy_growth_pct'), '%')} · CAGR: {_fmt(rev.get('revenue_cagr_pct'), '%')}",
            f"Net Income YoY Growth: {_fmt(rev.get('net_income_yoy_growth_pct'), '%')} · EPS YoY Growth: {_fmt(rev.get('eps_yoy_growth_pct'), '%')}",
            f"Gross Margin: {_fmt(prof.get('gross_margin_pct'), '%')} · Net Profit Margin: {_fmt(prof.get('net_profit_margin_pct'), '%')}",
            f"ROE: {_fmt(prof.get('roe_pct'), '%')} · ROA: {_fmt(prof.get('roa_pct'), '%')} · ROI: {_fmt(prof.get('roi_pct'), '%')}",
            f"Debt-to-Equity: {_fmt(debt.get('debt_to_equity_ratio'))} · Current Ratio: {_fmt(debt.get('current_ratio'))}",
            f"Valuation — P/E: {_fmt(val.get('pe_ratio'))} · P/B: {_fmt(val.get('pb_ratio'))}",
        ],
        ai_interpretations=[
            f"Financial Condition Rating: {f_out.get('condition_rating', 'Unavailable')} · Stability Rating: {debt.get('stability_rating', 'Unavailable')}",
            f_out.get("summary_markdown") or "Fundamental interpretation unavailable.",
        ],
    )

    # 3. Technical Analysis
    ma = t_out.get("moving_averages") or {}
    mom = t_out.get("momentum_indicators") or {}
    t_vol = t_out.get("volatility") or {}
    technical_section = _build_section(
        key="technical_analysis",
        title="Technical Analysis",
        factual_data=[
            f"Period Start Close: {_fmt(tr.get('period_start_close'))} · Latest Close: {_fmt(tr.get('latest_close'))} {currency}",
            f"Period Range: Low {_fmt(tr.get('period_low'))} to High {_fmt(tr.get('period_high'))} {currency}",
            f"Data Source: {t_out.get('data_source', 'Yahoo Finance (OHLCV Historical Data)')}",
        ],
        calculated_metrics=[
            f"Moving Averages — SMA-20: {_fmt(ma.get('sma_20'))} | SMA-50: {_fmt(ma.get('sma_50'))} | SMA-200: {_fmt(ma.get('sma_200'))}",
            f"Exponential MAs — EMA-12: {_fmt(ma.get('ema_12'))} | EMA-20: {_fmt(ma.get('ema_20'))} | EMA-50: {_fmt(ma.get('ema_50'))}",
            f"Momentum — RSI (14): {_fmt(mom.get('rsi_14'))} ({mom.get('rsi_zone', 'N/A')}) | MACD: {_fmt(mom.get('macd_line'))} (Signal: {_fmt(mom.get('macd_signal'))}, State: {mom.get('macd_state', 'N/A')})",
            f"20-Day Support / Resistance: {_fmt(tr.get('support_20d'))} / {_fmt(tr.get('resistance_20d'))} {currency}",
            f"Daily / Annualized Volatility: {_fmt(t_vol.get('daily_volatility_pct'), '%')} / {_fmt(t_vol.get('annualized_volatility_pct'), '%')}",
        ],
        ai_interpretations=[
            f"Overall Technical Trend Classification: {t_out.get('overall_trend', 'Unavailable')}",
            t_out.get("summary_text") or "Technical interpretation unavailable.",
        ],
    )

    # 4. News and Sentiment Summary
    sm = s_out.get("sentiment_metrics") or {}
    recent_news = s_out.get("recent_news") or []
    news_facts = [
        f"Articles Retrieved: {_fmt(sm.get('total_articles'), '')} from {s_out.get('data_source', 'Permitted Public Feeds')}",
    ]
    for art in recent_news[:6]:
        title = art.get("title") or "Untitled"
        pub = art.get("publisher") or art.get("source") or "Source"
        dt = art.get("published_at") or art.get("date") or "Unknown date"
        news_facts.append(f"Headline: {title} ({pub}, {dt})")
    news_section = _build_section(
        key="news_and_sentiment",
        title="News and Sentiment Summary",
        factual_data=news_facts,
        calculated_metrics=[
            f"Sentiment Counts — Positive: {_fmt(sm.get('positive_count'))} | Neutral: {_fmt(sm.get('neutral_count'))} | Negative: {_fmt(sm.get('negative_count'))}",
            f"Average Sentiment Polarity Score: {_fmt(sm.get('average_score'))}",
        ],
        ai_interpretations=[
            f"Overall Market Sentiment Tone: {s_out.get('overall_sentiment', 'Unavailable')}",
            s_out.get("summary_text") or "News sentiment interpretation unavailable (no synthetic headlines generated).",
        ],
    )

    # 5. Risk Assessment
    r_vol = r_out.get("volatility_analysis") or {}
    scenarios = r_out.get("alternative_scenarios") or []
    fin_risks = r_out.get("financial_and_sector_risks") or []
    risk_facts = [
        f"Observed Peak: {_fmt(dd.get('peak_price'))} {currency} on {_fmt(dd.get('peak_date'))}",
        f"Observed Trough: {_fmt(dd.get('trough_price'))} {currency} on {_fmt(dd.get('trough_date'))}",
    ]
    for fr in fin_risks[:5]:
        if isinstance(fr, dict):
            risk_facts.append(f"Risk Factor ({fr.get('severity', 'Info')}): {fr.get('factor') or fr.get('category') or 'Risk'} — {fr.get('detail') or fr.get('description') or ''}")
    risk_interpretations = [
        f"Overall Risk Rating: {r_out.get('overall_risk_rating', 'Unavailable')} ({r_vol.get('volatility_regime', 'N/A')})",
        r_out.get("summary_text") or "Risk assessment interpretation unavailable.",
    ]
    for sc in scenarios:
        if isinstance(sc, dict):
            risk_interpretations.append(f"Scenario — {sc.get('scenario')}: {sc.get('risk_impact')}")
    risk_section = _build_section(
        key="risk_assessment",
        title="Risk Assessment",
        factual_data=risk_facts,
        calculated_metrics=[
            f"Daily Volatility: {_fmt(r_vol.get('daily_volatility_pct'), '%')} · Annualized Volatility: {_fmt(r_vol.get('annualized_volatility_pct'), '%')}",
            f"Downside Volatility (Annualized): {_fmt(r_vol.get('downside_volatility_pct'), '%')} · Daily 95% VaR: {_fmt(r_vol.get('daily_var_95_pct'), '%')}",
            f"Predicted Volatility (High / Medium / Low): {_fmt(r_vol.get('predicted_high_volatility_pct'), '%')} / {_fmt(r_vol.get('predicted_medium_volatility_pct'), '%')} / {_fmt(r_vol.get('predicted_low_volatility_pct'), '%')}",
            f"Maximum Drawdown: {_fmt(dd.get('max_drawdown_pct'), '%')} · Current Drawdown: {_fmt(dd.get('current_drawdown_pct'), '%')}",
        ],
        ai_interpretations=risk_interpretations,
    )

    # 6. Conflicting Findings
    conflicts = list(r_out.get("conflicting_findings") or [])
    conflict_section = _build_section(
        key="conflicting_findings",
        title="Conflicting Findings (Cross-Agent Check)",
        factual_data=[
            f"Compared Signals — Fundamental: {f_out.get('condition_rating', 'Unavailable')} | Technical: {t_out.get('overall_trend', 'Unavailable')} | Sentiment: {s_out.get('overall_sentiment', 'Unavailable')}",
        ],
        calculated_metrics=[
            f"Total Conflicts / Alignment Checks Flagged: {len(conflicts)}",
            f"High-Severity Conflicts: {sum(1 for c in conflicts if str(c.get('severity', '')).lower() == 'high')}",
        ],
        ai_interpretations=[
            f"[{c.get('severity', 'Info')}] {c.get('agents', 'Cross-Agent Check')}: {c.get('detail', '')}"
            for c in conflicts
        ] or ["No cross-agent conflicting findings were flagged."],
    )

    # 7. Supporting Source Links & Timestamps
    sources: list[dict[str, str]] = [
        {
            "source_name": f_out.get("data_source") or "Fundamental Financial Dataset",
            "url": f_out.get("source_url") or f"https://finance.yahoo.com/quote/{yf_symbol}/financials",
            "agent": "Fundamental Analysis Agent",
            "timestamp": f_out.get("retrieved_at") or generated_at,
        },
        {
            "source_name": t_out.get("data_source") or "Yahoo Finance (OHLCV Historical Data)",
            "url": t_out.get("source_url") or f"https://finance.yahoo.com/quote/{yf_symbol}/history",
            "agent": "Technical Analysis Agent",
            "timestamp": t_out.get("retrieved_at") or generated_at,
        },
        {
            "source_name": s_out.get("data_source") or "Yahoo Finance & Google News RSS",
            "url": s_out.get("source_url") or f"https://finance.yahoo.com/quote/{yf_symbol}/news",
            "agent": "News and Sentiment Analysis Agent",
            "timestamp": s_out.get("retrieved_at") or generated_at,
        },
        {
            "source_name": r_out.get("data_source") or "Combined Risk Engine",
            "url": f"https://finance.yahoo.com/quote/{yf_symbol}",
            "agent": "Risk Analysis Agent",
            "timestamp": r_out.get("retrieved_at") or generated_at,
        },
    ]
    for art in recent_news[:8]:
        url = art.get("url") or art.get("link")
        if url:
            sources.append({
                "source_name": art.get("title") or "News Article",
                "url": url,
                "agent": "News Article",
                "timestamp": art.get("published_at") or art.get("date") or generated_at,
            })

    # 8. Data Limitations and Uncertainty
    limitations: list[str] = list(errors)
    for item in (f_out.get("data_quality_issues") or []):
        if item and item not in limitations:
            limitations.append(f"[Fundamental] {item}")
    for item in (r_out.get("missing_or_outdated_info") or []):
        if item and item not in limitations:
            limitations.append(item)
    for item in (r_out.get("uncertainty_and_limitations") or []):
        if item and item not in limitations:
            limitations.append(item)
    if t_out.get("disclaimer"):
        limitations.append(f"[Technical] {t_out['disclaimer']}")

    all_sections_ordered = [
        company_overview,
        fundamental_section,
        technical_section,
        news_section,
        risk_section,
        conflict_section,
    ]
    sections = [s for s in all_sections_ordered if s["key"] in active_keys]
    sources = [
        src for src in sources
        if (
            (src.get("agent") == "Fundamental Analysis Agent" and "fundamental_analysis" in active_keys)
            or (src.get("agent") == "Technical Analysis Agent" and "technical_analysis" in active_keys)
            or (src.get("agent") in ("News and Sentiment Analysis Agent", "News Article") and "news_and_sentiment" in active_keys)
            or (src.get("agent") == "Risk Analysis Agent" and bool(active_keys & {"risk_assessment", "conflicting_findings"}))
        )
    ]

    report: dict[str, Any] = {
        "report_title": f"AI-Powered Equity Research Report — {company_name} ({clean_ticker})",
        "ticker": clean_ticker,
        "yf_symbol": yf_symbol,
        "market": clean_market,
        "analysis_period": clean_period,
        "currency": currency,
        "company_name": company_name,
        "generated_at": generated_at,
        "execution_time_sec": round(time.time() - started, 2),
        "selected_sections": [s["key"] for s in sections],
        "epistemic_legend": {
            "factual_data": "Directly retrieved from market feeds, financial datasets, or permitted news sources.",
            "calculated_metrics": "Quantitatively computed formulas (growth rates, ratios, moving averages, RSI, MACD, volatility, VaR, drawdown).",
            "ai_interpretations": "Synthesized ratings, trend classifications, sentiment tones, conflict analyses, and scenario commentary.",
        },
        "sections": sections,
        "supporting_sources": sources,
        "data_limitations_and_uncertainty": limitations or ["No critical limitations reported."],
        "disclaimer": (
            "This report is generated for research and educational purposes only and does not constitute "
            "personalized financial or investment advice. Factual records, calculated metrics, and AI-generated "
            "interpretations are separated so readers can verify every claim independently."
        ),
    }
    report["markdown"] = render_report_markdown(report)
    return report


def render_report_markdown(report: dict[str, Any]) -> str:
    lines: list[str] = [
        f"# {report.get('report_title', 'AI-Powered Equity Research Report')}",
        "",
        f"**Ticker:** `{report.get('ticker')}` ({report.get('yf_symbol')}) | "
        f"**Market:** {report.get('market')} | **Period:** {report.get('analysis_period')} | "
        f"**Generated:** {report.get('generated_at')}",
        "",
        "> **How to Read This Report:** Every section separates **Factual Data** (retrieved records), "
        "**Calculated Metrics** (computed formulas), and **AI-Generated Interpretations** (synthesized ratings & commentary).",
        "",
    ]

    for sec in report.get("sections") or []:
        lines.append(f"## {sec['title']}")
        lines.append("")
        lines.append("### [FACTUAL DATA]")
        for item in sec.get("factual_data") or []:
            lines.append(f"- {item}")
        lines.append("")
        lines.append("### [CALCULATED METRICS]")
        for item in sec.get("calculated_metrics") or []:
            lines.append(f"- {item}")
        lines.append("")
        lines.append("### [AI-GENERATED INTERPRETATION]")
        for item in sec.get("ai_interpretations") or []:
            lines.append(f"- {item}")
        lines.append("")

    lines.append("## Supporting Source Links & Timestamps")
    lines.append("")
    lines.append("| Agent / Category | Source | URL | Timestamp |")
    lines.append("| --- | --- | --- | --- |")
    for s in report.get("supporting_sources") or []:
        name = str(s.get("source_name", "")).replace("|", "-")
        lines.append(f"| {s.get('agent', '')} | {name} | [{s.get('url', '')}]({s.get('url', '')}) | {s.get('timestamp', '')} |")
    lines.append("")

    lines.append("## Data Limitations & Uncertainty")
    lines.append("")
    for lim in report.get("data_limitations_and_uncertainty") or []:
        lines.append(f"- {lim}")
    lines.append("")
    lines.append(f"> **Disclaimer:** {report.get('disclaimer', '')}")
    return "\n".join(lines)


def render_report_pdf_bytes(report: dict[str, Any]) -> bytes:
    """Generate a polished executive report PDF using fpdf/fpdf2-compatible calls."""
    import importlib

    FPDF = importlib.import_module("fpdf").FPDF
    title_text = _safe_ascii(report.get("report_title", "AI-Powered Equity Research Report"))
    ticker = _safe_ascii(str(report.get("ticker") or "N/A"))
    market = _safe_ascii(str(report.get("market") or "N/A"))
    period = _safe_ascii(str(report.get("analysis_period") or "1Y"))
    generated_raw = str(report.get("generated_at") or "")
    generated_short = generated_raw[:10] if len(generated_raw) >= 10 else generated_raw or "Today"
    currency = _safe_ascii(str(report.get("currency") or ("INR" if market in ("NSE", "BSE") else "USD")))

    class AIReportPDF(FPDF):
        def footer(self):
            self.set_y(-13)
            self.set_draw_color(203, 213, 225)
            self.line(self.l_margin, self.get_y(), self.w - self.r_margin, self.get_y())
            self.set_font("Helvetica", "", 8)
            self.set_text_color(100, 116, 139)
            self.set_x(self.l_margin)
            self.cell(0, 7, _safe_ascii(f"{ticker} ({market}) - AI Research Report  |  Page {self.page_no()}"), align="R")

    pdf = AIReportPDF()
    pdf.set_margins(14, 14, 14)
    pdf.set_auto_page_break(auto=True, margin=18)
    pdf.add_page()
    content_w = pdf.w - pdf.l_margin - pdf.r_margin

    # --- Top Executive Banner ---
    pdf.set_fill_color(15, 23, 42)  # slate-900
    pdf.rect(0, 0, pdf.w, 36, "F")
    pdf.set_fill_color(79, 70, 229)  # indigo-600 accent stripe
    pdf.rect(0, 36, pdf.w, 2.5, "F")

    pdf.set_xy(pdf.l_margin, 8)
    pdf.set_font("Helvetica", "B", 14.5)
    pdf.set_text_color(255, 255, 255)
    pdf.multi_cell(content_w, 7, _wrap_long_tokens(title_text))

    pdf.set_x(pdf.l_margin)
    pdf.set_font("Helvetica", "", 9)
    pdf.set_text_color(203, 213, 225)
    pdf.cell(content_w, 5.5, _safe_ascii(f"{report.get('yf_symbol') or ticker}   |   Multi-Agent Equity Research Report"), ln=True)

    # --- Metadata Strip ---
    pdf.set_y(44)
    meta_items = [
        ("Ticker", ticker),
        ("Market", market),
        ("Period", period),
        ("Currency", currency),
        ("Generated", generated_short),
    ]
    cell_w = content_w / len(meta_items)
    for label, val in meta_items:
        x = pdf.get_x()
        y = pdf.get_y()
        pdf.set_fill_color(241, 245, 249)
        pdf.set_draw_color(203, 213, 225)
        pdf.rect(x, y, cell_w - 2, 13, "FD")
        pdf.set_xy(x + 2, y + 1.5)
        pdf.set_font("Helvetica", "B", 7)
        pdf.set_text_color(100, 116, 139)
        pdf.cell(cell_w - 6, 4, _safe_ascii(label.upper()), ln=False)
        pdf.set_xy(x + 2, y + 6)
        pdf.set_font("Helvetica", "B", 9.5)
        pdf.set_text_color(15, 23, 42)
        pdf.cell(cell_w - 6, 5, _safe_ascii(val), ln=False)
        pdf.set_xy(x + cell_w, y)
    pdf.set_y(61)

    # --- Legend Pill Box ---
    pdf.set_fill_color(248, 250, 252)
    pdf.set_draw_color(226, 232, 240)
    pdf.rect(pdf.l_margin, pdf.get_y(), content_w, 8.5, "FD")
    pdf.set_xy(pdf.l_margin + 3, pdf.get_y() + 1.8)
    pdf.set_font("Helvetica", "", 7.8)
    pdf.set_text_color(71, 85, 105)
    pdf.cell(
        content_w - 6,
        5,
        _safe_ascii("[FACTUAL DATA] Retrieved records   |   [CALCULATED METRICS] Computed formulas   |   [AI-GENERATED INTERPRETATION] Synthesized commentary"),
        ln=True,
    )
    pdf.ln(5)

    def section_bar(title: str):
        if pdf.get_y() > 250:
            pdf.add_page()
        y = pdf.get_y()
        pdf.set_fill_color(224, 231, 255)  # indigo-100
        pdf.rect(pdf.l_margin, y, content_w, 8, "F")
        pdf.set_fill_color(79, 70, 229)  # indigo-600
        pdf.rect(pdf.l_margin, y, 2.2, 8, "F")
        pdf.set_xy(pdf.l_margin + 5, y + 1)
        pdf.set_font("Helvetica", "B", 10.5)
        pdf.set_text_color(30, 27, 75)
        pdf.cell(content_w - 6, 6, _safe_ascii(title), ln=True)
        pdf.ln(2.5)

    tag_colors = {
        "[FACTUAL DATA]": (30, 64, 175),
        "[CALCULATED METRICS]": (6, 95, 70),
        "[AI-GENERATED INTERPRETATION]": (67, 56, 202),
    }

    for sec in report.get("sections") or []:
        section_bar(sec.get("title", "Section"))
        for label, key in (
            ("[FACTUAL DATA]", "factual_data"),
            ("[CALCULATED METRICS]", "calculated_metrics"),
            ("[AI-GENERATED INTERPRETATION]", "ai_interpretations"),
        ):
            items = sec.get(key) or []
            if not items:
                continue
            if pdf.get_y() > 262:
                pdf.add_page()
            r, g, b = tag_colors[label]
            pdf.set_font("Helvetica", "B", 8.5)
            pdf.set_text_color(r, g, b)
            pdf.set_x(pdf.l_margin + 2)
            pdf.cell(content_w - 4, 5, label, ln=True)
            pdf.set_font("Helvetica", "", 9)
            pdf.set_text_color(30, 41, 59)
            for item in items:
                if pdf.get_y() > 266:
                    pdf.add_page()
                pdf.set_x(pdf.l_margin + 3)
                pdf.multi_cell(content_w - 5, 4.7, _wrap_long_tokens(_safe_ascii(f"- {item}")))
            pdf.ln(1.8)
        pdf.ln(2)

    # --- Supporting Sources ---
    sources = report.get("supporting_sources") or []
    if sources:
        section_bar("Supporting Source Links & Timestamps")
        for s in sources:
            if pdf.get_y() > 264:
                pdf.add_page()
            pdf.set_font("Helvetica", "B", 8.5)
            pdf.set_text_color(15, 23, 42)
            pdf.set_x(pdf.l_margin + 2)
            pdf.cell(content_w - 4, 4.6, _safe_ascii(f"[{s.get('agent', '')}]  {s.get('source_name', '')}"), ln=True)
            pdf.set_font("Helvetica", "", 7.8)
            pdf.set_text_color(71, 85, 105)
            pdf.set_x(pdf.l_margin + 4)
            pdf.multi_cell(content_w - 6, 4.2, _wrap_long_tokens(_safe_ascii(f"{s.get('url', '')}   |   {s.get('timestamp', '')}")))
            pdf.ln(1.2)
        pdf.ln(2)

    # --- Data Limitations ---
    lims = report.get("data_limitations_and_uncertainty") or []
    if lims:
        section_bar("Data Limitations & Uncertainty")
        pdf.set_font("Helvetica", "", 9)
        pdf.set_text_color(51, 65, 85)
        for lim in lims:
            if pdf.get_y() > 265:
                pdf.add_page()
            pdf.set_x(pdf.l_margin + 3)
            pdf.multi_cell(content_w - 5, 4.8, _wrap_long_tokens(_safe_ascii(f"- {lim}")))
        pdf.ln(2)

    try:
        raw_out = pdf.output()
    except TypeError:
        raw_out = pdf.output(dest="S")
    return raw_out.encode("latin-1", "replace") if isinstance(raw_out, str) else bytes(raw_out)