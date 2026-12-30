"""Excel export of a research task: the report's evidence as sheets (openpyxl).

Every sheet is one table: a bold, frozen header row, set column widths, numbers stored as numbers (percentages with a percent
format, dates as dates). A part that is not available shows one row saying so and why; nothing is filled in.
"""

import io
import re
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from app.workflow.windows import VOL_1Y, dd_window, tech_window

PCT, NUM2, NUM4, INT, DATE = "0.0%", "#,##0.00", "0.0000", "#,##0", "yyyy-mm-dd"
HEAD_FILL = PatternFill("solid", fgColor="D7F25A")
SHEETS = ["Summary", "Process", "Comparison", "Prices", "Technical", "Fundamentals", "News", "Risk", "Scenarios", "Conflicts", "Data issues", "Sources"]


@dataclass
class F:
    """A cell value with its number format."""

    v: Any
    fmt: str | None = None


def _d(value: Any) -> Any:
    """ISO date / datetime text -> a real date (or the text unchanged)."""
    if isinstance(value, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}([T ][\d:.+\-Zz]*)?", value):
        try:
            dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
            return dt.replace(tzinfo=None) if "T" in value or " " in value else dt.date()
        except ValueError:
            return value
    return value


def _clean(v: Any) -> Any:
    if isinstance(v, (list, dict)):
        return "; ".join(str(x) for x in v) if isinstance(v, list) else str(v)
    return v


