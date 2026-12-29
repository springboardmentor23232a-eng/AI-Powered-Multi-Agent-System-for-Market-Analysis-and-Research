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
_SPARK = "\u2581\u2582\u2583\u2584\u2585\u2586\u2587\u2588"


def _sparkline(vals, width=48) -> str:
    v = [x for x in (vals or []) if x is not None]
    if len(v) < 2:
        return ""
    if len(v) > width:  # sample evenly
        v = [v[int(i * (len(v) - 1) / (width - 1))] for i in range(width)]
    lo, hi = min(v), max(v)
    return "".join(_SPARK[0 if hi == lo else int((x - lo) / (hi - lo) * 7)] for x in v)


def _md_charts(r: dict, name: str, images: bool) -> list[str]:
    ch, cur = r.get("charts") or {}, r.get("currency", "")
    out: list[str] = []
    if name == "technical" and ch.get("price") and len(ch["price"].get("close") or []) > 1:
        c = ch["price"]
        out += ["", "**Charts (past prices only)**", ""]
        if images:
            out += ["![Price with SMA 20/50 and support/resistance](charts/price.svg)", "", "![RSI 14](charts/rsi.svg)", ""]
        cl = [x for x in c["close"] if x is not None]
        out += [f"`{_sparkline(c['close'])}`  Close, {c['dates'][0][:10]} to {c['dates'][-1][:10]}: low {min(cl):,.2f}, high {max(cl):,.2f}, last {cl[-1]:,.2f} {cur}", ""]
        rsi = [x for x in (c.get("rsi14") or []) if x is not None]
        if rsi:
            out += [f"`{_sparkline(c['rsi14'])}`  RSI 14: last {rsi[-1]:.1f} (above 70 = overbought, below 30 = oversold)", ""]
        if c.get("levels"):
            out += ["Support / resistance: " + ", ".join(f"{lv['kind']} {lv['price']}" for lv in c["levels"]), ""]
    if name == "fundamental" and ch.get("fundamental"):
        h = ch["fundamental"]
        ser, mult = h.get("series") or {}, h.get("unit_multiplier") or 1
        rev, ni = ser.get("revenue"), ser.get("net_income") or []
        if rev and any(v is not None for v in rev):
            div, unit = _unit([v * mult for v in list(rev) + list(ni) if v is not None])
            f = lambda v: "n/a" if v is None else f"{v * mult / div:,.1f}"
            out += ["", "**Revenue and net income by year**", ""]
            if images:
                out += ["![Revenue and net income](charts/fundamental.svg)", ""]
            out += [f"| Year | Revenue ({cur}, {unit}) | Net income ({cur}, {unit}) |", "|---|---|---|"]
            out += [f"| {str(p)[:4]} | {f(rev[i])} | {f(ni[i]) if i < len(ni) else 'n/a'} |" for i, p in enumerate(h["periods"])]
            out += [""]
    return out


def to_zip(r: dict) -> bytes:
    """report.md (with image links) + charts/*.svg + the PDF - one self-contained bundle."""
    import zipfile
    from reportlab.graphics import renderSVG
    ch, cur = r.get("charts") or {}, r.get("currency", "")
    svgs: dict[str, object] = {}
    if ch.get("price"):
        svgs["price"] = _price_drawing(ch["price"], cur, 520, 220)
        svgs["rsi"] = _rsi_drawing(ch["price"], 520, 110)
    if ch.get("fundamental"):
        svgs["fundamental"] = _fund_drawing(ch["fundamental"], cur, 520, 190)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for k, d in svgs.items():
            if d is not None:
                z.writestr(f"charts/{k}.svg", renderSVG.drawToString(d))
        z.writestr("report.md", to_markdown(r, images=True))
        z.writestr(filename(r, "pdf"), to_pdf(r))
    return buf.getvalue()
def to_markdown(r: dict, images: bool = False) -> str:
    """images=True is used by the ZIP bundle: charts are linked as charts/*.svg. The plain .md carries text sparklines + data tables."""
    L: list[str] = [f"# {r['title']}", "", f"*Generated {_day(r['generated_at'])} - {r['market']} - currency {r['currency']} - summary written by: {r['generator']}*", "",
                    f"> {r['disclaimer']}", "", "## Executive summary", "", r["executive_summary"]["text"], ""]
    if r["executive_summary"].get("note"):
        L += [f"*Note: {r['executive_summary']['note']}*", ""]
    L += ["*Label legend:* " + " | ".join(f"**{TAG[k]}** = {v}" for k, v in r["legend"].items()), "", "## Company overview", ""]
    L += ["| Item | Value | Type |", "|---|---|---|"] + [f"| {_md_cell(a)} | {_md_cell(b)} | {c.upper()} |" for a, b, c in r["overview"]["facts"]]
    if r["overview"].get("note"):
        L += ["", f"*{r['overview']['note']}*"]
    for i, (name, sec) in enumerate(r["sections"].items(), 1):
        L += ["", f"## {i}. {sec['title']}", "", f"**Status:** {sec['status']} (attempts: {sec['attempts']})", "", sec["summary"], ""]
        if sec["status"] != "Completed":
            L += [f"> Not available. {_sentence(sec.get('error'))}Nothing was estimated or invented in its place.", ""]
        L += _md_charts(r, name, images)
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


