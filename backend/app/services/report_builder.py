"""Report builder: supervisor output -> labelled Markdown report.

[Fact]              = data taken from a source (links, dates, provider figures)
[Calculated]        = computed by our code from that data
[AI interpretation] = readable summary written by the analysis agents
"""
from __future__ import annotations

LEGEND = (
    "**How to read this report:** `[Fact]` = data taken from a source. "
    "`[Calculated]` = computed by our code from that data. "
    "`[AI interpretation]` = a readable summary written by the analysis agents; "
    "treat it as an opinion, not as a fact."
)
DISCLAIMER = "_This is an analysis aid, not investment advice. Past prices do not predict future prices._"


def _d(x):
    return x if isinstance(x, dict) else {}


def _num(x, digits=2):
    try:
        return f"{float(x):,.{digits}f}"
    except (TypeError, ValueError):
        return "n/a"


def _pct(x, digits=1, signed=False):
    try:
        v = float(x) * 100
    except (TypeError, ValueError):
        return "n/a"
    return f"{v:+.{digits}f}%" if signed else f"{v:.{digits}f}%"


def _text(c):
    if isinstance(c, dict):
        for k in ("message", "title", "detail", "summary", "description"):
            if isinstance(c.get(k), str) and c[k].strip():
                return c[k].strip()
    return str(c)


def _summary(r):
    a = _d(r.get("assessment"))
    for k in ("summary", "overall", "headline"):
        v = a.get(k)
        if isinstance(v, str) and v.strip():
            return v.strip()
    return None


def _fundamental(r):
    v, t, q = _d(r.get("valuation")), _d(r.get("trend")), _d(r.get("data_quality"))
    cur = r.get("currency") or ""
    pe = v.get("pe")
    L = ["**Valuation** [Calculated]",
         f"- P/E: {_num(pe) if pe is not None else 'n/a (EPS not available)'}"
         + (" (our own calculation: EPS = net income / year-end shares)" if v.get('eps_derived') and pe is not None else ""),
         f"- P/B: {_num(v.get('pb'))} | ROE: {_pct(v.get('roe'))} | "
         f"Market cap: {_num(v.get('market_cap'), 0)} {cur}"]
    prov = _d(v.get("provider"))
    if prov:
        L.append(f"- Provider-reported figures [Fact]: P/E {_num(prov.get('pe'))}, "
                 f"P/B {_num(prov.get('pb'))}, ROE {_pct(prov.get('roe'))}. "
                 "These can differ from ours because the formulas and dates differ.")
    if t:
        L += ["", "**Financial trend** [Calculated]",
              f"- {t.get('from')} to {t.get('to')} ({t.get('periods')} fiscal years)",
              f"- Revenue CAGR: {_pct(t.get('revenue_cagr'))} | "
              f"Net income CAGR: {_pct(t.get('net_income_cagr'))}",
              f"- Net margin change: {_num(t.get('net_margin_change_pp'))} percentage points"]
    L += ["", f"**Data quality**: confidence {q.get('confidence', 'unknown')}"]
    for i in q.get("issues") or []:
        L.append(f"- {_text(i)}")
    s = _summary(r)
    if s:
        L += ["", "**Summary** [AI interpretation]", s]
    return L


def _technical(r):
    i = _d(r.get("indicators"))
    L = ["**Indicators** [Calculated]",
         f"- SMA 20/50/200: {_num(i.get('sma20'))} / {_num(i.get('sma50'))} / {_num(i.get('sma200'))}",
         f"- EMA 12/26: {_num(i.get('ema12'))} / {_num(i.get('ema26'))}",
         f"- RSI: {_num(i.get('rsi'), 1)}",
         f"- MACD: {_num(i.get('macd'))} | Signal: {_num(i.get('macd_signal'))} | "
         f"Histogram: {_num(i.get('macd_hist'))}",
         f"- Volatility, annualised: 20-day {_pct(i.get('hv20'))}, 60-day {_pct(i.get('hv60'))}"]
    active = [c.get("label") for c in (r.get("conditions") or [])
              if isinstance(c, dict) and c.get("active")]
    L += ["", "**Conditions detected** [Calculated]"]
    L += [f"- {x}" for x in active] or ["- None of the predefined conditions are active."]
    a = _d(r.get("assessment"))
    if a:
        L += ["", f"**Reading** [AI interpretation]: {a.get('label', 'n/a')} "
                  f"({a.get('bullish', 0)} bullish, {a.get('bearish', 0)} bearish, "
                  f"{a.get('neutral', 0)} neutral)"]
        if a.get("summary"):
            L.append(a["summary"])
    L += ["", "_Note: the 1Y return in this section looks back 252 trading days. The price data block "
              "above starts at the first close in the fetched window, so the two start dates differ._"]
    return L


def _news_line(i):
    title = str(i.get("title") or "Untitled").replace("[", "(").replace("]", ")")
    url = i.get("url")
    head = f"[{title}]({url})" if url else title
    date = str(i.get("published_at") or "")[:10] or "date unknown"
    sent = _d(i.get("sentiment")).get("label", "n/a")
    tail = ", unconfirmed" if i.get("uncertain") else ""
    return f"- {head} - {i.get('publisher') or 'unknown publisher'}, {date}, sentiment: {sent}{tail}"


