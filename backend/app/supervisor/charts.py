"""Charts for the PDF report, drawn as vector graphics with reportlab (no image libraries, so they stay sharp and the text stays selectable).

Every chart reads the stored result of an agent and draws only what is in it. A chart whose data is missing is simply left out.
"""
import math
from datetime import datetime

from reportlab.graphics.shapes import Circle, Drawing, Line, PolyLine, Polygon, Rect, String, Wedge
from reportlab.lib import colors

INK, MUTE, GRID, TRACK = colors.HexColor("#0C1030"), colors.HexColor("#5B6180"), colors.HexColor("#E3E5EF"), colors.HexColor("#ECEEF6")
BLUE, GREEN, AMBER, RED, TEAL = (colors.HexColor(c) for c in ("#2430D6", "#2E9E6B", "#E08A00", "#C0392B", "#1B8FA6"))
LEVEL = {"low": GREEN, "moderate": AMBER, "high": RED, "Low": RED, "Medium": AMBER, "High": GREEN}  # risk: low is good; reliability: High is good
TONE = {"positive": GREEN, "neutral": MUTE, "negative": RED}
FONT = "Helvetica"


def _num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def nice_ticks(lo, hi, n=5):
    if hi == lo:
        hi, lo = hi + 1, lo - 1
    raw = (hi - lo) / max(1, n)
    mag = 10 ** math.floor(math.log10(raw))
    step = next(m * mag for m in (1, 2, 2.5, 5, 10) if m * mag >= raw)
    first = math.floor(lo / step) * step
    out, v = [], first
    while v <= hi + step * 0.001:
        out.append(round(v, 10)); v += step
    return out


def _fmt_axis(v, step):
    if abs(v) >= 1000 and step >= 1:
        return f"{v:,.0f}"
    return f"{v:.0f}" if step >= 1 else f"{v:.{min(3, max(1, -math.floor(math.log10(step))))}f}"


class Plot:
    """A drawing with a plot area, value scales, y grid and a title."""

    def __init__(self, w, h, title=None, ml=40, mr=10, mt=22, mb=24):
        self.d, self.w, self.h = Drawing(w, h), w, h
        self.l, self.r, self.t, self.b = ml, w - mr, h - mt, mb
        if title:
            self.d.add(String(0, h - 11, title, fontName="Helvetica-Bold", fontSize=8.5, fillColor=INK))

    def xscale(self, lo, hi):
        self.x0, self.x1 = lo, hi
        self.sx = lambda v: self.l + (v - lo) / ((hi - lo) or 1) * (self.r - self.l)

    def yscale(self, lo, hi, ticks=None, fmt=None, grid=True, n=4):
        ticks = ticks or nice_ticks(lo, hi, n)
        lo, hi = min(lo, ticks[0]), max(hi, ticks[-1])
        self.y0, self.y1 = lo, hi
        self.sy = lambda v: self.b + (v - lo) / ((hi - lo) or 1) * (self.t - self.b)
        step = (ticks[1] - ticks[0]) if len(ticks) > 1 else 1
        for tv in ticks:
            y = self.sy(tv)
            if grid:
                self.d.add(Line(self.l, y, self.r, y, strokeColor=GRID, strokeWidth=0.5))
            self.d.add(String(self.l - 4, y - 2.5, fmt(tv) if fmt else _fmt_axis(tv, step), fontName=FONT, fontSize=6.5, fillColor=MUTE, textAnchor="end"))
        self.d.add(Line(self.l, self.b, self.r, self.b, strokeColor=MUTE, strokeWidth=0.6))

    def xlabels(self, items):  # items: [(x position, text)]
        for x, text in items:
            self.d.add(Line(x, self.b, x, self.b - 2.5, strokeColor=MUTE, strokeWidth=0.5))
            self.d.add(String(x, self.b - 10, text, fontName=FONT, fontSize=6.5, fillColor=MUTE, textAnchor="middle"))

    def date_axis(self, dates, n=5):
        if not dates:
            return
        idx = sorted({round(i * (len(dates) - 1) / max(1, n - 1)) for i in range(n)})
        self.xlabels([(self.sx(i), _mon(dates[i])) for i in idx])

    def line(self, xs, ys, color, width=1.1, dash=None):
        seg = []
        for x, y in zip(xs, ys):
            if _num(y):
                seg += [self.sx(x), self.sy(y)]
            elif len(seg) >= 4:
                self.d.add(PolyLine(seg, strokeColor=color, strokeWidth=width, strokeDashArray=dash)); seg = []
            else:
                seg = []
        if len(seg) >= 4:
            self.d.add(PolyLine(seg, strokeColor=color, strokeWidth=width, strokeDashArray=dash))

    def band(self, xs, lo, hi, color, opacity=0.15):
        pts = [(x, h) for x, h, l in zip(xs, hi, lo) if _num(h) and _num(l)]
        pts2 = [(x, l) for x, h, l in zip(xs, hi, lo) if _num(h) and _num(l)]
        if len(pts) > 1:
            poly = [c for x, y in pts for c in (self.sx(x), self.sy(y))] + [c for x, y in reversed(pts2) for c in (self.sx(x), self.sy(y))]
            self.d.add(Polygon(poly, fillColor=color, fillOpacity=opacity, strokeColor=None, strokeWidth=0))

    def hline(self, y, color=MUTE, dash=(3, 2), label=None, below=False):
        self.d.add(Line(self.l, self.sy(y), self.r, self.sy(y), strokeColor=color, strokeWidth=0.7, strokeDashArray=list(dash)))
        if label:
            self.d.add(String(self.r - 2, self.sy(y) + (-8 if below else 2), label, fontName=FONT, fontSize=6.5, fillColor=color, textAnchor="end"))

    def legend(self, items, x=None, y=None):  # items: [(label, color)]
        x = self.l if x is None else x
        y = self.h - 11 if y is None else y
        for label, c in items:
            self.d.add(Rect(x, y - 1, 7, 7, fillColor=c, strokeColor=None))
            self.d.add(String(x + 10, y, label, fontName=FONT, fontSize=7, fillColor=MUTE))
            x += 16 + len(label) * 3.6
        return x