def _unit(values):
    """A readable divisor for big money numbers -> (divisor, label)."""
    top = max((abs(v) for v in values if v is not None), default=0)
    for div, name in ((1e12, "trillions"), (1e9, "billions"), (1e6, "millions"), (1e3, "thousands")):
        if top >= div:
            return div, name
    return 1, "units"


def _price_drawing(c: dict, currency: str, width: float, height: float):
    """Close price with SMA 20/50 and the support / resistance levels (lines only, no candles, to stay legible in print)."""
    from reportlab.graphics.charts.lineplots import LinePlot
    from reportlab.graphics.shapes import Drawing, Line, String
    from reportlab.lib import colors
    dates, close = c["dates"], c["close"]
    n = len(dates)
    series = [("Close", close, "#0b2c5f", None), ("SMA 20", c.get("sma20"), "#f26522", None), ("SMA 50", c.get("sma50"), "#7c3aed", None)]
    data, styles = [], []
    for name, vals, col, dash in series:
        pts = [(i, v) for i, v in enumerate(vals or []) if v is not None]
        if pts:
            data.append(pts)
            styles.append((name, col, dash))
    for lv in c.get("levels") or []:
        data.append([(0, lv["price"]), (n - 1, lv["price"])])
        styles.append((f"{lv['kind']} {lv['price']}", "#15803d" if lv["kind"] == "support" else "#b91c1c", [3, 2]))
    if not data or n < 2:
        return None
    allv = [y for ser in data for _, y in ser]
    lo, hi = min(allv), max(allv)
    pad = (hi - lo) * 0.05 or 1
    d = Drawing(width, height)
    lp = LinePlot()
    lp.x, lp.y, lp.width, lp.height = 38, 22, width - 48, height - 40
    lp.data = data
    for k, (name, col, dash) in enumerate(styles):
        lp.lines[k].strokeColor = colors.HexColor(col)
        lp.lines[k].strokeWidth = 1.1 if k < 3 else 0.8
        if dash:
            lp.lines[k].strokeDashArray = dash
    lp.xValueAxis.valueMin, lp.xValueAxis.valueMax = 0, n - 1
    lp.xValueAxis.valueSteps = sorted({int(i * (n - 1) / 4) for i in range(5)})
    lp.xValueAxis.labelTextFormat = lambda v: dates[min(int(v), n - 1)][:7]
    lp.yValueAxis.valueMin, lp.yValueAxis.valueMax = lo - pad, hi + pad
    lp.yValueAxis.labelTextFormat = "%.0f" if hi > 200 else "%.2f"
    for ax in (lp.xValueAxis, lp.yValueAxis):
        ax.labels.fontSize = 6.5
    d.add(lp)
    x = 40
    for name, col, dash in styles:
        d.add(Line(x, height - 8, x + 12, height - 8, strokeColor=colors.HexColor(col), strokeWidth=1.4))
        d.add(String(x + 15, height - 10.5, _t(name).replace("&amp;", "&"), fontSize=6.5))
        x += 24 + 4.2 * len(name)
    d.add(String(width - 6, 4, f"price in {_t(currency)}", fontSize=6, textAnchor="end", fillColor=colors.HexColor("#5a6477")))
    return d


