"""Technical Analysis Agent (Module 4), built as a LangGraph state graph.

    fetch_prices -> compute_indicators -> interpret -> finalize
         |
         +-- (no usable prices) --> END

Indicators and conditions come from tested Python functions (app.technicals).
The overall signal (upward / downward / mixed) is decided by fixed rules, not by
the LLM. Gemini only explains the results; without it, a rule-based explanation
is used.
"""

import json
import logging
from typing import Literal, TypedDict

from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel, Field

from app.agents.grounding import ungrounded_numbers
from app.agents.llm import LLMError, StructuredLLM
from app.market_data.base import MarketDataProvider, PriceHistory, ProviderError, SourceInfo
from app.market_data.markets import PERIOD_LABELS, AnalysisPeriod, Market
from app.market_data.validation import validate_price_history
from app.technicals.analysis import (
    CROSS_LOOKBACK_MA,
    CROSS_LOOKBACK_MACD,
    HIGH_VOL_RATIO,
    RSI_OVERBOUGHT,
    RSI_OVERSOLD,
    WARMUP_FETCH,
    OverallSignal,
    TechnicalAnalysis,
    compute_technical_analysis,
)

log = logging.getLogger(__name__)

AGENT_NAME = "technical_analysis"
DISCLAIMER = (
    "Technical indicators describe past price behaviour. They are not predictions and not investment advice."
)


class TechnicalInterpretation(BaseModel):
    summary: str = Field(description="2-3 sentence overview: price trend and what the indicators show overall")
    trend: str = Field(description="Price trend over the analysis window: return, trend line, drawdown, range")
    moving_averages: str = Field(description="Close vs 20/50/200-day SMAs and 12/26-day EMAs, and any crosses")
    momentum: str = Field(description="RSI level and zone; MACD vs signal line and histogram")
    volatility: str = Field(description="Period and 20-day annualised volatility, and what that means for price swings")
    conditions_summary: str = Field(description="Which predefined technical conditions are met")
    bullish_signals: list[str]
    bearish_signals: list[str]
    data_gaps: list[str]
    overall_signal: OverallSignal
    confidence: Literal["high", "medium", "low"]


class TechnicalAgentOutput(BaseModel):
    agent: str = AGENT_NAME
    ticker: str
    market: str
    analysis: TechnicalAnalysis
    interpretation: TechnicalInterpretation
    generated_by: str
    llm_error: str | None = None
    ungrounded_numbers: list[str] = []
    sources: list[SourceInfo]
    disclaimer: str = DISCLAIMER


class TechnicalAgentError(Exception):
    pass


class AgentState(TypedDict, total=False):
    ticker: str
    market: Market
    period: AnalysisPeriod
    history: PriceHistory
    analysis: TechnicalAnalysis
    interpretation: TechnicalInterpretation
    generated_by: str
    llm_error: str | None
    sources: list[SourceInfo]
    notes: list[str]
    error: str | None
    output: TechnicalAgentOutput


# ---------------------------------------------------------------------------
# Rule-based interpretation


def _pct(v: float | None) -> str:
    return "n/a" if v is None else f"{v * 100:.1f}%"


def _n(v: float | None, d: int = 2) -> str:
    return "n/a" if v is None else f"{v:,.{d}f}"


def _vs(close: float, ma: float | None, label: str) -> str | None:
    if ma is None:
        return None
    return f"{'above' if close > ma else 'below' if close < ma else 'at'} its {label} ({_n(ma)})"