def _mon(date_str):
    try:
        return datetime.strptime(str(date_str)[:10], "%Y-%m-%d").strftime("%b %y")
    except ValueError:
        return str(date_str)[:7]


def _money(v, cur=""):
    for div, suf in ((1e12, "T"), (1e9, "B"), (1e6, "M")):
        if abs(v) >= div:
            return f"{cur}{v / div:.1f}{suf}".replace(".0" + suf, suf)
    return f"{cur}{v:,.0f}"


# ---------------------------------------------------------------- at a glance

def gauge(value, caption, level, w=230, h=118, title=None, note=None):
    """Half-circle dial for a 0-100 score. Colour follows the level the agent assigned."""
    d = Drawing(w, h)
    cx, cy, r, ri = w / 2, 30, 78, 54
    d.add(Wedge(cx, cy, r, 0, 180, radius1=ri, fillColor=TRACK, strokeColor=None, strokeWidth=0))
    v = max(0, min(100, value))
    c = LEVEL.get(level, BLUE)
    if v > 0:
        d.add(Wedge(cx, cy, r, 180 - 180 * v / 100, 180, radius1=ri, fillColor=c, strokeColor=None, strokeWidth=0))
    for t in (33, 66):  # the app's low / moderate / high boundaries
        a = math.radians(180 - 180 * t / 100)
        d.add(Line(cx + (ri - 2) * math.cos(a), cy + (ri - 2) * math.sin(a), cx + (r + 2) * math.cos(a), cy + (r + 2) * math.sin(a), strokeColor=colors.white, strokeWidth=1.6))
    d.add(String(cx - r - 4 + 8, cy - 11, "0", fontName=FONT, fontSize=7, fillColor=MUTE, textAnchor="middle"))
    d.add(String(cx + r + 4 - 8, cy - 11, "100", fontName=FONT, fontSize=7, fillColor=MUTE, textAnchor="middle"))
    d.add(String(cx, cy + 6, f"{value:.0f}", fontName="Helvetica-Bold", fontSize=26, fillColor=c, textAnchor="middle"))
    d.add(String(cx, cy - 11, caption, fontName="Helvetica-Bold", fontSize=8.5, fillColor=INK, textAnchor="middle"))
    if note:
        d.add(String(cx, cy - 22, note, fontName=FONT, fontSize=7, fillColor=MUTE, textAnchor="middle"))
    if title:
        d.add(String(cx, h - 9, title, fontName="Helvetica-Bold", fontSize=8.5, fillColor=INK, textAnchor="middle"))
    return d


