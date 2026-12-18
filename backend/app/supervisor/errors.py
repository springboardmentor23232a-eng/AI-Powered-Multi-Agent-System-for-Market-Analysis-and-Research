"""Feature 6: classify why a step failed, so the Supervisor knows whether trying again can help.

TRANSIENT  - may recover (timeouts, connection errors, rate limits, empty responses): retry within the limit.
PERMANENT  - will not recover (ticker not found, the source has no news or financials, a bug): mark unavailable, no retry.
INCOMPLETE - not an error: the agent returned, but with gaps (see validation.py): completed_with_gaps.
"""

import json
from dataclasses import dataclass

from app.agents.comparison_agent import ComparisonAgentError
from app.agents.fundamental_agent import FundamentalAgentError
from app.agents.news_agent import NewsAgentError
from app.agents.risk_agent import RiskAgentError
from app.agents.technical_agent import TechnicalAgentError
from app.market_data.base import ProviderError, TickerNotFoundError

TRANSIENT, PERMANENT, INCOMPLETE = "transient", "permanent", "incomplete"

_TRANSIENT_WORDS = ("timed out", "timeout", "connection", "rate limit", "too many requests", "429", "temporar", "try again",
                    "unavailable right now", "empty response", "remote end closed", "502", "503", "504", "reset by peer", "ssl")
_PERMANENT_WORDS = ("not found", "no data", "does not provide", "not available for this data source", "delisted", "unauthor", "forbidden",
                    "401", "403", "invalid", "not enough", "too few")


class SimulatedTransientError(Exception):
    """Demo mode: a failure that looks like a timeout, so the retry path can be shown."""


class SimulatedPermanentError(Exception):
    pass


@dataclass
class Classified:
    kind: str  # transient | permanent
    error_type: str
    message: str


def classify(exc: BaseException) -> Classified:
    msg = str(exc) or exc.__class__.__name__
    name = exc.__class__.__name__
    low = msg.lower()
    if isinstance(exc, SimulatedTransientError):
        return Classified(TRANSIENT, "SimulatedTimeout", msg)
    if isinstance(exc, SimulatedPermanentError):
        return Classified(PERMANENT, "SimulatedFailure", msg)
    if isinstance(exc, (TimeoutError, ConnectionError)):
        return Classified(TRANSIENT, name, msg)
    if isinstance(exc, ComparisonAgentError):  # none of the companies had data: asking again will not change that
        return Classified(PERMANENT, name, msg)
    if isinstance(exc, TickerNotFoundError):
        return Classified(PERMANENT, name, msg)
    if isinstance(exc, NewsAgentError) and exc.not_found:
        return Classified(PERMANENT, name, msg)
    if isinstance(exc, (ProviderError, NewsAgentError, TechnicalAgentError, FundamentalAgentError, RiskAgentError)):
        if any(w in low for w in _PERMANENT_WORDS):
            return Classified(PERMANENT, name, msg)
        if isinstance(exc, ProviderError) or any(w in low for w in _TRANSIENT_WORDS):
            return Classified(TRANSIENT, name, msg)  # data-source trouble usually passes
        return Classified(PERMANENT, name, msg)  # an agent refusing its input will refuse it again
    if any(w in low for w in _TRANSIENT_WORDS) and isinstance(exc, OSError):
        return Classified(TRANSIENT, name, msg)
    return Classified(PERMANENT, name, f"Unexpected error: {msg}")  # a bug: retrying would repeat it


def log_json(entries: list[dict]) -> list[dict]:
    return json.loads(json.dumps(entries, default=str))
