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
from app.risk.correlation import fetch_correlations
from app.technicals.analysis import WARMUP_FETCH, compute_technical_analysis
from app.technicals.comparison import add_beta, compare_stocks, similar_stocks

log = logging.getLogger(__name__)
router = APIRouter(prefix="/api/market", tags=["market data"])


def _handle(exc: Exception) -> HTTPException:
    if isinstance(exc, InvalidTickerError):
        return HTTPException(status_code=422, detail=str(exc))
    if isinstance(exc, TickerNotFoundError):
        return HTTPException(status_code=404, detail=str(exc))
    return HTTPException(status_code=502, detail=f"Market data provider error: {exc}")


# The dashboard's market strip: Yahoo symbol and display name
INDICES = [("^NSEI", "NIFTY 50"), ("^BSESN", "SENSEX"), ("^GSPC", "S&P 500"), ("^IXIC", "NASDAQ Composite")]


@router.get("/indices")
def indices(_: User = Depends(get_current_user), provider: MarketDataProvider = Depends(get_provider)) -> dict:
    """Last value, day change and one month of closes for the main indices. A failed index is marked unavailable, never filled in."""
    fetch = getattr(provider, "get_index_history", None)
    out = []
    for symbol, name in INDICES:
        item: dict = {"symbol": symbol, "name": name, "status": "unavailable"}
        if fetch is None:
            item["reason"] = f"{getattr(provider, 'name', 'This data source')} has no index data"
            out.append(item)
            continue
        try:
            h = fetch(symbol, name, AnalysisPeriod.ONE_MONTH)
            bars = [b for b in h.bars if b.close is not None]
            if len(bars) < 2:
                raise ProviderError("fewer than two closes")
            last, prev = bars[-1].close, bars[-2].close
            item.update(status="available", last=last, last_date=bars[-1].date, prev_close=prev,
                        day_change=(last / prev - 1) if prev else None,
                        month_change=(last / bars[0].close - 1) if bars[0].close else None,
                        series=[{"date": b.date, "close": b.close} for b in bars], source=h.source.model_dump(mode="json"))
        except Exception as exc:  # one index failing must not hide the others
            log.info("Index %s unavailable: %s", symbol, exc)
            item["reason"] = str(exc)
        out.append(item)
    return {"indices": out}


@router.get("/correlation")
def correlation(
    tickers: str = Query(min_length=1, max_length=200, description="Comma-separated tickers, the stock of interest first; TICKER:MARKET for another market"),
    market: Market = Market.NSE,
    period: AnalysisPeriod = AnalysisPeriod.ONE_YEAR,
    _: User = Depends(get_current_user),
    provider: MarketDataProvider = Depends(get_provider),
):
    """Correlation of daily returns between a stock and its peers (risk heatmap). A peer without prices is listed as unavailable."""
    items: list[tuple[str, Market]] = []
    for raw in [t.strip() for t in tickers.split(",") if t.strip()]:
        sym, _sep, mk = raw.partition(":")
        try:
            m = Market(mk.upper()) if mk else market
            items.append((normalize_ticker(sym, m), m))
        except (ValueError, InvalidTickerError) as exc:
            raise HTTPException(status_code=422, detail=f"Invalid ticker '{raw}': {exc}") from exc
    if len(items) < 2:
        raise HTTPException(status_code=422, detail="Give the stock and at least one other ticker")

    def fetch(ticker: str, m: Market):
        cleaned, _report = validate_price_history(provider.get_price_history(ticker, m, period))
        bars = [b for b in cleaned.bars if b.close is not None]
        return [b.date for b in bars], [b.close for b in bars]

    out = fetch_correlations(items, fetch)
    return {"market": market, "period": period, **out}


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
    benchmark = add_beta(provider, items, market, period)
    return {
        "market": market,
        "period": period,
        "benchmark": benchmark,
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
    fund = outputs.get(FUNDAMENTAL_AGENT)
    # The fundamental ratios were computed anyway: the stock page's radar chart reads them from here (None when that agent failed)
    return {**result.model_dump(mode="json"), "fundamental_metrics": fund.metrics.model_dump(mode="json") if fund else None,
            "fundamental_peers": fund.peer_comparison.model_dump(mode="json") if fund and fund.peer_comparison else None,
            "fundamental_assessment": ({"overall": fund.interpretation.overall_assessment, "confidence": fund.interpretation.confidence,
                                        "summary": fund.interpretation.summary} if fund else None)}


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
