"""PDF version of a Supervisor research report.

Built only from the stored run (the validated report sections plus the task and trace data), so the PDF always matches what the app shows.
"""
from io import BytesIO
from xml.sax.saxutils import escape

from reportlab.graphics.shapes import Drawing, Line, Polygon, Rect, String
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import KeepTogether, ListFlowable, ListItem, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from .charts import at_a_glance, figures_for

INK, MUTE, BLUE = colors.HexColor("#0C1030"), colors.HexColor("#5B6180"), colors.HexColor("#2430D6")
STATUS_COLOR = {"done": "#2E9E6B", "done_with_warnings": "#E08A00", "unavailable": "#C0392B", "skipped": "#5B6180", "pending": "#5B6180"}

# The built-in PDF fonts only cover Western European characters, so anything else is swapped for a plain equivalent instead of printing as a box.
_SWAP = {"→": "->", "←": "<-", "≥": ">=", "≤": "<=", "≈": "~", "−": "-", "…": "...", "•": "-", "✓": "yes", "✗": "no", "\u00a0": " ", "\u2009": " ", "\u202f": " "}


def clean(text) -> str:
    s = str(text if text is not None else "")
    for a, b in _SWAP.items():
        s = s.replace(a, b)
    return s.encode("cp1252", "replace").decode("cp1252")


def para(text, style) -> Paragraph:
    return Paragraph(escape(clean(text)), style)


def _styles():
    ss = getSampleStyleSheet()
    return {
        "title": ParagraphStyle("t", parent=ss["Title"], fontName="Helvetica-Bold", fontSize=20, leading=25, alignment=TA_LEFT, textColor=INK, spaceAfter=4),
        "meta": ParagraphStyle("m", parent=ss["Normal"], fontSize=9, leading=12, textColor=MUTE, spaceAfter=10),
        "h": ParagraphStyle("h", parent=ss["Heading2"], fontName="Helvetica-Bold", fontSize=13, leading=17, textColor=INK, spaceBefore=14, spaceAfter=5),
        "body": ParagraphStyle("b", parent=ss["Normal"], fontName="Times-Roman", fontSize=11, leading=15.5, textColor=INK, spaceAfter=3),
        "small": ParagraphStyle("s", parent=ss["Normal"], fontSize=8.5, leading=11.5, textColor=MUTE),
        "cell": ParagraphStyle("c", parent=ss["Normal"], fontSize=8.5, leading=11, textColor=INK),
    }


# Same layout as frontend/src/components/WorkflowGraph.jsx (800 x 275 units, y downwards).
_NODES = {"understand_request": (20, 20), "plan_steps": (220, 20), "select_task": (420, 20), "check_conflicts": (620, 20),
          "run_agent": (420, 110), "validate_output": (420, 200), "write_report": (620, 110)}
_W, _H, _VB_W, _VB_H = 160, 46, 800, 275


