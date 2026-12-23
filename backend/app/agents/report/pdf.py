"""The report as a PDF, drawn with ReportLab (pure Python, nothing else to install)."""

from io import BytesIO
from xml.sax.saxutils import escape, quoteattr

from reportlab.graphics.charts.lineplots import LinePlot
from reportlab.graphics.shapes import Drawing, Line, String
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.agents.report.markdown import LABEL, cite
from app.schemas.report import PriceChart, ReportTable, ResearchReportDocument

INK, QUIET, RULE = colors.HexColor("#0f172a"), colors.HexColor("#64748b"), colors.HexColor("#cbd5e1")
KIND_COLOUR = {"fact": "#0369a1", "calculated": "#6d28d9", "interpretation": "#b45309"}
WIDTH = A4[0] - 36 * mm - 12  # the page frame has 6 points of padding on each side

# The built-in PDF fonts know Western characters only; these get a plain spelling.
REPLACE = {"\u2212": "-", "\u2265": ">=", "\u2264": "<=", "\u221a": "sqrt", "\u20b9": "INR ", "\u2192": "->",
           "\u2011": "-", "\u202f": " ", "\u2009": " "}

_base = getSampleStyleSheet()["Normal"]
BODY = ParagraphStyle("body", parent=_base, fontSize=9.5, leading=13.5, textColor=INK, spaceAfter=4)
SMALL = ParagraphStyle("small", parent=BODY, fontSize=8, leading=10.5, textColor=QUIET)
CELL = ParagraphStyle("cell", parent=BODY, fontSize=7.8, leading=9.8, spaceAfter=0, wordWrap="LTR", splitLongWords=1)
HEAD = ParagraphStyle("head", parent=CELL, fontName="Helvetica-Bold")
H1 = ParagraphStyle("h1", parent=BODY, fontName="Helvetica-Bold", fontSize=17, leading=21, spaceAfter=6)
H2 = ParagraphStyle("h2", parent=BODY, fontName="Helvetica-Bold", fontSize=13, leading=17, spaceBefore=12, spaceAfter=5, keepWithNext=1)
H3 = ParagraphStyle("h3", parent=BODY, fontName="Helvetica-Bold", spaceBefore=6, spaceAfter=3, keepWithNext=1)


def _text(value: str) -> str:
    for old, new in REPLACE.items():
        value = value.replace(old, new)
    return escape(value.encode("cp1252", "replace").decode("cp1252"))


def _label(kind: str) -> str:
    return f'<font size="7" color="{KIND_COLOUR[kind]}"><b>{LABEL[kind]}</b></font>'


def _table(table: ReportTable) -> list:
    if not table.rows:
        return []
    # Column widths follow the longest text, within limits, and fill the page width.
    longest = [max(len(table.columns[i]), *(min(len(r[i]), 60) for r in table.rows)) for i in range(len(table.columns))]
    shares = [max(n, 9) for n in longest]
    widths = [WIDTH * s / sum(shares) for s in shares]
    cells = [[Paragraph(_text(c), HEAD) for c in table.columns]]
    cells += [[Paragraph(_text(c), CELL) for c in row] for row in table.rows]
    grid = Table(cells, colWidths=widths, repeatRows=1)
    grid.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"), ("LINEBELOW", (0, 0), (-1, 0), 0.8, QUIET),
        ("LINEBELOW", (0, 1), (-1, -1), 0.3, RULE), ("TOPPADDING", (0, 0), (-1, -1), 2.5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 2.5), ("LEFTPADDING", (0, 0), (-1, -1), 3), ("RIGHTPADDING", (0, 0), (-1, -1), 3),
    ]))
    heading = Paragraph(f"{_text(table.title)} {_label(table.kind)}{cite(table.sources)}", H3)
    # Short tables stay on one page with their heading; long ones may break across pages.
    return [KeepTogether([heading, grid]) if len(table.rows) <= 14 else heading, *([] if len(table.rows) <= 14 else [grid]), Spacer(1, 6)]


