"""Render publication-ready charts directly from stored agent observations."""
from collections import Counter
from io import BytesIO
from math import isfinite

from PIL import Image, ImageDraw, ImageFont


def finite(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and isfinite(value)


def chart_specs(report):
    charts = []

    def add(section, title, rows, x_key, fields, units, kind="line"):
        if any(finite(row.get(key)) for row in rows for key, _ in fields):
            charts.append((section, title, [str(row.get(x_key, "")) for row in rows],
                           [(label, [row.get(key) if finite(row.get(key)) else None for row in rows])
                            for key, label in fields if any(finite(row.get(key)) for row in rows)], units, kind))

    company = report.get("company") or {}
    currency = company.get("currency") or "reporting currency"
    annual = sorted(report.get("history") or [], key=lambda row: row.get("year", 0))
    add("Fundamental", "Annual financial performance", annual, "year",
        [("revenue", "Revenue"), ("net_income", "Net income")], f"{currency} millions")
    add("Fundamental", "Profitability ratios", annual, "year",
        [("roe", "ROE"), ("net_margin", "Net margin")], "Percent")
    prediction = report.get("prediction") or {}
    votes = [{"class": "Positive income" if row.get("class_id") == 1 else "Non-positive income",
              "score": row["score"] * 100} for row in prediction.get("votes") or [] if finite(row.get("score"))]
    add("Fundamental", "Profitability model class scores", votes, "class", [("score", "Model score")], "Percent", "bar")

    tech = report.get("technical") or {}
    history = tech.get("history") or []
    add("Technical", "Historical close and moving averages", history, "date",
        [("close", "Close"), ("sma20", "SMA20"), ("sma50", "SMA50"), ("sma200", "SMA200"),
         ("ema12", "EMA12"), ("ema26", "EMA26")], tech.get("currency") or currency)
    if not history:
        add("Technical", "Saved historical closing prices", (report.get("prices") or {}).get("bars") or [],
            "date", [("close", "Close")], "Dataset price units")
    add("Technical", "Relative strength index (RSI 14)", history, "date", [("rsi14", "RSI")], "Index")
    add("Technical", "MACD and signal line", history, "date",
        [("macd_value", "MACD"), ("macd_signal", "Signal")], "Price units")
    scenario = (tech.get("forecast") or {}).get("scenario") or []
    scores = [{**row, "score_pct": row["score_above"] * 100} for row in scenario if finite(row.get("score_above"))]
    add("Technical", "Conditional above-SMA50 model scores", scores, "date", [("score_pct", "Model score")], "Percent")

    news = report.get("news_sentiment") or {}
    items = news.get("items") or []
    if items:
        counts = Counter(str(item.get("sentiment") or "Unclassified").capitalize() for item in items)
        add("News and sentiment", "Saved headline sentiment distribution",
            [{"label": label, "count": count} for label, count in sorted(counts.items())],
            "label", [("count", "Headlines")], "Count", "bar")

    risk = report.get("risk_analysis") or {}
    add("Risk", "Historical drawdown and annualized volatility", risk.get("history") or [], "date",
        [("drawdown_pct", "Drawdown"), ("volatility_pct", "Annualized volatility")], "Percent")
    add("Risk", "Alternative one-session sensitivity scenarios", risk.get("scenarios") or [], "label",
        [("change_pct", "Illustrative change")], "Percent", "bar")
    supervisor = report.get("supervisor") or {}
    add("Supervisor", "Agent execution latency", supervisor.get("progress") or [], "agent",
        [("duration_ms", "Elapsed")], "Milliseconds", "bar")
    return charts


def render_chart(spec):
    section, title, labels, series, units, kind = spec
    image = Image.new("RGB", (1200, 620), "#ffffff")
    draw = ImageDraw.Draw(image)
    small = ImageFont.load_default(size=19)
    heading = ImageFont.load_default(size=31)
    palette = ["#137b79", "#315cb5", "#b67216", "#a34b92", "#587c31", "#64748b"]
    left, top, right, bottom = 135, 150, 1150, 500
    values = [value for _, entries in series for value in entries if value is not None]
    minimum, maximum = min(values), max(values)
    if kind == "bar":
        minimum, maximum = min(minimum, 0), max(maximum, 0)
    span = maximum - minimum
    padding = span * .08 if span else max(1, abs(maximum) * .08)
    minimum = minimum if kind == "bar" and minimum == 0 else minimum - padding
    maximum = maximum if kind == "bar" and maximum == 0 and minimum < 0 else maximum + padding
    if maximum == minimum:
        maximum = minimum + 1

    def number_label(value):
        if abs(value) >= 1000:
            return f"{value:,.0f}"
        if abs(value) >= 1 or value == 0:
            return f"{value:,.2f}".rstrip("0").rstrip(".")
        return f"{value:.3g}"

    def y(value):
        return bottom - (value - minimum) / (maximum - minimum) * (bottom - top)

    def x(index):
        if kind == "bar":
            return left + (index + .5) / len(labels) * (right - left)
        return (left + right) / 2 if len(labels) == 1 else left + index / (len(labels) - 1) * (right - left)

    draw.text((left, 24), title, fill="#142a40", font=heading)
    draw.text((left, 67), units, fill="#516579", font=small)
    for i in range(5):
        value = minimum + (maximum - minimum) * i / 4
        pos = y(value)
        draw.line((left, pos, right, pos), fill="#e2e8ef", width=2)
        draw.text((left - 12, pos), number_label(value), fill="#475569", font=small, anchor="rm")
    if minimum < 0 < maximum:
        draw.line((left, y(0), right, y(0)), fill="#9aabbc", width=2)
    for series_index, (label, entries) in enumerate(series):
        colour = palette[series_index % len(palette)]
        legend_x = left + (series_index % 3) * 340
        legend_y = 97 + (series_index // 3) * 25
        draw.rectangle((legend_x, legend_y, legend_x + 17, legend_y + 17), fill=colour)
        draw.text((legend_x + 25, legend_y), label, fill="#334155", font=small)
        previous = None
        for index, value in enumerate(entries):
            if value is None:
                previous = None
                continue
            point = (x(index), y(value))
            if kind == "bar":
                width = min(100, (right - left) / len(labels) * .68)
                draw.rectangle((point[0] - width / 2, min(y(0), point[1]), point[0] + width / 2,
                                max(y(0), point[1])), fill=colour)
                draw.text((point[0], point[1] - 5 if value >= 0 else point[1] + 5), number_label(value),
                          fill="#25384a", font=small, anchor="mb" if value >= 0 else "mt")
            else:
                if previous is not None:
                    draw.line((*previous, *point), fill=colour, width=4)
                if len(labels) <= 20:
                    draw.ellipse((point[0]-4, point[1]-4, point[0]+4, point[1]+4), fill=colour)
                previous = point
    tick_indices = sorted({round(i * (len(labels) - 1) / min(4, len(labels) - 1)) for i in range(min(4, len(labels) - 1) + 1)}) if len(labels) > 1 else [0]
    if kind == "bar" and len(labels) <= 6:
        tick_indices = list(range(len(labels)))
    for index in tick_indices:
        label = labels[index]
        if len(label) > 22:
            words = label.split()
            label = ("\n".join([" ".join(words[:2]), " ".join(words[2:])]) if len(words) > 2 else label)
        draw.multiline_text((x(index), bottom + 16), label, fill="#475569", font=small, anchor="ma", align="center")
    draw.text((left, 594), "Saved report observations | Model scores and scenarios are conditional", fill="#64748b", font=small, anchor="ls")
    buffer = BytesIO()
    image.save(buffer, format="PNG", optimize=True)
    return buffer.getvalue()
