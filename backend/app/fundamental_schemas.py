"""Pydantic response models for Module 3 (Fundamental Analysis)."""
from typing import Dict, List, Literal, Optional

from pydantic import BaseModel


class Period(BaseModel):
    period_end: str
    # statement items (reported currency units)
    revenue: Optional[float] = None
    gross_profit: Optional[float] = None
    operating_income: Optional[float] = None
    net_income: Optional[float] = None
    ebitda: Optional[float] = None
    eps: Optional[float] = None
    interest_expense: Optional[float] = None
    total_assets: Optional[float] = None
    total_liabilities: Optional[float] = None
    total_equity: Optional[float] = None
    total_debt: Optional[float] = None
    cash: Optional[float] = None
    current_assets: Optional[float] = None
    current_liabilities: Optional[float] = None
    operating_cash_flow: Optional[float] = None
    free_cash_flow: Optional[float] = None
    # computed ratios (percent for margins/returns, times for the rest)
    gross_margin: Optional[float] = None
    operating_margin: Optional[float] = None
    net_margin: Optional[float] = None
    roe: Optional[float] = None
    roa: Optional[float] = None
    debt_to_equity: Optional[float] = None
    debt_to_assets: Optional[float] = None
    current_ratio: Optional[float] = None
    interest_coverage: Optional[float] = None
    net_debt: Optional[float] = None
    net_debt_to_ebitda: Optional[float] = None
    # growth in percent (annual: vs prior year; quarterly: year-over-year, plus quarter-over-quarter)
    revenue_growth: Optional[float] = None
    net_income_growth: Optional[float] = None
    eps_growth: Optional[float] = None
    revenue_growth_qoq: Optional[float] = None
    net_income_growth_qoq: Optional[float] = None


class Ratio(BaseModel):
    key: str
    label: str
    unit: Literal["%", "x"]
    value: Optional[float] = None
    available: bool
    method: str                      # how the value was obtained
    reason: Optional[str] = None     # why it is unavailable


class Issue(BaseModel):
    severity: Literal["error", "warning", "info"]
    area: str
    message: str


class Insight(BaseModel):
    category: str
    tone: Literal["positive", "neutral", "caution"]
    text: str


class FundamentalReport(BaseModel):
    symbol: str
    name: Optional[str] = None
    market: str
    sector: Optional[str] = None
    industry: Optional[str] = None
    price_currency: Optional[str] = None
    financial_currency: Optional[str] = None
    source: str
    retrieved_at: str
    from_cache: bool = False
    content_hash: Optional[str] = None
    snapshot_id: Optional[int] = None
    availability: Dict[str, bool]
    completeness_pct: Optional[float] = None
    annual: List[Period]
    quarterly: List[Period]
    key_ratios: List[Ratio]
    valuation: List[Ratio]
    insights: List[Insight]
    issues: List[Issue]
    disclaimer: str


class PeerRow(BaseModel):
    symbol: str
    name: Optional[str] = None
    sector: Optional[str] = None
    industry: Optional[str] = None
    currency: Optional[str] = None
    market_cap: Optional[float] = None
    pe: Optional[float] = None
    pb: Optional[float] = None
    roe: Optional[float] = None
    net_margin: Optional[float] = None
    operating_margin: Optional[float] = None
    revenue_growth: Optional[float] = None
    debt_to_equity: Optional[float] = None
    current_ratio: Optional[float] = None
    is_subject: bool = False


class PeerUnavailable(BaseModel):
    symbol: str
    reason: str


class PeerComparison(BaseModel):
    symbol: str
    source: str
    retrieved_at: str
    rows: List[PeerRow]
    medians: Dict[str, Optional[float]]
    suggested: List[str]
    auto_suggested: bool
    unavailable: List[PeerUnavailable]
    notes: List[str]


class RecentAnalysis(BaseModel):
    snapshot_id: int
    symbol: str
    market: str
    name: Optional[str] = None
    retrieved_at: str
