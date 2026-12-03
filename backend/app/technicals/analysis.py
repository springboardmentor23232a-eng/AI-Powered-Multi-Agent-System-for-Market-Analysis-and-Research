"""Technical analysis built on the indicator functions.

Indicators need warm-up data (SMA-200 needs 200 trading days), so the agent
fetches a longer history than the analysis period, computes indicators on all
of it, and then reports only the requested window.
"""

from datetime import date, timedelta
from typing import Literal

from pydantic import BaseModel

from app.market_data.base import PriceBar
from app.ml.registry import TrendPrediction, predict_trend_from_bars
from app.market_data.markets import PERIOD_DAYS, AnalysisPeriod
from app.technicals import indicators as ind

# History fetched for each analysis period, so long indicators are ready on day one of the window
# (SMA-200 needs ~200 trading days before the window starts: 1Y covers a 1M window, longer windows need 5Y)
WARMUP_FETCH = {
    AnalysisPeriod.ONE_MONTH: AnalysisPeriod.ONE_YEAR,
    AnalysisPeriod.THREE_MONTHS: AnalysisPeriod.FIVE_YEARS,
    AnalysisPeriod.SIX_MONTHS: AnalysisPeriod.FIVE_YEARS,
    AnalysisPeriod.ONE_YEAR: AnalysisPeriod.FIVE_YEARS,
    AnalysisPeriod.FIVE_YEARS: AnalysisPeriod.FIVE_YEARS,
}

RSI_OVERBOUGHT = 70
RSI_OVERSOLD = 30
CROSS_LOOKBACK_MA = 20  # sessions to look back for golden/death crosses
CROSS_LOOKBACK_MACD = 5
NEAR_EXTREME = 0.05  # within 5% of the 52-week high/low
HIGH_VOL_RATIO = 1.5
TREND_MIN_GROWTH = 0.05  # +/-5% a year
TREND_MIN_R2 = 0.30

Signal = Literal["bullish", "bearish", "neutral"]
Status = Literal["met", "not_met", "unavailable"]
OverallSignal = Literal["upward", "downward", "mixed", "insufficient_data"]


class IndicatorPoint(BaseModel):
    date: str
    open: float | None = None
    high: float | None = None
    low: float | None = None
    close: float
    volume: float | None = None
    sma_20: float | None = None
    sma_50: float | None = None
    sma_200: float | None = None
    ema_12: float | None = None
    ema_26: float | None = None
    rsi_14: float | None = None
    macd: float | None = None
    macd_signal: float | None = None
    macd_hist: float | None = None
    volatility_20d: float | None = None


class LatestIndicators(BaseModel):
    date: str
    close: float
    sma_20: float | None
    sma_50: float | None
    sma_200: float | None
    ema_12: float | None
    ema_26: float | None
    rsi_14: float | None
    macd: float | None
    macd_signal: float | None
    macd_hist: float | None
    volatility_20d: float | None


class TrendStats(BaseModel):
    period_return: float | None
    annualized_trend: float | None  # growth rate implied by a log-linear fit
    trend_r2: float | None
    direction: Literal["upward", "downward", "sideways", "insufficient_data"]
    period_volatility: float | None  # annualised, over the analysis window
    max_drawdown: float | None
    period_high: float | None
    period_low: float | None
    high_52w: float | None
    low_52w: float | None
    pct_from_52w_high: float | None
    pct_from_52w_low: float | None


class TechnicalCondition(BaseModel):
    id: str
    name: str
    status: Status
    signal: Signal  # what the condition suggests when met
    value: float | None = None
    detail: str


class SignalSummary(BaseModel):
    bullish: list[str]
    bearish: list[str]
    neutral: list[str]
    overall_signal: OverallSignal


class TechnicalAnalysis(BaseModel):
    ticker: str
    market: str
    period: str
    currency: str | None
    analysis_start: str
    analysis_end: str
    bars_in_window: int
    bars_total: int
    latest: LatestIndicators
    trend: TrendStats
    conditions: list[TechnicalCondition]
    signals: SignalSummary
    series: list[IndicatorPoint]
    issues: list[str]
    ml_trend: TrendPrediction | None = None  # trained Rising/Stable/Dropping classifier (notebook 3)


