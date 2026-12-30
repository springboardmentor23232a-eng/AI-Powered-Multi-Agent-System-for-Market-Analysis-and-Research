"""Static charts for the PDF report, drawn server-side with matplotlib from the agents' stored outputs.

Same colours as the web app, re-stepped for a white page (lime is too pale to read as a thin line on paper, so lines use a darker
olive of the same hue and lime is kept for fills and highlights). Each chart is built on its own: a chart whose data is missing or
whose drawing fails returns a reason instead of an image, and the PDF writes "Chart not available: <reason>" in its place.
Uses matplotlib's object API (no pyplot), so it is safe in the server's worker threads.
"""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass
from datetime import date, datetime
from io import BytesIO

from app.workflow.windows import dd_window

log = logging.getLogger(__name__)

INK = "#0A0A0A"
GREY = "#6B6B6B"
GRID = "#E3E3DC"
LIME = "#D7F25A"
OLIVE = "#6F8A12"  # the lime hue, dark enough for a line on white
OLIVE_LIGHT = "#A9C23A"
OLIVE_DARK = "#3F4F0A"
UP = "#15803D"
DOWN = "#C0262D"
NEUTRAL = "#A3A39C"
SERIES = [OLIVE, INK, "#4F6D7A", "#9C5B2E", "#8A8A85", "#2F7F73"]  # comparison lines, fixed order (never cycled past 6)

WIDTH_IN, HEIGHT_IN, DPI = 7.2, 2.7, 160


@dataclass
class Chart:
    section: str  # report section id the chart belongs to (technical, risk, news, comparison, overview)
    title: str
    png: bytes | None
    note: str  # what it shows (data and basis), or why it is not available
    label: str = "Calculated"
    width: float = 1.0  # share of the page width (the radar is square, so it is drawn narrower)


def _figure(height: float = HEIGHT_IN, polar: bool = False, width: float = WIDTH_IN):
    from matplotlib.figure import Figure

    fig = Figure(figsize=(width, height), dpi=DPI)
    fig.patch.set_facecolor("white")
    ax = fig.add_subplot(111, projection="polar" if polar else None)
    if not polar:
        ax.set_facecolor("white")
        for side in ("top", "right"):
            ax.spines[side].set_visible(False)
        for side in ("left", "bottom"):
            ax.spines[side].set_color(GRID)
        ax.grid(True, color=GRID, linewidth=0.6)
        ax.set_axisbelow(True)
    ax.tick_params(colors=GREY, labelsize=7)
    return fig, ax


def _png(fig) -> bytes:
    buf = BytesIO()
    fig.savefig(buf, format="png", facecolor="white", bbox_inches="tight", pad_inches=0.06)
    return buf.getvalue()


def _d(s: str) -> date:
    return datetime.strptime(s[:10], "%Y-%m-%d").date()


def _legend(ax, n: int = 5, handles=None):
    """Below the plot, so it never covers the data."""
    kw = {"handles": handles} if handles else {}
    ax.legend(loc="upper left", bbox_to_anchor=(0, -0.12), fontsize=6.5, frameon=False, ncol=n, **kw)


def _date_axis(ax):
    from matplotlib.dates import AutoDateLocator, ConciseDateFormatter, DateFormatter, DayLocator

    lo, hi = ax.get_xlim()
    if hi - lo <= 12:  # a few days of data (e.g. news): one tick per day, no hour ticks or offset label
        ax.xaxis.set_major_locator(DayLocator(interval=max(1, round((hi - lo) / 6))))
        ax.xaxis.set_major_formatter(DateFormatter("%d %b %Y" if hi - lo <= 3 else "%d %b"))
        return
    loc = AutoDateLocator(maxticks=8)
    ax.xaxis.set_major_locator(loc)
    ax.xaxis.set_major_formatter(ConciseDateFormatter(loc))


