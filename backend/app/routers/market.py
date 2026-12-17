"""Stock search and market data endpoints (Module 2)."""

from fastapi import APIRouter, Depends, HTTPException, Query

import logging

from app.agents.fundamental_agent import AGENT_NAME as FUNDAMENTAL_AGENT
from app.agents.fundamental_agent import FundamentalAnalysisAgent
from app.agents.news_agent import AGENT_NAME as NEWS_AGENT
from app.agents.news_agent import NewsAgentError, NewsAnalysisAgent
from app.agents.risk_agent import RiskAgentError, RiskAnalysisAgent
from app.agents.technical_agent import AGENT_NAME as TECHNICAL_AGENT
from app.agents.technical_agent import TechnicalAnalysisAgent
from app.config import get_settings
from app.deps import get_current_user, get_provider
from app.market_data.base import MarketDataProvider, ProviderError, TickerNotFoundError
from app.market_data.markets import AnalysisPeriod, InvalidTickerError, Market, normalize_ticker
from app.market_data.validation import summarize_prices, validate_price_history
from app.models import User
from app.technicals.analysis import WARMUP_FETCH, compute_technical_analysis
from app.technicals.comparison import compare_stocks, similar_stocks

log = logging.getLogger(__name__)
router = APIRouter(prefix="/api/market", tags=["market data"])


def _handle(exc: Exception) -> HTTPException:
    if isinstance(exc, InvalidTickerError):
        return HTTPException(status_code=422, detail=str(exc))
    if isinstance(exc, TickerNotFoundError):
        return HTTPException(status_code=404, detail=str(exc))
    return HTTPException(status_code=502, detail=f"Market data provider error: {exc}")


@router.get("/search")
def search(
    q: str = Query(min_length=1, max_length=64),
    market: Market | None = None,
    _: User = Depends(get_current_user),
    provider: MarketDataProvider = Depends(get_provider),
):
    try:
        results = provider.search(q, market=market)
    except ProviderError as exc:
        raise _handle(exc) from exc
    return {"query": q, "market": market, "results": [r.model_dump() for r in results]}


@router.get("/compare")
def compare(
    tickers: str = Query(min_length=1, max_length=200, description="Comma-separated tickers, up to 6"),
    market: Market = Market.NSE,
    period: AnalysisPeriod = AnalysisPeriod.ONE_YEAR,
    _: User = Depends(get_current_user),
    provider: MarketDataProvider = Depends(get_provider),
):
    """Several stocks on one chart (rebased to 100), each labelled Rising / Stable / Dropping."""
    items = compare_stocks(provider, tickers.split(","), market, period)
    if not items:
        raise HTTPException(status_code=422, detail="Give at least one ticker")
    return {
        "market": market,
        "period": period,
        "stocks": [i.model_dump(mode="json") for i in items],
        "note": "Rebased: every line starts at 100, so the chart shows % change. Labels describe the last "
        "20 trading days (trend model); they are not predictions.",
    }


@router.get("/{ticker}/similar")
def similar(
    ticker: str,
    market: Market,
    period: AnalysisPeriod = AnalysisPeriod.ONE_YEAR,
    limit: int = Query(default=4, ge=1, le=6),
    _: User = Depends(get_current_user),
    provider: MarketDataProvider = Depends(get_provider),
):
    """Other companies in the same sector, to suggest below a company's analysis."""
    try:
        sector, items = similar_stocks(provider, ticker, market, period, limit)
    except (InvalidTickerError, ProviderError) as exc:
        raise _handle(exc) from exc
    return {"ticker": ticker.upper(), "market": market, "sector": sector,
            "stocks": [i.model_dump(mode="json") for i in items]}


@router.get("/{ticker}/prices")
def prices(
    ticker: str,
    market: Market,
    period: AnalysisPeriod = AnalysisPeriod.ONE_YEAR,
    _: User = Depends(get_current_user),
    provider: MarketDataProvider = Depends(get_provider),
):
    try:
        history = provider.get_price_history(normalize_ticker(ticker, market), market, period)
    except (InvalidTickerError, ProviderError) as exc:
        raise _handle(exc) from exc
    cleaned, report = validate_price_history(history)
    return {
        "ticker": cleaned.ticker,
        "market": market,
        "period": period,
        "currency": cleaned.currency,
        "bars": [b.model_dump() for b in cleaned.bars],
        "summary": summarize_prices(cleaned),
        "validation": report.model_dump(),
        "source": cleaned.source.model_dump(mode="json"),
    }