def workflow_drawing(result: dict, width: float) -> Drawing:
    k = width / _VB_W
    d = Drawing(width, _VB_H * k)
    X = lambda x: x * k  # noqa: E731
    Y = lambda y: (_VB_H - y) * k  # noqa: E731

    visits = {}
    for e in result.get("log", []):
        visits[e["node"]] = visits.get(e["node"], 0) + 1
    tasks = result.get("tasks", {})
    runs = sum(t.get("attempts", 0) for t in tasks.values())
    retries = sum(max(0, t.get("attempts", 0) - 1) for t in tasks.values())
    count = {"understand_request": 1, "plan_steps": 1, "select_task": len(tasks) + 1, "run_agent": runs, "validate_output": runs, "check_conflicts": 1, "write_report": 1}

    def arrow(x, y, dx, dy):  # small filled head at (x, y) pointing along (dx, dy)
        px, py = -dy, dx
        d.add(Polygon([X(x), Y(y), X(x - 8 * dx + 3.5 * px), Y(y - 8 * dy + 3.5 * py), X(x - 8 * dx - 3.5 * px), Y(y - 8 * dy - 3.5 * py)], fillColor=INK, strokeColor=INK, strokeWidth=0.3))

    def seg(pts, dashed=False):
        for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
            d.add(Line(X(x1), Y(y1), X(x2), Y(y2), strokeColor=INK, strokeWidth=1.1, strokeDashArray=[4, 3] if dashed else None))

    def label(x, y, t, anchor="middle"):
        d.add(String(X(x), Y(y), t, fontName="Helvetica", fontSize=7.5, fillColor=MUTE, textAnchor=anchor))

    # straight arrows
    for pts, dx, dy in (([(180, 43), (220, 43)], 1, 0), ([(380, 43), (420, 43)], 1, 0), ([(580, 43), (620, 43)], 1, 0), ([(500, 66), (500, 110)], 0, 1),
                        ([(500, 156), (500, 200)], 0, 1), ([(700, 66), (700, 110)], 0, 1), ([(700, 156), (700, 200)], 0, 1)):
        seg(pts); arrow(pts[-1][0], pts[-1][1], dx, dy)
    label(600, 14, "no tasks left"); label(508, 92, "next task", "start"); label(8, 12, "START", "start")
    # retry loop (dashed when nothing was retried): validate_output -> run_agent
    loop = [(420, 223), (385, 223), (385, 133), (420, 133)]
    seg(loop, dashed=retries == 0); arrow(420, 133, 1, 0); label(378, 182, "retry", "end")
    # finished loop: validate_output -> select_task
    back = [(420, 236), (250, 236), (250, 84), (450, 84), (450, 66)]
    seg(back); arrow(450, 66, 0, -1); label(244, 156, "task finished:", "end"); label(244, 168, "select next", "end")
    # END
    d.add(Rect(X(660), Y(230), 80 * k, 30 * k, rx=15 * k, ry=15 * k, fillColor=colors.HexColor("#f4f5fa"), strokeColor=colors.HexColor("#8A90B0")))
    d.add(String(X(700), Y(219), "END", fontName="Helvetica", fontSize=7.5, fillColor=MUTE, textAnchor="middle"))

    for nid, (x, y) in _NODES.items():
        hit = visits.get(nid, 0) > 0
        d.add(Rect(X(x), Y(y + _H), _W * k, _H * k, rx=3, ry=3, fillColor=colors.HexColor("#E9EBFA") if hit else colors.HexColor("#f4f5fa"), strokeColor=BLUE if hit else colors.HexColor("#8A90B0"), strokeWidth=1.2))
        d.add(String(X(x + _W / 2), Y(y + 20), nid, fontName="Courier-Bold", fontSize=8, fillColor=INK, textAnchor="middle"))
        d.add(String(X(x + _W / 2), Y(y + 36), f"ran {count[nid]}x" if hit else "not reached", fontName="Helvetica", fontSize=7.5, fillColor=MUTE, textAnchor="middle"))
    return d


SECTION_AGENT = {"Fundamental analysis": "Fundamental", "Technical analysis": "Technical", "News and sentiment": "News", "Risk and reliability": "Risk"}


def _figure_rows(rows, width):
    """Chart rows as flowables: one chart full width, or two side by side."""
    out = []
    for row in rows:
        if len(row) == 1:
            out.append(KeepTogether([row[0], Spacer(1, 6)]))
        else:
            gap = width - sum(d.width for d in row)
            t = Table([row], colWidths=[d.width + (gap if i == 0 else 0) for i, d in enumerate(row)])
            t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0), ("TOPPADDING", (0, 0), (-1, -1), 0), ("BOTTOMPADDING", (0, 0), (-1, -1), 0)]))
            out.append(KeepTogether([t, Spacer(1, 8)]))
    return out


