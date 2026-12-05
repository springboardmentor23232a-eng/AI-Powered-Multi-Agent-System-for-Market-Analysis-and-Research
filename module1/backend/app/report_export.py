"""Downloadable versions of a consolidated report (Milestone 3): Markdown and PDF.

Both are rendered from the stored report JSON (agents/report.py) - nothing is recomputed or re-fetched, so a download
always matches what the web view shows. Statements keep their label: FACT / CALCULATED / INTERPRETATION.
"""
import io
import re
from xml.sax.saxutils import escape

TAG = {"fact": "FACT", "calculated": "CALCULATED", "interpretation": "INTERPRETATION"}
_MAP = {"\u2192": "->", "\u2265": ">=", "\u2264": "<=", "\u2248": "~", "\u2212": "-", "\u2022": "-", "\u2713": "yes", "\u2717": "no"}


def _day(s):
    return str(s)[:19].replace("T", " ") + " UTC" if s else "not given"


def _sentence(text) -> str:
    """'reason' -> 'reason. ' so it can be followed by another sentence ('' when there is no reason)."""
    return f"{str(text).rstrip('.')}. " if text else ""


def _md_cell(x):
    return str(x).replace("|", "\\|").replace("\n", " ")


def filename(report: dict, ext: str) -> str:
    base = re.sub(r"[^A-Za-z0-9_-]+", "_", f"{report.get('ticker', 'report')}_{report.get('period', '')}_research_report").strip("_")
    return f"{base}.{ext}"


# ------------------------------------------------------------------------------------------------ Markdown
def to_markdown(r: dict) -> str:
    L: list[str] = [f"# {r['title']}", "", f"*Generated {_day(r['generated_at'])} - {r['market']} - currency {r['currency']} - summary written by: {r['generator']}*", "",
                    f"> {r['disclaimer']}", "", "## Executive summary", "", r["executive_summary"]["text"], ""]
    if r["executive_summary"].get("note"):
        L += [f"*Note: {r['executive_summary']['note']}*", ""]
    L += ["*Label legend:* " + " | ".join(f"**{TAG[k]}** = {v}" for k, v in r["legend"].items()), "", "## Company overview", ""]
    L += ["| Item | Value | Type |", "|---|---|---|"] + [f"| {_md_cell(a)} | {_md_cell(b)} | {c.upper()} |" for a, b, c in r["overview"]["facts"]]
    if r["overview"].get("note"):
        L += ["", f"*{r['overview']['note']}*"]
    for i, sec in enumerate(r["sections"].values(), 1):
        L += ["", f"## {i}. {sec['title']}", "", f"**Status:** {sec['status']} (attempts: {sec['attempts']})", "", sec["summary"], ""]
        if sec["status"] != "Completed":
            L += [f"> Not available. {_sentence(sec.get('error'))}Nothing was estimated or invented in its place.", ""]
        for f in sec["findings"]:
            L.append(f"- **[{TAG.get(f['kind'], f['kind'].upper())}]** {f['text']}")
        for t in sec["tables"]:
            L += ["", f"**{t['title']}**", "", "| " + " | ".join(map(_md_cell, t["columns"])) + " |", "|" + "---|" * len(t["columns"])]
            L += ["| " + " | ".join(map(_md_cell, row)) + " |" for row in t["rows"]]
        for lst in sec["lists"]:
            L += ["", f"**{lst['title']}**", ""] + [f"- {x}" for x in lst["items"]]
    L += ["", "## Conflicting findings", ""]
    L += [f"- **{' vs '.join(c['between'])}** (raised by {c['raised_by']}): {c['description']}" for c in r["conflicts"]] or ["No conflicting findings were identified."]
    L += ["", "## Sources and retrieval times", ""]
    for s in r["sources"]:
        name = f"[{s['name']}]({s['url']})" if s.get("url") else s["name"]
        L.append(f"- {name}{' **(SYNTHETIC)**' if s['synthetic'] else ''} - retrieved {_day(s['retrieved_at'])} - used by: {', '.join(s['used_by'])}")
    for sec in r["sections"].values():  # article links
        for t in sec["tables"]:
            if t["title"] == "Headlines":
                L += ["", "**News links**", ""] + [f"- {row[1]} ({row[2]}, {row[3]}) - {row[4]}" for row in t["rows"]]
    L += ["", "## Data limitations and uncertainty", ""] + [f"- {x}" for x in r["limitations"]]
    w = r["workflow"]
    L += ["", "## How this report was produced", "", f"Supervisor plan: {' -> '.join(w['plan'])}. Failed steps are retried at most {w['max_retries']} time(s).", ""]
    L += [f"- {k}: {v['status']} after {v['attempts']} attempt(s)" + (f" - {v['error']}" if v["error"] else "") for k, v in w["agents"].items()]
    return "\n".join(L) + "\n"


