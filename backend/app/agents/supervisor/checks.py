"""Checking an agent's output before anyone relies on it."""

from pydantic import BaseModel, ValidationError

from app.models.enums import AgentStatus
from app.schemas.agents import FundamentalAnalysis, NewsAnalysis, RiskAnalysis, TechnicalAnalysis
from app.schemas.research import AgentCheck, AgentKey, ResolvedRequest

SCHEMAS: dict[AgentKey, type[BaseModel]] = {
    "fundamental": FundamentalAnalysis,
    "technical": TechnicalAnalysis,
    "news": NewsAnalysis,
    "risk": RiskAnalysis,
}
# Part of each successful result that must not be empty.
REQUIRED_CONTENT = {"fundamental": "metrics", "technical": "conditions", "news": "articles", "risk": "metrics"}
# An "unavailable" result with one of these issues means a source was down, so a retry can help.
RETRYABLE_ISSUES = {"news_unavailable", "filings_unavailable"}


def check_output(agent: AgentKey, result: BaseModel | None, request: ResolvedRequest) -> AgentCheck:
    if result is None:
        return AgentCheck(agent=agent, passed=False, problems=["The agent returned no result."])
    problems = []
    try:
        result = SCHEMAS[agent].model_validate(result.model_dump())
    except ValidationError as exc:
        return AgentCheck(agent=agent, passed=False,
                          problems=[f"The output does not follow its schema ({exc.error_count()} error(s))."])
    if (result.ticker, result.market) != (request.ticker, request.market):
        problems.append(f"The output is about {result.ticker} on {result.market}, not the requested stock.")
    if not result.summary.strip():
        problems.append("The summary is empty.")
    if result.status == AgentStatus.SUCCESS:
        if not getattr(result, REQUIRED_CONTENT[agent]):
            problems.append(f"The result is marked successful but has no {REQUIRED_CONTENT[agent]}.")
        if not result.sources:
            problems.append("The result has no sources.")
    return AgentCheck(agent=agent, passed=not problems, problems=problems)


def worth_retrying(result: BaseModel | None) -> bool:
    """A missing company stays missing; a source that was down may be back in a second."""
    if result is None:
        return True
    return result.status == AgentStatus.UNAVAILABLE and any(i.code in RETRYABLE_ISSUES for i in result.data_issues)