def _rsi_drawing(c: dict, width: float, height: float):
    from reportlab.graphics.charts.lineplots import LinePlot
    from reportlab.graphics.shapes import Drawing, String
    from reportlab.lib import colors
    dates, rsi = c["dates"], c.get("rsi14") or []
    pts = [(i, v) for i, v in enumerate(rsi) if v is not None]
    n = len(dates)
    if len(pts) < 2:
        return None
    d = Drawing(width, height)
    lp = LinePlot()
    lp.x, lp.y, lp.width, lp.height = 38, 18, width - 48, height - 28
    lp.data = [pts, [(0, 70), (n - 1, 70)], [(0, 30), (n - 1, 30)]]
    lp.lines[0].strokeColor, lp.lines[0].strokeWidth = colors.HexColor("#7c3aed"), 1.1
    for k in (1, 2):
        lp.lines[k].strokeColor, lp.lines[k].strokeDashArray, lp.lines[k].strokeWidth = colors.HexColor("#94a3b8"), [3, 2], 0.7
    lp.xValueAxis.valueMin, lp.xValueAxis.valueMax = 0, n - 1
    lp.xValueAxis.valueSteps = sorted({int(i * (n - 1) / 4) for i in range(5)})
    lp.xValueAxis.labelTextFormat = lambda v: dates[min(int(v), n - 1)][:7]
    lp.yValueAxis.valueMin, lp.yValueAxis.valueMax, lp.yValueAxis.valueSteps = 0, 100, [30, 50, 70]
    for ax in (lp.xValueAxis, lp.yValueAxis):
        ax.labels.fontSize = 6.5
    d.add(lp)
    d.add(String(40, height - 8, "RSI (14), with 30 and 70 lines", fontSize=6.5))
    return d


def _fund_drawing(h: dict, currency: str, width: float, height: float):
    """Revenue and net income per year as grouped bars."""
    from reportlab.graphics.charts.barcharts import VerticalBarChart
    from reportlab.graphics.shapes import Drawing, Rect, String
    from reportlab.lib import colors
    ser = h.get("series") or {}
    rev, ni = ser.get("revenue"), ser.get("net_income")
    if not rev or not any(v is not None for v in rev):
        return None
    mult = h.get("unit_multiplier") or 1                      # the Kaggle dataset stores millions
    rev = [None if v is None else v * mult for v in rev]
    ni = [None if v is None else v * mult for v in (ni or [])] or None
    div, unit = _unit(list(rev) + list(ni or []))
    data = [[0 if v is None else v / div for v in rev]] + ([[0 if v is None else v / div for v in ni]] if ni else [])
    d = Drawing(width, height)
    bc = VerticalBarChart()
    bc.x, bc.y, bc.width, bc.height = 38, 20, width - 48, height - 38
    bc.data = data
    bc.categoryAxis.categoryNames = [str(p)[:4] for p in h["periods"]]
    bc.bars[0].fillColor = colors.HexColor("#0b2c5f")
    if len(data) > 1:
        bc.bars[1].fillColor = colors.HexColor("#f26522")
    bc.valueAxis.valueMin = min(0, min(min(r) for r in data))
    bc.valueAxis.labelTextFormat = "%.1f"
    bc.categoryAxis.labels.fontSize = bc.valueAxis.labels.fontSize = 6.5
    d.add(bc)
    d.add(Rect(40, height - 11, 8, 6, fillColor=colors.HexColor("#0b2c5f"), strokeColor=None))
    d.add(String(51, height - 10.5, "Revenue", fontSize=6.5))
    if len(data) > 1:
        d.add(Rect(92, height - 11, 8, 6, fillColor=colors.HexColor("#f26522"), strokeColor=None))
        d.add(String(103, height - 10.5, "Net income", fontSize=6.5))
    d.add(String(width - 6, height - 10.5, f"{_t(currency)}, {unit}", fontSize=6.5, textAnchor="end", fillColor=colors.HexColor("#5a6477")))
    return d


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
    def _section_charts(rep, name):
        ch, out = rep.get("charts") or {}, []
        if name == "technical" and ch.get("price"):
            for dr in (_price_drawing(ch["price"], rep["currency"], 173 * mm, 62 * mm), _rsi_drawing(ch["price"], 173 * mm, 30 * mm)):
                if dr is not None:
                    out.append(dr)
            if out:
                out = [KeepTogether([P("Price and indicator charts (past prices only)", h3), out[0]]), *out[1:]]
        if name == "fundamental" and ch.get("fundamental"):
            dr = _fund_drawing(ch["fundamental"], rep["currency"], 173 * mm, 52 * mm)
            if dr is not None:
                out = [KeepTogether([P("Revenue and net income by year", h3), dr])]
        return out

    for i, (name, sec) in enumerate(r["sections"].items(), 1):
        story += [P(f"{i}. {sec['title']}", h2), P(f"Status: {sec['status']} (attempts: {sec['attempts']})", small), P(sec["summary"])]
        if sec["status"] != "Completed":
            story.append(P(f"Not available. {_sentence(sec.get('error'))}Nothing was estimated or invented in its place.", small))
        story += _section_charts(r, name)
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
