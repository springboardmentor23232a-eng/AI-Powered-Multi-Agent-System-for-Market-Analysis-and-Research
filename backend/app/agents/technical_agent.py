"""Technical Analysis Agent with genuine LLM interpretation and validated indicators fallback."""

import time
from typing import Any
from pydantic import BaseModel, Field

from app.agents import llm_client
from app.agents.llm_client import invoke_structured_llm
from app.schemas.agent import TechnicalAgentOutput


class _TechnicalLLMOutput(BaseModel):
    momentum_analysis: str = Field(..., min_length=15)
    potential_scenarios: list[str] = Field(default_factory=list)
    bullish_signals: list[str] = Field(default_factory=list)
    bearish_signals: list[str] = Field(default_factory=list)
    historical_observations: list[str] = Field(default_factory=list)
    explanation: str = Field(..., min_length=20)


def _validate_technical_claims(
    parsed: _TechnicalLLMOutput,
    latest: dict[str, Any],
) -> None:
    """Reject predictive guarantees or fabricated SMA 200 values when unavailable."""
    lower = parsed.explanation.lower()
    if "guaranteed" in lower or "certain to rise" in lower or "will definitely" in lower:
        raise ValueError("Unsupported claim: technical output must not make guaranteed predictions.")
    if latest.get("sma_200") is None and "sma 200 is " in lower and "unavailable" not in lower:
        raise ValueError("Unsupported claim: cited SMA 200 value when sma_200 is unavailable.")


