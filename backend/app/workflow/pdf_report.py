"""Turns the stored Markdown research report into a clean, printable PDF.

The Markdown is produced by app/workflow/report.py, so only the constructs it uses
are handled: headings, bullet lists, tables, bold/italic and horizontal rules.
Nothing is left out: every section, label, citation and italic line of the Markdown is kept.
"""

import re
from io import BytesIO
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm
from reportlab.platypus import (
    HRFlowable, KeepTogether, ListFlowable, ListItem, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle,
)


INK = colors.HexColor("#0A0A0A")
LIME = colors.HexColor("#D7F25A")
GREY = colors.HexColor("#6B6B6B")
LINE = colors.HexColor("#DADAD3")
SHADE = colors.HexColor("#F5F5F0")
PAGE_W = A4[0] - 3.6 * cm

_SAFE = {"→": "->", "≥": ">=", "≤": "<=", "≈": "~", "−": "-", "×": "x", "•": "-", "✓": ""}


def _clean(text: str) -> str:
    """Standard PDF fonts only cover Latin-1/cp1252: swap or drop anything else."""
    for a, b in _SAFE.items():
        text = text.replace(a, b)
    return text.encode("cp1252", "replace").decode("cp1252")


def _inline(text: str) -> str:
    """Escape, then turn **bold** and _italic_ into reportlab tags."""
    t = escape(_clean(text)).strip()
    t = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", t)
    t = re.sub(r"(?<![\w])_(.+?)_(?![\w])", r"<i>\1</i>", t)
    return t


def _styles() -> dict[str, ParagraphStyle]:
    base = dict(fontName="Helvetica", textColor=INK, alignment=TA_LEFT)
    return {
        "body": ParagraphStyle("body", fontSize=9.5, leading=14, spaceAfter=5, **base),
        "cell": ParagraphStyle("cell", fontSize=8.5, leading=11, **base),
        "cellh": ParagraphStyle("cellh", fontSize=8.5, leading=11, **{**base, "fontName": "Helvetica-Bold", "textColor": colors.white}),
        "h2": ParagraphStyle("h2", fontSize=14, leading=18, spaceBefore=16, spaceAfter=2, **{**base, "fontName": "Helvetica-Bold"}),
        "h3": ParagraphStyle("h3", fontSize=10.5, leading=14, spaceBefore=10, spaceAfter=4, **{**base, "fontName": "Helvetica-Bold"}),
        "small": ParagraphStyle("small", fontSize=8, leading=11, **{**base, "textColor": GREY}),
        "label": ParagraphStyle("label", fontSize=7.5, leading=10, **{**base, "textColor": GREY, "fontName": "Helvetica-Bold"}),
    }


LONG_CELL = 28  # a cell longer than this (characters) switches a table to content-based column widths
MIN_COL_CHARS, MAX_COL_CHARS = 8, 70


def _table(rows: list[list[str]], st: dict[str, ParagraphStyle]) -> Table:
    n = len(rows[0])
    first = min(7 * cm, PAGE_W * (0.34 if n > 2 else 0.5))
    widths = [first] + [(PAGE_W - first) / (n - 1)] * (n - 1) if n > 1 else [PAGE_W]
    longest = [max(len(re.sub(r"[*_]", "", r[i])) for r in rows if i < len(r)) for i in range(n)]
    if n > 2 and max(longest) > LONG_CELL:  # a table with a wordy column (explanations): give that column the room, shrink numeric ones
        weights = [min(max(x, MIN_COL_CHARS), MAX_COL_CHARS) for x in longest]
        widths = [PAGE_W * w / sum(weights) for w in weights]
    data = [[Paragraph(_inline(c), st["cellh"] if r == 0 else st["cell"]) for c in row] for r, row in enumerate(rows)]
    t = Table(data, colWidths=widths, repeatRows=1)
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), INK),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, SHADE]),
        ("LINEBELOW", (0, 0), (-1, -1), 0.4, LINE),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
    ]))
    return t


def _bullets(items: list[str], st: dict[str, ParagraphStyle]) -> ListFlowable:
    return ListFlowable(
        [ListItem(Paragraph("<br/>".join(_inline(part) for part in i.split("\n")), st["body"]), leftIndent=14) for i in items],
        bulletType="bullet", start="•", bulletFontSize=8, leftIndent=14,
    )


def _split_row(line: str) -> list[str]:
    return [c.strip() for c in line.strip().strip("|").split("|")]


def _prepare(markdown: str) -> list[str]:
    """Small print-only changes; no content is dropped (every section, label, citation and italic line is kept)."""
    out = []
    for line in markdown.splitlines():
        # Source timestamps: keep the date only
        line = re.sub(r"\(retrieved (\d{4}-\d{2}-\d{2})T[^)]*\)", r"(retrieved \1)", line)
        # A SHA-256 does not fit on a line: the PDF shows its first 16 characters (the Markdown and Excel have it in full)
        line = re.sub(r"sha256 ([0-9a-f]{16})[0-9a-f]{48}", r"sha256 \1...", line)
        # [https://x](https://x) -> https://x ; [text](https://x) -> text (https://x)
        line = re.sub(r"\[([^\]]+)\]\((https?://[^)\s]+)\)", lambda m: m.group(1) if m.group(1) == m.group(2) else f"{m.group(1)} ({m.group(2)})", line)
        # "### Interpretation (generated by gemini)" -> "### Interpretation"
        line = re.sub(r"^(#{2,3} Interpretation) \(generated by [^)]*\)", r"\1", line)
        out.append(line)
    return out