def rule_based_interpretation(a: TechnicalAnalysis) -> TechnicalInterpretation:
    L, T, S = a.latest, a.trend, a.signals
    cur = a.currency or ""
    period_label = PERIOD_LABELS[AnalysisPeriod(a.period)].lower()
    met = [c for c in a.conditions if c.status == "met"]

    ma_parts = [p for p in (_vs(L.close, L.sma_20, "20-day SMA"), _vs(L.close, L.sma_50, "50-day SMA"),
                            _vs(L.close, L.sma_200, "200-day SMA")) if p]
    ma_text = f"The close of {_n(L.close)} {cur} is " + ", ".join(ma_parts) + "." if ma_parts else "Moving averages unavailable."
    if L.ema_12 is not None and L.ema_26 is not None:
        ma_text += f" The 12-day EMA ({_n(L.ema_12)}) is {'above' if L.ema_12 > L.ema_26 else 'below'} the 26-day EMA ({_n(L.ema_26)})."
    crosses = [c.name + " (" + c.detail.split('; ')[-1] + ")" for c in met if c.id in ("golden_cross", "death_cross")]
    if crosses:
        ma_text += " " + "; ".join(crosses) + "."

    if L.rsi_14 is None:
        rsi_text = "RSI unavailable."
    else:
        zone = "overbought" if L.rsi_14 > RSI_OVERBOUGHT else "oversold" if L.rsi_14 < RSI_OVERSOLD else "neutral"
        rsi_text = f"14-day RSI is {L.rsi_14:.1f} ({zone} zone; {RSI_OVERSOLD}-{RSI_OVERBOUGHT} is neutral)."
    if L.macd is None or L.macd_signal is None:
        macd_text = "MACD unavailable."
    else:
        macd_text = (
            f"MACD ({_n(L.macd, 3)}) is {'above' if L.macd > L.macd_signal else 'below'} its signal line "
            f"({_n(L.macd_signal, 3)}), histogram {_n(L.macd_hist, 3)}."
        )
        if any(c.id == "macd_bullish_cross" for c in met):
            macd_text += f" It crossed above the signal line within the last {CROSS_LOOKBACK_MACD} sessions."
        if any(c.id == "macd_bearish_cross" for c in met):
            macd_text += f" It crossed below the signal line within the last {CROSS_LOOKBACK_MACD} sessions."

    pv = T.period_volatility
    level = "n/a" if pv is None else "low" if pv < 0.20 else "moderate" if pv < 0.40 else "high"
    vol_text = (
        f"Annualised volatility over the window is {_pct(pv)} ({level}); the latest 20-day volatility is "
        f"{_pct(L.volatility_20d)}."
    )
    if any(c.id == "high_volatility" for c in met):
        vol_text += f" Recent volatility is at least {HIGH_VOL_RATIO}x the period average."

    trend_text = (
        f"From {a.analysis_start} to {a.analysis_end} the price changed {_pct(T.period_return)}. "
        f"A trend line through the closes implies {_pct(T.annualized_trend)} a year (R² {_n(T.trend_r2)}), "
        f"so the trend is classed as {T.direction.replace('_', ' ')}. "
        f"Largest drawdown: {_pct(T.max_drawdown)}; range {_n(T.period_low)}-{_n(T.period_high)} {cur}."
    )
    if T.high_52w is not None:
        trend_text += f" The close is {_pct(T.pct_from_52w_high)} from the 52-week high of {_n(T.high_52w)}."

    signal_word = {"upward": "point upward", "downward": "point downward", "mixed": "are mixed",
                   "insufficient_data": "cannot be assessed (not enough data)"}[S.overall_signal]
    summary = (
        f"{a.ticker} closed at {_n(L.close)} {cur} on {L.date}, {_pct(T.period_return)} over the {period_label} window. "
        f"Technical signals {signal_word}: {len(S.bullish)} bullish and {len(S.bearish)} bearish conditions are met."
    )
    if a.ml_trend is not None:
        summary += (
            f" The trend model classifies the last {a.ml_trend.window_days} trading days as "
            f"{a.ml_trend.display} ({a.ml_trend.confidence * 100:.0f}% confidence)."
        )

    confidence = (
        "low" if S.overall_signal == "insufficient_data" or a.bars_in_window < 20
        else "high" if a.bars_in_window >= 60 and not a.issues and L.sma_200 is not None
        else "medium"
    )
    return TechnicalInterpretation(
        summary=summary,
        trend=trend_text,
        moving_averages=ma_text,
        momentum=f"{rsi_text} {macd_text}",
        volatility=vol_text,
        conditions_summary=("Met: " + "; ".join(c.name for c in met) + ".") if met else "No predefined conditions are met.",
        bullish_signals=S.bullish,
        bearish_signals=S.bearish,
        data_gaps=list(a.issues),
        overall_signal=S.overall_signal,
        confidence=confidence,
    )


# ---------------------------------------------------------------------------
# LLM prompt

SYSTEM_PROMPT = f"""You are the Technical Analysis Agent in a stock research system.
You explain technical indicators using ONLY the computed values you are given.

Rules:
- Never invent or recalculate numbers. Quote values as provided. Fractions are percentages
  (0.153 means 15.3%); RSI is already on a 0-100 scale.
- overall_signal must equal the computed overall_signal you are given; explain why using the met conditions.
- ml_trend_model is a trained classifier's label for the last 20 trading days (Rising/Stable/Dropping);
  mention it in the summary with its confidence. It describes the recent trend, not the future.
- RSI above {RSI_OVERBOUGHT} is overbought, below {RSI_OVERSOLD} oversold. Golden/death crosses are checked over the
  last {CROSS_LOOKBACK_MA} sessions, MACD crosses over the last {CROSS_LOOKBACK_MACD}.
- If a value is null, say it is unavailable and why (see issues). List every issue in data_gaps.
- Technical indicators describe past behaviour; never present them as predictions.
  Do not give buy/sell/hold recommendations or price targets."""


def _llm_payload(a: TechnicalAnalysis) -> dict:
    return {
        "ticker": a.ticker,
        "market": a.market,
        "currency": a.currency,
        "analysis_period": a.period,
        "window": {"start": a.analysis_start, "end": a.analysis_end, "trading_days": a.bars_in_window},
        "latest": a.latest.model_dump(),
        "trend": a.trend.model_dump(),
        "conditions": [c.model_dump() for c in a.conditions],
        "computed_overall_signal": a.signals.overall_signal,
        "ml_trend_model": None if a.ml_trend is None else {
            "label": a.ml_trend.display,
            "confidence": a.ml_trend.confidence,
            "window_trading_days": a.ml_trend.window_days,
            "model_test_accuracy": a.ml_trend.model.test_accuracy,
        },
        "issues": a.issues,
    }