# ----------------------------------------------------------------------------------------------------------- the charts
def price_chart(technical: dict | None, market_data: dict | None) -> tuple[bytes, str]:
    a = (technical or {}).get("analysis") or {}
    series = a.get("series") or []
    fig, ax = _figure()
    if series:
        xs = [_d(p["date"]) for p in series]
        ax.plot(xs, [p.get("close") for p in series], color=INK, linewidth=1.4, label="Close")
        for key, name, color, style in (("sma_20", "SMA 20", OLIVE_LIGHT, "-"), ("sma_50", "SMA 50", OLIVE, "-"), ("sma_200", "SMA 200", OLIVE_DARK, "-"),
                                        ("ema_12", "EMA 12", "#8A8A85", "--"), ("ema_26", "EMA 26", "#B5B5AF", "--")):
            ys = [p.get(key) for p in series]
            if any(v is not None for v in ys):
                ax.plot(xs, [math.nan if v is None else v for v in ys], color=color, linewidth=0.9, linestyle=style, label=name)
        note = f"Daily close with simple (SMA) and exponential (EMA) moving averages, {a.get('analysis_start')} to {a.get('analysis_end')} ({a.get('currency') or ''})."
    else:
        bars = [b for b in (market_data or {}).get("bars") or [] if b.get("close") is not None]
        if len(bars) < 2:
            raise ValueError("no price history was stored for this report")
        ax.plot([_d(b["date"]) for b in bars], [b["close"] for b in bars], color=INK, linewidth=1.4, label="Close")
        note = (f"Daily close, {bars[0]['date']} to {bars[-1]['date']} ({market_data.get('currency') or ''}). Moving averages are drawn when the "
                "technical analysis ran; it was not run for this request.")
    _date_axis(ax)
    _legend(ax, 6)
    return _png(fig), note


def drawdown_chart(risk: dict) -> tuple[bytes, str]:
    uw = ((risk or {}).get("drawdown") or {}).get("underwater") or {}
    dates, dd = uw.get("dates") or [], uw.get("drawdown") or []
    if len(dates) < 2:
        raise ValueError("the risk analysis stored no drawdown series")
    xs = [_d(d) for d in dates]
    ys = [v * 100 for v in dd]
    fig, ax = _figure(2.3)
    ax.fill_between(xs, ys, 0, color=DOWN, alpha=0.18, linewidth=0)
    ax.plot(xs, ys, color=DOWN, linewidth=1)
    worst = risk["drawdown"].get("max_drawdown")
    if worst is not None:
        ax.axhline(worst * 100, color=GREY, linewidth=0.7, linestyle=":")
        ax.annotate(f"worst {worst * 100:.1f}% ({dd_window(risk['drawdown'])})", (xs[0], worst * 100), fontsize=6.5, color=GREY, va="bottom")
    ax.set_ylabel("% below previous peak", fontsize=7, color=GREY)
    _date_axis(ax)
    return _png(fig), (f"How far the close was below its running peak each day, {dd_window(risk['drawdown'])} "
                       f"({risk['drawdown'].get('period_used', '')}).")


