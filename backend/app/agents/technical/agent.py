"""Technical Analysis Agent (Module 4).

Looks only at the price history: moving averages, RSI, MACD, volatility and
the overall trend, then checks a fixed list of conditions (conditions.py) and
says whether they point to an upward trend, a downward trend or mixed signals.

Indicators are calculated on a longer history than the period shown, so that
for example the 200-day average already has a value on the first day of the
chart. Technical indicators describe what prices have done; they are not
predictions.
"""

import math
from datetime import UTC, datetime

import pandas as pd

from app.agents.technical import indicators as ind
from app.agents.technical.conditions import Snapshot, evaluate
from app.models.enums import AgentStatus, AnalysisPeriod, Market
from app.schemas.agents import (
    ChartSeries,
    DataIssue,
    Finding,
    IndicatorValue,
    TechnicalAnalysis,
)
from app.services.market_data import MarketDataService, SymbolNotFoundError
from app.services.market_data.symbols import MARKET_CURRENCY, PERIOD_DAYS

AGENT_NAME = "technical_analysis"
AGENT_VERSION = "1.0"

# About 300 calendar days = the ~200 trading days SMA(200) needs, plus a margin.
WARMUP_DAYS = 300
MIN_ROWS = 30  # below this, indicators are not worth reporting
VERDICT_MARGIN = 2  # bullish minus bearish conditions needed for a clear verdict

LIMITATIONS = [
    "Technical indicators describe historical market conditions and should not be treated as guaranteed predictions.",
    "Prices are not adjusted for dividends. Stock splits show up as large one-day moves (see data checks).",
    "Indicators use daily closing prices from Yahoo Finance; the latest day may still be in progress during market hours.",
    "This is research support, not investment advice.",
]


def _clean(values: pd.Series, digits: int = 4) -> list[float | None]:
    return [None if pd.isna(v) else round(float(v), digits) for v in values]


def _last(series: pd.Series) -> float | None:
    value = series.iloc[-1] if len(series) else math.nan
    return None if pd.isna(value) else float(value)


