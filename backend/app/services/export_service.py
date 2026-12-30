"""Markdown and pure-Python PDF export generators for consolidated research reports."""

import textwrap
from typing import Any


def _format_list(items: list[Any], empty_msg: str = "None reported.") -> list[str]:
    if not items:
        return [f"- {empty_msg}"]
    return [f"- {item}" for item in items]


def render_report_markdown(report: dict[str, Any]) -> str:
    """Render a consolidated research report dictionary as clean Markdown."""
    ticker = report.get("ticker", "STOCK")
    company = report.get("company_name") or ticker
    market = report.get("market", "")
    period = report.get("requested_period", "")
    ts = report.get("research_timestamp", "")
    mode = report.get("generation_mode", "deterministic_fallback")

    lines: list[str] = [
        f"# Multi-Agent Stock Research Report: {company} ({ticker})",
        "",
        f"- **Market:** {market}",
        f"- **Period:** {period}",
        f"- **Research Timestamp:** {ts}",
        f"- **Generation Mode:** {mode}",
        "",
        "## 1. Executive Summary",
        str(report.get("executive_summary", "")),
        "",
        "## 2. Company Overview",
        str(report.get("company_overview", "")),
        "",
        "## 3. Fundamental Analysis (AI Interpretation + Verified Figures)",
        str(report.get("fundamental_analysis", "")),
        "",
        "## 4. Technical Analysis (Calculated Indicators + Interpretation)",
        str(report.get("technical_analysis", "")),
        "",
        "## 5. News & Sentiment Analysis",
        str(report.get("news_and_sentiment_analysis", "")),
        "",
        "## 6. Risk Assessment",
        str(report.get("risk_assessment", "")),
        "",
        "## 7. Conflicting Evidence",
        *_format_list(report.get("conflicting_evidence") or [], "No major cross-agent contradictions flagged."),
        "",
        "## 8. Bullish Factors",
        *_format_list(report.get("bullish_factors") or [], "No prominent bullish signals detected."),
        "",
        "## 9. Bearish & Risk Factors",
        *_format_list(report.get("bearish_factors") or [], "No prominent bearish signals detected."),
        "",
        "## Verified Numerical Data (Factual & Calculated Metrics)",
    ]

    verified = dict(report.get("verified_numerical_data") or {})
    pct_keys = {
        "price_change_percent", "historical_volatility_pct", "max_drawdown_pct",
        "roe_pct", "profit_margin_pct", "revenue_growth_pct",
    }
    ratio_pct_keys = {"roe", "profit_margin"}
    x_keys = {"pe_ratio", "pb_ratio", "debt_to_equity"}

    def _fmt_verified(key: str, value: Any) -> str:
        if value is None:
            return "Unavailable"
        companion = verified.get(f"{key}_display")
        if isinstance(companion, str) and companion and companion != "Unavailable":
            return companion
        if key in pct_keys and isinstance(value, (int, float)):
            return f"{float(value):.2f}%"
        if key in ratio_pct_keys and isinstance(value, (int, float)):
            return f"{float(value) * 100:.2f}%"
        if key in x_keys and isinstance(value, (int, float)):
            return f"{float(value):.2f}x"
        if key == "avg_volume_20d" and isinstance(value, (int, float)):
            return f"{float(value):,.0f} shares"
        if key == "rule_based_risk_score" and isinstance(value, (int, float)):
            return f"{float(value):.0f} / 100"
        return str(value)

    for k, v in verified.items():
        if k.endswith("_display") or k.endswith("_pct") and f"{k[:-4]}_display" in verified:
            # Display companions are rendered through their canonical metric row only.
            continue
        val_str = _fmt_verified(k, v)
        lines.append(f"- **{k.replace('_', ' ').title()}:** {val_str}")

    lines.extend(
        [
            "",
            "## Historical Observations",
            *_format_list(report.get("historical_observations") or [], "No historical observations recorded."),
            "",
            "## AI-Generated Interpretations",
            *_format_list(report.get("ai_generated_interpretations") or [], "None recorded."),
            "",
            "## 10. Missing Information & Limitations",
            *_format_list(report.get("missing_information") or [], "None reported."),
            "",
            "## Unverified Assumptions",
            *_format_list(report.get("unverified_assumptions") or [], "None recorded."),
            "",
            "## 11. Data Source References & Timestamps",
        ]
    )

    refs = report.get("data_source_references") or []
    if not refs:
        lines.append("- No source references recorded.")
    else:
        for ref in refs:
            title = ref.get("title", "Source")
            src_type = ref.get("source_type", "source")
            retrieved = ref.get("retrieved_at", "")
            url = ref.get("source_url") or ""
            link_part = f" | URL: {url}" if url else ""
            lines.append(f"- [{src_type}] {title} (Retrieved: {retrieved}{link_part})")

    eval_metrics = report.get("evaluation_metrics") or {}
    if eval_metrics:
        lines.extend(["", "## Overall Evaluation Metrics"])
        for k, v in eval_metrics.items():
            lines.append(f"- **{k.replace('_', ' ').title()}:** {v}")

    agent_modes = report.get("agent_execution_modes") or {}
    if agent_modes:
        lines.extend(["", "## Individual Agent Execution Modes"])
        for key, meta in agent_modes.items():
            lines.append(
                f"- **{meta.get('agent_name', key)}:** "
                f"Status={meta.get('status', 'unknown')} | "
                f"Mode={meta.get('execution_mode', 'DETERMINISTIC_FALLBACK')} | "
                f"Model={meta.get('llm_model') or 'N/A'} | "
                f"Schema={meta.get('schema_validation_status', 'VALIDATED')} | "
                f"Duration={meta.get('duration_ms', 0)} ms | "
                f"Retries={meta.get('retry_count', 0)}"
            )

    lines.extend(
        [
            "",
            "## 12. Research Timestamp",
            str(ts),
            "",
            "## 13. Overall Research Conclusion",
            str(report.get("overall_research_conclusion", "")),
            "",
            "---",
            f"**Disclaimer:** {report.get('disclaimer', '')}",
            "",
        ]
    )
    return "\n".join(lines)