def _chart(chart: PriceChart, currency: str | None) -> list:
    if len(chart.close) < 2:
        return []
    series = [("Close", chart.close, INK), ("50-day average", chart.sma50, colors.HexColor("#f59e0b")),
              ("200-day average", chart.sma200, colors.HexColor("#8b5cf6"))]
    series = [(name, [(i, v) for i, v in enumerate(values) if v is not None], colour) for name, values, colour in series]
    series = [s for s in series if len(s[1]) > 1]
    height = 165
    drawing = Drawing(WIDTH, height)
    plot = LinePlot()
    plot.x, plot.y, plot.width, plot.height = 42, 22, WIDTH - 52, height - 45
    plot.data = [points for _name, points, _colour in series]
    for i, (_name, _points, colour) in enumerate(series):
        plot.lines[i].strokeColor, plot.lines[i].strokeWidth = colour, 1.1
    last = len(chart.dates) - 1
    ticks = sorted({round(last * k / 4) for k in range(5)})
    plot.xValueAxis.valueSteps = ticks
    plot.xValueAxis.labelTextFormat = lambda i: chart.dates[int(i)].strftime("%d %b %y")
    for axis in (plot.xValueAxis, plot.yValueAxis):
        axis.labels.fontSize, axis.labels.fillColor, axis.strokeColor = 7, QUIET, RULE
    plot.yValueAxis.visibleGrid, plot.yValueAxis.gridStrokeColor = True, RULE
    plot.yValueAxis.labelTextFormat = "{:,.0f}".format if max(chart.close) >= 100 else "{:,.2f}".format
    drawing.add(plot)
    x = 42
    for name, _points, colour in series:
        drawing.add(Line(x, height - 9, x + 14, height - 9, strokeColor=colour, strokeWidth=1.5))
        drawing.add(String(x + 18, height - 12, name, fontSize=7.5, fillColor=QUIET))
        x += 105
    return [KeepTogether([Paragraph(f"Price and moving averages{f' ({currency})' if currency else ''}", H3), drawing])]


def render_pdf(report: ResearchReportDocument) -> bytes:
    q = report.quality
    story = [
        Paragraph(_text(report.title), H1),
        Paragraph(f"Period {report.period} &nbsp;|&nbsp; generated {report.generated_at:%Y-%m-%d %H:%M} UTC &nbsp;|&nbsp; "
                  f"{q.sections_complete} of {q.sections_required} sections complete &nbsp;|&nbsp; citation coverage {q.citation_coverage:.0%}", SMALL),
        Paragraph(_text(report.disclaimer), SMALL),
        Paragraph(f"{_label('fact')} taken from a source &nbsp; {_label('calculated')} computed from sourced data &nbsp; "
                  f"{_label('interpretation')} a judgement. Numbers in brackets refer to the sources at the end.", SMALL),
        Paragraph("Executive summary", H2), Paragraph(_text(report.summary.text), BODY), Paragraph(_text(report.summary.note), SMALL),
    ]
    for section in report.sections:
        story.append(Paragraph(section.title, H2))
        if section.status == "unavailable":
            story.append(Paragraph("Not available in this report. " + (_text(section.claims[0].text) if section.claims else ""), BODY))
            continue
        story += [Paragraph(f"{_label(c.kind)} {_text(c.text)}{cite(c.sources)}", BODY) for c in section.claims]
        if section.key == "technical" and report.chart:
            story += _chart(report.chart, report.currency)
        for table in section.tables:
            story += _table(table)
    story.append(Paragraph("Data limitations and uncertainty", H2))
    story += [Paragraph(f"&bull; In this run: {_text(g)}", BODY) for g in report.gaps]
    story += [Paragraph(f"&bull; {_text(t)}", BODY) for t in report.limitations]
    story.append(Paragraph("Sources", H2))
    for s in report.sources:
        title = f'<link href={quoteattr(s.url)} color="#4338ca">{_text(s.title)}</link>' if s.url else _text(s.title)
        published = f", published {s.published_at:%Y-%m-%d}" if s.published_at else ""
        story.append(Paragraph(f"[{s.id}] {title}{published}, retrieved {s.retrieved_at:%Y-%m-%d %H:%M} UTC", SMALL))

    def footer(canvas, document):
        canvas.saveState()
        canvas.setFont("Helvetica", 7.5)
        canvas.setFillColor(QUIET)
        canvas.drawString(18 * mm, 10 * mm, f"{report.ticker} ({report.market}) - research and education only, not investment advice")
        canvas.drawRightString(A4[0] - 18 * mm, 10 * mm, f"Page {document.page}")
        canvas.restoreState()

    buffer = BytesIO()
    SimpleDocTemplate(buffer, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm, bottomMargin=18 * mm,
                      title=report.title, author="Stock Research Analyst").build(story, onFirstPage=footer, onLaterPages=footer)
    return buffer.getvalue()
