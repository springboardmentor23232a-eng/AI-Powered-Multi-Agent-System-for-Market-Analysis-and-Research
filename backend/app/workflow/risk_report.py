"""Markdown sections for the Risk Agent (Module 6): 'Conflicting findings' and 'Risk assessment'.

Uses only constructs the PDF builder understands (headings, bullets, tables, bold). Whole-line italics are avoided because
the PDF drops them. Fact / Calculated / Automated interpretation labels follow the news section.
"""

from app.risk.text import plural
from app.workflow.report import _num, _pct

LABELS = ("**Labels:** **Fact** = retrieved from the data provider, with its date. **Calculated** = computed by code from "
          "that data. **Automated interpretation** = levels, explanations and cross-checks produced by fixed rules.")
NOT_ADVICE = "Risk analysis describes historical and reported data. It is not investment advice."


def _cell(text) -> str:
    return str(text if text is not None else "n/a").replace("|", "/").replace("\n", " ")


def _table(header: list[str], rows: list[list]) -> list[str]:
    out = ["| " + " | ".join(header) + " |", "|" + "|".join("---" for _ in header) + "|"]
    out += ["| " + " | ".join(_cell(c) for c in r) + " |" for r in rows]
    return out + [""]


def _day(iso: str | None) -> str:
    return iso or "n/a"


def conflicts_section(risk: dict | None, failures: dict, limitations: list[str], supervisor_found: list[dict] | None = None) -> list[str]:
    """Disagreements between findings, each marked with who found it: the Risk agent or the Supervisor."""
    lines = ["## Conflicting findings", ""]
    supervisor_found = supervisor_found or []
    if risk is None:
        lines += [f"The cross-check between agents is unavailable: {failures.get('risk_analysis', 'risk analysis did not run')}.", ""]
        limitations.append("The risk analysis could not be completed, so disagreements between agents were not checked.")
    else:
        rep = risk["conflicts"]
        total = len(rep["conflicts"]) + len(supervisor_found)
        lines += [f"**Automated interpretation:** {total} disagreement(s) or consistency issue(s) found. "
                  f"{rep['summary']}" if supervisor_found else f"**Automated interpretation:** {rep['summary']}", ""]
        for c in rep["conflicts"]:
            first, second = c["first"], c.get("second")
            lines.append(f"- **{c['severity'].upper()} - {c['kind'].replace('_', ' ')}** (found by: Risk agent). {first['agent']} ({first['stance']}): {first['statement']}"
                         + (f" **versus** {second['agent']} ({second['stance']}): {second['statement']}." if second else ".")
                         + f" Why it matters: {c['why_it_matters']}")
    for c in supervisor_found:
        lines.append(f"- **{c['severity'].upper()} - {c['kind'].replace('_', ' ')}** (found by: Supervisor). {c['summary']} Why it matters: {c['why_it_matters']}")
    if (risk and risk["conflicts"]["conflicts"]) or supervisor_found:
        lines.append("")
    if risk is not None:
        lines += ["**Findings compared** (Fact where the agent quotes retrieved numbers; the positive / negative mapping is an automated interpretation):", ""]
        lines += [f"- {s['agent']} - {s['stance']}: {s['statement']}" for s in risk["conflicts"]["signals"]]
    return lines + [""]


