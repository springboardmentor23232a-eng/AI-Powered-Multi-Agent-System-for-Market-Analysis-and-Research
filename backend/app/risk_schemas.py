from typing import Any, Dict, List, Optional

from pydantic import BaseModel


class AgentStatus(BaseModel):
    agent: str
    status: str                      # completed | unavailable | not_run
    reason: Optional[str] = None
    run_at: Optional[str] = None     # when the stored result was produced (None if it was just run)


class RiskReport(BaseModel):
    symbol: str
    market: str
    company: Optional[str] = None
    as_of: str
    overall: Dict[str, Any]
    reliability: Dict[str, Any]
    price_risk: Dict[str, Any]
    financial_risks: Dict[str, Any]
    sector_risks: Dict[str, Any]
    conflicts: List[Dict[str, Any]]
    data_gaps: List[Dict[str, Any]]
    scenarios: Dict[str, Any]
    agents: List[AgentStatus]
    limitations: List[str]
    disclaimer: str
    price_source: Optional[str] = None
    price_retrieved_at: Optional[str] = None
    price_from_cache: bool = False