@router.get("/{ticker}/profile")
def profile(
    ticker: str,
    market: Market,
    _: User = Depends(get_current_user),
    provider: MarketDataProvider = Depends(get_provider),
):
    try:
        return provider.get_profile(normalize_ticker(ticker, market), market).model_dump(mode="json")
    except (InvalidTickerError, ProviderError) as exc:
        raise _handle(exc) from exc


@router.get("/{ticker}/financials")
def financials(
    ticker: str,
    market: Market,
    _: User = Depends(get_current_user),
    provider: MarketDataProvider = Depends(get_provider),
):
    try:
        return provider.get_financials(normalize_ticker(ticker, market), market).model_dump(mode="json")
    except (InvalidTickerError, ProviderError) as exc:
        raise _handle(exc) from exc


@router.get("/{ticker}/news")
def news(
    ticker: str,
    market: Market,
    limit: int = Query(default=20, ge=1, le=50),
    _: User = Depends(get_current_user),
    provider: MarketDataProvider = Depends(get_provider),
):
    """Recent Yahoo Finance news and press releases with rule-based sentiment (not stored)."""
    try:
        symbol = normalize_ticker(ticker, market)
        return NewsAnalysisAgent(provider).run(symbol, market, limit=limit).model_dump(mode="json")
    except InvalidTickerError as exc:
        raise _handle(exc) from exc
    except NewsAgentError as exc:
        raise HTTPException(status_code=404 if exc.not_found else 502, detail=str(exc)) from exc


@router.get("/{ticker}/risk")
def risk(
    ticker: str,
    market: Market,
    period: AnalysisPeriod = AnalysisPeriod.ONE_YEAR,
    _: User = Depends(get_current_user),
    provider: MarketDataProvider = Depends(get_provider),
):
    """Risk analysis (Module 6). Runs the technical, fundamental, news and risk agents (rule-based, nothing stored).

    An earlier agent that fails is recorded as a data issue in the risk output instead of failing the request."""
    try:
        symbol = normalize_ticker(ticker, market)
    except InvalidTickerError as exc:
        raise _handle(exc) from exc
    failures: dict[str, str] = {}
    outputs: dict[str, object] = {}
    for name, run in (
        (TECHNICAL_AGENT, lambda: TechnicalAnalysisAgent(provider, None).run(symbol, market, period)),
        (FUNDAMENTAL_AGENT, lambda: FundamentalAnalysisAgent(provider, None, max_peers=get_settings().max_peers).run(symbol, market)),
        (NEWS_AGENT, lambda: NewsAnalysisAgent(provider).run(symbol, market)),
    ):
        try:
            outputs[name] = run()
        except Exception as exc:  # the risk agent reports it as a data issue
            log.info("Risk lookup: %s unavailable for %s: %s", name, symbol, exc)
            failures[name] = str(exc)
    try:
        result = RiskAnalysisAgent(provider).run(symbol, market, technical=outputs.get(TECHNICAL_AGENT), fundamental=outputs.get(FUNDAMENTAL_AGENT),
                                                 news=outputs.get(NEWS_AGENT), failures=failures)
    except RiskAgentError as exc:
        raise HTTPException(status_code=404 if exc.not_found else 502, detail=str(exc)) from exc
    return result.model_dump(mode="json")


@router.get("/{ticker}/technicals")
def technicals(
    ticker: str,
    market: Market,
    period: AnalysisPeriod = AnalysisPeriod.ONE_YEAR,
    _: User = Depends(get_current_user),
    provider: MarketDataProvider = Depends(get_provider),
):
    """Indicators and predefined conditions for charts (no LLM; the research task adds the explanation)."""
    try:
        symbol = normalize_ticker(ticker, market)
        try:
            history = provider.get_price_history(symbol, market, WARMUP_FETCH[period])
        except ProviderError:
            history = provider.get_price_history(symbol, market, period)
    except (InvalidTickerError, ProviderError) as exc:
        raise _handle(exc) from exc
    cleaned, _report = validate_price_history(history)
    try:
        analysis = compute_technical_analysis(cleaned.bars, symbol, market.value, period, cleaned.currency)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {**analysis.model_dump(mode="json"), "source": cleaned.source.model_dump(mode="json")}
