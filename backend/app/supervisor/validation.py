"""Feature 5: validate an agent's structured result before the Supervisor accepts it.

Result: valid | valid_with_gaps | invalid, with an issues list. `invalid` counts as a failed attempt (it can be retried);
`valid_with_gaps` is accepted and the gaps are listed (the step finishes as "completed with gaps").
Checks: the output schema, required fields, finite numbers, parseable dates that are not in the future, source links and dates
where the step needs them, the agent's own grounding check (numbers an LLM wrote that are not in the data) and the price date
agreeing across agents.
"""

import math
from datetime import date, datetime, timedelta, timezone
from typing import Any

from pydantic import BaseModel, ValidationError

DATE_KEYS = {"as_of", "published_at", "date", "peak_date", "trough_date", "recovery_date", "data_as_of", "analysis_end", "analysis_start",
             "last_date", "first_date"}
MAX_FUTURE_DAYS = 1  # a timestamp in a different time zone can be a day ahead

# step -> required dotted paths in the dumped output
REQUIRED = {
    "market_data": ["bars", "currency", "summary.last_date", "source"],
    "technical": ["analysis.latest", "analysis.trend", "analysis.signals", "interpretation"],
    "fundamental": ["company_name", "metrics.years", "interpretation"],
    "news": ["status", "items", "overall"],
    "risk": ["volatility", "drawdown", "overall_risk", "reliability", "conflicts", "scenarios"],
    "comparison": ["companies", "rows", "groups"],
}


def _issue(check: str, severity: str, detail: str) -> dict[str, str]:
    return {"check": check, "severity": severity, "detail": detail}  # severity: error | gap


def _get(d: Any, path: str) -> Any:
    for part in path.split("."):
        if not isinstance(d, dict) or part not in d:
            return None
        d = d[part]
    return d


def _walk(node: Any, path: str = ""):
    if isinstance(node, dict):
        for k, v in node.items():
            yield from _walk(v, f"{path}.{k}" if path else k)
    elif isinstance(node, list):
        for i, v in enumerate(node[:2000]):  # price series and news lists are long; the first rows show a systematic problem
            yield from _walk(v, f"{path}[{i}]")
    else:
        yield path, node


def _parse_date(value: str) -> date | None:
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).date()
    except (ValueError, AttributeError):
        return None


def _finite_and_dates(dumped: dict, today: date, issues: list[dict]) -> None:
    bad_numbers, bad_dates, future = [], [], []
    for path, v in _walk(dumped):
        if isinstance(v, float) and not math.isfinite(v):
            bad_numbers.append(path)
        key = path.rsplit(".", 1)[-1].split("[")[0]
        if key in DATE_KEYS and isinstance(v, str) and v:
            d = _parse_date(v)
            if d is None:
                bad_dates.append(f"{path}={v!r}")
            elif d > today + timedelta(days=MAX_FUTURE_DAYS):
                future.append(f"{path}={v}")
    if bad_numbers:
        issues.append(_issue("finite_numbers", "error", f"{len(bad_numbers)} value(s) are not finite numbers (e.g. {bad_numbers[0]})"))
    if bad_dates:
        issues.append(_issue("dates_parse", "error", f"{len(bad_dates)} date(s) cannot be read (e.g. {bad_dates[0]})"))
    if future:
        issues.append(_issue("dates_not_future", "error", f"{len(future)} date(s) are in the future (e.g. {future[0]})"))