def build_prompt(a: TechnicalAnalysis) -> str:
    return "Explain these technical analysis results.\n\n" + json.dumps(_llm_payload(a), indent=1)


# Thresholds and window lengths the explanation may legitimately mention
_ALLOWED_CONSTANTS = (14, 20, 26, 50, 52, 70, 30, 200, 252, 9, 12, 5, 1.5, 0.3, 365, 3)


# ---------------------------------------------------------------------------
# Graph


class TechnicalAnalysisAgent:
    def __init__(self, provider: MarketDataProvider, llm: StructuredLLM | None = None):
        self.provider = provider
        self.llm = llm
        self.graph = self._build_graph()

    def _build_graph(self):
        g = StateGraph(AgentState)
        g.add_node("fetch_prices", self._fetch_prices)
        g.add_node("compute_indicators", self._compute)
        g.add_node("interpret", self._interpret)
        g.add_node("finalize", self._finalize)
        g.add_edge(START, "fetch_prices")
        g.add_conditional_edges(
            "fetch_prices", lambda s: "stop" if s.get("error") else "go", {"stop": END, "go": "compute_indicators"}
        )
        g.add_edge("compute_indicators", "interpret")
        g.add_edge("interpret", "finalize")
        g.add_edge("finalize", END)
        return g.compile()

    def _fetch_prices(self, state: AgentState) -> dict:
        ticker, market, period = state["ticker"], state["market"], state["period"]
        notes: list[str] = []
        fetch_period = WARMUP_FETCH[period]
        try:
            history = self.provider.get_price_history(ticker, market, fetch_period)
        except ProviderError as exc:
            if fetch_period == period:
                return {"error": f"Could not retrieve prices for {ticker} ({market.value}): {exc}"}
            notes.append(f"Longer warm-up history unavailable ({exc}); indicators use the requested period only")
            try:
                history = self.provider.get_price_history(ticker, market, period)
            except ProviderError as exc2:
                return {"error": f"Could not retrieve prices for {ticker} ({market.value}): {exc2}"}
        cleaned, report = validate_price_history(history)
        if len(cleaned.bars) < 2:
            return {"error": f"Not enough valid price data for {ticker} after validation"}
        removed = report.removed_rows
        if removed:
            notes.append(f"{removed} invalid price row(s) removed before calculating indicators")
        return {"history": cleaned, "sources": [cleaned.source], "notes": notes}

    def _compute(self, state: AgentState) -> dict:
        h = state["history"]
        analysis = compute_technical_analysis(h.bars, h.ticker, state["market"].value, state["period"], h.currency)
        if state.get("notes"):
            analysis.issues.extend(state["notes"])
        return {"analysis": analysis}

    def _interpret(self, state: AgentState) -> dict:
        a = state["analysis"]
        if self.llm is None:
            return {"interpretation": rule_based_interpretation(a), "generated_by": "rule-based", "llm_error": None}
        try:
            interp = self.llm.generate(SYSTEM_PROMPT, build_prompt(a), TechnicalInterpretation)
            return {"interpretation": interp, "generated_by": f"gemini:{self.llm.model_name}", "llm_error": None}
        except LLMError as exc:
            log.warning("LLM technical interpretation failed, using rule-based text: %s", exc)
            return {"interpretation": rule_based_interpretation(a), "generated_by": "rule-based", "llm_error": str(exc)}

    def _finalize(self, state: AgentState) -> dict:
        a = state["analysis"]
        interp = state["interpretation"].model_copy(deep=True)
        # The signal is rule-based; the model only explains it
        interp.overall_signal = a.signals.overall_signal
        for issue in a.issues:
            if issue not in interp.data_gaps:
                interp.data_gaps.append(issue)

        ungrounded: list[str] = []
        if state.get("generated_by", "").startswith("gemini"):
            text = " ".join([interp.summary, interp.trend, interp.moving_averages, interp.momentum,
                             interp.volatility, interp.conditions_summary, *interp.bullish_signals,
                             *interp.bearish_signals])
            ungrounded = ungrounded_numbers(text, _llm_payload(a), extra_allowed=_ALLOWED_CONSTANTS)

        return {
            "output": TechnicalAgentOutput(
                ticker=a.ticker,
                market=a.market,
                analysis=a,
                interpretation=interp,
                generated_by=state.get("generated_by", "rule-based"),
                llm_error=state.get("llm_error"),
                ungrounded_numbers=ungrounded,
                sources=state.get("sources", []),
            )
        }

    def run(self, ticker: str, market: Market, period: AnalysisPeriod) -> TechnicalAgentOutput:
        final = self.graph.invoke({"ticker": ticker, "market": market, "period": period})
        if final.get("error"):
            raise TechnicalAgentError(final["error"])
        return final["output"]