def _pdf_safe_text(text: str) -> str:
    """Convert Unicode text to Latin-1 safe string and escape PDF literal parentheses."""
    replacements = {
        "\u2014": "-",
        "\u2013": "-",
        "\u2018": "'",
        "\u2019": "'",
        "\u201c": '"',
        "\u201d": '"',
        "\u2022": "*",
        "\u00b7": "|",
        "\u20b9": "INR ",
    }
    cleaned = text
    for src, dst in replacements.items():
        cleaned = cleaned.replace(src, dst)
    cleaned = cleaned.encode("latin-1", errors="replace").decode("latin-1")
    return cleaned.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def render_report_pdf(report: dict[str, Any]) -> bytes:
    """Render a valid multi-page PDF 1.4 document with zero external native dependencies."""
    md_text = render_report_markdown(report)
    wrapped_lines: list[tuple[str, bool]] = []
    for raw_line in md_text.splitlines():
        stripped = raw_line.strip()
        if not stripped:
            wrapped_lines.append(("", False))
            continue
        is_heading = stripped.startswith("#")
        clean_line = stripped.lstrip("#").strip()
        clean_line = clean_line.replace("**", "")
        width = 76 if is_heading else 90
        for part in textwrap.wrap(clean_line, width=width) or [""]:
            wrapped_lines.append((part, is_heading))

    # Paginate (~48 lines per US Letter page)
    lines_per_page = 48
    pages: list[list[tuple[str, bool]]] = [
        wrapped_lines[i : i + lines_per_page]
        for i in range(0, max(1, len(wrapped_lines)), lines_per_page)
    ]

    objects: list[bytes] = []

    def add_obj(body: bytes) -> int:
        objects.append(body)
        return len(objects)

    # 1: Catalog, 2: Pages placeholder, 3: Regular Font, 4: Bold Font
    catalog_id = add_obj(b"<< /Type /Catalog /Pages 2 0 R >>")
    assert catalog_id == 1
    pages_id = add_obj(b"")  # placeholder replaced below
    assert pages_id == 2
    font_reg_id = add_obj(
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>"
    )
    font_bold_id = add_obj(
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>"
    )

    page_ids: list[int] = []
    for page_lines in pages:
        stream_cmds: list[str] = ["BT"]
        y = 750
        for text_line, is_heading in page_lines:
            font_ref = "/F2" if is_heading else "/F1"
            font_size = 11 if is_heading else 9.5
            safe = _pdf_safe_text(text_line)
            stream_cmds.append(f"{font_ref} {font_size} Tf")
            stream_cmds.append(f"1 0 0 1 48 {y} Tm ({safe}) Tj")
            y -= 15 if is_heading else 13.5
        stream_cmds.append("ET")
        stream_bytes = "\n".join(stream_cmds).encode("latin-1")
        content_id = add_obj(
            f"<< /Length {len(stream_bytes)} >>\nstream\n".encode("latin-1")
            + stream_bytes
            + b"\nendstream"
        )
        page_id = add_obj(
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            f"/Resources << /Font << /F1 {font_reg_id} 0 R /F2 {font_bold_id} 0 R >> >> "
            f"/Contents {content_id} 0 R >>".encode("latin-1")
        )
        page_ids.append(page_id)

    kids_str = " ".join(f"{pid} 0 R" for pid in page_ids)
    objects[pages_id - 1] = (
        f"<< /Type /Pages /Kids [{kids_str}] /Count {len(page_ids)} >>".encode("latin-1")
    )

    # Assemble PDF with accurate xref byte offsets
    output = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets: list[int] = [0]
    for idx, obj_body in enumerate(objects, start=1):
        offsets.append(len(output))
        output.extend(f"{idx} 0 obj\n".encode("latin-1"))
        output.extend(obj_body)
        output.extend(b"\nendobj\n")

    xref_offset = len(output)
    output.extend(f"xref\n0 {len(objects) + 1}\n".encode("latin-1"))
    output.extend(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        output.extend(f"{off:010d} 00000 n \n".encode("latin-1"))

    output.extend(
        f"trailer\n<< /Size {len(objects) + 1} /Root {catalog_id} 0 R >>\n"
        f"startxref\n{xref_offset}\n%%EOF\n".encode("latin-1")
    )
    return bytes(output)
