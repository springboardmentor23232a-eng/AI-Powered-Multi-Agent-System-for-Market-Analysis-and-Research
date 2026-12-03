"""Endpoints that run one analysis agent for one stock.

In Module 7 the Supervisor will run all agents together and store their results;
these endpoints let each agent be used and checked on its own.
"""

from fastapi import APIRouter

from app.agents.fundamental import FundamentalAnalysisAgent
from app.api.deps import CurrentUser, MarketData, market_data_errors
from app.api.routes.stocks import TickerPath, clean_ticker
from app.models.enums import Market
from app.schemas.agents import FundamentalAnalysis
from app.services.market_data import MarketDataError

router = APIRouter(prefix="/agents", tags=["agents"])


@router.get("/fundamental/{market}/{ticker}", response_model=FundamentalAnalysis)
def fundamental_analysis(market: Market, ticker: TickerPath, _user: CurrentUser, market_data: MarketData):
    """Growth, profitability, financial health and valuation from the annual statements,
    with peer comparison and data quality checks.

    A stock without statements returns status "unavailable" rather than an error.
    """
    try:
        return FundamentalAnalysisAgent(market_data).run(clean_ticker(ticker), market)
    except MarketDataError as exc:
        raise market_data_errors(exc) from None