# ----------------------------------------------------------------------------------------------------- PDF
def _t(x) -> str:
    """reportlab's built-in fonts are Latin-1: swap the few symbols we use, drop the rest to '?', then XML-escape."""
    s = str(x)
    for k, v in _MAP.items():
        s = s.replace(k, v)
    return escape(s.encode("cp1252", "replace").decode("cp1252"))


def to_pdf(r: dict) -> bytes:
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_LEFT
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    NAVY, ORANGE, GREY = colors.HexColor("#0b2c5f"), colors.HexColor("#f26522"), colors.HexColor("#5a6477")
    ss = getSampleStyleSheet()
    body = ParagraphStyle("b", parent=ss["BodyText"], fontSize=9, leading=12.5, alignment=TA_LEFT)
    small = ParagraphStyle("s", parent=body, fontSize=7.8, leading=10.5, textColor=GREY)
    cell = ParagraphStyle("c", parent=body, fontSize=7.8, leading=10)
    h1 = ParagraphStyle("h1", parent=ss["Title"], fontSize=17, leading=21, textColor=NAVY, alignment=TA_LEFT, spaceAfter=4)
    h2 = ParagraphStyle("h2", parent=ss["Heading2"], fontSize=12, textColor=NAVY, spaceBefore=11, spaceAfter=4)
    h3 = ParagraphStyle("h3", parent=ss["Heading3"], fontSize=9.5, textColor=NAVY, spaceBefore=6, spaceAfter=2)
    bullet = ParagraphStyle("bl", parent=body, leftIndent=10, bulletIndent=2)
    kind_color = {"fact": "#334155", "calculated": "#15803d", "interpretation": "#b45309"}

    def P(x, st=body):
        return Paragraph(_t(x), st)

    def table(columns, rows, widths=None):
        data = [[Paragraph(f"<b>{_t(c)}</b>", cell) for c in columns]] + [[Paragraph(_t(c), cell) for c in row] for row in rows]
        t = Table(data, colWidths=widths, repeatRows=1)
        t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e8eef8")), ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#c7d0e0")),
                               ("VALIGN", (0, 0), (-1, -1), "TOP"), ("TOPPADDING", (0, 0), (-1, -1), 2), ("BOTTOMPADDING", (0, 0), (-1, -1), 2)]))
        return t

    def bullets(items):
        return [Paragraph(_t(i), bullet, bulletText="\u2022") for i in items]

    story = [P(r["title"], h1), P(f"Generated {_day(r['generated_at'])} | {r['market']} | currency {r['currency']} | summary written by: {r['generator']}", small),
             Spacer(1, 4), P(r["disclaimer"], small), P("Executive summary", h2), P(r["executive_summary"]["text"])]
    if r["executive_summary"].get("note"):
        story.append(P("Note: " + r["executive_summary"]["note"], small))
    story.append(Paragraph("<b>Labels:</b> " + " &nbsp; ".join(f"<font color='{kind_color[k]}'><b>{TAG[k]}</b></font> = {_t(v)}" for k, v in r["legend"].items()), small))
    story += [P("Company overview", h2), table(["Item", "Value", "Type"], [[a, b, c.upper()] for a, b, c in r["overview"]["facts"]], [45 * mm, 100 * mm, 28 * mm])]
    if r["overview"].get("note"):
        story.append(P(r["overview"]["note"], small))
    for i, sec in enumerate(r["sections"].values(), 1):
        story += [P(f"{i}. {sec['title']}", h2), P(f"Status: {sec['status']} (attempts: {sec['attempts']})", small), P(sec["summary"])]
        if sec["status"] != "Completed":
            story.append(P(f"Not available. {_sentence(sec.get('error'))}Nothing was estimated or invented in its place.", small))
        for f in sec["findings"]:
            c = kind_color.get(f["kind"], "#334155")
            story.append(Paragraph(f"<font color='{c}'><b>[{TAG.get(f['kind'], f['kind'].upper())}]</b></font> {_t(f['text'])}", bullet, bulletText="\u2022"))
        for t in sec["tables"]:
            n = len(t["columns"])
            w = [173 * mm / n] * n if n != 4 else [38 * mm, 24 * mm, 24 * mm, 87 * mm]
            if t["title"] == "Headlines":
                w = [18 * mm, 70 * mm, 22 * mm, 20 * mm, 43 * mm]
            story += [P(t["title"], h3), table(t["columns"], t["rows"], w)]
        for lst in sec["lists"]:
            story += [P(lst["title"], h3), *bullets(lst["items"])]
    story += [P("Conflicting findings", h2)]
    story += [Paragraph(f"<b>{_t(' vs '.join(c['between']))}</b> (raised by {_t(c['raised_by'])}): {_t(c['description'])}", bullet, bulletText="\u2022") for c in r["conflicts"]] \
        or [P("No conflicting findings were identified.")]
    story.append(P("Sources and retrieval times", h2))
    for s in r["sources"]:
        link = f"<link href='{escape(s['url'])}' color='#1d4ed8'>{_t(s['name'])}</link>" if s.get("url") else _t(s["name"])
        story.append(Paragraph(f"{link}{' <b>(SYNTHETIC)</b>' if s['synthetic'] else ''} - retrieved {_t(_day(s['retrieved_at']))} - used by: {_t(', '.join(s['used_by']))}", bullet, bulletText="\u2022"))
    story += [P("Data limitations and uncertainty", h2), *bullets(r["limitations"])]
    w = r["workflow"]
    story += [P("How this report was produced", h2), P(f"Supervisor plan: {' -> '.join(w['plan'])}. Failed steps are retried at most {w['max_retries']} time(s)."),
              *bullets([f"{k}: {v['status']} after {v['attempts']} attempt(s)" + (f" - {v['error']}" if v["error"] else "") for k, v in w["agents"].items()])]

    def deco(canvas, doc):
        canvas.saveState()
        canvas.setFillColor(NAVY)
        canvas.rect(0, A4[1] - 9 * mm, A4[0], 9 * mm, stroke=0, fill=1)
        canvas.setFillColor(ORANGE)
        canvas.rect(0, A4[1] - 10 * mm, A4[0], 1 * mm, stroke=0, fill=1)
        canvas.setFillColor(colors.white)
        canvas.setFont("Helvetica-Bold", 8.5)
        canvas.drawString(15 * mm, A4[1] - 6.2 * mm, "Multi-Agent Stock Research Analyst")
        canvas.setFillColor(GREY)
        canvas.setFont("Helvetica", 7.5)
        canvas.drawString(15 * mm, 8 * mm, _t(f"{r['ticker']} research report - study purposes only, not investment advice").replace("&amp;", "&"))
        canvas.drawRightString(A4[0] - 15 * mm, 8 * mm, f"Page {doc.page}")
        canvas.restoreState()

    buf = io.BytesIO()
    SimpleDocTemplate(buf, pagesize=A4, leftMargin=15 * mm, rightMargin=15 * mm, topMargin=17 * mm, bottomMargin=15 * mm,
                      title=r["title"], author="Multi-Agent Stock Research Analyst").build(story, onFirstPage=deco, onLaterPages=deco)
    return buf.getvalue()