def stance_strip(stances, w=480, h=40):
    """One pill per agent: where its analysis leans (positive, neutral or negative)."""
    d = Drawing(w, h)
    d.add(String(0, h - 9, "Where each analysis leans", fontName="Helvetica-Bold", fontSize=8.5, fillColor=INK))
    x, label = 0, {"positive": "leans positive", "neutral": "neutral or mixed", "negative": "leans negative"}
    for agent, stance in stances.items():
        c, txt = TONE.get(stance, MUTE), f"{agent}: {label.get(stance, stance)}"
        pw = 14 + len(txt) * 4.1
        d.add(Rect(x, 4, pw, 18, rx=9, ry=9, fillColor=c, fillOpacity=0.12, strokeColor=c, strokeWidth=0.9))
        d.add(Circle(x + 9, 13, 3, fillColor=c, strokeColor=None))
        d.add(String(x + 16, 10.5, txt, fontName=FONT, fontSize=7.5, fillColor=INK))
        x += pw + 8
    return d


def hbars(items, title, w=235, h=None, maxv=100, fmt=lambda v: f"{v:.0f}", label_w=88):
    """Horizontal bars: items = [(label, value, color)]."""
    rows = len(items)
    h = h or 26 + rows * 17
    d = Drawing(w, h)
    d.add(String(0, h - 11, title, fontName="Helvetica-Bold", fontSize=8.5, fillColor=INK))
    x0, x1 = label_w, w - 28
    for i, (label, v, c) in enumerate(items):
        y = h - 32 - i * 17
        d.add(String(0, y + 2.5, label, fontName=FONT, fontSize=7.5, fillColor=INK))
        d.add(Rect(x0, y, x1 - x0, 9, fillColor=TRACK, strokeColor=None))
        if _num(v) and v > 0:
            d.add(Rect(x0, y, (x1 - x0) * min(v, maxv) / maxv, 9, fillColor=c, strokeColor=None))
        d.add(String(x1 + 4, y + 1.5, fmt(v) if _num(v) else "n/a", fontName="Helvetica-Bold", fontSize=7.5, fillColor=INK))
    return d


# ---------------------------------------------------------------- fundamental

def revenue_income_bars(fund, w=235, h=150):
    s, yrs, cur = fund.get("series") or {}, fund.get("years") or [], fund.get("currency", "")
    rev, ni = s.get("revenue") or {}, s.get("net_income") or {}
    yrs = [y for y in yrs if _num(rev.get(y)) or _num(ni.get(y))]
    if len(yrs) < 2:
        return None
    vals = [v for y in yrs for v in (rev.get(y), ni.get(y)) if _num(v)]
    p = Plot(w, h, f"Revenue and net income ({cur})", ml=36, mt=36, mb=22)
    lo, hi = min(0, min(vals)), max(vals)
    ticks = nice_ticks(lo, hi, 4)
    p.yscale(lo, hi, ticks, fmt=lambda v: _money(v), n=4)
    p.legend([("Revenue", BLUE), ("Net income", GREEN)], y=h - 23)
    slot = (p.r - p.l) / len(yrs)
    for i, y in enumerate(yrs):
        for j, (src, c) in enumerate(((rev, BLUE), (ni, GREEN))):
            v = src.get(y)
            if not _num(v):
                continue
            bw = slot * 0.32
            x = p.l + slot * i + slot * 0.18 + j * (bw + 2)
            y0, y1 = p.sy(0), p.sy(v)
            p.d.add(Rect(x, min(y0, y1), bw, abs(y1 - y0), fillColor=c, strokeColor=None))
            p.d.add(String(x + bw / 2, max(y0, y1) + 2, _money(v), fontName=FONT, fontSize=5.8, fillColor=INK, textAnchor="middle"))
        p.d.add(String(p.l + slot * (i + 0.5), p.b - 10, f"FY{str(y)[:4]}", fontName=FONT, fontSize=6.5, fillColor=MUTE, textAnchor="middle"))
    return p.d


