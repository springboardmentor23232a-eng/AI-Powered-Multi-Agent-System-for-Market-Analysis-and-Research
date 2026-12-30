"""Risk Analysis Agent with transparent rule-based scoring, LLM synthesis, and deterministic fallback."""

from datetime import datetime, timezone
import time
from typing import Any, Literal
from pydantic import BaseModel, Field

from app.agents import llm_client
from app.agents.llm_client import invoke_structured_llm
from app.schemas.agent import AlternativeScenario, RiskAgentOutput, RiskFactor

SECTOR_RISK_CATALOG: dict[str, str] = {
    "Technology": "Rapid product-cycle obsolescence, R&D execution risk, antitrust/privacy scrutiny, and high valuation sensitivity to interest rates.",
    "Financial Services": "Net-interest-margin compression, credit-cycle loan defaults, regulatory capital rules, and macroeconomic sensitivity.",
    "Energy": "Commodity price volatility, refining/crack-spread swings, geopolitical supply disruptions, and energy-transition capex risk.",
    "Consumer Cyclical": "Discretionary spending slowdowns, supply-chain cost inflation, and intense price competition.",
    "Healthcare": "Clinical/regulatory approval risk, patent cliffs, reimbursement pricing pressure, and litigation exposure.",
    "Communication Services": "Advertising cyclicality, subscriber churn, content-cost inflation, and platform regulation.",
    "Consumer Defensive": "Input-cost inflation, private-label competition, and foreign-exchange translation headwinds.",
}


class _RiskLLMOutput(BaseModel):
    explanation: str = Field(..., min_length=20)
    uncertainty_explanation: str = Field(..., min_length=15)
    alternative_scenarios: list[AlternativeScenario] = Field(default_factory=list)


_BULL_DOWNSIDE_MARKERS = (
    "downside", "decline", "losses", "drawdown", "bearish", "collapse",
)
_BEAR_DOWNSIDE_MARKERS = (
    "downside", "decline", "drawdown", "volatility", "loss", "bearish",
    "contraction", "correction", "pullback",
)
_BEAR_UPSIDE_MARKERS = (
    "rally", "rallies", "upside", "appreciate", "appreciation", "surge higher",
    "new highs", "bullish",
)


def _sentence_scoped_pct_numbers(text: str, keyword: str) -> list[float]:
    """Return percentage numbers appearing in sentences that mention ``keyword``."""
    import re as _re

    values: list[float] = []
    for sentence in _re.split(r"(?<=[.!?])\s+", str(text or "")):
        if keyword.lower() not in sentence.lower():
            continue
        for raw in _re.findall(r"(\d+(?:\.\d+)?)\s*%", sentence):
            try:
                values.append(float(raw))
            except ValueError:
                continue
    return values


def _validate_risk_llm_output(parsed: _RiskLLMOutput, vol: float | None, mdd: float | None) -> None:
    """Reject contradictory or numerically unsupported risk scenarios.

    Direction guards keep each scenario's narrative aligned with its label, and
    numeric guards require any volatility/drawdown percentages quoted near those
    keywords to stay within 10 percentage points of the verified values.
    """
    scenarios = list(parsed.alternative_scenarios or [])
    labels = {s.scenario for s in scenarios}
    if labels != {"Bull Case", "Base Case", "Bear Case"} or len(scenarios) != 3:
        raise ValueError(
            "alternative_scenarios must contain exactly one Bull Case, Base Case, and Bear Case entry."
        )

    for scenario in scenarios:
        text = f"{scenario.trigger_conditions} {scenario.risk_implication} {scenario.caveat}"
        if scenario.scenario == "Bull Case":
            lowered_bull = text.lower()
            if any(marker in lowered_bull for marker in _BULL_DOWNSIDE_MARKERS):
                containment_cues = (
                    "controlled", "limited", "contained", "capped", "manageable",
                    "stays contained", "remains contained", "below", "under",
                )
                if not any(cue in lowered_bull for cue in containment_cues):
                    raise ValueError(
                        "Contradictory scenario: the Bull Case narrative must describe favourable conditions, "
                        "not downside/decline language."
                    )
        if scenario.scenario == "Bear Case":
            lowered = text.lower()
            if any(marker in lowered for marker in _BEAR_UPSIDE_MARKERS) and not any(
                marker in lowered for marker in _BEAR_DOWNSIDE_MARKERS
            ):
                raise ValueError(
                    "Contradictory scenario: the Bear Case narrative must centre on downside risk, "
                    "not rally/upside language."
                )
            if not any(marker in lowered for marker in _BEAR_DOWNSIDE_MARKERS):
                raise ValueError(
                    "Bear Case must describe downside risk (decline, drawdown, volatility, or similar)."
                )

        if vol is not None:
            for value in _sentence_scoped_pct_numbers(text, "volatil"):
                if abs(value - float(vol)) > 10.0:
                    raise ValueError(
                        f"Numerically inconsistent scenario: quoted volatility {value:.2f}% deviates from the "
                        f"verified annualized volatility ({float(vol):.2f}%) by more than 10 percentage points."
                    )
        if mdd is not None:
            for value in _sentence_scoped_pct_numbers(text, "drawdown"):
                if abs(value - float(mdd)) > 10.0:
                    raise ValueError(
                        f"Numerically inconsistent scenario: quoted drawdown {value:.2f}% deviates from the "
                        f"verified maximum drawdown ({float(mdd):.2f}%) by more than 10 percentage points."
                    )


