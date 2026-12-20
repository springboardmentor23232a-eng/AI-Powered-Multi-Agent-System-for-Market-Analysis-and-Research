import io
from typing import Any, Dict, List
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import (
    HRFlowable,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

EMERALD = colors.HexColor("#0A624C")
EMERALD_SOFT = colors.HexColor("#ECFDF5")
SLATE_DARK = colors.HexColor("#0F172A")
SLATE_MID = colors.HexColor("#475569")
ALABASTER = colors.HexColor("#FAF9F5")
BORDER = colors.HexColor("#E4E1D8")
AMBER_BG = colors.HexColor("#FFFBEB")
AMBER_TEXT = colors.HexColor("#92400E")
SKY_BG = colors.HexColor("#F0F9FF")
SKY_TEXT = colors.HexColor("#0369A1")
ROSE_BG = colors.HexColor("#FFF1F2")
ROSE_TEXT = colors.HexColor("#9F1239")


def _safe(val: Any) -> str:
    if val is None or val == "":
        return "N/A"
    return escape(str(val))


def _fmt_num(val: Any, suffix: str = "") -> str:
    if val is None or val == "" or val == "N/A":
        return "N/A"
    if isinstance(val, float):
        return f"{val:,.2f}{suffix}"
    if isinstance(val, int):
        return f"{val:,}{suffix}"
    return f"{val}{suffix}"


def _build_kv_table(rows: List[List[str]], col_widths=None) -> Table:
    tbl = Table(rows, colWidths=col_widths or [2.1 * inch, 4.9 * inch])
    tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), EMERALD),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, 0), 8.5),
                ("FONTNAME", (0, 1), (0, -1), "Helvetica-Bold"),
                ("FONTNAME", (1, 1), (-1, -1), "Helvetica"),
                ("FONTSIZE", (0, 1), (-1, -1), 8),
                ("TEXTCOLOR", (0, 1), (-1, -1), SLATE_DARK),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, ALABASTER]),
                ("GRID", (0, 0), (-1, -1), 0.4, BORDER),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ("LEFTPADDING", (0, 0), (-1, -1), 7),
                ("RIGHTPADDING", (0, 0), (-1, -1), 7),
            ]
        )
    )
    return tbl


