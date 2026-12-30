"""Schema exports."""

from app.schemas.agent import (
    ConsolidatedReportContent,
    FundamentalAgentOutput,
    NewsAgentOutput,
    NewsItem,
    RiskAgentOutput,
    RiskFactor,
    SourceReference,
    TechnicalAgentOutput,
)
from app.schemas.auth import (
    AuthTokenResponse,
    UserLoginRequest,
    UserRegisterRequest,
    UserResponse,
)
from app.schemas.research import (
    AgentExecutionSummary,
    ResearchCreateRequest,
    ResearchHistoryItem,
    ResearchHistoryResponse,
    ResearchReportSummary,
    ResearchTaskResponse,
)
from app.schemas.stock import (
    FinancialPeriodRecord,
    OHLCVPoint,
    StockFinancialsResponse,
    StockHistoryResponse,
    StockQuoteResponse,
    StockSearchItem,
    StockSearchResponse,
    TechnicalSeriesPoint,
)
from app.schemas.watchlist import (
    WatchlistCreateRequest,
    WatchlistItemResponse,
    WatchlistListResponse,
)

__all__ = [
    "AuthTokenResponse",
    "UserLoginRequest",
    "UserRegisterRequest",
    "UserResponse",
    "StockSearchItem",
    "StockSearchResponse",
    "StockQuoteResponse",
    "OHLCVPoint",
    "TechnicalSeriesPoint",
    "StockHistoryResponse",
    "FinancialPeriodRecord",
    "StockFinancialsResponse",
    "FundamentalAgentOutput",
    "TechnicalAgentOutput",
    "NewsItem",
    "NewsAgentOutput",
    "RiskFactor",
    "RiskAgentOutput",
    "SourceReference",
    "ConsolidatedReportContent",
    "ResearchCreateRequest",
    "AgentExecutionSummary",
    "ResearchReportSummary",
    "ResearchTaskResponse",
    "ResearchHistoryItem",
    "ResearchHistoryResponse",
    "WatchlistCreateRequest",
    "WatchlistItemResponse",
    "WatchlistListResponse",
]
