"""Markdown report -> PDF (reportlab). Handles #, ##, -, **bold**, `code`, [text](url), _italic_."""
import io
import re
from xml.sax.saxutils import escape

from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import ListFlowable, ListItem, Paragraph, SimpleDocTemplate, Spacer

_INLINE = re.compile(r"(\*\*[^*]+\*\*|`[^`]+`|\[[^\]]+\]\([^)]+\)|_[^_]+_)")


def _inline(text: str) -> str:
    out = []
    for part in _INLINE.split(text):
        if not part:
            continue
        if part.startswith("**") and part.endswith("**") and len(part) > 4:
            out.append(f"<b>{escape(part[2:-2])}</b>")
        elif part.startswith("`") and part.endswith("`") and len(part) > 2:
            out.append(f"<font face='Courier'>{escape(part[1:-1])}</font>")
        elif part.startswith("["):
            m = re.match(r"^\[([^\]]+)\]\((https?://[^)]+)\)$", part)
            if m:
                out.append(f"<link href='{escape(m.group(2))}' color='blue'>{escape(m.group(1))}</link>")
            else:
                out.append(escape(part))
        elif part.startswith("_") and part.endswith("_") and len(part) > 2:
            out.append(f"<i>{escape(part[1:-1])}</i>")
        else:
            out.append(escape(part))
    return "".join(out)


def markdown_to_pdf(md: str, title: str = "Research report") -> bytes:
    ss = getSampleStyleSheet()
    body = ParagraphStyle("body", parent=ss["BodyText"], fontSize=10, leading=14)
    h1 = ParagraphStyle("h1", parent=ss["Heading1"], fontSize=18, spaceAfter=6)
    h2 = ParagraphStyle("h2", parent=ss["Heading2"], fontSize=13, spaceBefore=10, spaceAfter=4)

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, title=title,
                            leftMargin=18 * mm, rightMargin=18 * mm,
                            topMargin=16 * mm, bottomMargin=16 * mm)
    story, items = [], []

    def flush():
        nonlocal items
        if items:
            story.append(ListFlowable(items, bulletType="bullet", leftIndent=14))
            items = []

    for line in md.split("\n"):
        if line.startswith("- "):
            items.append(ListItem(Paragraph(_inline(line[2:]), body)))
            continue
        flush()
        if line.startswith("## "):
            story.append(Paragraph(_inline(line[3:]), h2))
        elif line.startswith("# "):
            story.append(Paragraph(_inline(line[2:]), h1))
        elif line.strip():
            story.append(Paragraph(_inline(line), body))
        else:
            story.append(Spacer(1, 3))
    flush()
    doc.build(story)
    return buf.getvalue()