def _parse_dt(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except Exception:
        return None


def _build_alternative_scenarios(
    trend: str | None,
    vol: float | None,
    mdd: float | None,
    margin: float | None,
    dte: float | None,
    news_sent: str | None,
) -> list[AlternativeScenario]:
    vol_text = f"{vol:.1f}%" if vol is not None else "unverified"
    mdd_text = f"{mdd:.1f}%" if mdd is not None else "unverified"
    margin_text = f"{margin * 100:.1f}%" if margin is not None else "unavailable"
    dte_text = f"{dte:.2f}x" if dte is not None else "unavailable"

    return [
        AlternativeScenario(
            scenario="Bull Case",
            trigger_conditions=(
                f"Sustained earnings/revenue execution (current margin: {margin_text}), "
                f"supportive news flow (current: {news_sent or 'neutral'}), and price holding above key moving averages."
            ),
            risk_implication=(
                f"Volatility (currently {vol_text}) remains contained while balance-sheet leverage ({dte_text}) stays manageable."
            ),
            caveat="Favorable momentum can reverse quickly if valuation multiples expand faster than cash flows.",
        ),
        AlternativeScenario(
            scenario="Base Case",
            trigger_conditions=(
                f"Range-bound or moderate trend continuation (current regime: {trend or 'unavailable'}) "
                "with mixed macro and sector catalysts."
            ),
            risk_implication=(
                f"Periodic pullbacks comparable to historical volatility ({vol_text}) remain normal without structural balance-sheet stress."
            ),
            caveat="Assumes no sudden earnings misses, liquidity shocks, or regulatory actions.",
        ),
        AlternativeScenario(
            scenario="Bear Case",
            trigger_conditions=(
                "Profitability compression, negative corporate/regulatory headlines, or broad sector multiple contraction."
            ),
            risk_implication=(
                f"Downside swings could match or exceed the observed historical max drawdown ({mdd_text}), "
                f"amplified if leverage ({dte_text}) or valuation is elevated."
            ),
            caveat="Historical max drawdown is a backward-looking floor, not a worst-case guarantee.",
        ),
    ]


def run_risk_analysis(
    ticker: str,
    quote_data: dict[str, Any],
    fundamental_output: dict[str, Any],
    technical_output: dict[str, Any],
    news_output: dict[str, Any],
    preflight_status: dict[str, Any] | None = None,
) -> RiskAgentOutput:
    """Compute transparent rule-based risk score (0-100), run LLM interpretation, and preserve fallback."""
    t0 = time.perf_counter()
    risk_factors: list[RiskFactor] = []
    identified_risks: list[str] = []
    sector_risks: list[str] = []
    conflicting_evidence: list[str] = []
    missing_or_outdated_data: list[str] = []
    limitations: list[str] = [
        "Risk score uses a transparent deterministic weighting of volatility, drawdown, leverage, profitability, liquidity, valuation, news sentiment, and data completeness; it is NOT a statistical probability of loss."
    ]

    score = 0.0
    indicators = technical_output.get("indicator_values", {})
    metrics = fundamental_output.get("financial_metrics", {})

    # 1. Historical volatility analysis (0 - 25 pts)
    vol = indicators.get("historical_volatility_pct")
    if vol is None:
        score += 12.0
        risk_factors.append(
            RiskFactor(
                category="Historical Volatility",
                severity="medium",
                score_contribution=12.0,
                rationale="Volatility unavailable due to insufficient price history; moderate uncertainty penalty applied.",
            )
        )
        missing_or_outdated_data.append("Historical volatility could not be calculated from price history.")
    elif vol >= 40.0:
        score += 25.0
        identified_risks.append(f"High annualized historical volatility ({vol:.2f}%).")
        risk_factors.append(
            RiskFactor(
                category="Historical Volatility",
                severity="high",
                score_contribution=25.0,
                rationale=f"Annualized volatility of {vol:.2f}% exceeds 40% threshold.",
            )
        )
    elif vol >= 25.0:
        score += 15.0
        identified_risks.append(f"Moderate annualized volatility ({vol:.2f}%).")
        risk_factors.append(
            RiskFactor(
                category="Historical Volatility",
                severity="medium",
                score_contribution=15.0,
                rationale=f"Annualized volatility of {vol:.2f}% sits in 25%-40% band.",
            )
        )
    else:
        score += 6.0
        risk_factors.append(
            RiskFactor(
                category="Historical Volatility",
                severity="low",
                score_contribution=6.0,
                rationale=f"Relatively contained annualized volatility ({vol:.2f}% < 25%).",
            )
        )

    # 2. Maximum drawdown analysis (0 - 20 pts)
    mdd = indicators.get("max_drawdown_pct")
    if mdd is None:
        score += 10.0
        risk_factors.append(
            RiskFactor(
                category="Drawdown Risk",
                severity="medium",
                score_contribution=10.0,
                rationale="Max drawdown unavailable due to limited price history.",
            )
        )
        missing_or_outdated_data.append("Maximum drawdown unavailable due to insufficient price bars.")
    elif mdd >= 30.0:
        score += 20.0
        identified_risks.append(f"Deep historical drawdown observed ({mdd:.2f}%).")
        risk_factors.append(
            RiskFactor(
                category="Drawdown Risk",
                severity="high",
                score_contribution=20.0,
                rationale=f"Peak-to-trough drawdown of {mdd:.2f}% exceeds 30%.",
            )
        )
    elif mdd >= 15.0:
        score += 12.0
        identified_risks.append(f"Notable period drawdown ({mdd:.2f}%).")
        risk_factors.append(
            RiskFactor(
                category="Drawdown Risk",
                severity="medium",
                score_contribution=12.0,
                rationale=f"Peak-to-trough drawdown of {mdd:.2f}% is between 15% and 30%.",
            )
        )
    else:
        score += 5.0
        risk_factors.append(
            RiskFactor(
                category="Drawdown Risk",
                severity="low",
                score_contribution=5.0,
                rationale=f"Period max drawdown remained under 15% ({mdd:.2f}%).",
            )
        )

    # 3. Financial leverage risk (0 - 15 pts)
    dte = metrics.get("debt_to_equity")
    if dte is None:
        score += 7.5
        risk_factors.append(
            RiskFactor(
                category="Financial Leverage",
                severity="medium",
                score_contribution=7.5,
                rationale="Debt-to-Equity ratio unavailable from provider.",
            )
        )
    elif dte > 2.0:
        score += 15.0
        identified_risks.append(f"Elevated leverage with Debt-to-Equity of {dte:.2f}x.")
        risk_factors.append(
            RiskFactor(
                category="Financial Leverage",
                severity="high",
                score_contribution=15.0,
                rationale=f"Debt-to-Equity ({dte:.2f}x) exceeds 2.0x.",
            )
        )
    elif dte > 1.0:
        score += 9.0
        risk_factors.append(
            RiskFactor(
                category="Financial Leverage",
                severity="medium",
                score_contribution=9.0,
                rationale=f"Moderate Debt-to-Equity ({dte:.2f}x between 1.0x and 2.0x).",
            )
        )
    else:
        score += 3.0
        risk_factors.append(
            RiskFactor(
                category="Financial Leverage",
                severity="low",
                score_contribution=3.0,
                rationale=f"Conservative Debt-to-Equity ({dte:.2f}x <= 1.0x).",
            )
        )

    # 4. Profitability risk (0 - 15 pts)
    margin = metrics.get("profit_margin")
    ni_growth = metrics.get("net_income_growth_yoy")
    if margin is None:
        score += 7.5
        risk_factors.append(
            RiskFactor(
                category="Profitability",
                severity="medium",
                score_contribution=7.5,
                rationale="Net profit margin unavailable.",
            )
        )
    elif margin < 0.0:
        score += 15.0
        identified_risks.append(f"Negative profitability (net margin: {margin * 100:.2f}%).")
        risk_factors.append(
            RiskFactor(
                category="Profitability",
                severity="high",
                score_contribution=15.0,
                rationale=f"Company reported negative net profit margin ({margin * 100:.2f}%).",
            )
        )
    elif margin < 0.08 or (ni_growth is not None and ni_growth < 0.0):
        score += 9.0
        reason = (
            f"Net profit margin ({margin * 100:.2f}%) offers limited cushion"
            if margin < 0.08
            else f"Net income declined {ni_growth * 100:.2f}% YoY despite positive margin"
        )
        identified_risks.append(f"Compressed or declining profitability ({reason.lower()}).")
        risk_factors.append(
            RiskFactor(
                category="Profitability",
                severity="medium",
                score_contribution=9.0,
                rationale=f"{reason}.",
            )
        )
    else:
        score += 3.0
        risk_factors.append(
            RiskFactor(
                category="Profitability",
                severity="low",
                score_contribution=3.0,
                rationale=f"Positive net profit margin ({margin * 100:.2f}% >= 8%).",
            )
        )

    # 5. Liquidity / Volume risk (0 - 10 pts)
    vol_trend = indicators.get("volume_trend") or {}
    avg_vol_20 = vol_trend.get("avg_volume_20d")
    if avg_vol_20 is None:
        score += 5.0
        risk_factors.append(
            RiskFactor(
                category="Liquidity",
                severity="medium",
                score_contribution=5.0,
                rationale="20-day average trading volume unavailable.",
            )
        )
    elif avg_vol_20 < 100_000:
        score += 10.0
        identified_risks.append(f"Low average daily trading volume ({avg_vol_20:,.0f} shares).")
        risk_factors.append(
            RiskFactor(
                category="Liquidity",
                severity="high",
                score_contribution=10.0,
                rationale=f"20-day average volume ({avg_vol_20:,.0f}) is below 100,000 shares.",
            )
        )
    else:
        score += 2.0
        risk_factors.append(
            RiskFactor(
                category="Liquidity",
                severity="low",
                score_contribution=2.0,
                rationale=f"Adequate 20-day average trading volume ({avg_vol_20:,.0f} shares).",
            )
        )

    # 6. News & sentiment risk (0 - 10 pts)
    news_status = news_output.get("status")
    sent_score = news_output.get("sentiment_score", 0.0)
    neg_count = len(news_output.get("negative_news", []))
    if news_status not in ("completed",):
        score += 5.0
        identified_risks.append(
            f"News analysis is {news_status or 'incomplete'}; headline risk remains unverified."
        )
        missing_or_outdated_data.append(
            f"News & sentiment feed status: '{news_status or 'unavailable'}' (no news fabricated)."
        )
        risk_factors.append(
            RiskFactor(
                category="News Sentiment",
                severity="medium",
                score_contribution=5.0,
                rationale="News retrieval was unavailable or incomplete.",
            )
        )
    elif sent_score < -20.0 or neg_count >= 3:
        score += 10.0
        identified_risks.append(f"Negative news sentiment skew ({neg_count} negative article(s)).")
        risk_factors.append(
            RiskFactor(
                category="News Sentiment",
                severity="high",
                score_contribution=10.0,
                rationale=f"Sentiment score of {sent_score} with {neg_count} negative news item(s).",
            )
        )
    elif neg_count > 0:
        score += 5.0
        risk_factors.append(
            RiskFactor(
                category="News Sentiment",
                severity="medium",
                score_contribution=5.0,
                rationale=f"Some negative headlines present ({neg_count} item(s)).",
            )
        )
    else:
        score += 2.0
        risk_factors.append(
            RiskFactor(
                category="News Sentiment",
                severity="low",
                score_contribution=2.0,
                rationale="No predominantly negative news cluster observed.",
            )
        )

    # 7. Missing & outdated data inspection (0 - 5 pts)
    missing_fund = fundamental_output.get("missing_data", [])
    missing_quote = quote_data.get("missing_fields", [])
    missing_count = len(missing_fund) + len(missing_quote)
    if missing_fund:
        missing_or_outdated_data.append(f"Missing fundamental fields: {', '.join(missing_fund)}.")
    if missing_quote:
        missing_or_outdated_data.append(f"Missing quote fields: {', '.join(missing_quote)}.")

    now_utc = datetime.now(timezone.utc)
    mkt_dt = _parse_dt(quote_data.get("market_data_timestamp"))
    if mkt_dt is None:
        missing_or_outdated_data.append("Market quote timestamp is missing; data recency unverified.")
    elif (now_utc - mkt_dt).days > 5:
        missing_or_outdated_data.append(
            f"Market data timestamp ({mkt_dt.date().isoformat()}) is {(now_utc - mkt_dt).days} days old (may be outdated)."
        )

    periods = metrics.get("historical_periods", [])
    if not periods:
        missing_or_outdated_data.append("Multi-period historical financial statements were unavailable.")
    else:
        latest_period_dt = _parse_dt(periods[0].get("period_end"))
        if latest_period_dt and (now_utc - latest_period_dt).days > 420:
            missing_or_outdated_data.append(
                f"Latest annual financial statement period ({periods[0].get('period_end')}) is over 14 months old."
            )

    if technical_output.get("status") != "completed":
        missing_or_outdated_data.append("Technical indicator analysis was incomplete or unavailable.")

    if missing_count >= 5:
        score += 5.0
        identified_risks.append(f"Data completeness gap ({missing_count} missing fields).")
        risk_factors.append(
            RiskFactor(
                category="Data Reliability",
                severity="high",
                score_contribution=5.0,
                rationale=f"{missing_count} fundamental/quote fields unavailable.",
            )
        )
    elif missing_count > 0 or len(missing_or_outdated_data) >= 2:
        score += 2.5
        risk_factors.append(
            RiskFactor(
                category="Data Reliability",
                severity="medium",
                score_contribution=2.5,
                rationale=f"{missing_count} missing field(s) and {len(missing_or_outdated_data)} recency/completeness note(s).",
            )
        )

    # Valuation risk observation (non-additive note to preserve deterministic 0-100 scale)
    pe = metrics.get("pe_ratio")
    if pe is not None and pe > 35:
        identified_risks.append(f"Valuation multiple risk (trailing P/E: {pe:.2f}x).")

    # 8. Sector-related risks
    sector = quote_data.get("sector")
    industry = quote_data.get("industry")
    if sector:
        sector_detail = SECTOR_RISK_CATALOG.get(
            sector,
            f"Exposed to macroeconomic, competitive, and regulatory dynamics in the {sector} sector.",
        )
        sector_risks.append(
            f"{sector}{f' ({industry})' if industry else ''}: {sector_detail}"
        )
        risk_factors.append(
            RiskFactor(
                category="Sector Exposure",
                severity="medium",
                score_contribution=0.0,
                rationale=sector_detail,
            )
        )
    else:
        missing_or_outdated_data.append("Company sector classification unavailable; sector-specific risk cannot be tailored.")

    # 9. Conflicting findings detection across agents
    trend = technical_output.get("trend_interpretation")
    news_sent = news_output.get("overall_sentiment")
    strengths = fundamental_output.get("strengths", [])
    weaknesses = fundamental_output.get("weaknesses", [])
    rev_growth = metrics.get("revenue_growth_yoy")
    declining_profitability = (
        (ni_growth is not None and ni_growth < 0.0)
        or (margin is not None and margin < 0.05)
        or any("declined" in w.lower() or "profit" in w.lower() for w in weaknesses)
    )

    if trend == "bullish" and declining_profitability:
        conflicting_evidence.append(
            "Technical analysis is bullish while fundamental analysis identifies declining or compressed profitability—highlighting a price-vs-earnings disagreement."
        )
    if trend == "bullish" and rev_growth is not None and rev_growth < 0.0:
        conflicting_evidence.append(
            f"Technical momentum is bullish despite YoY revenue contraction ({rev_growth * 100:.2f}%)."
        )
    if trend == "bullish" and news_sent == "negative":
        conflicting_evidence.append(
            "Technical trend is bullish while recent news sentiment skews negative."
        )
    if trend == "bearish" and news_sent == "positive":
        conflicting_evidence.append(
            "Technical trend is bearish despite positive recent news headlines."
        )
    if trend == "bullish" and len(weaknesses) > len(strengths):
        conflicting_evidence.append(
            "Price momentum is bullish while fundamental screening flagged more weaknesses than strengths."
        )
    if trend == "bearish" and len(strengths) > len(weaknesses):
        conflicting_evidence.append(
            "Technical price action is bearish despite comparatively resilient fundamental metrics."
        )
    for item in news_output.get("contradictory_news", []):
        if item not in conflicting_evidence:
            conflicting_evidence.append(item)

    # 10. Alternative scenarios
    alternative_scenarios = _build_alternative_scenarios(
        trend=trend,
        vol=vol,
        mdd=mdd,
        margin=margin,
        dte=dte,
        news_sent=news_sent,
    )

    bounded_score = round(min(100.0, max(0.0, score)), 2)
    overall_risk: Literal["low", "medium", "high"] = (
        "high" if bounded_score >= 65.0 else "medium" if bounded_score >= 35.0 else "low"
    )

    uncertainty_explanation = (
        "Uncertainty stems from non-stationary historical volatility, delayed or incomplete third-party market feeds, "
        "and unmodeled macroeconomic or company-specific shocks. "
        + (
            f"Specifically, {len(missing_or_outdated_data)} data completeness/recency gap(s) and "
            f"{len(conflicting_evidence)} cross-agent conflict(s) limit conviction."
            if (missing_or_outdated_data or conflicting_evidence)
            else "All core risk inputs were present, though historical metrics cannot guarantee future risk levels."
        )
    )
    limitations.extend(missing_or_outdated_data)

    current_ratio = metrics.get("current_ratio")
    if avg_vol_20 is None:
        liquidity_phrase = "20-day average trading volume unavailable from the provider."
    elif avg_vol_20 < 100_000:
        liquidity_phrase = f"Low 20-day average trading volume ({avg_vol_20:,.0f} shares)."
    else:
        liquidity_phrase = f"Adequate 20-day average trading volume ({avg_vol_20:,.0f} shares)."
    liquidity_phrase += (
        f" Balance-sheet liquidity (current ratio): {current_ratio:.2f}x."
        if current_ratio is not None
        else ""
    )

    deterministic_explanation = (
        f"Rule-based risk assessment for {ticker} yielded a {overall_risk.upper()} risk profile "
        f"(score: {bounded_score}/100 across volatility, drawdown, leverage, profitability, liquidity, news, and data reliability). "
        + (
            f"Primary risk drivers: {'; '.join(identified_risks[:3])}."
            if identified_risks
            else "No severe single-factor threshold breaches were triggered."
        )
        + f" Liquidity: {liquidity_phrase}"
    )

    if llm_client.get_settings().is_local_ollama:
        risk_payload = {
            "ticker": ticker,
            "overall_risk": overall_risk,
            "risk_score": bounded_score,
            "historical_volatility_pct": vol,
            "max_drawdown_pct": mdd,
            "fundamental_summary": {
                "outlook": fundamental_output.get("fundamental_outlook"),
                "pe_ratio": pe,
                "debt_to_equity": dte,
                "profit_margin": margin,
            },
            "technical_summary": {
                "trend": trend,
                "bullish_count": len(technical_output.get("bullish_signals", [])),
                "bearish_count": len(technical_output.get("bearish_signals", [])),
            },
            "liquidity": {
                "avg_volume_20d": avg_vol_20,
                "current_ratio": current_ratio,
                "reference_wording": liquidity_phrase,
            },
            "news_summary": {
                "status": news_status,
                "overall_sentiment": news_sent,
                "sentiment_score": sent_score,
            },
            "identified_risks": identified_risks[:4],
            "sector_risks": sector_risks[:2],
            "conflicting_evidence": conflicting_evidence[:4],
            "missing_or_outdated_data": missing_or_outdated_data[:4],
        }
    else:
        risk_payload = {
            "ticker": ticker,
            "overall_risk": overall_risk,
            "risk_score": bounded_score,
            "historical_volatility_pct": vol,
            "max_drawdown_pct": mdd,
            "fundamental_summary": {
                "outlook": fundamental_output.get("fundamental_outlook"),
                "strengths": strengths,
                "weaknesses": weaknesses,
                "pe_ratio": pe,
                "debt_to_equity": dte,
                "profit_margin": margin,
            },
            "technical_summary": {
                "trend": trend,
                "bullish_signals": technical_output.get("bullish_signals", []),
                "bearish_signals": technical_output.get("bearish_signals", []),
            },
            "liquidity": {
                "avg_volume_20d": avg_vol_20,
                "current_ratio": current_ratio,
                "reference_wording": liquidity_phrase,
            },
            "news_summary": {
                "status": news_status,
                "overall_sentiment": news_sent,
                "sentiment_score": sent_score,
                "negative_catalysts": news_output.get("negative_catalysts", []),
            },
            "identified_risks": identified_risks,
            "sector_risks": sector_risks,
            "conflicting_evidence": conflicting_evidence,
            "missing_or_outdated_data": missing_or_outdated_data,
        }

    llm_res = invoke_structured_llm(
        _RiskLLMOutput,
        (
            "You are a Senior Financial Risk Officer. Interpret the calculated risk metrics "
            "(volatility, drawdown, leverage, profitability, liquidity, valuation, news risk), "
            "conflicting evidence across Fundamental/Technical/News agents, and data reliability. "
            "Reuse the supplied liquidity.reference_wording verbatim when discussing liquidity so the "
            "risk assessment and consolidated report cannot disagree. Produce a concise evidence-based "
            "explanation, uncertainty_explanation, and exactly 3 alternative_scenarios (Bull Case, Base "
            "Case, Bear Case) whose narratives match their labels and quote only the verified volatility "
            "and drawdown figures. NEVER alter risk_score or invent numerical risk metrics."
        ),
        risk_payload,
        validator_fn=lambda p: _validate_risk_llm_output(p, vol, mdd),
        preflight_status=preflight_status,
    )

    if llm_res.mode == "REAL_LLM" and isinstance(llm_res.data, _RiskLLMOutput):
        parsed = llm_res.data
        execution_mode = "REAL_LLM"
        generation_mode = "llm"
        explanation = parsed.explanation
        uncertainty_explanation = parsed.uncertainty_explanation
        if len(parsed.alternative_scenarios) == 3:
            alternative_scenarios = parsed.alternative_scenarios
        fallback_reason = None
    else:
        execution_mode = "DETERMINISTIC_FALLBACK"
        generation_mode = "deterministic_fallback"
        explanation = deterministic_explanation
        fallback_reason = llm_res.error_detail

    total_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    return RiskAgentOutput(
        agent_name="Risk Analysis",
        status="completed",
        execution_mode=execution_mode,
        llm_model=llm_res.model_name,
        duration_ms=total_ms,
        retry_count=llm_res.retries_used,
        schema_validation_status=llm_res.validation_status,
        fallback_reason=fallback_reason,
        overall_risk=overall_risk,
        risk_score=bounded_score,
        historical_volatility_pct=vol,
        max_drawdown_pct=mdd,
        identified_risks=identified_risks,
        sector_risks=sector_risks,
        risk_factors=risk_factors,
        conflicting_evidence=conflicting_evidence,
        missing_or_outdated_data=missing_or_outdated_data,
        alternative_scenarios=alternative_scenarios,
        uncertainty_explanation=uncertainty_explanation,
        limitations=list(dict.fromkeys(limitations)),
        explanation=explanation,
        generation_mode=generation_mode,
    )
