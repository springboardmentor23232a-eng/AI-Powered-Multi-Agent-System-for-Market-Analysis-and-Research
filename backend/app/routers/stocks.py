from types import SimpleNamespace
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from app.core.config import settings
from app.models.user import User
from app.schemas.stock import MarketDataCollectionResponse, StockSearchResult
from app.services.agents import (
    FundamentalAnalysisAgent,
    NewsSentimentAgent,
    RiskAnalysisAgent,
    TechnicalAnalysisAgent,
)
from app.services.auth_service import get_current_user
from app.services.market_data_service import MarketDataCollector
from app.services.research_engine import research_engine
from app.services.stock_data_service import StockDataService

router = APIRouter(prefix="/stocks", tags=["Stocks"])


def _validate_market_and_period(market: str, period: str) -> tuple[str, str]:
    clean_market = market.strip().upper()
    if clean_market not in settings.SUPPORTED_MARKETS:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Market '{market}' is not supported. Supported markets: {settings.SUPPORTED_MARKETS}",
        )
    clean_period = period.strip()
    if clean_period not in settings.SUPPORTED_PERIODS:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Period '{period}' is not supported. Supported periods: {settings.SUPPORTED_PERIODS}",
        )
    return clean_market, clean_period


@router.get("/search", response_model=List[StockSearchResult])
async def search_stocks(
    q: str = Query(..., min_length=1, description="Ticker symbol or company name"),
    market: Optional[str] = Query(None, description="Optional exchange filter (NSE, BSE, NASDAQ, NYSE)"),
    current_user: User = Depends(get_current_user),
):
    """Search stocks across supported exchanges (NSE, BSE, NASDAQ, NYSE)."""
    if market:
        m_upper = market.strip().upper()
        if m_upper not in settings.SUPPORTED_MARKETS:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Market '{market}' is not supported.",
            )
        market = m_upper
    return await StockDataService.search_stocks(q, market=market)


@router.get("/{ticker}/market-data", response_model=MarketDataCollectionResponse)
async def get_stock_market_data(
    ticker: str,
    market: str = Query("NASDAQ", description="Target exchange (NSE, BSE, NASDAQ, NYSE)"),
    period: str = Query("1 Year", description="Analysis period"),
    current_user: User = Depends(get_current_user),
):
    """Market Data Collector Agent: OHLCV, profile, statements, quality checks, provenance."""
    clean_market, clean_period = _validate_market_and_period(market, period)
    data = MarketDataCollector.collect_market_data(
        ticker=ticker,
        market=clean_market,
        period=clean_period,
        include_warmup=False,
    )
    return MarketDataCollectionResponse(
        ticker=data["ticker"],
        market=data["market"],
        yf_symbol=data["yf_symbol"],
        period=data["period"],
        retrieved_at=data["retrieved_at"],
        profile=data["profile"],
        period_performance=data["period_performance"],
        ohlcv=data["ohlcv"],
        data_quality=data["data_quality"],
        financial_statements=data["financial_statements"],
        sources=data["sources"],
    )


@router.get("/{ticker}/fundamental")
async def analyze_stock_fundamentals(
    ticker: str,
    market: str = Query("NASDAQ", description="Target exchange (NSE, BSE, NASDAQ, NYSE)"),
    period: str = Query("1 Year", description="Analysis period"),
    include_peers: bool = Query(True, description="Include sector peer comparison"),
    current_user: User = Depends(get_current_user),
) -> Dict[str, Any]:
    """Fundamental Analysis Agent standalone endpoint."""
    clean_market, clean_period = _validate_market_and_period(market, period)
    market_data = MarketDataCollector.collect_market_data(
        ticker=ticker,
        market=clean_market,
        period=clean_period,
        include_warmup=False,
    )
    agent = FundamentalAnalysisAgent()
    analysis = await agent.analyze(
        ticker=market_data["ticker"],
        market=clean_market,
        period=clean_period,
        market_data=market_data,
        include_peers=include_peers,
    )
    return {
        "ticker": market_data["ticker"],
        "market": clean_market,
        "yf_symbol": market_data["yf_symbol"],
        "profile": market_data["profile"],
        "data_quality": market_data["data_quality"],
        "sources": market_data["sources"],
        "fundamental_analysis": analysis,
    }


@router.get("/{ticker}/technical")
async def analyze_stock_technical(
    ticker: str,
    market: str = Query("NASDAQ", description="Target exchange (NSE, BSE, NASDAQ, NYSE)"),
    period: str = Query("1 Year", description="Analysis period"),
    current_user: User = Depends(get_current_user),
) -> Dict[str, Any]:
    """Technical Analysis Agent standalone endpoint."""
    clean_market, clean_period = _validate_market_and_period(market, period)
    market_data = MarketDataCollector.collect_market_data(
        ticker=ticker,
        market=clean_market,
        period=clean_period,
        include_warmup=True,
    )
    agent = TechnicalAnalysisAgent()
    analysis = await agent.analyze(
        ticker=market_data["ticker"],
        market=clean_market,
        period=clean_period,
        market_data=market_data,
    )
    return {
        "ticker": market_data["ticker"],
        "market": clean_market,
        "yf_symbol": market_data["yf_symbol"],
        "profile": market_data["profile"],
        "data_quality": market_data["data_quality"],
        "sources": market_data["sources"],
        "technical_analysis": analysis,
    }


