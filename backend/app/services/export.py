"""Markdown report -> PDF with reportlab."""
import io
import re
from xml.sax.saxutils import escape, quoteattr

from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate

LINK = re.compile(r"(?<!\\)\[link\]\((https?://[^)\s]+)\)")


def inline(text: str) -> str:
    parts = LINK.split(text)
    out = []
    for i, p in enumerate(parts):
        if i % 2:
            out.append(f'<a href={quoteattr(p)} color="blue">link</a>')
        else:
            p = escape(re.sub(r"\\(.)", r"\1", p.replace("**", "").replace("*", "") if p.startswith("*") else p.replace("**", "")))
            out.append(p)
    return "".join(out)


def to_pdf(markdown: str) -> bytes:
    buf, css = io.BytesIO(), getSampleStyleSheet()
    story = []
    for line in markdown.split("\n"):
        line = line.strip()
        if not line:
            continue
        if line.startswith("## "):
            story.append(Paragraph(inline(line[3:]), css["Heading2"]))
        elif line.startswith("# "):
            story.append(Paragraph(inline(line[2:]), css["Title"]))
        elif line.startswith("- "):
            story.append(Paragraph(inline(line[2:]), css["Bullet"], bulletText="•"))
        else:
            story.append(Paragraph(inline(line), css["BodyText"]))
    SimpleDocTemplate(buf, pagesize=A4).build(story)
    return buf.getvalue()
