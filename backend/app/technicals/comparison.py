"""Multi-stock comparison and similar-company suggestions (Module 4).

Each stock is analysed with the same indicator code as the Technical Analysis Agent,
labelled Rising / Stable / Dropping by the trained trend model, and its prices are rebased
to 100 at the start of the period so stocks with very different prices share one chart.
"""

from concurrent.futures import ThreadPoolExecutor

from pydantic import BaseModel

from app.fundamentals.peers import default_peers
from app.market_data.base import MarketDataProvider, ProviderError
from app.market_data.markets import AnalysisPeriod, InvalidTickerError, Market, normalize_ticker
from app.market_data.usage import map_with_context
from app.market_data.validation import validate_price_history
from app.ml.registry import TrendPrediction
from app.technicals.analysis import WARMUP_FETCH, OverallSignal, TechnicalAnalysis, compute_technical_analysis

MAX_COMPARE = 6
SPARKLINE_POINTS = 60


class SeriesPoint(BaseModel):
    date: str
    close: float
    rebased: float  # close / first close in the window x 100


class StockSnapshot(BaseModel):
    ticker: str
    market: str
    name: str
    sector: str | None = None
    status: str  # ok | error
    error: str | None = None
    currency: str | None = None
    last_close: float | None = None
    last_date: str | None = None
    period_return: float | None = None
    period_return_note: str | None = None  # why period_return is missing, shown instead of a blank
    period_volatility: float | None = None
    max_drawdown: float | None = None  # deepest fall from a peak within the period (negative fraction)
    rsi_14: float | None = None
    macd_state: str | None = None  # above_signal | below_signal
    rule_signal: OverallSignal | None = None
    ml_trend: TrendPrediction | None = None
    series: list[SeriesPoint] = []


def analyze_stock(provider: MarketDataProvider, ticker: str, market: Market, period: AnalysisPeriod) -> TechnicalAnalysis:
    try:
        history = provider.get_price_history(ticker, market, WARMUP_FETCH[period])
    except ProviderError:
        history = provider.get_price_history(ticker, market, period)
    cleaned, _ = validate_price_history(history)
    return compute_technical_analysis(cleaned.bars, cleaned.ticker, market.value, period, cleaned.currency)


def _downsample(points: list[SeriesPoint], n: int) -> list[SeriesPoint]:
    if len(points) <= n:
        return points
    step = (len(points) - 1) / (n - 1)
    return [points[round(i * step)] for i in range(n)]


def snapshot(
    provider: MarketDataProvider, ticker: str, market: Market, period: AnalysisPeriod, sparkline: bool = False
) -> StockSnapshot:
    try:
        symbol = normalize_ticker(ticker, market)
    except InvalidTickerError as exc:
        return StockSnapshot(ticker=ticker, market=market.value, name=ticker, status="error", error=str(exc))
    name, sector = symbol, None
    try:
        profile = provider.get_profile(symbol, market)
        name, sector = profile.name, profile.sector
    except ProviderError:
        pass  # the chart still works without a company name
    try:
        a = analyze_stock(provider, symbol, market, period)
    except (ProviderError, ValueError) as exc:
        return StockSnapshot(ticker=symbol, market=market.value, name=name, sector=sector, status="error", error=str(exc))

    base = a.series[0].close
    note = None
    if a.trend.period_return is None:
        first = a.series[0] if a.series else None
        note = (f"the {getattr(period, 'value', period)} price change could not be calculated: "
                + ("the first close of the window is zero or missing" if first is None or not first.close
                   else "the data source returned too few prices for this window"))
    points = [SeriesPoint(date=p.date, close=p.close, rebased=round(100 * p.close / base, 3)) for p in a.series]
    L = a.latest
    return StockSnapshot(
        ticker=symbol,
        market=market.value,
        name=name,
        sector=sector,
        status="ok",
        currency=a.currency,
        last_close=L.close,
        last_date=L.date,
        period_return=a.trend.period_return,
        period_return_note=note,
        period_volatility=a.trend.period_volatility,
        max_drawdown=a.trend.max_drawdown,
        rsi_14=L.rsi_14,
        macd_state=None if L.macd is None or L.macd_signal is None
        else ("above_signal" if L.macd > L.macd_signal else "below_signal"),
        rule_signal=a.signals.overall_signal,
        ml_trend=a.ml_trend,
        series=_downsample(points, SPARKLINE_POINTS) if sparkline else points,
    )


def compare_stocks(
    provider: MarketDataProvider, tickers: list[str], market: Market, period: AnalysisPeriod
) -> list[StockSnapshot]:
    unique = list(dict.fromkeys(t.strip().upper() for t in tickers if t.strip()))[:MAX_COMPARE]
    with ThreadPoolExecutor(max_workers=MAX_COMPARE) as pool:
        return map_with_context(pool, lambda t: snapshot(provider, t, market, period), unique)


def similar_stocks(
    provider: MarketDataProvider, ticker: str, market: Market, period: AnalysisPeriod, limit: int = 4
) -> tuple[str | None, list[StockSnapshot]]:
    """Companies in the same sector and market, with their trend snapshot."""
    symbol = normalize_ticker(ticker, market)
    profile = provider.get_profile(symbol, market)
    candidates = default_peers(profile.sector, symbol, market, limit=limit + 4)
    with ThreadPoolExecutor(max_workers=6) as pool:
        snaps = map_with_context(pool, lambda tm: snapshot(provider, tm[0], tm[1], period, sparkline=True), candidates)
    return profile.sector, [s for s in snaps if s.status == "ok"][:limit]