def sentiment_chart(news: dict, market_data: dict | None) -> tuple[bytes, str]:
    items = [i for i in (news or {}).get("items") or [] if i.get("published_at") and (i.get("sentiment") or {}).get("label")]
    if not items:
        raise ValueError("no dated news items with a sentiment reading")
    days: dict[date, dict[str, int]] = {}
    for i in items:
        d = _d(i["published_at"])
        days.setdefault(d, {"positive": 0, "negative": 0, "neutral": 0})
        lab = i["sentiment"]["label"]
        days[d][lab if lab in ("positive", "negative") else "neutral"] += 1
    xs = sorted(days)
    pos = [days[d]["positive"] for d in xs]
    neg = [days[d]["negative"] for d in xs]
    neu = [days[d]["neutral"] for d in xs]
    fig, ax = _figure()
    ax.bar(xs, pos, color=UP, width=0.8, label="Positive")
    ax.bar(xs, neu, bottom=pos, color=NEUTRAL, width=0.8, label="Neutral")
    ax.bar(xs, neg, bottom=[p + n for p, n in zip(pos, neu)], color=DOWN, width=0.8, label="Negative")
    ax.set_ylabel("items per day", fontsize=7, color=GREY)
    ax.yaxis.get_major_locator().set_params(integer=True)
    bars = [b for b in (market_data or {}).get("bars") or [] if b.get("close") is not None and xs[0] <= _d(b["date"]) <= xs[-1]]
    note = f"Each day's news items by sentiment ({len(items)} items, {xs[0]} to {xs[-1]})."
    if len(bars) >= 2:
        ax2 = ax.twinx()
        ax2.plot([_d(b["date"]) for b in bars], [b["close"] for b in bars], color=INK, linewidth=1.1, label="Close")
        ax2.tick_params(colors=GREY, labelsize=7)
        for side in ("top", "left", "bottom"):
            ax2.spines[side].set_visible(False)
        ax2.spines["right"].set_color(GRID)
        ax2.set_ylabel(f"close ({market_data.get('currency') or ''})", fontsize=7, color=GREY)
        note += " The black line is the daily close on the right-hand scale."
        h1, _ = ax.get_legend_handles_labels()
        h2, _ = ax2.get_legend_handles_labels()
        _date_axis(ax)
        _legend(ax, 4, h1 + h2)
        return _png(fig), note
    note += f" No close line: {len(bars)} trading day(s) with a close in this news window (needs two)."
    _date_axis(ax)
    _legend(ax, 4)
    return _png(fig), note


RADAR_AXES = ["Volatility", "Drawdown", "Financial flags", "Sector", "Conflicting findings"]


def radar_values(risk: dict) -> list[tuple[str, float, str]]:
    """(axis, 0-100, basis): each factor's points / its maximum from the risk agent's points table; data quality from the
    reliability penalty points. Used by the PDF and mirrored by the web radar."""
    rows = {r["factor"]: r for r in ((risk or {}).get("overall_risk") or {}).get("rows") or []}
    out = []
    for name in RADAR_AXES:
        r = rows.get(name)
        if r and r.get("max_points"):
            out.append((name, 100 * r["points"] / r["max_points"], f"{r['points']}/{r['max_points']} points"))
    rel = (risk or {}).get("reliability") or {}
    mx = sum(r.get("max_points") or 0 for r in rel.get("rows") or [])
    if mx:
        out.append(("Data quality", 100 * (rel.get("penalty") or 0) / mx, f"{rel.get('penalty') or 0}/{mx} penalty points"))
    return out


def radar_chart(risk: dict) -> tuple[bytes, str]:
    vals = radar_values(risk)
    if len(vals) < 3:
        raise ValueError("the risk points table has fewer than three factors")
    fig, ax = _figure(3.6, polar=True, width=4.6)
    n = len(vals)
    angles = [2 * math.pi * k / n for k in range(n)] + [0]
    ys = [v for _, v, _ in vals] + [vals[0][1]]
    ax.plot(angles, ys, color=OLIVE, linewidth=1.4)
    ax.fill(angles, ys, color=LIME, alpha=0.45)
    ax.set_xticks(angles[:-1])
    ax.set_xticklabels([f"{a}\n{b}" for a, _, b in vals], fontsize=6.5, color=INK)
    ax.set_ylim(0, 100)
    ax.set_yticks([25, 50, 75, 100])
    ax.set_yticklabels(["25", "50", "75", "100"], fontsize=6, color=GREY)
    ax.grid(color=GRID)
    level = (risk.get("overall_risk") or {}).get("level")
    return _png(fig), (f"Each axis = the factor's points as a share of its maximum in the risk agent's points table (0 = no points, 100 = the "
                       f"maximum); data quality = the reliability penalty points. Overall risk level: {level}.")