def _step_checks(step: str, d: dict, issues: list[dict]) -> None:
    """Gaps that are specific to one agent; the output is usable but incomplete."""
    if step == "market_data":
        v = d.get("validation") or {}
        if v.get("input_rows") and v["output_rows"] < 0.9 * v["input_rows"]:
            issues.append(_issue("price_rows", "gap", f"only {v['output_rows']} of {v['input_rows']} price rows passed the data checks"))
    elif step == "technical":
        if _get(d, "analysis.ml_trend") is None:
            issues.append(_issue("trend_model", "gap", "the trend model gave no result"))
        if d.get("ungrounded_numbers"):
            issues.append(_issue("grounding", "gap", f"{len(d['ungrounded_numbers'])} number(s) in the text are not in the data"))
    elif step == "fundamental":
        years = _get(d, "metrics.years") or []
        if years and len(years) < 2:
            issues.append(_issue("statement_years", "gap", f"only {len(years)} year of financial statements"))
        if d.get("ungrounded_numbers"):
            issues.append(_issue("grounding", "gap", f"{len(d['ungrounded_numbers'])} number(s) in the text are not in the data"))
    elif step == "news":
        if d.get("status") != "available" or not d.get("items"):
            issues.append(_issue("news_found", "gap", "no relevant recent news was found"))
        else:
            n_nolink = sum(1 for i in d["items"] if not i.get("url"))
            n_nodate = sum(1 for i in d["items"] if not i.get("published_at"))
            if n_nolink:
                issues.append(_issue("news_links", "gap", f"{n_nolink} news item(s) have no link"))
            if n_nodate:
                issues.append(_issue("news_dates", "gap", f"{n_nodate} news item(s) have no date"))
    elif step == "comparison":
        gone = [c["ticker"] for c in d.get("companies", []) if c.get("status") != "ok"]
        if gone:
            issues.append(_issue("company_data", "gap", f"no data for {', '.join(gone)}; the others are still compared"))
        elif len(d.get("companies", [])) < 2:
            issues.append(_issue("companies", "gap", "fewer than two companies to compare"))
    elif step == "risk":
        if any(i.get("severity") == "high" for i in d.get("data_issues", [])):
            issues.append(_issue("risk_inputs", "gap", "the risk analysis lists high-severity data issues (see its data issues)"))


def validate(step: str, output: Any, dumped: dict | None, output_model: type[BaseModel] | None, price_date: str | None = None,
             today: date | None = None, sources: list | None = None) -> dict[str, Any]:
    today = today or datetime.now(timezone.utc).date()
    issues: list[dict] = []
    if dumped is None or not isinstance(dumped, dict):
        return {"status": "invalid", "issues": [_issue("output", "error", "the agent returned nothing")]}
    if output_model is not None:  # schema
        try:
            output_model.model_validate(dumped)
        except ValidationError as exc:
            issues.append(_issue("schema", "error", f"{exc.error_count()} field(s) do not match the output schema: {exc.errors()[0]['loc']}"))
    for path in REQUIRED.get(step, []):
        val = _get(dumped, path)
        if val is None or val == "" or (isinstance(val, (list, dict)) and not val and step != "news"):
            issues.append(_issue("required_field", "error", f"required field '{path}' is missing"))
    _finite_and_dates(dumped, today, issues)
    if step in ("news", "risk", "report") and sources is not None and not sources and not (step == "news" and dumped.get("status") != "available"):
        issues.append(_issue("sources", "error", "no source links were attached"))
    if step in ("technical", "risk") and price_date:  # the same last price date across agents
        theirs = _get(dumped, "analysis.analysis_end") if step == "technical" else dumped.get("as_of")
        if theirs and str(theirs)[:10] != price_date:
            issues.append(_issue("price_date", "gap", f"last price date {str(theirs)[:10]} differs from the market data's {price_date}"))
    if not any(i["severity"] == "error" for i in issues):
        _step_checks(step, dumped, issues)
    status = "invalid" if any(i["severity"] == "error" for i in issues) else "valid_with_gaps" if issues else "valid"
    return {"status": status, "issues": issues}


def validate_report(markdown: str, source_count: int) -> dict[str, Any]:
    issues = []
    if not markdown.strip() or markdown.count("\n## ") < 3:
        issues.append(_issue("sections", "error", "the report has too few sections"))
    if source_count == 0:
        issues.append(_issue("sources", "error", "the report lists no sources"))
    status = "invalid" if issues else "valid"
    return {"status": status, "issues": issues}
