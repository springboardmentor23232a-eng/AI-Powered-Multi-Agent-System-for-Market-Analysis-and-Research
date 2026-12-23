"""The report as a Markdown file."""

from app.schemas.report import ReportClaim, ReportTable, ResearchReportDocument

LABEL = {"fact": "FACT", "calculated": "CALCULATED", "interpretation": "INTERPRETATION"}


def _text(value: str) -> str:
    """Text from outside (headlines, names) must not break the layout or add formatting."""
    value = " ".join(str(value).split())
    for char in "\\`*_|<>[]":
        value = value.replace(char, "\\" + char)
    return value


def cite(ids: list[int]) -> str:
    return "" if not ids else " [" + ", ".join(str(i) for i in ids) + "]"


def _claim(claim: ReportClaim) -> str:
    return f"- **{LABEL[claim.kind]}** {_text(claim.text)}{cite(claim.sources)}"


def _table(table: ReportTable) -> list[str]:
    if not table.rows:
        return []
    lines = [f"**{_text(table.title)}** ({LABEL[table.kind]}){cite(table.sources)}", "",
             "| " + " | ".join(_text(c) for c in table.columns) + " |", "|" + " --- |" * len(table.columns)]
    return lines + ["| " + " | ".join(_text(cell) for cell in row) + " |" for row in table.rows] + [""]


def render_markdown(report: ResearchReportDocument) -> str:
    q = report.quality
    lines = [f"# {_text(report.title)}", "",
             f"Period: {report.period} | Generated: {report.generated_at:%Y-%m-%d %H:%M} UTC | "
             f"Sections complete: {q.sections_complete} of {q.sections_required} | Citation coverage: {q.citation_coverage:.0%}", "",
             f"> {_text(report.disclaimer)}", "",
             "Labels: **FACT** = taken from a source, **CALCULATED** = computed from sourced data, "
             "**INTERPRETATION** = a judgement by rules or a language model. Numbers in brackets refer to the sources at the end.", "",
             "## Executive summary", "", _text(report.summary.text), "", f"*{_text(report.summary.note)}*", ""]
    for section in report.sections:
        lines += [f"## {section.title}", ""]
        if section.status == "unavailable":
            lines += [f"Not available in this report. {_text(section.claims[0].text) if section.claims else ''}".strip(), ""]
            continue
        lines += [_claim(c) for c in section.claims] + [""]
        for table in section.tables:
            lines += _table(table)
    lines += ["## Data limitations and uncertainty", ""]
    lines += [f"- In this run: {_text(g)}" for g in report.gaps] + [f"- {_text(t)}" for t in report.limitations] + [""]
    lines += ["## Sources", ""]
    for s in report.sources:
        title = f"[{_text(s.title)}](<{s.url}>)" if s.url else _text(s.title)
        published = f", published {s.published_at:%Y-%m-%d}" if s.published_at else ""
        lines.append(f"{s.id}. {title}{published}, retrieved {s.retrieved_at:%Y-%m-%d %H:%M} UTC")
    return "\n".join(lines) + "\n"