def _sheet(wb: Workbook, name: str, headers: list[str], rows: list[list[Any]], empty_note: str | None = None) -> None:
    ws = wb.create_sheet(name)
    ws.append(headers)
    for c in ws[1]:
        c.font = Font(bold=True)
        c.fill = HEAD_FILL
        c.alignment = Alignment(vertical="center", wrap_text=True)
    if not rows:
        rows = [[empty_note or "Not available"] + [None] * (len(headers) - 1)]
    row_no = 1  # a counter: ws.max_row scans every cell on the sheet, so reading it per row made large sheets very slow
    for r in rows:
        ws.append([None] * len(r))
        row_no += 1
        for i, v in enumerate(r, 1):
            cell = ws.cell(row=row_no, column=i)
            fmt = None
            if isinstance(v, F):
                v, fmt = v.v, v.fmt
            v = _clean(v)
            if isinstance(v, datetime) and v.tzinfo is not None:
                v = v.replace(tzinfo=None)  # Excel has no time zones (all stored times are UTC)
            if isinstance(v, (date, datetime)) or (isinstance(v, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}.*", v)):
                v = _d(v)
                fmt = fmt or (DATE if isinstance(v, date) and not isinstance(v, datetime) else "yyyy-mm-dd hh:mm")
            if isinstance(v, bool):
                v = "yes" if v else "no"
            cell.value = v
            if fmt and v is not None:
                cell.number_format = fmt
            elif isinstance(v, float):
                cell.number_format = NUM4 if abs(v) < 10 else NUM2
            elif isinstance(v, int):
                cell.number_format = INT if abs(v) >= 1000 else "0"
    ws.freeze_panes = "A2"
    for i, h in enumerate(headers, 1):
        longest = max([len(str(h))] + [len(str(c.value)) for c in ws[get_column_letter(i)][1:60] if c.value is not None])
        ws.column_dimensions[get_column_letter(i)].width = min(max(10, longest + 2), 70)
    for row in ws.iter_rows(min_row=2):
        for c in row:
            if isinstance(c.value, str) and len(c.value) > 70:
                c.alignment = Alignment(wrap_text=True, vertical="top")


def _na(out: dict | None, why: dict[str, str], agent: str) -> str:
    return f"Not available: {why.get(agent, 'this analysis did not run')}"


def report_sources(task, report: dict | None) -> list[dict[str, Any]]:
    """The numbered sources of the report ([S1], [S2]...), so the Excel Sources sheet uses the report's numbering. Without a stored
    report-agent output (older tasks) the stored source documents are numbered in the same order the report agent uses."""
    if report and report.get("sources"):
        return report["sources"]
    from app.workflow.report_sections import NEWS_TYPES
    rank = {"company_profile": 0, "price_history": 1, "benchmark_history": 2, "financial_statements": 3, "fx_rate": 4}
    docs = sorted(enumerate(task.source_documents), key=lambda p: (rank.get(p[1].source_type, 5 if p[1].source_type in NEWS_TYPES else 4), p[0]))
    return [{"id": f"S{k + 1}", "type_label": d.source_type, "source_type": d.source_type, "title": d.title, "publisher": None, "url": d.source_url,
             "published_at": d.published_at, "data_as_of": d.data_as_of, "retrieved_at": d.retrieved_at, "content_hash": d.content_hash}
            for k, (_, d) in enumerate(docs)]


SECTIONS_AND_AGENTS = "Sections and agents"


def section_agents(report: dict | None) -> list[list[str]]:
    """[section title, 'Risk analysis agent (The risk officer) + Supervisor (The manager)'] for every part of the report."""
    if not report:
        return []

    def who(authors: list[dict]) -> str:
        return " + ".join(f"{a['name']} ({a['role_name']})" + (f" - {a['note']}" if a.get("note") else "") for a in authors)

    rows = [["Executive summary", who(report.get("summary_authors") or [])]] if report.get("summary_authors") else []
    rows += [[s["title"], who(s["authors"])] for s in report.get("sections", []) if s.get("authors")]
    if report.get("sources_authors"):
        rows.append(["Sources", who(report["sources_authors"])])
    return rows


def build_xlsx(task, results: dict[str, dict | None], failures: dict[str, str], report: dict | None = None) -> bytes:
    """task: ResearchTask with request, steps, source_documents, report loaded. results: agent name -> output_json (None if failed).
    report: the Report Generation Agent's output (its numbered sources and executive summary)."""
    report = report or results.get("report_agent")
    md, tech, fund = results.get("market_data"), results.get("technical_analysis"), results.get("fundamental_analysis")
    news, risk = results.get("news_analysis"), results.get("risk_analysis")
    req = task.request
    plan = (req.plan if req else None) or {}
    roles = {s["step"]: s.get("role") or "requested" for s in plan.get("steps", [])}
    comparing = plan.get("mode") == "comparison"
    cmp_out = results.get("comparison_agent")

    def needed(step: str) -> bool:
        return roles.get(step, "requested") != "not_needed"

    skipped = [st for st in ("technical", "fundamental", "news", "risk") if not needed(st)] if not comparing else []
    wb = Workbook()
    wb.remove(wb.active)

    # ---- Summary
    parsed = (req.parsed if req else {}) or {}
    rows: list[list[Any]] = [["Company", task.company_name or task.ticker], ["Ticker", task.ticker], ["Market", task.market],
                             ["Analysis period", task.requested_period], ["Task status", task.status],
                             ["Request (as typed)", (req.request_text if req and req.request_text else "structured form")],
                             ["Understood", parsed.get("understood")], ["Assumptions", parsed.get("assumptions")],
                             ["Focus", ", ".join(parsed.get("focus") or []) or "full analysis"],
                             ["Scope", plan.get("scope") or "Full analysis"],
                             ["Not requested", ", ".join(skipped) if skipped else None],
                             ["Report status", (req.report_note or req.report_status) if req else None]]
    if risk:
        rows += [["Overall risk level", risk["overall_risk"]["level"]],
                 ["Risk points", F(risk["overall_risk"]["total_points"], "0")], ["Risk points maximum", F(risk["overall_risk"]["max_points"], "0")],
                 ["Research reliability", risk["reliability"]["level"]]]
    elif needed("risk") and not comparing:
        rows += [["Overall risk level", _na(risk, failures, "risk_analysis")]]
    for f_ in (report or {}).get("executive_summary", []):
        rows.append([f"Key finding: {f_['topic']}", f"{f_['text']} ({ {'fact': 'Fact', 'calculated': 'Calculated', 'interpretation': 'Automated interpretation'}[f_['label']] }; "
                     f"sources {', '.join(f_['citations']) or 'none'})"])
    rows += [["Task started", task.started_at], ["Task completed", task.completed_at],
             ["Disclaimer", "For research and education. Not investment advice."]]
    authored = section_agents(report)
    if authored:
        rows += [[None, None], [SECTIONS_AND_AGENTS, "Prepared by (role)"]] + authored
    _sheet(wb, "Summary", ["Item", "Value"], rows)
    ws_sum = wb["Summary"]
    for r in ws_sum.iter_rows(min_col=1, max_col=2):
        if r[0].value == SECTIONS_AND_AGENTS:
            for c in r:
                c.font = Font(bold=True)
                c.fill = HEAD_FILL

    # ---- Process
    prow = []
    for s in sorted(task.steps, key=lambda r: r.step_id):
        v = s.validation or {}
        prow.append([s.step, s.agent, roles.get(s.step) or ("required" if s.required else "optional"), s.status, F(s.attempts, "0"), v.get("status"),
                     "; ".join(i["detail"] for i in v.get("issues", [])) or None,
                     "; ".join(f"#{a['n']} {a['outcome']}" + (f" ({a.get('kind')}: {a.get('error')})" if a.get("error") else "") for a in (s.attempt_log or [])) or None,
                     s.started_at, s.finished_at, F(s.duration_ms, "0") if s.duration_ms is not None else None, s.output_summary or s.error_message])
    _sheet(wb, "Process", ["Step", "Agent", "Role", "Status", "Attempts", "Validation", "Validation issues", "Attempt log", "Started", "Finished",
                           "Duration (ms)", "Summary / reason"], prow)

    # ---- Comparison (only when the request compared companies)
    if comparing:
        if cmp_out:
            cols = cmp_out["companies"]
            crows = []
            for r in cmp_out["rows"]:
                if not any(v is not None for v in r["values"].values()):
                    continue
                fmt = {"pct": PCT, "x": NUM2, "num": NUM2}.get(r["fmt"])
                crows.append([next(g["title"] for g in cmp_out["groups"] if g["key"] == r["group"]), r["label"], r["basis"]]
                             + [F(r["values"].get(c["ticker"]), fmt) if fmt and r["values"].get(c["ticker"]) is not None else r["values"].get(c["ticker"]) for c in cols])
            for n in cmp_out["notes"]:
                crows.append(["Note", n, None] + [None] * len(cols))
            _sheet(wb, "Comparison", ["Group", "Measure", "Basis"] + [c["ticker"] + ("" if c["status"] == "ok" else " (unavailable)") for c in cols], crows)
        else:
            _sheet(wb, "Comparison", ["Group", "Measure", "Basis"], [], _na(None, failures, "comparison_agent"))

    # ---- Prices
    if comparing:
        prow2 = []
        for key, out in results.items():
            if (key == "market_data" or key.startswith("market_data:")) and out:
                src = out.get("source", {})
                prow2 += [[out["ticker"], b["date"], F(b["open"], NUM2), F(b["high"], NUM2), F(b["low"], NUM2), F(b["close"], NUM2), F(b["volume"], INT),
                           out.get("currency"), src.get("title"), src.get("url")] for b in out["bars"]]
        _sheet(wb, "Prices", ["Ticker", "Date", "Open", "High", "Low", "Close", "Volume", "Currency", "Source", "Source URL"], prow2,
               "Not available: no company had price data")
    elif md:
        src = md.get("source", {})
        cur = md.get("currency")
        _sheet(wb, "Prices", ["Date", "Open", "High", "Low", "Close", "Volume", "Currency", "Source", "Source URL"],
               [[b["date"], F(b["open"], NUM2), F(b["high"], NUM2), F(b["low"], NUM2), F(b["close"], NUM2), F(b["volume"], INT), cur, src.get("title"), src.get("url")]
                for b in md["bars"]])
    else:
        _sheet(wb, "Prices", ["Date", "Open", "High", "Low", "Close", "Volume", "Currency", "Source", "Source URL"], [], _na(md, failures, "market_data"))

    # ---- Technical
    trows: list[list[Any]] = []
    if tech:
        a = tech["analysis"]
        L, T = a["latest"], a["trend"]
        for k, label in (("close", "Close"), ("sma_20", "SMA 20"), ("sma_50", "SMA 50"), ("sma_200", "SMA 200"), ("ema_12", "EMA 12"), ("ema_26", "EMA 26"),
                         ("rsi_14", "RSI (14)"), ("macd", "MACD"), ("macd_signal", "MACD signal"), ("macd_hist", "MACD histogram")):
            trows.append(["Indicator (latest)", label, F(L.get(k), NUM2 if k not in ("macd", "macd_signal", "macd_hist") else NUM4), L.get("date"), None])
        trows.append(["Indicator (latest)", "Volatility 20-day (annualised)", F(L.get("volatility_20d"), PCT), L.get("date"), None])
        for k, label, fmt in (("period_return", "Period return", PCT), ("annualized_trend", "Trend line (annualised)", PCT), ("trend_r2", "Trend R-squared", NUM4),
                              ("period_volatility", f"Volatility, annualised ({tech_window(a)})", PCT), ("max_drawdown", f"Max drawdown ({tech_window(a)})", PCT),
                              ("high_52w", "52-week high", NUM2), ("low_52w", "52-week low", NUM2), ("pct_from_52w_high", "From 52-week high", PCT),
                              ("pct_from_52w_low", "From 52-week low", PCT)):
            trows.append(["Trend", label, F(T.get(k), fmt), f"{a['analysis_start']} to {a['analysis_end']}", T.get("direction") if k == "period_return" else None])
        for c in a["conditions"]:
            trows.append(["Condition", c["name"], F(c.get("value"), NUM4) if c.get("value") is not None else None, c["status"], f"{c['signal']}: {c['detail']}"])
        trows.append(["Signals", "Overall signal", a["signals"]["overall_signal"], None,
                      f"{len(a['signals']['bullish'])} bullish, {len(a['signals']['bearish'])} bearish"])
        if a.get("ml_trend"):
            m = a["ml_trend"]
            trows.append(["Trend model", "20-day trend", m.get("display") or m.get("label"), None, f"confidence {m.get('confidence')}" if m.get("confidence") is not None else None])
    _sheet(wb, "Technical", ["Section", "Item", "Value", "Date / window / status", "Detail"], trows, _na(tech, failures, "technical_analysis"))

    # ---- Fundamentals
    frows: list[list[Any]] = []
    fheaders = ["Metric"]
    if fund:
        years = fund["metrics"]["years"]
        fheaders = ["Metric"] + [y["period_end"] for y in years]
        spec = [("Revenue", "revenue", NUM2), ("Gross profit", "gross_profit", NUM2), ("Operating income", "operating_income", NUM2),
                ("Net income", "net_income", NUM2), ("Shareholders' equity", "shareholders_equity", NUM2), ("Total debt", "total_debt", NUM2),
                ("Free cash flow", "free_cash_flow", NUM2), ("Gross margin", "gross_margin", PCT), ("Operating margin", "operating_margin", PCT),
                ("Net margin", "net_margin", PCT), ("ROE", "roe", PCT), ("ROA", "roa", PCT), ("Debt-to-equity", "debt_to_equity", NUM2),
                ("Current ratio", "current_ratio", NUM2), ("Interest coverage", "interest_coverage", NUM2), ("EPS", "eps", NUM4),
                ("Revenue growth", "revenue_growth", PCT), ("Net income growth", "net_income_growth", PCT)]
        for label, key, fmt in spec:
            frows.append([label] + [F(y.get(key), fmt) if y.get(key) is not None else None for y in years])
        val = fund["metrics"]["valuation"]
        na = f"not available: {val['unavailable_reason']}" if val.get("unavailable_reason") else None
        for label, key, fmt in (("P/E (valuation)", "pe_ratio", NUM2), ("P/B (valuation)", "pb_ratio", NUM2), ("Market cap (valuation)", "market_cap", NUM2)):
            missing = na if key in ("pe_ratio", "pb_ratio") else None
            frows.append([label, F(val.get(key), fmt) if val.get(key) is not None else missing] + [None] * (len(years) - 1))
        if val.get("basis"):  # how P/E and P/B were calculated, e.g. converted at an exchange rate (cited under Sources)
            frows.append(["P/E and P/B basis", val["basis"]] + [None] * (len(years) - 1))
        if val.get("fx_rate"):
            frows.append([f"Exchange rate {val.get('fx_pair')} ({val.get('fx_date')})", F(val["fx_rate"], NUM4)] + [None] * (len(years) - 1))
    _sheet(wb, "Fundamentals", fheaders if fund else ["Metric", "Value"], frows, _na(fund, failures, "fundamental_analysis"))

    # ---- News
    nrows = []
    if news:
        for i in news["items"]:
            nrows.append([i.get("published_at"), i["title"], i.get("publisher"), i.get("url"), i["sentiment"]["label"],
                          F(i["sentiment"].get("score"), NUM4), ", ".join(i.get("events") or []), i.get("content_type")])
    _sheet(wb, "News", ["Date", "Headline", "Publisher", "Link", "Sentiment", "Sentiment score", "Events", "Type"], nrows,
           "No news items: " + (failures.get("news_analysis") or "no relevant recent news was found") + ". Nothing was invented.")

    # ---- Risk
    rr: list[list[Any]] = []
    if risk:
        v, d, ov, rel = risk["volatility"], risk["drawdown"], risk["overall_risk"], risk["reliability"]
        for label, key in (("Volatility 20-day", "vol_20d"), ("Volatility 60-day", "vol_60d"), (f"Volatility ({VOL_1Y})", "vol_1y"), ("Downside deviation (1y)", "downside_deviation_1y")):
            rr.append(["Volatility", label, F(v.get(key), PCT), None, v["period_used"]])
        rr.append(["Volatility", "Volatility level", v["level"], None, v["level_basis"]])
        rr.append(["Volatility", "1-day historical VaR 95%", F(v.get("var_95_1d"), "0.00%"), None, f"{v['var_window_days']} trading days"])
        b = v["benchmark"]
        if b["status"] == "available":
            rr += [["Benchmark", f"Beta vs {b['name']}", F(b["beta"], NUM2), None, f"{b['aligned_days']} aligned days"],
                   ["Benchmark", "Correlation", F(b["correlation"], NUM2), None, None],
                   ["Benchmark", "Index volatility (1y)", F(b["benchmark_vol_1y"], PCT), None, None],
                   ["Benchmark", "Volatility ratio (stock / index)", F(b["vol_ratio"], NUM2), None, None]]
        else:
            rr.append(["Benchmark", "Index comparison", "Not available", None, b.get("reason")])
        rr.append(["Drawdown", f"Maximum drawdown ({dd_window(d)})", F(d.get("max_drawdown"), PCT), None, d["period_used"]])
        if d.get("worst"):
            w = d["worst"]
            rr.append(["Drawdown", "Worst: peak date", w["peak_date"], None, f"trough {w['trough_date']}; " + (f"recovered {w['recovery_date']}" if w["recovered"] else "not recovered")])
        rr.append(["Drawdown", "Current drawdown from 1-year high", F(d.get("current_drawdown_from_1y_high"), PCT), None, f"1-year high {d.get('high_1y_date')}"])
        for e in d.get("top", [])[:3]:
            rr.append(["Drawdown", f"Drawdown {e['peak_date']} to {e['trough_date']}", F(e["depth"], PCT), None, "recovered " + str(e["recovery_date"]) if e["recovered"] else "not recovered"])
        for r in ov["rows"]:
            rr.append(["Risk points", r["factor"], F(r["points"], "0"), F(r["max_points"], "0"), r["reason"]])
        rr.append(["Risk points", f"Overall: {ov['level']}", F(ov["total_points"], "0"), F(ov["max_points"], "0"), "; ".join(ov["level_table"])])
        for r in rel["rows"]:
            rr.append(["Reliability penalty", r["factor"], F(r["points"], "0"), F(r["max_points"], "0"), r["reason"]])
        rr.append(["Reliability penalty", f"Overall: {rel['level']}", F(rel["penalty"], "0"), None, "; ".join(rel["level_table"])])
        for f_ in risk["financial_risks"]:
            rr.append(["Financial risk check", f_["name"], F(f_["value"], NUM2) if isinstance(f_.get("value"), (int, float)) else f_.get("value_text"),
                       f_["status"] + (f" / {f_['severity']}" if f_["status"] == "flagged" else ""), f_["explanation"]])
        for t in risk["top_risks"]:
            rr.append(["Top risk", t["title"], t["severity"], None, t["detail"]])
    _sheet(wb, "Risk", ["Section", "Item", "Value", "Max / status", "Detail"], rr, _na(risk, failures, "risk_analysis"))

    # ---- Scenarios
    srows = []
    if risk and risk["scenarios"].get("available"):
        sc = risk["scenarios"]
        for b in sc["bands"]:
            srows.append([f"Historical range, {b['horizon']}", F(b["bear_return"], PCT), F(b["base_return"], PCT), F(b["bull_return"], PCT),
                          F(b["bear_price"], NUM2), F(b["base_price"], NUM2), F(b["bull_price"], NUM2), b["sample_period"] + f" ({b['samples']} samples)"])
        for s in sc["stress_tests"]:
            srows.append([f"Stress test: {s['name']}", F(s.get("move"), PCT) if s["status"] == "computed" else None, None, None,
                          F(s.get("price"), NUM2) if s["status"] == "computed" else None, None, None, s["explanation"]])
        for t in sc["triggers"]:
            srows.append(["What could change this", None, None, None, None, None, None, t])
    _sheet(wb, "Scenarios", ["Scenario", "Bear / move", "Base", "Bull", "Bear price", "Base price", "Bull price", "Basis / note"], srows,
           "Not available: " + (risk["scenarios"].get("unavailable_reason") if risk and risk["scenarios"].get("unavailable_reason") else _na(risk, failures, "risk_analysis")))

    # ---- Conflicts
    crow = []
    if risk:
        for c in risk["conflicts"]["conflicts"]:
            second = c.get("second")
            crow.append([c["severity"], c["kind"], "Risk agent", f"{c['first']['agent']} ({c['first']['stance']}): {c['first']['statement']}",
                         f"{second['agent']} ({second['stance']}): {second['statement']}" if second else None, c["why_it_matters"]])
    for c in (req.supervisor_conflicts if req and req.supervisor_conflicts else []):
        crow.append([c["severity"], c["kind"], "Supervisor", c["summary"], None, c["why_it_matters"]])
    _sheet(wb, "Conflicts", ["Severity", "Kind", "Found by", "Finding", "Versus", "Why it matters"], crow,
           "No disagreements or consistency issues were found between the findings.")

    # ---- Data issues
    irows: list[list[Any]] = []
    if md:
        for i in md["validation"]["issues"]:
            irows.append(["Market data", i["severity"], i["check"], i["message"], None, i.get("date")])
    if fund:
        for i in fund["metrics"]["issues"]:
            irows.append(["Fundamental analysis", i["severity"], i["field"], i["message"], None, None])
    if risk:
        for i in risk["data_issues"]:
            irows.append(["Risk analysis", i["severity"], i["what"], i["detail"], i["effect"], None])
    for s in task.steps:
        for i in (s.validation or {}).get("issues", []):
            irows.append(["Supervisor validation: " + s.step, i["severity"], i["check"], i["detail"], None, None])
        if s.status in ("unavailable", "failed") and s.error_message:
            irows.append(["Supervisor: " + s.step, s.status, "step", s.error_message, "Nothing was estimated or invented for this step", None])
    _sheet(wb, "Data issues", ["Source", "Severity", "Check", "Detail", "Effect", "Date"], irows, "No data issues were recorded.")

    # ---- Sources
    _sheet(wb, "Sources", ["ID", "Type", "Title", "Publisher", "URL", "Published", "Data as of", "Retrieved", "Content hash"],
           [[s["id"], s.get("type_label") or s.get("source_type"), s["title"], s.get("publisher"), s.get("url"), s.get("published_at"),
             s.get("data_as_of"), s.get("retrieved_at"), s.get("content_hash")] for s in report_sources(task, report)], "No sources were stored.")
    drop = [n for n, st in (("Technical", "technical"), ("Fundamentals", "fundamental"), ("News", "news"), ("Risk", "risk"), ("Scenarios", "risk")) if not needed(st)]
    if comparing:
        drop += [n for n in ("Technical", "Fundamentals", "News", "Risk", "Scenarios", "Conflicts") if n not in drop]
    elif not needed("risk") and not (req and req.supervisor_conflicts):
        drop.append("Conflicts")  # nothing to say: the cross-check belongs to the risk analysis
    if not comparing:
        drop.append("Comparison")
    for n in drop:  # sections that were not needed for this request are left out of the workbook
        if n in wb.sheetnames:
            wb.remove(wb[n])
    assert [w.title for w in wb.worksheets] == [n for n in SHEETS if n not in drop]
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