def _r(v: float | None, digits: int = 4) -> float | None:
    return None if v is None else round(v, digits)


def _cond(
    id: str, name: str, signal: Signal, test: bool | None, value: float | None, detail: str
) -> TechnicalCondition:
    status: Status = "unavailable" if test is None else "met" if test else "not_met"
    return TechnicalCondition(id=id, name=name, status=status, signal=signal, value=_r(value), detail=detail)


def _cmp(a: float | None, b: float | None, op) -> bool | None:
    return None if a is None or b is None else op(a, b)


def evaluate_conditions(
    latest: LatestIndicators,
    trend: TrendStats,
    sma50: ind.Series,
    sma200: ind.Series,
    macd_line: ind.Series,
    macd_sig: ind.Series,
) -> list[TechnicalCondition]:
    c, s50, s200, rsi_v = latest.close, latest.sma_50, latest.sma_200, latest.rsi_14
    gt, lt = (lambda a, b: a > b), (lambda a, b: a < b)
    ma_cross, ma_ago = ind.last_cross(sma50, sma200, CROSS_LOOKBACK_MA)
    m_cross, m_ago = ind.last_cross(macd_line, macd_sig, CROSS_LOOKBACK_MACD)
    ma_ready = s50 is not None and s200 is not None
    macd_ready = latest.macd is not None and latest.macd_signal is not None
    vol_ratio = (
        latest.volatility_20d / trend.period_volatility
        if latest.volatility_20d is not None and trend.period_volatility
        else None
    )
    ago = lambda n: "today" if n == 0 else f"{n} session{'s' if n != 1 else ''} ago"  # noqa: E731

    return [
        _cond("trend_up", "Price in a steady uptrend", "bullish",
              None if trend.direction == "insufficient_data" else trend.direction == "upward", trend.annualized_trend,
              "Log-linear fit of closing prices rises at least 5% a year with R² ≥ 0.30"),
        _cond("trend_down", "Price in a steady downtrend", "bearish",
              None if trend.direction == "insufficient_data" else trend.direction == "downward", trend.annualized_trend,
              "Log-linear fit of closing prices falls at least 5% a year with R² ≥ 0.30"),
        _cond("above_sma50", "Close above 50-day SMA", "bullish", _cmp(c, s50, gt), s50,
              "Short-to-medium-term trend is up"),
        _cond("below_sma50", "Close below 50-day SMA", "bearish", _cmp(c, s50, lt), s50,
              "Short-to-medium-term trend is down"),
        _cond("above_sma200", "Close above 200-day SMA", "bullish", _cmp(c, s200, gt), s200,
              "Long-term trend is up"),
        _cond("below_sma200", "Close below 200-day SMA", "bearish", _cmp(c, s200, lt), s200,
              "Long-term trend is down"),
        _cond("golden_cross", "Golden cross (SMA-50 crossed above SMA-200)", "bullish",
              (ma_cross == "above") if ma_ready else None, None,
              f"Within the last {CROSS_LOOKBACK_MA} sessions" + (f"; occurred {ago(ma_ago)}" if ma_cross == "above" else "")),
        _cond("death_cross", "Death cross (SMA-50 crossed below SMA-200)", "bearish",
              (ma_cross == "below") if ma_ready else None, None,
              f"Within the last {CROSS_LOOKBACK_MA} sessions" + (f"; occurred {ago(ma_ago)}" if ma_cross == "below" else "")),
        _cond("rsi_overbought", f"RSI above {RSI_OVERBOUGHT} (overbought)", "bearish",
              _cmp(rsi_v, RSI_OVERBOUGHT, gt), rsi_v, "Strong recent gains; risk of a pullback"),
        _cond("rsi_oversold", f"RSI below {RSI_OVERSOLD} (oversold)", "bullish",
              _cmp(rsi_v, RSI_OVERSOLD, lt), rsi_v, "Strong recent losses; potential for a rebound"),
        _cond("macd_above_signal", "MACD above signal line", "bullish",
              _cmp(latest.macd, latest.macd_signal, gt), latest.macd_hist, "Positive momentum"),
        _cond("macd_below_signal", "MACD below signal line", "bearish",
              _cmp(latest.macd, latest.macd_signal, lt), latest.macd_hist, "Negative momentum"),
        _cond("macd_bullish_cross", "MACD crossed above signal recently", "bullish",
              (m_cross == "above") if macd_ready else None, None,
              f"Within the last {CROSS_LOOKBACK_MACD} sessions" + (f"; occurred {ago(m_ago)}" if m_cross == "above" else "")),
        _cond("macd_bearish_cross", "MACD crossed below signal recently", "bearish",
              (m_cross == "below") if macd_ready else None, None,
              f"Within the last {CROSS_LOOKBACK_MACD} sessions" + (f"; occurred {ago(m_ago)}" if m_cross == "below" else "")),
        _cond("near_52w_high", "Within 5% of 52-week high", "bullish",
              None if trend.pct_from_52w_high is None else trend.pct_from_52w_high >= -NEAR_EXTREME,
              trend.pct_from_52w_high, "Trading close to its highest level of the past year"),
        _cond("near_52w_low", "Within 5% of 52-week low", "bearish",
              None if trend.pct_from_52w_low is None else trend.pct_from_52w_low <= NEAR_EXTREME,
              trend.pct_from_52w_low, "Trading close to its lowest level of the past year"),
        _cond("high_volatility", "Volatility elevated (20-day vs period)", "neutral",
              None if vol_ratio is None else vol_ratio >= HIGH_VOL_RATIO, vol_ratio,
              f"20-day volatility at least {HIGH_VOL_RATIO}x the period's average; larger price swings than usual"),
    ]


