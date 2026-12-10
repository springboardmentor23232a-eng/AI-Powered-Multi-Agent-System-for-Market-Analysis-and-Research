"""Endpoints that run one analysis agent for one stock.

In Module 7 the Supervisor will run all agents together and store their results;
these endpoints let each agent be used and checked on its own.
"""

from fastapi import APIRouter

from app.agents.fundamental import FundamentalAnalysisAgent
from app.agents.news import NewsSentimentAgent
from app.agents.risk import RiskAnalysisAgent
from app.agents.technical import TechnicalAnalysisAgent
from app.api.deps import CurrentUser, Filings, MarketData, market_data_errors
from app.api.routes.stocks import TickerPath, clean_ticker
from app.models.enums import AnalysisPeriod, Market
from app.schemas.agents import FundamentalAnalysis, NewsAnalysis, RiskAnalysis, TechnicalAnalysis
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


@router.get("/technical/{market}/{ticker}", response_model=TechnicalAnalysis)
def technical_analysis(
    market: Market,
    ticker: TickerPath,
    _user: CurrentUser,
    market_data: MarketData,
    period: AnalysisPeriod = AnalysisPeriod.ONE_YEAR,
):
    """SMA, EMA, RSI, MACD, volatility and trend over the period, a fixed list of
    technical conditions and an upward / downward / mixed verdict, plus the
    indicator series for charts.
    """
    try:
        return TechnicalAnalysisAgent(market_data).run(clean_ticker(ticker), market, period)
    except MarketDataError as exc:
        raise market_data_errors(exc) from None


@router.get("/news/{market}/{ticker}", response_model=NewsAnalysis)
def news_sentiment(market: Market, ticker: TickerPath, _user: CurrentUser, market_data: MarketData, filings: Filings):
    """Recent news and (for US stocks) official SEC filings: sentiment per story, key events,
    unconfirmed reports and conflicting coverage, with links and dates.

    No relevant news returns status "unavailable"; nothing is invented.
    """
    try:
        return NewsSentimentAgent(market_data, filings).run(clean_ticker(ticker), market)
    except MarketDataError as exc:
        raise market_data_errors(exc) from None


@router.get("/risk/{market}/{ticker}", response_model=RiskAnalysis)
def risk_analysis(
    market: Market,
    ticker: TickerPath,
    _user: CurrentUser,
    market_data: MarketData,
    filings: Filings,
    period: AnalysisPeriod = AnalysisPeriod.ONE_YEAR,
):
    """Volatility, drawdown, VaR, beta and scenarios over the period, plus the risks and
    disagreements found by the fundamental, technical and news agents (run in parallel),
    combined into a 0-100 risk score whose parts are all shown.
    """
    try:
        return RiskAnalysisAgent(market_data, filings).run(clean_ticker(ticker), market, period)
    except MarketDataError as exc:
        raise market_data_errors(exc) from None