def margin_lines(fund, w=235, h=150):
    s, yrs = fund.get("series") or {}, fund.get("years") or []
    spec = [("gross_margin", "Gross", BLUE), ("operating_margin", "Operating", TEAL), ("net_margin", "Net", GREEN)]
    spec = [(k, n, c) for k, n, c in spec if sum(_num((s.get(k) or {}).get(y)) for y in yrs) >= 2]
    if len(yrs) < 2 or not spec:
        return None
    allv = [(s[k][y]) * 100 for k, _, _ in spec for y in yrs if _num(s[k].get(y))]
    p = Plot(w, h, "Profit margins (% of revenue)", ml=34, mt=36)
    p.xscale(0, len(yrs) - 1 or 1)
    p.yscale(min(0, min(allv)), max(allv) * 1.1, fmt=lambda v: f"{v:.0f}%")
    p.legend([(n, c) for _, n, c in spec], y=h - 23)
    for k, n, c in spec:
        xs = list(range(len(yrs)))
        ys = [(s[k].get(y) * 100) if _num(s[k].get(y)) else None for y in yrs]
        p.line(xs, ys, c, 1.4)
        for x, v in zip(xs, ys):
            if v is not None:
                p.d.add(Circle(p.sx(x), p.sy(v), 1.9, fillColor=c, strokeColor=None))
        last = next(((x, v) for x, v in reversed(list(zip(xs, ys))) if v is not None), None)
        if last:
            p.d.add(String(p.sx(last[0]) - 2, p.sy(last[1]) + 4, f"{last[1]:.0f}%", fontName="Helvetica-Bold", fontSize=6.5, fillColor=c, textAnchor="end"))
    p.xlabels([(p.sx(i), f"FY{str(y)[:4]}") for i, y in enumerate(yrs)])
    return p.d


# ---------------------------------------------------------------- technical

def price_chart(tech, w=480, h=165):
    c = tech.get("chart") or {}
    dates, close = c.get("dates") or [], c.get("close") or []
    if len(close) < 20:
        return None
    n = len(close)
    p = Plot(w, h, f"Price with 50-day and 200-day averages ({tech.get('currency', '')})", ml=40, mt=36)
    xs = list(range(n))
    allv = [v for k in ("close", "sma50", "sma200", "bb_up", "bb_low") for v in (c.get(k) or []) if _num(v)]
    p.xscale(0, n - 1)
    p.yscale(min(allv) * 0.98, max(allv) * 1.02, n=5)
    if c.get("bb_up") and c.get("bb_low"):
        p.band(xs, c["bb_low"], c["bb_up"], BLUE, 0.07)
    p.line(xs, c.get("sma200") or [], RED, 1.1)
    p.line(xs, c.get("sma50") or [], AMBER, 1.1)
    p.line(xs, close, BLUE, 1.3)
    p.legend([("Close", BLUE), ("50-day average", AMBER), ("200-day average", RED), ("Bollinger band", colors.HexColor("#C4C8F0"))], y=h - 23)
    p.date_axis(dates)
    return p.d


def rsi_chart(tech, w=480, h=82):
    c = tech.get("chart") or {}
    rsi, dates = c.get("rsi14") or [], c.get("dates") or []
    if len([v for v in rsi if _num(v)]) < 20:
        return None
    p = Plot(w, h, "Momentum: relative strength index (RSI, 14 days)", ml=40, mt=20, mb=20)
    p.xscale(0, len(rsi) - 1)
    p.yscale(0, 100, ticks=[0, 30, 70, 100], grid=False)
    p.d.add(Rect(p.l, p.sy(70), p.r - p.l, p.sy(100) - p.sy(70), fillColor=RED, fillOpacity=0.07, strokeColor=None))
    p.d.add(Rect(p.l, p.sy(0), p.r - p.l, p.sy(30) - p.sy(0), fillColor=GREEN, fillOpacity=0.07, strokeColor=None))
    p.hline(70, RED, label="overbought 70"); p.hline(30, GREEN, label="oversold 30", below=True)
    p.line(list(range(len(rsi))), rsi, BLUE, 1.2)
    p.date_axis(dates)
    return p.d