def risk_section(risk: dict | None, failures: dict, limitations: list[str]) -> list[str]:
    lines = ["## Risk assessment", ""]
    if risk is None:
        lines += [f"Risk analysis unavailable: {failures.get('risk_analysis', 'unknown error')}", ""]
        return lines
    cur = risk.get("currency") or ""
    ov, rel, vol, dd = risk["overall_risk"], risk["reliability"], risk["volatility"], risk["drawdown"]
    lines += [LABELS, "",
              f"**Automated interpretation - overall risk level: {ov['level']}** ({ov['total_points']} of {ov['max_points']} points). "
              f"Bands: {'; '.join(ov['level_table'])}.", ""]
    lines += _table(["Factor", "Points", "Max", "Reason (calculated)"], [[r["factor"], r["points"], r["max_points"], r["reason"]] for r in ov["rows"]])
    lines += [f"**Automated interpretation - research reliability: {rel['level']}** ({plural(rel['penalty'], 'penalty point')}). "
              f"Bands: {'; '.join(rel['level_table'])}.", ""]
    lines += _table(["Factor", "Penalty", "Max", "Reason"], [[r["factor"], r["points"], r["max_points"], r["reason"]] for r in rel["rows"]])

    # volatility
    b = vol["benchmark"]
    lines += ["### Volatility", "",
              f"**Fact:** daily closes, {vol['period_used']}.", "",
              f"**Calculated:** annualised volatility 20-day {_pct(vol['vol_20d'])}, 60-day {_pct(vol['vol_60d'])}, 1-year {_pct(vol['vol_1y'])}; "
              f"downside deviation (1-year) {_pct(vol['downside_deviation_1y'])}; one-day historical VaR 95% "
              f"{_pct(vol['var_95_1d'])} (the 5th-percentile daily return over the last {vol['var_window_days']} days).", "",
              f"**Automated interpretation:** volatility level {vol['level']} (based on {vol['level_basis']}; cut-offs: "
              + ", ".join(f"{c['level']} below {c['upper'] * 100:.0f}%" if c["upper"] else f"{c['level']} above" for c in vol["cutoffs"]) + ").", ""]
    if b["status"] == "available":
        ratio = f"{b['vol_ratio']:.2f} times as volatile as the {b['name']}" if b.get("vol_ratio") else "volatility ratio n/a"
        lines += [f"**Calculated vs {b['name']}:** beta {_num(b['beta'])}, correlation {_num(b['correlation'])}, index 1-year volatility "
                  f"{_pct(b['benchmark_vol_1y'])}; the stock was {ratio} ({b['aligned_days']} matching trading days, {_day(b['aligned_start'])} to {_day(b['aligned_end'])}).", ""]
        if b.get("note"):
            lines += [f"**Note:** {b['note']}.", ""]
    else:
        lines += [f"Index comparison unavailable: {b.get('reason')}.", ""]

    # drawdown
    lines += ["### Drawdown", ""]
    w = dd["worst"]
    if w:
        rec = (f"recovered on {w['recovery_date']} ({w['days_to_recover']} days after the trough)" if w["recovered"] else "not yet recovered")
        lines += [f"**Calculated:** maximum drawdown {_pct(dd['max_drawdown'])}: peak {w['peak_date']} at {_num(w['peak_price'])} {cur}, "
                  f"trough {w['trough_date']} at {_num(w['trough_price'])} {cur} ({w['days_peak_to_trough']} days), {rec}.", ""]
    else:
        lines += [f"**Calculated:** maximum drawdown {_pct(dd['max_drawdown'])}; no fall of 2% or more from a peak in the period ({dd['period_used']}).", ""]
    lines += [f"**Calculated:** the last close is {_pct(dd['current_drawdown_from_1y_high'])} from its 1-year high of {_num(dd['high_1y_price'])} {cur} on {_day(dd['high_1y_date'])}.", ""]
    if dd["top"]:
        lines += _table(["Rank", "Depth", "Peak", "Trough", "Recovered"], [
            [i + 1, _pct(e["depth"]), e["peak_date"], e["trough_date"], e["recovery_date"] or "not yet recovered"] for i, e in enumerate(dd["top"])])

    # financial
    fin = risk["financial_risks"]
    lines += ["### Financial risks (rule checks on reported statements)", ""]
    lines += _table(["Check", "Result", "Value", "Severity", "Period"], [
        [c["name"], {"flagged": "FLAGGED", "ok": "ok", "not_checked": "not checked", "not_applicable": "not applicable"}[c["status"]],
         c.get("value_text") or "n/a", c["severity"] if c["status"] in ("flagged", "ok") else "-", c.get("period") or "-"] for c in fin])
    for c in fin:
        if c["status"] == "flagged":
            lines.append(f"- **{c['name']} ({c['severity']}):** {c['explanation']} Threshold: {c['threshold']}.")
        elif c["status"] in ("not_checked", "not_applicable"):
            lines.append(f"- {c['name']}: {c['explanation']}")
    lines.append("")

    # sector + peers
    sec = risk["sector_risks"]
    lines += [f"### Sector risks - {sec['sector_label']}", "", f"**Note:** {sec['label']} (matched on {sec['matched_on']}).", ""]
    lines += [f"- {r}" for r in sec["risks"]] + [""]
    peers = risk["peer_comparison"]
    if peers:
        lines += ["### Peer comparison (calculated)", ""]
        lines += _table(["Metric", "Company", "Peer median", "Peers", "Flagged"], [
            [p["metric"], _num(p["company_value"]), _num(p["peer_median"]), p["peers_with_data"], "yes" if p["flagged"] else "no"] for p in peers])
        lines += [f"- {p['note']}" for p in peers] + [""]

    # scenarios
    sc = risk["scenarios"]
    lines += ["### Scenarios (historical ranges, not forecasts)", "", f"**Note:** {sc['note']}", ""]
    if sc["bands"]:
        rows = [[f"Bear (10th percentile)"] + [f"{_pct(b['bear_return'])} ({_num(b['bear_price'])})" for b in sc["bands"]],
                [f"Base (median)"] + [f"{_pct(b['base_return'])} ({_num(b['base_price'])})" for b in sc["bands"]],
                [f"Bull (90th percentile)"] + [f"{_pct(b['bull_return'])} ({_num(b['bull_price'])})" for b in sc["bands"]]]
        lines += _table(["Scenario"] + [f"{b['horizon']} (return, price {cur})" for b in sc["bands"]], rows)
        lines += [f"**Calculated** from the stock's own rolling returns, {sc['bands'][0]['sample_period']} ({sc['bands'][0]['samples']} one-month windows); "
                  f"prices are applied to the last close of {_num(sc['last_close'])} {cur} on {sc['last_date']}.", ""]
    else:
        lines += [f"Scenario ranges unavailable: {sc.get('unavailable_reason')}.", ""]
    lines += ["**Stress tests (calculated, illustrative):**", ""]
    lines += [f"- **{s['name']}:** " + (f"{_pct(s['move'])}, price {_num(s['price'])} {cur}. {s['explanation']}" if s["status"] == "computed" else f"not computed. {s['explanation']}")
              for s in sc["stress_tests"]] + [""]
    if sc["triggers"]:
        lines += ["**What could change this** (automated interpretation, each tied to another agent's finding):", ""]
        lines += [f"- {t}" for t in sc["triggers"]] + [""]

    # data limitations merged into the shared section
    limitations.extend(f"Risk data ({i['severity']}): {i['what']} - {i['detail']}. Effect: {i['effect']}." for i in risk["data_issues"])
    limitations.extend(f"Uncertainty: {u}" for u in risk["uncertainty"])
    limitations.extend(f"Limitation: {x}" for x in risk["limitations"])
    lines.append(f"**Note:** {risk.get('disclaimer', NOT_ADVICE)}")
    return lines + [""]