def _news(r):
    items = [i for i in (r.get("items") or []) if isinstance(i, dict)]
    rel = [i for i in items if i.get("mentions_company")]
    oth = [i for i in items if not i.get("mentions_company")]
    shown = min(len(rel), 10)
    L = [f"**Stories that name the company** [Fact] (showing {shown} of {len(rel)})"]
    L += [_news_line(i) for i in rel[:10]] or ["- None found in the selected period."]
    if oth:
        L += ["", "**Related market news that does not name the company** [Fact]"]
        L += [_news_line(i) for i in oth[:5]]
    na = [s for s in (r.get("sources") or []) if isinstance(s, dict) and s.get("status") != "ok"]
    if na:
        L += ["", "**Sources not connected**"]
        L += [f"- {s.get('name')}: {s.get('detail')}" for s in na]
    s = _summary(r)
    if s:
        L += ["", "**Summary** [AI interpretation]", s]
    return L


def _risk(r):
    v, dd = _d(r.get("volatility")), _d(_d(r.get("drawdown")).get("all"))
    wd, wm = _d(v.get("worst_day")), _d(v.get("worst_month"))
    L = ["**Volatility and loss measures** [Calculated]",
         f"- Volatility, annualised: 1Y {_pct(v.get('vol_1y'))}, 20-day {_pct(v.get('vol_20d'))}, "
         f"60-day {_pct(v.get('vol_60d'))} (level: {v.get('level', 'n/a')})",
         f"- Worst day: {_pct(wd.get('value'), signed=True)} ({wd.get('date')}) | "
         f"Worst month: {_pct(wm.get('value'), signed=True)} ({wm.get('date')})",
         f"- 1-day 95% value at risk: {_pct(v.get('var_95_1d'), 2)}",
         "",
         "**Drawdown** [Calculated]",
         f"- Maximum drawdown: {_pct(dd.get('value'), signed=True)} "
         f"(peak {dd.get('peak_date')}, trough {dd.get('trough_date')})",
         f"- Current drawdown from the peak: {_pct(dd.get('current'), signed=True)} | "
         f"Recovered: {'yes' if dd.get('recovered') else 'no'}"]
    sc = [x for x in (r.get("scenarios") or []) if isinstance(x, dict)][:4]
    if sc:
        L += ["", "**Scenarios** [Calculated, illustrative only]"]
        for x in sc:
            L.append(f"- {x.get('name')}: {x.get('assumption')} "
                     f"Change {_pct(x.get('change'), signed=True)}, price {_num(x.get('price'))}.")
    gaps = r.get("data_gaps") or []
    if gaps:
        L += ["", "**Data gaps**"] + [f"- {_text(g)}" for g in gaps]
    s = _summary(r)
    if s:
        L += ["", "**Summary** [AI interpretation]", s]
    return L


SECTIONS = [
    ("fundamental", "Fundamental analysis", _fundamental),
    ("technical", "Technical analysis", _technical),
    ("news", "News and sentiment", _news),
    ("risk", "Risk analysis", _risk),
]


def _overview(ticker, agents):
    f = _d(_d(agents.get("fundamental")).get("result"))
    t = _d(_d(agents.get("technical")).get("result"))
    name = f.get("company_name") or t.get("company_name") or ticker
    L = ["## Company overview [Fact]", f"- Company: {name} ({ticker})"]
    if f.get("sector"):
        L.append(f"- Sector: {f['sector']}")
    if f.get("fiscal_year"):
        L.append(f"- Latest fiscal year used: {f['fiscal_year']}")
    return "\n".join(L)


def build_markdown(ticker, market, period, report, price_block, done, total):
    agents = _d(report.get("agents"))
    out = [f"# Research Report: {ticker}",
           f"Market: {market} | Period: {period} | Analyses completed: {done} of {total}",
           LEGEND, _overview(ticker, agents)]
    if price_block:
        out.append(price_block.strip())
    for key, title, fn in SECTIONS:
        info = agents.get(key)
        if info is None:
            continue
        lines = [f"## {title}"]
        res = info.get("result")
        if info.get("status") == "done" and isinstance(res, dict):
            try:
                lines += fn(res)
            except Exception:
                lines.append(_summary(res) or "Analysis completed, but its details could not be formatted.")
        else:
            lines.append(f"**Unavailable.** {info.get('error') or 'No data was retrieved.'}")
            lines.append("Nothing was estimated or filled in for this analysis.")
        out.append("\n".join(lines))
    out.append("## Conflicting findings")
    conflicts = report.get("conflicts") or []
    out.append("\n".join(f"- {_text(c)}" for c in conflicts) if conflicts
               else "No conflicting findings were detected between the agents.")
    if report.get("unavailable"):
        out.append("## Missing analyses\n" + "\n".join(
            f"- {u['agent'].capitalize()}: {u['reason']}" for u in report["unavailable"]))
    out.append(DISCLAIMER)
    return "\n\n".join(out)