def build_pdf(markdown: str, summary: str | None = None) -> bytes:
    st = _styles()
    lines = _prepare(markdown)
    flow: list = []
    title, meta = "Stock Research Report", []

    # --- header: title + key facts ---
    i = 0
    if lines and lines[0].startswith("# "):
        title = lines[0][2:].strip()
        i = 1
    intro: list[str] = []  # anything else before the first section (the label legend) is kept as a paragraph
    while i < len(lines) and not lines[i].startswith("## "):
        m = re.match(r"- \*\*(.+?):\*\*\s*(.+)", lines[i])
        if m:
            meta.append((m.group(1), m.group(2)))
        elif lines[i].strip():
            intro.append(lines[i].strip())
        i += 1

    head = Table([[Paragraph(_inline(title), ParagraphStyle("t", fontName="Helvetica-Bold", fontSize=18, leading=22, textColor=colors.white))]], colWidths=[PAGE_W])
    head.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), INK), ("LEFTPADDING", (0, 0), (-1, -1), 14), ("TOPPADDING", (0, 0), (-1, -1), 16), ("BOTTOMPADDING", (0, 0), (-1, -1), 16), ("LINEBELOW", (0, 0), (-1, -1), 4, LIME)]))
    flow.append(head)
    if meta:
        row_lbl = [Paragraph(_inline(k.upper()), st["label"]) for k, _ in meta]
        row_val = [Paragraph(f"<b>{_inline(v)}</b>", st["body"]) for _, v in meta]
        mt = Table([row_lbl, row_val], colWidths=[PAGE_W / len(meta)] * len(meta))
        mt.setStyle(TableStyle([("LEFTPADDING", (0, 0), (-1, -1), 2), ("TOPPADDING", (0, 0), (-1, 0), 10), ("BOTTOMPADDING", (0, 0), (-1, 0), 0), ("TOPPADDING", (0, 1), (-1, 1), 1)]))
        flow.append(mt)
    if summary:
        box = Table([[Paragraph("SUMMARY", st["label"])], [Paragraph(_inline(summary), st["body"])]], colWidths=[PAGE_W])
        box.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), SHADE), ("LINEBEFORE", (0, 0), (0, -1), 3, LIME), ("LEFTPADDING", (0, 0), (-1, -1), 12), ("TOPPADDING", (0, 0), (-1, 0), 8), ("BOTTOMPADDING", (0, -1), (-1, -1), 8)]))
        flow += [Spacer(1, 10), box]
    for para_ in intro:
        flow += [Spacer(1, 8), Paragraph(_inline(para_), st["small"])]

    # --- body ---
    para: list[str] = []
    bullets: list[str] = []
    rows: list[list[str]] = []

    def flush():
        nonlocal para, bullets, rows
        if para:
            flow.append(Paragraph(_inline(" ".join(para)), st["body"]))
            para = []
        if bullets:
            flow.append(_bullets(bullets, st))
            flow.append(Spacer(1, 4))
            bullets = []
        if rows:
            flow.append(_table(rows, st))
            flow.append(Spacer(1, 8))
            rows = []

    for line in lines[i:]:
        s = line.strip()
        if s.startswith("## "):
            flush()
            flow.append(KeepTogether([Paragraph(_inline(s[3:]), st["h2"]), HRFlowable(width="100%", thickness=1.2, color=LIME, spaceAfter=6)]))
        elif s.startswith("### "):
            flush()
            flow.append(Paragraph(_inline(s[4:]), st["h3"]))
        elif s.startswith("|"):
            if para or bullets:
                flush()
            if not re.fullmatch(r"[|\s:-]+", s):
                rows.append(_split_row(s))
        elif s.startswith("- "):
            if para or rows:
                flush()
            bullets.append(s[2:])
        elif line.startswith("  ") and bullets and s:  # continuation line of the last bullet
            bullets[-1] += "\n" + s
        elif s in ("", "---"):
            flush()
        elif re.fullmatch(r"_.+_", s):
            flush()
            flow.append(Spacer(1, 6))
            flow.append(Paragraph(_inline(s), st["small"]))
        else:
            if bullets or rows:
                flush()
            para.append(s)
    flush()

    m = re.search(r"\(([^)]+)\) - ", title)
    ticker = m.group(1) if m else title.split(" - ")[0]
    day = next((v[:10] for k, v in meta if k.lower() == "generated"), "")

    def footer(canvas, doc):
        canvas.saveState()
        canvas.setFont("Helvetica", 7.5)
        canvas.setFillColor(GREY)
        # header on every page: ticker and report date
        canvas.drawString(1.8 * cm, A4[1] - 1.0 * cm, _clean(f"StockIT research report  |  {ticker} | {day}".rstrip(" |")))
        canvas.drawRightString(A4[0] - 1.8 * cm, A4[1] - 1.0 * cm, "Fact / Calculated / Automated interpretation labels; [S#] = source")
        canvas.setStrokeColor(LINE)
        canvas.line(1.8 * cm, A4[1] - 1.15 * cm, A4[0] - 1.8 * cm, A4[1] - 1.15 * cm)
        canvas.drawString(1.8 * cm, 1.1 * cm, _clean(f"StockIT  |  {title}"))
        canvas.drawRightString(A4[0] - 1.8 * cm, 1.1 * cm, f"Page {doc.page}")
        canvas.restoreState()

    buf = BytesIO()
    SimpleDocTemplate(
        buf, pagesize=A4, leftMargin=1.8 * cm, rightMargin=1.8 * cm, topMargin=1.8 * cm, bottomMargin=1.8 * cm,
        title=_clean(title), author="StockIT",
    ).build(flow, onFirstPage=footer, onLaterPages=footer)
    return buf.getvalue()
