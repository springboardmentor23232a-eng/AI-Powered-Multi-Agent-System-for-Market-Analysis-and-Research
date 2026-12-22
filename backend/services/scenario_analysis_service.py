
"""
Scenario Analysis Service

Generates bullish, bearish and neutral market scenarios
using MarketMind AI research findings.

These scenarios are rule-based interpretations, not
guaranteed predictions of future stock prices.
"""

from typing import Any


# =========================================================
# HELPER FUNCTIONS
# =========================================================

def _get_number(data: dict, key: str) -> float | None:
    """Safely extracts a finite numeric value."""

    if not isinstance(data, dict):
        return None

    value = data.get(key)

    if isinstance(value, bool):
        return None

    if not isinstance(value, (int, float)):
        return None

    import math

    if not math.isfinite(value):
        return None

    return float(value)


def _normalize_direction(value: Any) -> str:
    """Normalizes directional labels."""

    if not isinstance(value, str):
        return "uncertain"

    value = value.strip().lower()

    if value in ("bullish", "upward", "positive"):
        return "bullish"

    if value in ("bearish", "downward", "negative"):
        return "bearish"

    if value in ("neutral", "sideways"):
        return "neutral"

    return "uncertain"


def _get_fundamental_findings(
    fundamental_analysis: dict
) -> dict:
    """
    Reuses the existing fundamental direction analysis.
    """

    from services.agent_conflict_service import (
        analyze_fundamental_direction
    )

    return analyze_fundamental_direction(
        fundamental_analysis
    )


# =========================================================
# MAIN SCENARIO ANALYSIS
# =========================================================