def scenario_chart(risk: dict) -> tuple[bytes, str]:
    sc = (risk or {}).get("scenarios") or {}
    bands = sc.get("bands") or []
    if not sc.get("available") or not bands:
        raise ValueError(sc.get("unavailable_reason") or "no scenario ranges were calculated")
    last = sc["last_close"]
    xs = [0] + [b["trading_days"] for b in bands]
    bull = [last] + [b["bull_price"] for b in bands]
    base = [last] + [b["base_price"] for b in bands]
    bear = [last] + [b["bear_price"] for b in bands]
    fig, ax = _figure(2.5)
    ax.fill_between(xs, bear, bull, color=LIME, alpha=0.35, linewidth=0, label="Bear to bull range")
    ax.plot(xs, bull, color=UP, linewidth=1, label="Bull (90th percentile)")
    ax.plot(xs, base, color=INK, linewidth=1.2, label="Base (median)")
    ax.plot(xs, bear, color=DOWN, linewidth=1, label="Bear (10th percentile)")
    for b in bands:
        ax.annotate(f"{b['horizon']}: {b['bear_price']:,.0f} / {b['base_price']:,.0f} / {b['bull_price']:,.0f}", (b["trading_days"], b["bull_price"]),
                    xytext=(-4, 6), textcoords="offset points", fontsize=6, color=GREY, ha="right", va="bottom")
    ax.margins(y=0.18)
    ax.set_xlabel("trading days ahead", fontsize=7, color=GREY)
    ax.set_ylabel(f"price ({sc.get('currency') or ''})", fontsize=7, color=GREY)
    _legend(ax, 4)
    return _png(fig), (f"Historical ranges, not forecasts: the 10th, 50th and 90th percentile of past {', '.join(b['horizon'] for b in bands)} returns "
                       f"({bands[0].get('sample_period', '')}) applied to the last close {last:,.2f}.")


def comparison_chart(comparison: dict) -> tuple[bytes, str]:
    stocks = [s for s in (comparison or {}).get("stocks") or [] if s.get("series")]
    if len(stocks) < 2:
        raise ValueError("fewer than two companies have a price series")
    fig, ax = _figure()
    for k, s in enumerate(stocks[: len(SERIES)]):
        pts = [p for p in s["series"] if p.get("rebased") is not None]
        ax.plot([_d(p["date"]) for p in pts], [p["rebased"] for p in pts], color=SERIES[k], linewidth=1.3, label=s["ticker"])
    ax.axhline(100, color=GREY, linewidth=0.6, linestyle=":")
    ax.set_ylabel("rebased (start = 100)", fontsize=7, color=GREY)
    _date_axis(ax)
    _legend(ax, 6)
    return _png(fig), f"Each company's close divided by its first close of the period x 100 ({comparison.get('period')}), so the lines show % change."


# ----------------------------------------------------------------------------------------------------------- assembly
def _one(section: str, title: str, fn, *args) -> Chart:
    try:
        png, note = fn(*args)
        return Chart(section, title, png, note, width=0.62 if fn is radar_chart else 1.0)
    except Exception as exc:  # a chart must never stop the PDF
        log.info("PDF chart '%s' not drawn: %s", title, exc)
        return Chart(section, title, None, str(exc) or type(exc).__name__)


def build_charts(results: dict[str, dict | None], mode: str, roles: dict[str, str] | None = None) -> list[Chart]:
    """The charts for this report's requested sections (4-6 for a full analysis), each with its section id."""
    roles = roles or {}
    ran = lambda step: roles.get(step, "requested") != "not_needed"  # noqa: E731
    md, tech, news, risk, cmp = (results.get(k) for k in ("market_data", "technical_analysis", "news_analysis", "risk_analysis", "comparison_agent"))
    charts: list[Chart] = []
    if mode == "comparison":
        charts.append(_one("comparison", "Performance rebased to 100", comparison_chart, cmp))
        return charts
    if tech and ran("technical"):
        charts.append(_one("technical", "Price with moving averages", price_chart, tech, md))
    elif md:
        charts.append(_one("overview", "Price history", price_chart, None, md))
    if news and ran("news"):
        charts.append(_one("news", "News sentiment by day", sentiment_chart, news, md))
    if risk and ran("risk"):
        charts.append(_one("risk", "Drawdown from previous peak", drawdown_chart, risk))
        charts.append(_one("risk", "Risk profile (points table)", radar_chart, risk))
        charts.append(_one("risk", "Scenario ranges (1 and 3 months)", scenario_chart, risk))
    return charts