@router.get("/{ticker}/news")
async def analyze_stock_news(
    ticker: str,
    market: str = Query("NASDAQ", description="Target exchange (NSE, BSE, NASDAQ, NYSE)"),
    current_user: User = Depends(get_current_user),
) -> Dict[str, Any]:
    """
    Module 5 endpoint: Run the News & Sentiment Analysis Agent independently.
    """
    clean_market, _ = _validate_market_and_period(market, "1 Year")
    agent = NewsSentimentAgent()
    analysis = await agent.analyze(
        ticker=ticker.strip().upper(),
        market=clean_market,
        period="1 Year",
        market_data={},
    )
    return {
        "ticker": ticker.strip().upper(),
        "market": clean_market,
        "yf_symbol": analysis.get("yf_symbol"),
        "news_analysis": analysis,
    }


@router.get("/{ticker}/risk")
async def analyze_stock_risk(
    ticker: str,
    market: str = Query("NASDAQ", description="Target exchange (NSE, BSE, NASDAQ, NYSE)"),
    period: str = Query("1 Year", description="Analysis period"),
    current_user: User = Depends(get_current_user),
) -> Dict[str, Any]:
    """
    Module 6 endpoint: Run the Risk Analysis Agent independently (with cross-agent checks).
    """
    clean_market, clean_period = _validate_market_and_period(market, period)
    market_data = MarketDataCollector.collect_market_data(
        ticker=ticker,
        market=clean_market,
        period=clean_period,
        include_warmup=True,
    )
    fund_res = await FundamentalAnalysisAgent().analyze(
        ticker=market_data["ticker"],
        market=clean_market,
        period=clean_period,
        market_data=market_data,
        include_peers=False,
    )
    tech_res = await TechnicalAnalysisAgent().analyze(
        ticker=market_data["ticker"],
        market=clean_market,
        period=clean_period,
        market_data=market_data,
    )
    news_res = await NewsSentimentAgent().analyze(
        ticker=market_data["ticker"],
        market=clean_market,
        period=clean_period,
        market_data=market_data,
    )
    risk_res = await RiskAnalysisAgent().analyze(
        ticker=market_data["ticker"],
        market=clean_market,
        period=clean_period,
        market_data=market_data,
        fundamental_result=fund_res,
        technical_result=tech_res,
        news_result=news_res,
    )
    return {
        "ticker": market_data["ticker"],
        "market": clean_market,
        "yf_symbol": market_data["yf_symbol"],
        "profile": market_data["profile"],
        "risk_analysis": risk_res,
    }


@router.get("/{ticker}/news")
async def analyze_stock_news(
    ticker: str,
    market: str = Query("NASDAQ", description="Target exchange (NSE, BSE, NASDAQ, NYSE)"),
    period: str = Query("1 Year", description="Analysis period"),
    current_user: User = Depends(get_current_user),
) -> Dict[str, Any]:
    """News & Sentiment Analysis Agent standalone endpoint."""
    clean_market, clean_period = _validate_market_and_period(market, period)
    market_data = MarketDataCollector.collect_market_data(
        ticker=ticker,
        market=clean_market,
        period=clean_period,
        include_warmup=False,
    )
    agent = NewsSentimentAnalysisAgent()
    analysis = await agent.analyze(
        ticker=market_data["ticker"],
        market=clean_market,
        period=clean_period,
        market_data=market_data,
    )
    return {
        "ticker": market_data["ticker"],
        "market": clean_market,
        "yf_symbol": market_data["yf_symbol"],
        "profile": market_data["profile"],
        "news_sentiment": analysis,
    }


@router.get("/{ticker}/risk")
async def analyze_stock_risk(
    ticker: str,
    market: str = Query("NASDAQ", description="Target exchange (NSE, BSE, NASDAQ, NYSE)"),
    period: str = Query("1 Year", description="Analysis period"),
    current_user: User = Depends(get_current_user),
) -> Dict[str, Any]:
    """Risk Analysis Agent standalone endpoint (drawdown, VaR, cross-agent conflicts, scenarios)."""
    clean_market, clean_period = _validate_market_and_period(market, period)
    market_data = MarketDataCollector.collect_market_data(
        ticker=ticker,
        market=clean_market,
        period=clean_period,
        include_warmup=True,
    )
    fund = await FundamentalAnalysisAgent().analyze(
        ticker=market_data["ticker"],
        market=clean_market,
        period=clean_period,
        market_data=market_data,
        include_peers=False,
    )
    tech = await TechnicalAnalysisAgent().analyze(
        ticker=market_data["ticker"],
        market=clean_market,
        period=clean_period,
        market_data=market_data,
    )
    news = await NewsSentimentAnalysisAgent().analyze(
        ticker=market_data["ticker"],
        market=clean_market,
        period=clean_period,
        market_data=market_data,
    )
    risk = await RiskAnalysisAgent().analyze(
        ticker=market_data["ticker"],
        market=clean_market,
        period=clean_period,
        market_data=market_data,
        fundamental=fund,
        technical=tech,
        news=news,
    )
    return {
        "ticker": market_data["ticker"],
        "market": clean_market,
        "yf_symbol": market_data["yf_symbol"],
        "profile": market_data["profile"],
        "data_quality": market_data["data_quality"],
        "risk_assessment": risk,
    }


@router.get("/{ticker}/supervisor")
async def run_supervisor_live(
    ticker: str,
    market: str = Query("NASDAQ", description="Target exchange (NSE, BSE, NASDAQ, NYSE)"),
    period: str = Query("1 Year", description="Analysis period"),
    current_user: User = Depends(get_current_user),
) -> Dict[str, Any]:
    """Run all specialized agents through the Supervisor Coordinator live."""
    clean_market, clean_period = _validate_market_and_period(market, period)
    pseudo_task = SimpleNamespace(
        task_id=0,
        ticker=ticker.strip().upper(),
        company_name=ticker.strip().upper(),
        market=clean_market,
        analysis_period=clean_period,
    )
    payload = await research_engine.run_pipeline(pseudo_task, include_peers=True)
    payload.pop("_agent_records", None)
    payload.pop("_sources", None)
    return payload
