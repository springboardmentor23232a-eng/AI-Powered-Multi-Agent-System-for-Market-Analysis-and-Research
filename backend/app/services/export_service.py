"""PDF and Markdown Research Report Export Service (Feature 8)."""

from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path
import re
from typing import Any, Dict, List, Optional
from xml.sax.saxutils import escape

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import Image, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

EXPORT_DIR = Path(__file__).resolve().parents[2] / "generated_reports"


def _safe_filename(raw: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]", "_", raw).strip("_") or "report"


def _ensure_export_dir() -> Path:
    EXPORT_DIR.mkdir(parents=True, exist_ok=True)
    return EXPORT_DIR


def _render_technical_chart_png(chart_series: List[Dict[str, Any]], ticker: str) -> Optional[BytesIO]:
    """Render Price + SMA20 + Bollinger Bands PNG into memory for PDF embedding."""
    if not chart_series or len(chart_series) < 5:
        return None
    try:
        dates = [pt.get("date", "") for pt in chart_series]
        closes = [pt.get("close") for pt in chart_series]
        sma20 = [pt.get("sma_20") for pt in chart_series]
        bb_up = [pt.get("bb_upper") for pt in chart_series]
        bb_low = [pt.get("bb_lower") for pt in chart_series]

        fig, ax = plt.subplots(figsize=(7.0, 2.7), dpi=140)
        x = list(range(len(dates)))
        ax.plot(x, closes, label="Close", color="#059669", linewidth=1.6)
        if any(v is not None for v in sma20):
            ax.plot(x, sma20, label="SMA 20", color="#0284c7", linewidth=1.1, linestyle="--")
        if any(v is not None for v in bb_up) and any(v is not None for v in bb_low):
            ax.plot(x, bb_up, label="BB Upper", color="#94a3b8", linewidth=0.9, linestyle=":")
            ax.plot(x, bb_low, label="BB Lower", color="#94a3b8", linewidth=0.9, linestyle=":")

        step = max(1, len(dates) // 6)
        tick_idx = list(range(0, len(dates), step))
        ax.set_xticks(tick_idx)
        ax.set_xticklabels([dates[i] for i in tick_idx], fontsize=7, rotation=15)
        ax.tick_params(axis="y", labelsize=7)
        ax.set_title(f"{ticker} Price, SMA 20 & Bollinger Bands", fontsize=9, fontweight="bold")
        ax.grid(True, alpha=0.25)
        ax.legend(loc="upper left", fontsize=7, frameon=False)
        fig.tight_layout()

        buf = BytesIO()
        fig.savefig(buf, format="png")
        plt.close(fig)
        buf.seek(0)
        return buf
    except Exception:
        return None


def export_markdown_file(task_id: str, ticker: str, markdown_text: str) -> str:
    """Persist a clean Markdown report file safely and return its absolute path."""
    export_dir = _ensure_export_dir()
    filename = f"{_safe_filename(ticker)}_{_safe_filename(task_id)}.md"
    path = export_dir / filename
    path.write_text(markdown_text, encoding="utf-8")
    return str(path)


def export_pdf_file(
    task_id: str,
    ticker: str,
    structured_report: Dict[str, Any],
    markdown_fallback: str = "",
) -> str:
    """Generate a formatted multi-page PDF research report using ReportLab."""
    export_dir = _ensure_export_dir()
    filename = f"{_safe_filename(ticker)}_{_safe_filename(task_id)}.pdf"
    pdf_path = export_dir / filename

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "ReportTitle",
        parent=styles["Title"],
        fontSize=17,
        textColor=colors.HexColor("#0f172a"),
        spaceAfter=6,
    )
    h2_style = ParagraphStyle(
        "SectionH2",
        parent=styles["Heading2"],
        fontSize=12,
        textColor=colors.HexColor("#065f46"),
        spaceBefore=10,
        spaceAfter=4,
    )
    body_style = ParagraphStyle(
        "BodyTextCustom",
        parent=styles["BodyText"],
        fontSize=9.2,
        leading=13,
        textColor=colors.HexColor("#1e293b"),
    )
    small_style = ParagraphStyle(
        "SmallNote",
        parent=styles["BodyText"],
        fontSize=8.0,
        leading=11,
        textColor=colors.HexColor("#475569"),
    )

    generated_at = structured_report.get("generated_at") or datetime.now(timezone.utc).isoformat()
    company_name = structured_report.get("company_name") or ticker
    overview = structured_report.get("company_overview") or {}
    fund = structured_report.get("fundamental_analysis") or {}
    tech = structured_report.get("technical_analysis") or {}
    news = structured_report.get("news_sentiment") or {}
    risk = structured_report.get("risk_assessment") or {}
    conflicts = structured_report.get("conflicting_findings") or []
    limitations = structured_report.get("limitations") or []
    sources = structured_report.get("sources") or []

    def _draw_footer(canvas, doc_obj):
        canvas.saveState()
        canvas.setFont("Helvetica", 8)
        canvas.setFillColor(colors.HexColor("#64748b"))
        canvas.drawString(
            doc_obj.leftMargin,
            0.45 * inch,
            f"AI Multi-Agent Stock Research | {ticker} | Generated: {generated_at[:19]} UTC",
        )
        canvas.drawRightString(
            A4[0] - doc_obj.rightMargin,
            0.45 * inch,
            f"Page {doc_obj.page}",
        )
        canvas.restoreState()

    story: List[Any] = []
    story.append(Paragraph(escape(f"Equity Research Report: {company_name} ({ticker})"), title_style))
    story.append(
        Paragraph(
            escape(
                f"Task ID: {task_id} | Exchange: {overview.get('exchange', 'N/A')} | "
                f"Status: {structured_report.get('status', 'Completed')} | Generated: {generated_at[:19]} UTC"
            ),
            small_style,
        )
    )
    story.append(Spacer(1, 8))

    # 1. Executive Summary
    story.append(Paragraph("1. Executive Summary", h2_style))
    story.append(Paragraph(escape(structured_report.get("executive_summary") or markdown_fallback[:400]), body_style))

    # 2. Company Overview
    story.append(Paragraph("2. Company Overview", h2_style))
    ov_rows = [
        ["Field", "Detail", "Classification"],
        ["Company / Ticker", f"{company_name} ({ticker})", "Factual Data"],
        ["Exchange / Sector", f"{overview.get('exchange', 'N/A')} / {overview.get('sector', 'N/A')}", "Factual Data"],
        ["Industry", str(overview.get("industry", "N/A")), "Factual Data"],
        ["Market Cap", str(overview.get("market_cap_formatted", "N/A")), "Factual Data"],
    ]
    ov_table = Table(ov_rows, colWidths=[1.6 * inch, 3.6 * inch, 1.3 * inch])
    ov_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0f172a")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cbd5e1")),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
            ]
        )
    )
    story.append(ov_table)
    story.append(Spacer(1, 4))
    story.append(Paragraph(escape(str(overview.get("operations_and_products_summary", ""))), small_style))

    # 3. Fundamental Analysis
    story.append(Paragraph("3. Fundamental Analysis", h2_style))
    story.append(
        Paragraph(
            escape(
                f"Health Rating: {fund.get('health_rating', 'N/A')} | Reporting Period: {fund.get('reporting_period', 'N/A')}"
            ),
            body_style,
        )
    )
    metrics_rows = fund.get("metrics_table") or []
    if metrics_rows:
        f_table_data = [["Metric", "Value", "Classification"]] + [
            [str(r["metric"]), str(r["value"]), str(r["classification"])] for r in metrics_rows
        ]
        f_table = Table(f_table_data, colWidths=[2.3 * inch, 2.2 * inch, 2.0 * inch])
        f_table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#065f46")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                    ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cbd5e1")),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
                ]
            )
        )
        story.append(Spacer(1, 4))
        story.append(f_table)

    # 4. Technical Analysis + Embedded Chart
    story.append(Paragraph("4. Technical Analysis", h2_style))
    ind = tech.get("indicators") or {}
    story.append(
        Paragraph(
            escape(
                f"Trend: {tech.get('trend', 'N/A')} | Latest Price: {tech.get('latest_price', 'N/A')} | "
                f"SMA20: {ind.get('sma_20', 'N/A')} | SMA50: {ind.get('sma_50', 'N/A')} | "
                f"RSI(14): {ind.get('rsi_14', 'N/A')} | MACD: {ind.get('macd', 'N/A')} | "
                f"Bollinger: [{ind.get('bb_lower', 'N/A')}, {ind.get('bb_upper', 'N/A')}]"
            ),
            body_style,
        )
    )
    chart_png = _render_technical_chart_png(tech.get("chart_series") or [], ticker)
    if chart_png is not None:
        story.append(Spacer(1, 4))
        story.append(Image(chart_png, width=6.4 * inch, height=2.45 * inch))

    # 5. News & Sentiment
    story.append(Paragraph("5. News & Sentiment Analysis", h2_style))
    story.append(
        Paragraph(
            escape(
                f"Overall Sentiment: {news.get('overall_sentiment', 'N/A')} | "
                f"Articles: {news.get('article_count', 0)} | "
                f"Avg Score: {news.get('average_sentiment_score', 'N/A')}"
            ),
            body_style,
        )
    )
    for art in (news.get("articles") or [])[:5]:
        story.append(
            Paragraph(
                escape(
                    f"• [{art.get('sentiment_label', 'Neutral')}] {art.get('title', '')} "
                    f"({art.get('publisher', 'Source')}, {art.get('published_at', '')})"
                ),
                small_style,
            )
        )

    # 6. Risk Assessment
    story.append(Paragraph("6. Risk Assessment", h2_style))
    story.append(
        Paragraph(
            escape(
                f"Risk Level: {risk.get('risk_level', 'N/A')} ({risk.get('risk_score', 'N/A')}/100) | "
                f"Volatility: {risk.get('historical_volatility_pct', 'N/A')}% | "
                f"Max Drawdown: -{risk.get('max_drawdown_pct', 'N/A')}%"
            ),
            body_style,
        )
    )
    for rf in (risk.get("identified_risks") or [])[:5]:
        story.append(Paragraph(escape(f"• [{rf.get('severity')}] {rf.get('title')}: {rf.get('detail')}"), small_style))

    # 7. Conflicting Findings
    story.append(Paragraph("7. Conflicting Findings", h2_style))
    if conflicts:
        for cf in conflicts:
            story.append(Paragraph(escape(f"• {cf.get('agents')}: {cf.get('conflict')} — {cf.get('detail')}"), small_style))
    else:
        story.append(Paragraph("No major cross-agent conflicts detected.", small_style))

    # 8. Data Limitations & Overall Insights
    story.append(Paragraph("8. Data Limitations & Overall Insights", h2_style))
    for lim in limitations[:6]:
        story.append(Paragraph(escape(f"• {lim}"), small_style))
    story.append(Spacer(1, 4))
    story.append(Paragraph(escape(structured_report.get("overall_insights") or ""), body_style))

    # 9. References & Timestamps
    story.append(Paragraph("9. Supporting Sources & Timestamps", h2_style))
    for src in sources[:10]:
        story.append(
            Paragraph(
                escape(f"• {src.get('source_name')} ({src.get('agent')}) — {src.get('url')} [Retrieved: {src.get('retrieved_at')}]"),
                small_style,
            )
        )

    doc = SimpleDocTemplate(
        str(pdf_path),
        pagesize=A4,
        leftMargin=0.6 * inch,
        rightMargin=0.6 * inch,
        topMargin=0.6 * inch,
        bottomMargin=0.75 * inch,
    )
    doc.build(story, onFirstPage=_draw_footer, onLaterPages=_draw_footer)
    return str(pdf_path)