def analyze_market_scenarios(
    combined_report: dict
) -> dict:
    """
    Generates three alternative market scenarios:

    1. Bullish
    2. Bearish
    3. Neutral

    Inputs are taken from the existing combined research report.
    """

    if not isinstance(combined_report, dict):
        return {
            "analysis_status": "failed",
            "message": "Invalid research report."
        }

    technical = combined_report.get(
        "technical_analysis_data"
    )

    fundamental = combined_report.get(
        "fundamental_analysis"
    )

    prediction = combined_report.get(
        "prediction_analysis"
    )

    news = combined_report.get(
        "news_sentiment_analysis"
    )

    if not isinstance(technical, dict):
        technical = {}

    if not isinstance(fundamental, dict):
        fundamental = {}

    if not isinstance(prediction, dict):
        prediction = {}

    if not isinstance(news, dict):
        news = {}

    if not any([
        technical,
        fundamental,
        prediction,
        news
    ]):
        return {
            "analysis_status": "failed",
            "message": "No research data is available for scenario analysis."
        }

    # -----------------------------------------------------
    # 1. COLLECT TECHNICAL EVIDENCE
    # -----------------------------------------------------

    technical_direction = _normalize_direction(
        technical.get("trend")
    )

    if technical_direction == "uncertain":
        technical_direction = _normalize_direction(
            technical.get("interpretation")
        )

    bullish_conditions = _get_number(
        technical,
        "bullish_conditions"
    )

    bearish_conditions = _get_number(
        technical,
        "bearish_conditions"
    )

    if (
        technical_direction == "uncertain"
        and bullish_conditions is not None
        and bearish_conditions is not None
    ):
        if bullish_conditions > bearish_conditions:
            technical_direction = "bullish"

        elif bearish_conditions > bullish_conditions:
            technical_direction = "bearish"

    # -----------------------------------------------------
    # 2. COLLECT FUNDAMENTAL EVIDENCE
    # -----------------------------------------------------

    fundamental_result = _get_fundamental_findings(
        fundamental
    )

    fundamental_direction = fundamental_result.get(
        "direction",
        "insufficient_data"
    )

    # -----------------------------------------------------
    # 3. COLLECT PREDICTION EVIDENCE
    # -----------------------------------------------------

    prediction_direction = _normalize_direction(
        prediction.get("forecast_direction")
    )

    model_beats_baseline = prediction.get(
        "model_beats_baseline"
    )

    if not isinstance(model_beats_baseline, bool):
        model_beats_baseline = None

    predicted_return = _get_number(
        prediction,
        "predicted_return_percentage"
    )

    # -----------------------------------------------------
    # 4. COLLECT NEWS SENTIMENT EVIDENCE
    # -----------------------------------------------------

    news_sentiment = news.get(
        "sentiment_distribution"
    )

    news_direction = "uncertain"

    if isinstance(news_sentiment, dict):

        positive = _get_number(
            news_sentiment,
            "positive"
        ) or 0

        negative = _get_number(
            news_sentiment,
            "negative"
        ) or 0

        neutral = _get_number(
            news_sentiment,
            "neutral"
        ) or 0

        if positive > negative:
            news_direction = "bullish"

        elif negative > positive:
            news_direction = "bearish"

        elif neutral > 0:
            news_direction = "neutral"

    # -----------------------------------------------------
    # 5. BUILD EVIDENCE
    # -----------------------------------------------------

    bullish_evidence = []
    bearish_evidence = []
    neutral_evidence = []
    limitations = []

    if technical_direction == "bullish":
        bullish_evidence.append(
            "Technical analysis indicates bullish conditions."
        )

    elif technical_direction == "bearish":
        bearish_evidence.append(
            "Technical analysis indicates bearish conditions."
        )

    elif technical_direction == "neutral":
        neutral_evidence.append(
            "Technical analysis indicates relatively neutral conditions."
        )

    else:
        limitations.append(
            "Technical direction is unavailable or uncertain."
        )

    if fundamental_direction in (
        "positive",
        "mostly_positive"
    ):
        bullish_evidence.append(
            "Historical fundamental indicators show broadly improving performance."
        )

    elif fundamental_direction in (
        "negative",
        "mostly_negative"
    ):
        bearish_evidence.append(
            "Historical fundamental indicators show broadly weakening performance."
        )

    elif fundamental_direction == "mixed":
        neutral_evidence.append(
            "Fundamental indicators show mixed financial performance."
        )

    else:
        limitations.append(
            "Fundamental direction could not be established."
        )

    if prediction_direction == "bullish":

        if model_beats_baseline is True:
            bullish_evidence.append(
                "The prediction model forecasts a bullish direction "
                "and outperformed the required baselines."
            )

        else:
            limitations.append(
                "The bullish prediction has not demonstrated "
                "reliable performance against all required baselines."
            )

    elif prediction_direction == "bearish":

        if model_beats_baseline is True:
            bearish_evidence.append(
                "The prediction model forecasts a bearish direction "
                "and outperformed the required baselines."
            )

        else:
            limitations.append(
                "The bearish prediction has not demonstrated "
                "reliable performance against all required baselines."
            )

    elif prediction_direction == "neutral":
        neutral_evidence.append(
            "The prediction model forecasts a neutral direction."
        )

    else:
        limitations.append(
            "A valid prediction direction is unavailable."
        )

    if news_direction == "bullish":
        bullish_evidence.append(
            "Available news sentiment is more positive than negative."
        )

    elif news_direction == "bearish":
        bearish_evidence.append(
            "Available news sentiment is more negative than positive."
        )

    elif news_direction == "neutral":
        neutral_evidence.append(
            "Available news sentiment is predominantly neutral or balanced."
        )

    else:
        limitations.append(
            "News sentiment direction is unavailable."
        )

    # -----------------------------------------------------
    # 6. DETERMINE SCENARIO SUPPORT
    # -----------------------------------------------------

    bullish_score = len(bullish_evidence)
    bearish_score = len(bearish_evidence)
    neutral_score = len(neutral_evidence)

    total_evidence = (
        bullish_score
        + bearish_score
        + neutral_score
    )

    if total_evidence == 0:
        overall_direction = "uncertain"

    elif bullish_score > bearish_score and bullish_score > neutral_score:
        overall_direction = "bullish"

    elif bearish_score > bullish_score and bearish_score > neutral_score:
        overall_direction = "bearish"

    else:
        overall_direction = "mixed"

    # -----------------------------------------------------
    # 7. CREATE THREE ALTERNATIVE SCENARIOS
    # -----------------------------------------------------

    bullish_scenario = {
        "scenario": "bullish",
        "description": (
            "A favourable market environment in which positive "
            "business performance, market conditions or sentiment "
            "may support upward price movement."
        ),
        "supporting_evidence": bullish_evidence,
        "potential_outcome": (
            "The stock may experience upward price movement "
            "if favourable conditions persist."
        ),
        "key_risks": bearish_evidence + limitations
    }

    bearish_scenario = {
        "scenario": "bearish",
        "description": (
            "An unfavourable market environment in which weakening "
            "financial performance, negative market conditions or "
            "sentiment may create downward pressure."
        ),
        "supporting_evidence": bearish_evidence,
        "potential_outcome": (
            "The stock may experience downward price movement "
            "if unfavourable conditions persist."
        ),
        "key_risks": bullish_evidence + limitations
    }

    neutral_scenario = {
        "scenario": "neutral",
        "description": (
            "A relatively stable or uncertain market environment "
            "in which positive and negative signals may offset "
            "one another."
        ),
        "supporting_evidence": neutral_evidence,
        "potential_outcome": (
            "The stock may move sideways or experience "
            "limited directional movement."
        ),
        "key_risks": limitations + [
            "A change in market conditions could invalidate "
            "the neutral scenario."
        ]
    }

    # -----------------------------------------------------
    # 8. SCENARIO SUPPORT SUMMARY
    # -----------------------------------------------------

    scenarios = [
        bullish_scenario,
        bearish_scenario,
        neutral_scenario
    ]

    scenario_support = {
        "bullish": bullish_score,
        "bearish": bearish_score,
        "neutral": neutral_score
    }

    # -----------------------------------------------------
    # 9. RETURN RESULTS
    # -----------------------------------------------------

    return {
        "analysis_status": "completed",

        "overall_direction": overall_direction,

        "scenario_support": scenario_support,

        "scenarios": scenarios,

        "evidence_summary": {
            "technical_direction": technical_direction,
            "fundamental_direction": fundamental_direction,
            "prediction_direction": prediction_direction,
            "prediction_model_beats_baseline": model_beats_baseline,
            "news_direction": news_direction
        },

        "limitations": list(dict.fromkeys(limitations)),

        "disclaimer": (
            "These scenarios are rule-based analytical possibilities, "
            "not guaranteed outcomes or personalized investment advice."
        )
    }