def render_pdf_report(task: Any, content: Dict[str, Any]) -> bytes:
    """
    Generate a structured, downloadable PDF equity research report that explicitly
    distinguishes FACTUAL DATA, CALCULATED METRICS, and AI-GENERATED INTERPRETATIONS.
    """
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=0.6 * inch,
        rightMargin=0.6 * inch,
        topMargin=0.55 * inch,
        bottomMargin=0.55 * inch,
        title=f"{task.ticker} ({task.market}) Multi-Agent Equity Research Report",
    )

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "ReportTitle",
        parent=styles["Heading1"],
        fontName="Helvetica-Bold",
        fontSize=17,
        leading=21,
        textColor=colors.white,
    )
    subtitle_style = ParagraphStyle(
        "ReportSub",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=9,
        leading=12,
        textColor=colors.HexColor("#D1FAE5"),
    )
    h2_style = ParagraphStyle(
        "SectionH2",
        parent=styles["Heading2"],
        fontName="Helvetica-Bold",
        fontSize=11.5,
        leading=14,
        textColor=EMERALD,
        spaceBefore=12,
        spaceAfter=4,
    )
    tag_fact = ParagraphStyle("TagFact", fontName="Helvetica-Bold", fontSize=7, textColor=SKY_TEXT)
    tag_calc = ParagraphStyle("TagCalc", fontName="Helvetica-Bold", fontSize=7, textColor=EMERALD)
    tag_ai = ParagraphStyle("TagAI", fontName="Helvetica-Bold", fontSize=7, textColor=AMBER_TEXT)
    body_style = ParagraphStyle(
        "BodyTextCustom",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=8.5,
        leading=12.5,
        textColor=SLATE_DARK,
        spaceAfter=4,
    )
    small_style = ParagraphStyle(
        "SmallCustom",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=7.5,
        leading=10.5,
        textColor=SLATE_MID,
    )

    meta = content.get("meta") or {}
    metrics = content.get("market_metrics") or {}
    fund = content.get("fundamental_analysis") or {}
    tech = content.get("technical_analysis") or {}
    news = content.get("news_sentiment") or {}
    risk = content.get("risk_assessment") or {}
    conflicts = content.get("conflicting_findings") or risk.get("conflicting_findings") or []
    dq = content.get("data_quality") or {}
    sources = content.get("sources") or []
    limitations = content.get("limitations") or []
    epistemic = content.get("epistemic_classification") or {}

    rev = fund.get("revenue_and_earnings") or {}
    prof = fund.get("profitability") or {}
    stab = fund.get("debt_and_stability") or {}
    ratios = fund.get("financial_ratios") or {}
    trend = tech.get("trend_summary") or {}
    ind = tech.get("latest_indicators") or {}
    vol = tech.get("volatility") or {}
    risk_metrics = risk.get("risk_metrics") or {}
    currency = metrics.get("currency") or ""

    story: List[Any] = []

    # Header Banner
    banner = Table(
        [
            [
                Paragraph(
                    f"QUANTAGENT  |  {_safe(meta.get('company_name', task.company_name))} ({_safe(task.ticker)})",
                    title_style,
                )
            ],
            [
                Paragraph(
                    f"Exchange: {_safe(task.market)}  •  Horizon: {_safe(task.analysis_period)}  •  "
                    f"Pipeline: {_safe(meta.get('pipeline_version', 'LangGraph-Supervisor-Full-Suite'))}  •  "
                    f"Generated: {_safe(meta.get('generated_at', ''))}",
                    subtitle_style,
                )
            ],
        ],
        colWidths=[7.0 * inch],
    )
    banner.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), EMERALD),
                ("TOPPADDING", (0, 0), (-1, 0), 12),
                ("BOTTOMPADDING", (0, 1), (-1, 1), 11),
                ("LEFTPADDING", (0, 0), (-1, -1), 14),
                ("RIGHTPADDING", (0, 0), (-1, -1), 14),
            ]
        )
    )
    story.append(banner)
    story.append(Spacer(1, 8))

    # Epistemic Legend Banner
    legend = Table(
        [
            [
                Paragraph("FACTUAL DATA<br/><font size=6.5 color='#475569'>Retrieved directly from exchange/filings/news</font>", tag_fact),
                Paragraph("CALCULATED METRIC<br/><font size=6.5 color='#475569'>Computed by deterministic formulas</font>", tag_calc),
                Paragraph("AI INTERPRETATION<br/><font size=6.5 color='#475569'>Synthesized multi-agent judgment</font>", tag_ai),
            ]
        ],
        colWidths=[2.33 * inch, 2.34 * inch, 2.33 * inch],
    )
    legend.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (0, 0), SKY_BG),
                ("BACKGROUND", (1, 0), (1, 0), EMERALD_SOFT),
                ("BACKGROUND", (2, 0), (2, 0), AMBER_BG),
                ("GRID", (0, 0), (-1, -1), 0.5, BORDER),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                ("LEFTPADDING", (0, 0), (-1, -1), 8),
            ]
        )
    )
    story.append(legend)

    # 1. Executive Summary (AI Interpretation)
    story.append(Paragraph("1. Executive Summary  [AI INTERPRETATION]", h2_style))
    story.append(Paragraph(_safe(content.get("executive_summary", "N/A")), body_style))

    # 2. Company Overview (Factual Data)
    story.append(Paragraph("2. Company Overview & Market Snapshot  [FACTUAL DATA]", h2_style))
    story.append(Paragraph(_safe(content.get("company_overview", "Company overview unavailable.")), body_style))
    story.append(
        _build_kv_table(
            [
                ["Metric", "Value & Classification"],
                ["Current Market Price [FACTUAL]", f"{currency} {_fmt_num(metrics.get('current_price'))}"],
                ["Period Change % [CALCULATED]", _fmt_num(metrics.get("period_change_pct"), "%")],
                ["Market Cap [FACTUAL]", f"{currency} {_fmt_num(metrics.get('market_cap'))}"],
                ["52-Week Range [FACTUAL]", f"{currency} {_fmt_num(metrics.get('fifty_two_week_low'))} - {_fmt_num(metrics.get('fifty_two_week_high'))}"],
                ["Sector / Industry [FACTUAL]", f"{_safe(metrics.get('sector'))} / {_safe(metrics.get('industry'))}"],
                ["Beta [CALCULATED]", _fmt_num(metrics.get("beta"))],
            ]
        )
    )

    # 3. Fundamental Analysis
    story.append(Paragraph("3. Fundamental Analysis  [FACTUAL + CALCULATED + AI INTERPRETATION]", h2_style))
    story.append(Paragraph(f"<b>AI Interpretation:</b> {_safe(fund.get('explanation', 'Unavailable'))}", body_style))
    story.append(
        _build_kv_table(
            [
                ["Financial Field", "Value"],
                ["Latest Revenue [FACTUAL]", _fmt_num(rev.get("latest_revenue"))],
                ["Revenue YoY Growth [CALCULATED]", _fmt_num(rev.get("revenue_yoy_growth_pct"), "%")],
                ["Latest Net Income [FACTUAL]", _fmt_num(rev.get("latest_net_income"))],
                ["Earnings YoY Growth [CALCULATED]", _fmt_num(rev.get("earnings_yoy_growth_pct"), "%")],
                ["Gross / Operating / Net Margin [CALCULATED]", f"{_fmt_num(prof.get('gross_margin_pct'), '%')} / {_fmt_num(prof.get('operating_margin_pct'), '%')} / {_fmt_num(prof.get('net_margin_pct'), '%')}"],
                ["P/E | P/B | ROE [CALCULATED]", f"{_fmt_num((ratios.get('pe_ratio') or {}).get('value'))}x | {_fmt_num((ratios.get('pb_ratio') or {}).get('value'))}x | {_fmt_num((ratios.get('roe_pct') or {}).get('value'), '%')}"],
                ["Debt-to-Equity | Current Ratio [CALCULATED]", f"{_fmt_num(stab.get('debt_to_equity'))}x | {_fmt_num(stab.get('current_ratio'))}x"],
                ["Free Cash Flow [CALCULATED]", _fmt_num(stab.get("free_cash_flow"))],
            ]
        )
    )

    # 4. Technical Analysis
    story.append(Paragraph("4. Technical Analysis  [CALCULATED METRICS + AI INTERPRETATION]", h2_style))
    story.append(Paragraph(f"<b>AI Interpretation:</b> {_safe(tech.get('explanation', 'Unavailable'))}", body_style))
    story.append(
        _build_kv_table(
            [
                ["Indicator / Posture", "Value"],
                ["Overall Trend Signal [AI INTERPRETATION]", _safe(trend.get("overall_signal"))],
                ["SMA (20 / 50 / 200) [CALCULATED]", f"{_fmt_num(ind.get('sma_20'))} / {_fmt_num(ind.get('sma_50'))} / {_fmt_num(ind.get('sma_200'))}"],
                ["EMA (12 / 26 / 50) [CALCULATED]", f"{_fmt_num(ind.get('ema_12'))} / {_fmt_num(ind.get('ema_26'))} / {_fmt_num(ind.get('ema_50'))}"],
                ["RSI (14) [CALCULATED]", _fmt_num(ind.get("rsi_14"))],
                ["MACD / Signal / Hist [CALCULATED]", f"{_fmt_num(ind.get('macd'))} / {_fmt_num(ind.get('macd_signal'))} / {_fmt_num(ind.get('macd_histogram'))}"],
                ["Annualized Volatility [CALCULATED]", f"{_fmt_num(vol.get('annualized_volatility_pct'), '%')} ({_safe(vol.get('volatility_regime'))})"],
            ]
        )
    )

    # 5. News & Sentiment Summary
    story.append(Paragraph("5. News & Sentiment Summary  [FACTUAL HEADLINES + AI SENTIMENT]", h2_style))
    story.append(Paragraph(f"<b>AI Interpretation:</b> {_safe(news.get('explanation', 'Unavailable'))}", body_style))
    articles = (news.get("articles") or [])[:8]
    if articles:
        art_rows = [["Sentiment", "Headline & Publisher [FACTUAL]", "Published"]]
        for a in articles:
            art_rows.append([
                _safe(a.get("sentiment", "Neutral")),
                Paragraph(f"<b>{_safe(a.get('title'))}</b><br/><font size=6.5 color='#475569'>{_safe(a.get('publisher'))} | {_safe(a.get('source_url') or 'No link')}</font>", small_style),
                _safe(str(a.get("published_at") or "N/A")[:10]),
            ])
        art_tbl = Table(art_rows, colWidths=[0.95 * inch, 4.95 * inch, 1.1 * inch])
        art_tbl.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), EMERALD),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("FONTSIZE", (0, 0), (-1, 0), 8),
                    ("FONTSIZE", (0, 1), (-1, -1), 7.5),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, ALABASTER]),
                    ("GRID", (0, 0), (-1, -1), 0.4, BORDER),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("TOPPADDING", (0, 0), (-1, -1), 4),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                ]
            )
        )
        story.append(art_tbl)

    # 6. Risk Assessment & Scenarios
    story.append(Paragraph("6. Risk Assessment & Alternative Scenarios  [CALCULATED + AI INTERPRETATION]", h2_style))
    story.append(Paragraph(f"<b>Overall Risk Rating:</b> {_safe(risk.get('overall_risk_level') or risk.get('overall_risk_rating'))} — {_safe(risk.get('explanation', 'Unavailable'))}", body_style))
    story.append(
        _build_kv_table(
            [
                ["Risk Metric [CALCULATED]", "Value"],
                ["Annualized Volatility", _fmt_num(risk_metrics.get("annualized_volatility_pct"), "%")],
                ["Maximum Drawdown", _fmt_num(risk_metrics.get("max_drawdown_pct"), "%")],
                ["Daily VaR (95%)", _fmt_num(risk_metrics.get("daily_var_95_pct"), "%")],
                ["Annualized Sharpe Proxy", _fmt_num(risk_metrics.get("annualized_sharpe_proxy"))],
            ]
        )
    )
    scenarios = risk.get("alternative_scenarios") or []
    if scenarios:
        story.append(Spacer(1, 5))
        sc_rows = [["Scenario [AI INTERPRETATION]", "Assumption", "Implication"]]
        for sc in scenarios:
            sc_rows.append([
                _safe(sc.get("scenario")),
                Paragraph(_safe(sc.get("assumption")), small_style),
                Paragraph(_safe(sc.get("implication")), small_style),
            ])
        sc_tbl = Table(sc_rows, colWidths=[1.35 * inch, 2.8 * inch, 2.85 * inch])
        sc_tbl.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), SLATE_DARK),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("FONTSIZE", (0, 0), (-1, 0), 8),
                    ("FONTSIZE", (0, 1), (-1, -1), 7.5),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, ALABASTER]),
                    ("GRID", (0, 0), (-1, -1), 0.4, BORDER),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("TOPPADDING", (0, 0), (-1, -1), 4),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                ]
            )
        )
        story.append(sc_tbl)

    # 7. Conflicting Findings
    story.append(Paragraph("7. Conflicting Findings Across Agents  [AI INTERPRETATION]", h2_style))
    if conflicts:
        for c in conflicts:
            if isinstance(c, dict):
                txt = f"<b>{_safe(c.get('title'))} ({_safe(c.get('severity'))}):</b> {_safe(c.get('description'))}"
            else:
                txt = _safe(c)
            box = Table([[Paragraph(txt, small_style)]], colWidths=[7.0 * inch])
            box.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), ROSE_BG), ("BOX", (0, 0), (-1, -1), 0.5, ROSE_TEXT), ("LEFTPADDING", (0, 0), (-1, -1), 8), ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5)]))
            story.append(box)
            story.append(Spacer(1, 3))
    else:
        story.append(Paragraph("No material conflicting findings detected across active agents.", body_style))

    # 8. Sources & Data Provenance
    story.append(Paragraph("8. Supporting Sources & Timestamps  [FACTUAL DATA PROVENANCE]", h2_style))
    story.append(Paragraph(f"OHLCV Data Quality: <b>{_safe(dq.get('quality_status'))}</b> ({dq.get('valid_rows', 0)} / {dq.get('total_raw_rows', 0)} validated bars).", small_style))
    if sources:
        src_rows = [["Type", "Source & URL", "Retrieved / Published"]]
        for s in sources[:12]:
            src_rows.append([
                _safe(s.get("source_type")),
                Paragraph(f"<b>{_safe(s.get('title'))}</b><br/><font size=6.2 color='#475569'>{_safe(s.get('source_url') or 'N/A')}</font>", small_style),
                _safe(str(s.get("published_at") or s.get("retrieved_at") or "N/A")[:19]),
            ])
        src_tbl = Table(src_rows, colWidths=[1.2 * inch, 4.35 * inch, 1.45 * inch])
        src_tbl.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), EMERALD),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("FONTSIZE", (0, 0), (-1, 0), 7.5),
                    ("FONTSIZE", (0, 1), (-1, -1), 7),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, ALABASTER]),
                    ("GRID", (0, 0), (-1, -1), 0.35, BORDER),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("TOPPADDING", (0, 0), (-1, -1), 3.5),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 3.5),
                ]
            )
        )
        story.append(src_tbl)

    # 9. Epistemic Summary
    if epistemic:
        story.append(Paragraph("9. Epistemic Transparency Summary", h2_style))
        for label, key in [
            ("Factual Data Items", "factual_data"),
            ("Calculated Metric Items", "calculated_metrics"),
            ("AI-Generated Interpretations", "ai_interpretations"),
        ]:
            items = epistemic.get(key) or []
            if items:
                story.append(Paragraph(f"<b>{label}:</b> {_safe('; '.join(str(x) for x in items[:6]))}", small_style))

    # 10. Limitations & Uncertainty
    story.append(Paragraph("10. Data Limitations, Uncertainty & Disclaimer", h2_style))
    for lim in limitations[:12]:
        story.append(Paragraph(f"• {_safe(lim)}", small_style))
    story.append(Spacer(1, 6))
    story.append(HRFlowable(width="100%", thickness=0.5, color=BORDER))
    story.append(Spacer(1, 4))
    story.append(
        Paragraph(
            "Disclaimer: This report is generated by an automated multi-agent research pipeline for informational "
            "and educational purposes only. It does not constitute personalized investment advice.",
            small_style,
        )
    )

    doc.build(story)
    return buffer.getvalue()