# ---------------------------------------------------------------- news

def sentiment_donut(news, w=235, h=150):
    cn = news.get("counts") or {}
    parts = [(k, cn.get(k, 0), TONE[k]) for k in ("positive", "neutral", "negative")]
    total = sum(v for _, v, _ in parts)
    if not total:
        return None
    d = Drawing(w, h)
    d.add(String(0, h - 11, "Tone of recent stories", fontName="Helvetica-Bold", fontSize=8.5, fillColor=INK))
    cx, cy, r, ri = 62, h / 2 - 8, 50, 31
    a = 90.0  # start at the top, go clockwise
    for k, v, c in parts:
        if not v:
            continue
        sweep = 360.0 * v / total
        if sweep < 359.9:
            d.add(Wedge(cx, cy, r, a - sweep, a, radius1=ri, fillColor=c, strokeColor=colors.white, strokeWidth=1))
        else:  # a single category fills the whole ring
            d.add(Wedge(cx, cy, r, 0, 359.99, radius1=ri, fillColor=c, strokeColor=None))
        a -= sweep
    d.add(String(cx, cy - 1, str(total), fontName="Helvetica-Bold", fontSize=16, fillColor=INK, textAnchor="middle"))
    d.add(String(cx, cy - 11, "stories", fontName=FONT, fontSize=7, fillColor=MUTE, textAnchor="middle"))
    for i, (k, v, c) in enumerate(parts):
        y = h / 2 + 22 - i * 22
        d.add(Rect(128, y - 1, 9, 9, fillColor=c, strokeColor=None))
        d.add(String(142, y, f"{k.capitalize()}", fontName="Helvetica-Bold", fontSize=8, fillColor=INK))
        d.add(String(142, y - 10, f"{v} ({v / total * 100:.0f}%)", fontName=FONT, fontSize=7.5, fillColor=MUTE))
    return d


