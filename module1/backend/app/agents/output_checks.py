"""Supervisor validation of agent outputs (Milestone 3: "Validate structured results", "incomplete outputs").

`check_output` returns a list of problems; an empty list means the output is structurally and numerically sane.
A Completed output that fails here is NOT passed on to the report: the supervisor marks it Failed and (within the
retry limit) runs the agent again.
"""
import math

from pydantic import ValidationError

from .schemas import AGENT_MODELS, AgentOutput


def _walk(value, path=""):
    if isinstance(value, dict):
        for k, v in value.items():
            yield from _walk(v, f"{path}.{k}" if path else str(k))
    elif isinstance(value, (list, tuple)):
        for i, v in enumerate(value):
            yield from _walk(v, f"{path}[{i}]")
    else:
        yield path, value


def check_output(name: str, out: AgentOutput, ticker: str, market: str) -> list[str]:
    problems: list[str] = []
    try:                                              # round-trip proves the output matches the declared schema
        AGENT_MODELS[name].model_validate(out.model_dump(mode="json"))
    except ValidationError as exc:
        return [f"does not match its output schema: {exc.errors()[0].get('msg', 'invalid')}"]
    if out.agent != name:
        problems.append(f"reports itself as '{out.agent}' instead of '{name}'")
    if out.ticker != ticker or out.market != market:
        problems.append(f"is about {out.ticker}/{out.market}, not {ticker}/{market}")
    if out.status != "Completed":
        return problems                               # Failed / Unavailable outputs carry no numbers to check
    if not out.summary.strip():
        problems.append("has an empty summary")
    if not out.findings:
        problems.append("has no findings")
    if not out.sources:
        problems.append("cites no data source")
    for path, v in _walk(out.model_dump(mode="json", exclude={"generated_at"})):
        if isinstance(v, float) and not math.isfinite(v):
            problems.append(f"contains a non-finite number at '{path}'")
            break

    d = out.model_dump(mode="json")
    if name == "technical":
        rsi = d["indicators"].get("rsi_14")
        if rsi is not None and not 0 <= rsi <= 100:
            problems.append(f"RSI {rsi} is outside 0-100")
        sizes = {len(v) for k, v in d["chart"].items() if k != "levels"}      # 'levels' = support/resistance lines, not a price series
        if len(sizes) > 1:
            problems.append("chart series have different lengths")
        bad = [lv for lv in d["chart"].get("levels", []) if not lv["price"] > 0]
        if bad:
            problems.append("a support/resistance level is not a positive price")
    elif name == "risk":
        m = d["metrics"]
        if (m.get("annualised_volatility_pct") or 0) < 0 or (m.get("max_drawdown_pct") or 0) > 0 or (m.get("var_95_1d_pct") or 0) < 0:
            problems.append("a risk metric has the wrong sign (volatility/VaR must be >= 0, drawdown <= 0)")
        rets = [s["return_pct"] for s in d["scenarios"]]
        if rets != sorted(rets):
            problems.append("scenarios are not ordered downside <= median <= upside")
    elif name == "fundamental":
        for r in d["ratios"]:
            if r["value"] is None and not r.get("reason_unavailable"):
                problems.append(f"ratio '{r['key']}' is empty without a reason")
    elif name == "news":
        if sum(d["counts"].values()) != len(d["articles"]):
            problems.append("sentiment counts do not add up to the number of articles")
        if any(not a["title"].strip() for a in d["articles"]):
            problems.append("an article has no title")
    return problems