def run_technical_analysis(
    ticker: str,
    history_data: dict[str, Any],
    tech_summary: dict[str, Any],
    preflight_status: dict[str, Any] | None = None,
) -> TechnicalAgentOutput:
    """Interpret validated technical indicators via LLM with deterministic fallback."""
    t0 = time.perf_counter()
    latest = dict(tech_summary.get("latest", {}))
    trend = tech_summary.get("trend_interpretation", "unavailable")
    conditions = list(tech_summary.get("detected_conditions", []))
    bullish = list(tech_summary.get("bullish_signals", []))
    bearish = list(tech_summary.get("bearish_signals", []))
    observations = list(tech_summary.get("historical_observations", []))
    limitations = list(
        dict.fromkeys(
            list(tech_summary.get("limitations", []))
            + ["Technical indicators reflect historical price/volume behavior and do not guarantee future price direction."]
        )
    )

    latest_close = latest.get("latest_close")
    rsi = latest.get("rsi_14")
    macd = latest.get("macd")
    macd_sig = latest.get("macd_signal")
    vol = latest.get("historical_volatility_pct")
    bb_upper = latest.get("bb_upper")
    bb_lower = latest.get("bb_lower")
    sup20 = latest.get("support_20d")
    res20 = latest.get("resistance_20d")

    deterministic_momentum = (
        f"RSI(14) is {rsi if rsi is not None else 'Unavailable'} and MACD ({macd if macd is not None else 'Unavailable'}) "
        f"is {'above' if (macd is not None and macd_sig is not None and macd > macd_sig) else 'below' if (macd is not None and macd_sig is not None and macd < macd_sig) else 'near'} "
        f"its signal line ({macd_sig if macd_sig is not None else 'Unavailable'})."
    )
    deterministic_scenarios = [
        f"Bullish continuation: sustained closes above resistance ({res20 if res20 is not None else '20d high'}) on elevated volume.",
        f"Bearish breakdown: loss of near-term support ({sup20 if sup20 is not None else '20d low'}) or lower Bollinger Band ({bb_lower if bb_lower is not None else 'N/A'}).",
    ]
    deterministic_explanation = (
        f"Technical analysis for {ticker} across {latest.get('sessions_analyzed', 0)} sessions "
        f"(as of {latest.get('as_of_date', 'N/A')}): overall trend regime is '{trend}'. "
        f"Latest close: {latest_close if latest_close is not None else 'Unavailable'}, "
        f"RSI(14): {rsi if rsi is not None else 'Unavailable'}, "
        f"MACD: {macd if macd is not None else 'Unavailable'} vs Signal: {macd_sig if macd_sig is not None else 'Unavailable'}, "
        f"Bollinger Bands: [{bb_lower if bb_lower is not None else 'N/A'} – {bb_upper if bb_upper is not None else 'N/A'}], "
        f"Annualized Volatility: {f'{vol:.2f}%' if vol is not None else 'Unavailable'}. "
        "Note: Indicators describe past market action and are not predictive guarantees."
    )

    if llm_client.get_settings().is_local_ollama:
        compact_latest = {
            k: v
            for k, v in latest.items()
            if k != "volume_trend"
        }
        if isinstance(latest.get("volume_trend"), dict):
            compact_latest["volume_status"] = latest["volume_trend"].get("status")
        tech_payload = {
            "ticker": ticker,
            "latest_indicators": compact_latest,
            "trend_interpretation": trend,
            "detected_conditions": conditions[:5],
            "baseline_bullish_signals": bullish[:3],
            "baseline_bearish_signals": bearish[:3],
        }
    else:
        tech_payload = {
            "ticker": ticker,
            "latest_indicators": latest,
            "trend_interpretation": trend,
            "detected_conditions": conditions,
            "baseline_bullish_signals": bullish,
            "baseline_bearish_signals": bearish,
            "limitations": limitations,
        }

    llm_res = invoke_structured_llm(
        _TechnicalLLMOutput,
        (
            "You are a Senior Technical Market Analyst. Interpret the verified indicator values "
            "(SMA 20/50/200, EMA 12/26, RSI 14, MACD, Bollinger Bands, volume, support/resistance, "
            "and historical volatility). Provide concise momentum_analysis, potential_scenarios, bullish_signals, "
            "bearish_signals, historical_observations, and indicator-based explanation (2-3 sentences). "
            "NEVER invent prices or indicators and NEVER claim guaranteed future direction."
        ),
        tech_payload,
        validator_fn=lambda p: _validate_technical_claims(p, latest),
        preflight_status=preflight_status,
    )

    if llm_res.mode == "REAL_LLM" and isinstance(llm_res.data, _TechnicalLLMOutput):
        parsed = llm_res.data
        execution_mode = "REAL_LLM"
        generation_mode = "llm"
        momentum_analysis = parsed.momentum_analysis
        potential_scenarios = parsed.potential_scenarios or deterministic_scenarios
        bullish = parsed.bullish_signals or bullish
        bearish = parsed.bearish_signals or bearish
        if parsed.historical_observations:
            observations = list(dict.fromkeys(observations + parsed.historical_observations))
        explanation = parsed.explanation
        fallback_reason = None
    else:
        execution_mode = "DETERMINISTIC_FALLBACK"
        generation_mode = "deterministic_fallback"
        momentum_analysis = deterministic_momentum
        potential_scenarios = deterministic_scenarios
        explanation = deterministic_explanation
        fallback_reason = llm_res.error_detail

    total_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    sources = [
        {
            "source_type": "market_data",
            "title": f"{ticker} Historical OHLCV ({history_data.get('provider', 'yfinance')})",
            "source_url": history_data.get("source_url"),
            "published_at": history_data.get("market_data_timestamp"),
            "retrieved_at": history_data.get("retrieved_at"),
        }
    ]

    return TechnicalAgentOutput(
        agent_name="Technical Analysis",
        status="completed",
        execution_mode=execution_mode,
        llm_model=llm_res.model_name,
        duration_ms=total_ms,
        retry_count=llm_res.retries_used,
        schema_validation_status=llm_res.validation_status,
        fallback_reason=fallback_reason,
        indicator_values=latest,
        trend_interpretation=trend,
        momentum_analysis=momentum_analysis,
        potential_scenarios=potential_scenarios,
        detected_conditions=conditions,
        bullish_signals=bullish,
        bearish_signals=bearish,
        historical_observations=observations,
        limitations=limitations,
        explanation=explanation,
        sources=sources,
        generation_mode=generation_mode,
    )