def build_pdf(*, ticker: str, market: str, company: str, request: str, run_at, result: dict, analyses: dict | None = None) -> bytes:
    rep = result.get("report")
    if not rep:
        raise ValueError("No report was written for this run")
    S = _styles()
    buf = BytesIO()
    title = clean(rep.get("title") or f"Research report: {company} ({ticker})")
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=20 * mm, rightMargin=20 * mm, topMargin=18 * mm, bottomMargin=18 * mm, title=title, author="OrionNex", subject=f"{ticker} research report")
    width = A4[0] - 40 * mm

    story = [para(title, S["title"])]
    meta = [f"Status: {str(rep.get('status', '')).replace('_', ' ')}", f"Run {run_at:%Y-%m-%d %H:%M}" if run_at else None, f"Generated {str(rep.get('generated_at', ''))[:19].replace('T', ' ')} UTC" if rep.get("generated_at") else None,
            f"Data up to {rep['data_as_of']}" if rep.get("data_as_of") else None, f"Engine: {result.get('engine')}" if result.get("engine") else None]
    story += [para("  |  ".join(m for m in meta if m), S["meta"]), para(f"Request: \u201c{request}\u201d", S["body"])]

    analyses = analyses or {}
    glance = at_a_glance(analyses.get("Risk"))
    if glance:
        story.append(para("At a glance", S["h"]))
        for kind, item in glance:
            if kind == "gauges":
                t = Table([item], colWidths=[width / 2] * 2)
                t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("ALIGN", (0, 0), (-1, -1), "CENTER")]))
                story.append(t)
            else:
                story += [Spacer(1, 4), item]

    for s in rep.get("sections", []):
        head = para(s["title"], S["h"])
        items = [ListItem(para(p, S["body"]), leftIndent=14) for p in s.get("paragraphs", [])]
        bullets = lambda xs: ListFlowable(xs, bulletType="bullet", leftIndent=14, bulletFontSize=8)  # noqa: E731
        agent = SECTION_AGENT.get(s["title"])
        figs = _figure_rows(figures_for(agent, analyses[agent]), width) if agent and analyses.get(agent) else []
        # charts go straight under the heading, so the picture comes first and the detail follows
        if figs:
            story += [KeepTogether([head, figs[0]])] + figs[1:]
            story.append(bullets(items)) if items else None
        else:
            # keep the heading with the first bullet so it is never stranded at the bottom of a page
            story.append(KeepTogether([head, bullets(items[:1])]) if items else head)
            if len(items) > 1:
                story.append(bullets(items[1:]))

    # appendix: how the report was produced
    tasks, plan = result.get("tasks", {}), result.get("plan", [])
    runs = sum(t.get("attempts", 0) for t in tasks.values())
    retries = sum(max(0, t.get("attempts", 0) - 1) for t in tasks.values())
    story.append(KeepTogether([para("How this report was produced", S["h"]), workflow_drawing(result, width),
                               para(f"This run: {runs} agent execution{'' if runs == 1 else 's'}, {retries} retr{'y' if retries == 1 else 'ies'}. Highlighted boxes ran; a dashed retry arrow means no retry was needed.", S["small"])]))
    rows = [[para(h, S["cell"]) for h in ("Step", "Status", "Attempts", "Time")]]
    for p in plan:
        t = tasks.get(p["name"])
        st = (t["status"] if t else ("done" if rep else "pending")).replace("_", " ")
        rows.append([para(p["name"], S["cell"]), para(st, S["cell"]), para(f"{t['attempts']} of {t['max_attempts']}" if t else "", S["cell"]), para(f"{t['seconds']}s" if t else "", S["cell"])])
    tbl = Table(rows, colWidths=[width * 0.4, width * 0.3, width * 0.15, width * 0.15], repeatRows=1)
    style = [("LINEBELOW", (0, 0), (-1, 0), 0.8, INK), ("LINEBELOW", (0, 1), (-1, -1), 0.25, colors.HexColor("#C9CCDD")), ("VALIGN", (0, 0), (-1, -1), "TOP"), ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3)]
    for i, p in enumerate(plan, start=1):
        t = tasks.get(p["name"])
        if t:
            style.append(("TEXTCOLOR", (1, i), (1, i), colors.HexColor(STATUS_COLOR.get(t["status"], "#5B6180"))))
    tbl.setStyle(TableStyle(style))
    story += [Spacer(1, 6), tbl]

    def footer(c, d):
        c.saveState(); c.setFont("Helvetica", 8); c.setFillColor(MUTE)
        c.drawString(20 * mm, 10 * mm, clean(f"OrionNex  |  {ticker} ({market})  |  not investment advice"))
        c.drawRightString(A4[0] - 20 * mm, 10 * mm, f"Page {d.page}")
        c.restoreState()

    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return buf.getvalue()