class TechnicalAnalysisAgent:
    def __init__(self, market_data: MarketDataService):
        self.market_data = market_data

    def run(self, ticker: str, market: Market, period: AnalysisPeriod = AnalysisPeriod.ONE_YEAR) -> TechnicalAnalysis:
        generated_at = datetime.now(UTC)
        try:
            frame, quality, source = self.market_data.get_history_frame(ticker, market, period, extra_days=WARMUP_DAYS)
        except SymbolNotFoundError as exc:
            return self._unavailable(ticker, market, period, generated_at, str(exc))

        issues = [
            DataIssue(code=i.code, severity=i.severity, message=i.message)
            for i in quality.issues
            if i.severity != "info" or i.code in ("zero_volume", "long_gaps")
        ]
        close = frame["close"].astype(float)
        if len(close) < MIN_ROWS:
            return self._unavailable(ticker, market, period, generated_at,
                                     f"only {len(close)} trading day(s) of prices are available, at least {MIN_ROWS} are needed",
                                     issues, [source])

        # Indicators on the full history (including the warm-up days) ...
        series = {
            "sma20": ind.sma(close, 20), "sma50": ind.sma(close, 50), "sma200": ind.sma(close, 200),
            "ema20": ind.ema(close, 20), "ema50": ind.ema(close, 50), "rsi14": ind.rsi(close, 14),
            "volatility20": ind.rolling_volatility(close, 20),
        }
        macd = ind.macd(close)
        conditions = evaluate(Snapshot(
            close=close, sma20=series["sma20"], sma50=series["sma50"], sma200=series["sma200"],
            ema20=series["ema20"], ema50=series["ema50"], rsi14=series["rsi14"],
            macd=macd["macd"], signal=macd["signal"], volatility20=series["volatility20"],
        ))
        if pd.isna(series["sma200"].iloc[-1]):
            issues.append(DataIssue(code="short_for_sma200", severity="info",
                                    message="Less than 200 trading days of history: the 200-day average and the conditions that use it are skipped."))

        # ... but statistics and the chart cover only the requested period.
        start = close.index[-1] - pd.Timedelta(days=PERIOD_DAYS[period])
        window = close.index >= start
        shown = close[window]
        period_return = float(shown.iloc[-1] / shown.iloc[0] - 1) if len(shown) > 1 else None
        slope, r2 = ind.trend_line(shown)
        volatility = ind.annualised_volatility(shown)

        bullish = sum(c.triggered and c.signal == "bullish" for c in conditions)
        bearish = sum(c.triggered and c.signal == "bearish" for c in conditions)
        verdict = self._verdict(bullish, bearish, close.iloc[-1], _last(series["sma50"]))

        indicators = [
            IndicatorValue(key="sma20", label="SMA 20", value=_last(series["sma20"]), description="Average close of the last 20 trading days"),
            IndicatorValue(key="sma50", label="SMA 50", value=_last(series["sma50"]), description="Average close of the last 50 trading days"),
            IndicatorValue(key="sma200", label="SMA 200", value=_last(series["sma200"]), description="Average close of the last 200 trading days"),
            IndicatorValue(key="ema20", label="EMA 20", value=_last(series["ema20"]), description="Exponential average, recent days weigh more (k = 2/21)"),
            IndicatorValue(key="ema50", label="EMA 50", value=_last(series["ema50"]), description="Exponential average over 50 days (k = 2/51)"),
            IndicatorValue(key="rsi14", label="RSI 14", value=_last(series["rsi14"]), description="Wilder's Relative Strength Index, 0-100; above 70 overbought, below 30 oversold"),
            IndicatorValue(key="macd", label="MACD", value=_last(macd["macd"]), description="EMA(12) - EMA(26)"),
            IndicatorValue(key="macd_signal", label="MACD signal", value=_last(macd["signal"]), description="EMA(9) of MACD"),
            IndicatorValue(key="macd_histogram", label="MACD histogram", value=_last(macd["histogram"]), description="MACD - signal; growing bars mean strengthening momentum"),
            IndicatorValue(key="volatility20", label="Volatility (20 days)", value=_last(series["volatility20"]), description="Annualised standard deviation of daily log returns, last 20 days"),
        ]

        chart = ChartSeries(
            dates=[d.date() for d in shown.index],
            close=_clean(shown),
            **{name: _clean(values[window]) for name, values in series.items()},
            macd=_clean(macd["macd"][window]),
            macd_signal=_clean(macd["signal"][window]),
            macd_histogram=_clean(macd["histogram"][window]),
        )

        currency = MARKET_CURRENCY[market]
        findings = self._findings(conditions, period, period_return, slope, r2, volatility)
        summary = self._summary(ticker, period, verdict, bullish, bearish, period_return, close.iloc[-1],
                                _last(series["rsi14"]), volatility, currency)

        return TechnicalAnalysis(
            agent=AGENT_NAME, version=AGENT_VERSION, ticker=ticker, market=market,
            status=AgentStatus.SUCCESS, generated_at=generated_at, period=period,
            as_of=close.index[-1].date(), currency=currency, price=float(close.iloc[-1]),
            verdict=verdict, period_return=period_return, trend_slope=slope, trend_r2=r2,
            volatility=volatility, period_high=float(frame["high"][window].max()),
            period_low=float(frame["low"][window].min()),
            indicators=indicators, conditions=conditions, chart=chart,
            summary=summary, findings=findings, data_issues=issues,
            limitations=LIMITATIONS, sources=[source],
        )

    # ---------- pieces ----------

    @staticmethod
    def _verdict(bullish: int, bearish: int, price: float, sma50: float | None) -> str:
        """Upward / downward only when the conditions clearly agree and the price is on the same side of SMA50."""
        if bullish + bearish < 3:
            return "insufficient_data"
        if bullish - bearish >= VERDICT_MARGIN and (sma50 is None or price > sma50):
            return "upward"
        if bearish - bullish >= VERDICT_MARGIN and (sma50 is None or price < sma50):
            return "downward"
        return "mixed"

    def _unavailable(self, ticker, market, period, generated_at, reason, issues=None, sources=None) -> TechnicalAnalysis:
        return TechnicalAnalysis(
            agent=AGENT_NAME, version=AGENT_VERSION, ticker=ticker, market=market,
            status=AgentStatus.UNAVAILABLE, generated_at=generated_at, period=period, as_of=None,
            currency=MARKET_CURRENCY[market], price=None, verdict="insufficient_data", period_return=None,
            trend_slope=None, trend_r2=None, volatility=None, period_high=None, period_low=None,
            indicators=[], conditions=[],
            chart=ChartSeries(dates=[], close=[], sma20=[], sma50=[], sma200=[], ema20=[], ema50=[], rsi14=[],
                              macd=[], macd_signal=[], macd_histogram=[], volatility20=[]),
            summary=f"Technical analysis is unavailable: {reason}.",
            findings=[], data_issues=(issues or []) + [DataIssue(code="not_enough_prices", severity="error", message=reason)],
            limitations=LIMITATIONS, sources=sources or [],
        )

    @staticmethod
    def _findings(conditions, period, period_return, slope, r2, volatility) -> list[Finding]:
        findings = []
        if period_return is not None:
            findings.append(Finding(category="Trend", kind="calculated",
                                    signal="positive" if period_return > 0 else "negative" if period_return < 0 else "neutral",
                                    text=f"The price changed by {period_return:+.1%} over {period.value}."))
        if slope is not None:
            strength = "closely" if r2 >= 0.7 else "loosely" if r2 >= 0.3 else "barely"
            findings.append(Finding(category="Trend", kind="calculated", signal="neutral",
                                    text=f"A straight-line fit has a slope of {slope:+.1%} a year (R² {r2:.2f}): prices followed it {strength}."))
        if volatility is not None:
            findings.append(Finding(category="Volatility", kind="calculated", signal="neutral",
                                    text=f"Annualised volatility over {period.value} was {volatility:.1%}."))
        for c in conditions:
            if c.triggered and c.signal != "neutral":
                findings.append(Finding(category="Condition", kind="interpretation",
                                        signal="positive" if c.signal == "bullish" else "negative",
                                        text=f"{c.name}: {c.detail}"))
        return findings

    @staticmethod
    def _summary(ticker, period, verdict, bullish, bearish, period_return, price, rsi_now, volatility, currency) -> str:
        verdict_text = {
            "upward": "point to an upward trend",
            "downward": "point to a downward trend",
            "mixed": "give mixed signals",
            "insufficient_data": "are too few to judge the trend",
        }[verdict]
        parts = [f"{ticker} closed at {price:,.2f} {currency}"]
        if period_return is not None:
            parts[0] += f", {period_return:+.1%} over {period.value}"
        parts[0] += "."
        parts.append(f"Of the predefined conditions, {bullish} are bullish and {bearish} bearish, which {verdict_text}.")
        if rsi_now is not None:
            parts.append(f"RSI(14) is {rsi_now:.1f}.")
        if volatility is not None:
            parts.append(f"Annualised volatility is {volatility:.1%}.")
        parts.append("These indicators describe past prices and are not a prediction.")
        return " ".join(parts)