def summarize_signals(conditions: list[TechnicalCondition]) -> SignalSummary:
    met = [c for c in conditions if c.status == "met"]
    bull = [c.name for c in met if c.signal == "bullish"]
    bear = [c.name for c in met if c.signal == "bearish"]
    neutral = [c.name for c in met if c.signal == "neutral"]
    # Need at least two independent indicator families (trend line, 50-day SMA, MACD) to call a direction
    families = {"trend_up": "trend", "above_sma50": "sma50", "macd_above_signal": "macd"}
    available = {families[c.id] for c in conditions if c.id in families and c.status != "unavailable"}
    if len(available) < 2:
        overall: OverallSignal = "insufficient_data"
    elif len(bull) >= len(bear) + 2:
        overall = "upward"
    elif len(bear) >= len(bull) + 2:
        overall = "downward"
    else:
        overall = "mixed"
    return SignalSummary(bullish=bull, bearish=bear, neutral=neutral, overall_signal=overall)


def compute_technical_analysis(
    bars: list[PriceBar],
    ticker: str,
    market: str,
    period: AnalysisPeriod,
    currency: str | None = None,
) -> TechnicalAnalysis:
    """`bars` are validated daily bars (oldest first), covering at least the analysis period."""
    bars = [b for b in bars if b.close is not None]
    if len(bars) < 2:
        raise ValueError("At least two price observations are needed for technical analysis")
    closes = [b.close for b in bars]  # type: ignore[misc]
    issues: list[str] = []

    sma20, sma50, sma200 = ind.sma(closes, 20), ind.sma(closes, 50), ind.sma(closes, 200)
    ema12, ema26 = ind.ema(closes, 12), ind.ema(closes, 26)
    rsi14 = ind.rsi(closes, 14)
    macd_line, macd_sig, macd_hist = ind.macd(closes)
    vol20 = ind.rolling_volatility(closes, 20)

    # Analysis window = the requested period, ending at the latest bar
    end = date.fromisoformat(bars[-1].date)
    start_cutoff = (end - timedelta(days=PERIOD_DAYS[period] - 1)).isoformat()
    w0 = next(i for i, b in enumerate(bars) if b.date >= start_cutoff)
    window = closes[w0:]
    if w0 == 0 and len(bars) < 200:
        issues.append(
            f"Only {len(bars)} trading days of history were available; indicators that need a longer history "
            "(such as the 200-day SMA) may be missing at the start of the window"
        )
    for name, series, need in (("20-day SMA", sma20, 20), ("50-day SMA", sma50, 50), ("200-day SMA", sma200, 200),
                               ("MACD signal", macd_sig, 34), ("14-day RSI", rsi14, 15)):
        if series[-1] is None:
            issues.append(f"{name} unavailable: needs about {need} trading days, only {len(closes)} available")

    # 52-week extremes from the full history (needs ~1 year)
    year_cutoff = (end - timedelta(days=364)).isoformat()
    y0 = next(i for i, b in enumerate(bars) if b.date >= year_cutoff)
    has_full_year = date.fromisoformat(bars[0].date) <= end - timedelta(days=350)
    year_closes = closes[y0:]
    high_52w = max(year_closes) if has_full_year else None
    low_52w = min(year_closes) if has_full_year else None
    if not has_full_year:
        issues.append("Less than a year of history; 52-week high/low not computed")

    growth, r2 = ind.linear_trend(window)
    if growth is None or r2 is None or len(window) < 10:
        direction = "insufficient_data"
    elif growth >= TREND_MIN_GROWTH and r2 >= TREND_MIN_R2:
        direction = "upward"
    elif growth <= -TREND_MIN_GROWTH and r2 >= TREND_MIN_R2:
        direction = "downward"
    else:
        direction = "sideways"

    last = closes[-1]
    trend = TrendStats(
        period_return=_r(window[-1] / window[0] - 1 if window[0] else None, 6),
        annualized_trend=_r(growth, 6),
        trend_r2=_r(r2, 4),
        direction=direction,
        period_volatility=_r(ind.annualized_volatility(window), 6),
        max_drawdown=_r(ind.max_drawdown(window), 6),
        period_high=max(b.high if b.high is not None else b.close for b in bars[w0:]),
        period_low=min(b.low if b.low is not None else b.close for b in bars[w0:]),
        high_52w=high_52w,
        low_52w=low_52w,
        pct_from_52w_high=_r(last / high_52w - 1, 6) if high_52w else None,
        pct_from_52w_low=_r(last / low_52w - 1, 6) if low_52w else None,
    )

    i = len(closes) - 1
    latest = LatestIndicators(
        date=bars[-1].date,
        close=last,
        sma_20=_r(sma20[i]), sma_50=_r(sma50[i]), sma_200=_r(sma200[i]),
        ema_12=_r(ema12[i]), ema_26=_r(ema26[i]),
        rsi_14=_r(rsi14[i], 2),
        macd=_r(macd_line[i]), macd_signal=_r(macd_sig[i]), macd_hist=_r(macd_hist[i]),
        volatility_20d=_r(vol20[i], 6),
    )
    conditions = evaluate_conditions(latest, trend, sma50, sma200, macd_line, macd_sig)

    series = [
        IndicatorPoint(
            date=b.date, open=b.open, high=b.high, low=b.low, close=b.close, volume=b.volume,
            sma_20=_r(sma20[k]), sma_50=_r(sma50[k]), sma_200=_r(sma200[k]),
            ema_12=_r(ema12[k]), ema_26=_r(ema26[k]), rsi_14=_r(rsi14[k], 2),
            macd=_r(macd_line[k]), macd_signal=_r(macd_sig[k]), macd_hist=_r(macd_hist[k]),
            volatility_20d=_r(vol20[k], 6),
        )
        for k, b in enumerate(bars)
        if k >= w0
    ]
    try:
        ml_trend = predict_trend_from_bars(bars)
    except Exception as exc:  # a model problem must never break the analysis
        ml_trend = None
        issues.append(f"Trend model unavailable: {exc}")
    if ml_trend is None and len(bars) >= 60:
        issues.append("Trend model not loaded; run notebook 3 to create backend/app/ml/models/trend_model.joblib")

    return TechnicalAnalysis(
        ml_trend=ml_trend,
        ticker=ticker,
        market=market,
        period=period.value,
        currency=currency,
        analysis_start=bars[w0].date,
        analysis_end=bars[-1].date,
        bars_in_window=len(window),
        bars_total=len(bars),
        latest=latest,
        trend=trend,
        conditions=conditions,
        signals=summarize_signals(conditions),
        series=series,
        issues=issues,
    )