def sentiment_timeline(news, w=235, h=150):
    tl = [t for t in (news.get("timeline") or []) if _num(t.get("score"))]
    if len(tl) < 2:
        return None
    p = Plot(w, h, "Sentiment by day (-1 negative, +1 positive)", ml=30)
    p.xscale(0, len(tl))
    p.yscale(-1, 1, ticks=[-1, -0.5, 0, 0.5, 1], fmt=lambda v: f"{v:+.1f}".replace("+0.0", "0").replace("-0.0", "0"))
    slot = (p.r - p.l) / len(tl)
    z = p.sy(0)
    for i, t in enumerate(tl):
        y = p.sy(t["score"])
        p.d.add(Rect(p.l + slot * i + slot * 0.15, min(y, z), slot * 0.7, abs(y - z) or 0.6, fillColor=GREEN if t["score"] >= 0 else RED, strokeColor=None))
    p.d.add(Line(p.l, z, p.r, z, strokeColor=INK, strokeWidth=0.6))
    for i in sorted({0, len(tl) // 2, len(tl) - 1}):
        p.d.add(String(p.l + slot * (i + 0.5), p.b - 10, str(tl[i]["date"])[5:], fontName=FONT, fontSize=6.5, fillColor=MUTE, textAnchor="middle"))
    return p.d


# ---------------------------------------------------------------- risk

def drawdown_chart(risk, w=235, h=150):
    s = risk.get("series") or {}
    dates, dd = s.get("dates") or [], s.get("drawdown") or []
    if len([v for v in dd if _num(v)]) < 20:
        return None
    vals = [v * 100 for v in dd if _num(v)]
    p = Plot(w, h, "Fall from the previous peak (drawdown)", ml=34)
    p.xscale(0, len(dd) - 1)
    p.yscale(min(vals) * 1.1, 0, fmt=lambda v: f"{v:.0f}%")
    pts = [(i, v * 100) for i, v in enumerate(dd) if _num(v)]
    poly = [p.sx(pts[0][0]), p.sy(0)] + [c for i, v in pts for c in (p.sx(i), p.sy(v))] + [p.sx(pts[-1][0]), p.sy(0)]
    p.d.add(Polygon(poly, fillColor=RED, fillOpacity=0.18, strokeColor=None, strokeWidth=0))
    p.line([i for i, _ in pts], [v for _, v in pts], RED, 1.0)
    worst = min(pts, key=lambda t: t[1])
    p.d.add(Circle(p.sx(worst[0]), p.sy(worst[1]), 2.2, fillColor=RED, strokeColor=None))
    p.d.add(String(p.sx(worst[0]) + (4 if worst[0] < len(dd) * 0.7 else -4), p.sy(worst[1]) - 1, f"worst {worst[1]:.0f}%", fontName="Helvetica-Bold", fontSize=6.5, fillColor=RED, textAnchor="start" if worst[0] < len(dd) * 0.7 else "end"))
    p.date_axis(dates, 4)
    return p.d


def fan_chart(risk, w=235, h=150):
    f = risk.get("fan") or {}
    days = f.get("days") or []
    if len(days) < 3 or not f.get("p50"):
        return None
    allv = [v for k in ("p5", "p95") for v in f.get(k, []) if _num(v)]
    p = Plot(w, h, f"Possible price range over {risk.get('horizon_days', days[-1])} trading days", ml=34, mt=36)
    p.xscale(0, days[-1])
    p.yscale(min(allv) * 0.98, max(allv) * 1.02)
    p.band(days, f["p5"], f["p95"], BLUE, 0.10)
    p.band(days, f["p25"], f["p75"], BLUE, 0.20)
    p.line(days, f["p50"], BLUE, 1.5)
    if _num(f.get("price")):
        p.hline(f["price"], MUTE, label="today")
    p.legend([("Median", BLUE), ("Middle half", colors.HexColor("#A9AEEA")), ("90% range", colors.HexColor("#D6D8F6"))], y=h - 23)
    p.xlabels([(p.sx(v), f"day {v}") for v in (0, days[-1] // 2 // 3 * 3, days[-1])])
    return p.d


def risk_category_bars(risk):
    cats = (risk.get("risk") or {}).get("categories") or {}
    if not cats:
        return None
    col = lambda v: GREEN if v < 33 else AMBER if v < 66 else RED  # noqa: E731
    return hbars([(k, v, col(v)) for k, v in cats.items()], "Risk by category (0 low - 100 high)", label_w=96)


def reliability_penalties(risk):
    pen = (risk.get("reliability") or {}).get("penalties") or {}
    if not pen:
        return None
    return hbars([(k, v, AMBER if v else GREEN) for k, v in pen.items()], "What lowered reliability (points lost)", label_w=112, fmt=lambda v: f"-{v:.0f}" if v else "0")


# ---------------------------------------------------------------- assembly

def at_a_glance(risk):
    """Gauges for the headline scores plus the agents' stances (None if no risk analysis exists)."""
    out = []
    if risk:
        r, rel = risk["risk"], risk["reliability"]
        out.append(("gauges", [gauge(r["score"], r["verdict"], r["level"], title="Overall risk", note="lower is safer"),
                               gauge(rel["score"], f"{rel['level']} reliability", rel["level"], title="Reliability of this research", note="higher is more dependable")]))
    st = (risk or {}).get("stances") or {}
    if st:
        out.append(("single", stance_strip(st)))
    return out


def figures_for(agent, res):
    """Chart rows for one agent's section: a list of rows, each a list of 1 or 2 drawings. Missing data is skipped."""
    if not res:
        return []
    rows = []
    if agent == "Fundamental":
        rows.append([revenue_income_bars(res), margin_lines(res)])
    elif agent == "Technical":
        rows += [[price_chart(res)], [rsi_chart(res)]]
    elif agent == "News":
        rows.append([sentiment_donut(res), sentiment_timeline(res)])
    elif agent == "Risk":
        rows += [[risk_category_bars(res), reliability_penalties(res)], [drawdown_chart(res), fan_chart(res)]]
    out = []
    for row in rows:
        row = [d for d in row if d is not None]
        if row:
            out.append(row)
    return out
