
"""
Agent Conflict Detection Service

Compares findings from:
1. Technical Analysis
2. Fundamental Analysis
3. Stock Prediction

Identifies disagreements between the agents and
reports prediction model reliability.
"""

from typing import Any


# =========================================================
# HELPER FUNCTIONS
# =========================================================

def _get_latest_two(
    records: Any
) -> tuple[dict | None, dict | None]:
    """
    Returns the latest and previous records based on year.
    """

    if not isinstance(records, list):
        return None, None

    valid_records = [
        record
        for record in records
        if isinstance(record, dict)
    ]

    valid_records.sort(
        key=lambda item: item.get("year", 0)
    )

    if len(valid_records) < 2:
        return None, valid_records[-1] if valid_records else None

    return valid_records[-1], valid_records[-2]


def _get_number(
    record: dict | None,
    key: str
) -> float | None:
    """
    Safely extracts a finite numeric value.
    """

    if not isinstance(record, dict):
        return None

    value = record.get(key)

    if isinstance(value, bool):
        return None

    if not isinstance(value, (int, float)):
        return None

    try:
        import math

        if not math.isfinite(value):
            return None

        return float(value)

    except (TypeError, ValueError):
        return None


def _get_technical_direction(
    technical_analysis: dict
) -> tuple[str, list[str]]:
    """
    Determines technical direction from the available
    technical analysis fields.
    """

    missing_data = []

    trend = technical_analysis.get("trend")

    if not isinstance(trend, str) or not trend.strip():
        trend = technical_analysis.get("interpretation")

    if isinstance(trend, str):
        trend = trend.lower().strip()
    else:
        trend = None

    bullish_conditions = _get_number(
        technical_analysis,
        "bullish_conditions"
    )

    bearish_conditions = _get_number(
        technical_analysis,
        "bearish_conditions"
    )

    technical_direction = "uncertain"

    if trend in ("bullish", "upward"):
        technical_direction = "bullish"

    elif trend in ("bearish", "downward"):
        technical_direction = "bearish"

    elif (
        bullish_conditions is not None
        and bearish_conditions is not None
    ):
        if bullish_conditions > bearish_conditions:
            technical_direction = "bullish"

        elif bearish_conditions > bullish_conditions:
            technical_direction = "bearish"

    if technical_direction == "uncertain":
        missing_data.append(
            "Technical direction could not be determined."
        )

    return technical_direction, missing_data


# =========================================================
# FUNDAMENTAL ANALYSIS
# =========================================================

def analyze_fundamental_direction(
    fundamental_analysis: dict
) -> dict:
    """
    Examines financial trends to classify the overall
    fundamental direction as positive, negative or mixed.
    """

    if not isinstance(fundamental_analysis, dict):
        fundamental_analysis = {}

    positive_findings = []
    negative_findings = []
    missing_data = []

    # -----------------------------------------------------
    # 1. REVENUE ANALYSIS
    # -----------------------------------------------------

    latest, previous = _get_latest_two(
        fundamental_analysis.get("revenue_analysis")
    )

    latest_revenue = _get_number(
        latest,
        "revenue"
    )

    previous_revenue = _get_number(
        previous,
        "revenue"
    )

    if (
        latest_revenue is not None
        and previous_revenue is not None
    ):
        if latest_revenue > previous_revenue:
            positive_findings.append(
                "Revenue increased."
            )

        elif latest_revenue < previous_revenue:
            negative_findings.append(
                "Revenue decreased."
            )

    else:
        missing_data.append(
            "Revenue trend unavailable."
        )

    # -----------------------------------------------------
    # 2. PROFITABILITY ANALYSIS
    # -----------------------------------------------------

    latest, previous = _get_latest_two(
        fundamental_analysis.get("profitability_analysis")
    )

    latest_income = _get_number(
        latest,
        "net_income"
    )

    previous_income = _get_number(
        previous,
        "net_income"
    )

    if (
        latest_income is not None
        and previous_income is not None
    ):
        if latest_income > previous_income:
            positive_findings.append(
                "Net income increased."
            )

        elif latest_income < previous_income:
            negative_findings.append(
                "Net income decreased."
            )

    else:
        missing_data.append(
            "Net income trend unavailable."
        )

    latest_margin = _get_number(
        latest,
        "net_profit_margin"
    )

    previous_margin = _get_number(
        previous,
        "net_profit_margin"
    )

    if (
        latest_margin is not None
        and previous_margin is not None
    ):
        if latest_margin > previous_margin:
            positive_findings.append(
                "Net profit margin improved."
            )

        elif latest_margin < previous_margin:
            negative_findings.append(
                "Net profit margin declined."
            )

    else:
        missing_data.append(
            "Net profit margin trend unavailable."
        )

    # -----------------------------------------------------
    # 3. FINANCIAL STABILITY
    # -----------------------------------------------------

    latest, previous = _get_latest_two(
        fundamental_analysis.get("financial_stability")
    )

    latest_debt_ratio = _get_number(
        latest,
        "debt_to_equity_ratio"
    )

    previous_debt_ratio = _get_number(
        previous,
        "debt_to_equity_ratio"
    )

    if (
        latest_debt_ratio is not None
        and previous_debt_ratio is not None
    ):
        if latest_debt_ratio < previous_debt_ratio:
            positive_findings.append(
                "Debt-to-equity ratio decreased."
            )

        elif latest_debt_ratio > previous_debt_ratio:
            negative_findings.append(
                "Debt-to-equity ratio increased."
            )

    else:
        missing_data.append(
            "Debt-to-equity trend unavailable."
        )

    latest_current_ratio = _get_number(
        latest,
        "current_ratio"
    )

    if latest_current_ratio is not None:

        if latest_current_ratio < 1:
            negative_findings.append(
                "Current ratio is below 1, indicating "
                "a potential liquidity concern."
            )

    else:
        missing_data.append(
            "Current ratio unavailable."
        )

    # -----------------------------------------------------
    # 4. CASH FLOW ANALYSIS
    # -----------------------------------------------------

    cash_records = fundamental_analysis.get(
        "cash_flow_analysis"
    )

    if isinstance(cash_records, list):

        valid_cash_records = [
            record
            for record in cash_records
            if isinstance(record, dict)
            and _get_number(
                record,
                "free_cash_flow"
            ) is not None
        ]

        if valid_cash_records:

            valid_cash_records.sort(
                key=lambda item: item.get("year", 0)
            )

            latest_fcf = _get_number(
                valid_cash_records[-1],
                "free_cash_flow"
            )

            if latest_fcf < 0:
                negative_findings.append(
                    "Latest free cash flow is negative."
                )

            elif latest_fcf > 0:
                positive_findings.append(
                    "Latest free cash flow is positive."
                )

        else:
            missing_data.append(
                "Free cash flow unavailable."
            )

    else:
        missing_data.append(
            "Cash flow analysis unavailable."
        )

    # -----------------------------------------------------
    # 5. DETERMINE FUNDAMENTAL DIRECTION
    # -----------------------------------------------------

    positive_count = len(positive_findings)
    negative_count = len(negative_findings)

    if positive_count > 0 and negative_count == 0:
        direction = "positive"

    elif negative_count > 0 and positive_count == 0:
        direction = "negative"

    elif positive_count > negative_count:
        direction = "mostly_positive"

    elif negative_count > positive_count:
        direction = "mostly_negative"

    elif positive_count == 0 and negative_count == 0:
        direction = "insufficient_data"

    else:
        direction = "mixed"

    return {
        "direction": direction,
        "positive_findings": positive_findings,
        "negative_findings": negative_findings,
        "missing_data": missing_data,
        "positive_finding_count": positive_count,
        "negative_finding_count": negative_count
    }


# =========================================================
# TECHNICAL VS FUNDAMENTAL CONFLICT
# =========================================================

def analyze_technical_fundamental_conflict(
    technical_analysis: dict,
    fundamental_analysis: dict
) -> dict:
    """
    Compares technical analysis with fundamental analysis
    and identifies potential disagreements.
    """

    conflicts = []
    observations = []
    missing_data = []

    if not isinstance(technical_analysis, dict):
        technical_analysis = {}

    if not isinstance(fundamental_analysis, dict):
        fundamental_analysis = {}

    # Determine technical direction
    technical_direction, technical_missing = (
        _get_technical_direction(technical_analysis)
    )

    missing_data.extend(technical_missing)

    # Analyze fundamental direction
    fundamental_result = analyze_fundamental_direction(
        fundamental_analysis
    )

    fundamental_direction = fundamental_result["direction"]

    # -----------------------------------------------------
    # COMPARE DIRECTIONS
    # -----------------------------------------------------

    if (
        technical_direction == "bearish"
        and fundamental_direction in (
            "positive",
            "mostly_positive"
        )
    ):
        conflicts.append({
            "conflict_type": "technical_vs_fundamental",
            "severity": "medium",
            "technical_finding": (
                "Technical indicators show bearish market conditions."
            ),
            "fundamental_finding": (
                "Financial indicators show improving business performance."
            ),
            "explanation": (
                "Market conditions appear weak despite improving "
                "historical financial performance."
            )
        })

    elif (
        technical_direction == "bullish"
        and fundamental_direction in (
            "negative",
            "mostly_negative"
        )
    ):
        conflicts.append({
            "conflict_type": "technical_vs_fundamental",
            "severity": "medium",
            "technical_finding": (
                "Technical indicators show bullish market conditions."
            ),
            "fundamental_finding": (
                "Financial indicators show deteriorating performance."
            ),
            "explanation": (
                "Market conditions appear positive despite weakening "
                "historical financial performance."
            )
        })

    elif (
        technical_direction == "bullish"
        and fundamental_direction in (
            "positive",
            "mostly_positive"
        )
    ):
        observations.append(
            "Technical and fundamental findings are broadly aligned."
        )

    elif (
        technical_direction == "bearish"
        and fundamental_direction in (
            "negative",
            "mostly_negative"
        )
    ):
        observations.append(
            "Technical and fundamental findings are broadly aligned."
        )

    elif fundamental_direction == "mixed":
        observations.append(
            "Fundamental indicators show mixed financial performance."
        )

    elif fundamental_direction == "insufficient_data":
        missing_data.append(
            "Insufficient fundamental data for comparison."
        )

    else:
        observations.append(
            "No clear technical-fundamental disagreement was identified."
        )

    missing_data.extend(
        fundamental_result["missing_data"]
    )

    return {
        "analysis_status": "completed",
        "technical_direction": technical_direction,
        "fundamental_direction": fundamental_direction,
        "conflict_detected": len(conflicts) > 0,
        "conflict_count": len(conflicts),
        "conflicts": conflicts,
        "observations": observations,
        "fundamental_findings": fundamental_result,
        "missing_data": list(dict.fromkeys(missing_data))
    }


# =========================================================
# TECHNICAL VS PREDICTION CONFLICT
# =========================================================

def analyze_technical_prediction_conflict(
    technical_analysis: dict,
    prediction_analysis: dict
) -> dict:
    """
    Compares technical analysis with stock prediction
    and identifies potential disagreements.

    Also checks historical prediction model reliability.
    """

    conflicts = []
    observations = []
    missing_data = []

    if not isinstance(technical_analysis, dict):
        technical_analysis = {}

    if not isinstance(prediction_analysis, dict):
        prediction_analysis = {}

    # -----------------------------------------------------
    # 1. TECHNICAL DIRECTION
    # -----------------------------------------------------

    technical_direction, technical_missing = (
        _get_technical_direction(technical_analysis)
    )

    missing_data.extend(technical_missing)

    # -----------------------------------------------------
    # 2. PREDICTION DIRECTION
    # -----------------------------------------------------

    forecast_direction = prediction_analysis.get(
        "forecast_direction"
    )

    if isinstance(forecast_direction, str):
        forecast_direction = forecast_direction.lower().strip()
    else:
        forecast_direction = None

    if forecast_direction not in (
        "bullish",
        "bearish",
        "neutral"
    ):
        forecast_direction = "uncertain"

        missing_data.append(
            "Prediction direction is missing or invalid."
        )

    # -----------------------------------------------------
    # 3. MODEL RELIABILITY
    # -----------------------------------------------------

    model_beats_baseline = prediction_analysis.get(
        "model_beats_baseline"
    )

    if isinstance(model_beats_baseline, bool):

        if model_beats_baseline:
            observations.append(
                "The prediction model outperformed all three "
                "baselines on both MAE and RMSE during the final "
                "chronological holdout."
            )

        else:
            observations.append(
                "The prediction model did not outperform all "
                "three baselines on both MAE and RMSE. Forecast "
                "reliability is limited."
            )

    else:
        missing_data.append(
            "Prediction model baseline-comparison result is unavailable."
        )

    # -----------------------------------------------------
    # 4. COMPARE DIRECTIONS
    # -----------------------------------------------------

    if (
        technical_direction == "bearish"
        and forecast_direction == "bullish"
    ):
        conflicts.append({
            "conflict_type": "technical_vs_prediction",
            "severity": "medium",
            "technical_finding": (
                "Technical analysis indicates bearish conditions."
            ),
            "prediction_finding": (
                "The prediction model forecasts a bullish direction."
            ),
            "explanation": (
                "Technical indicators and the machine-learning "
                "forecast disagree. The forecast should be evaluated "
                "alongside its historical model performance."
            )
        })

    elif (
        technical_direction == "bullish"
        and forecast_direction == "bearish"
    ):
        conflicts.append({
            "conflict_type": "technical_vs_prediction",
            "severity": "medium",
            "technical_finding": (
                "Technical analysis indicates bullish conditions."
            ),
            "prediction_finding": (
                "The prediction model forecasts a bearish direction."
            ),
            "explanation": (
                "Technical indicators and the machine-learning "
                "forecast disagree. The forecast should be evaluated "
                "alongside its historical model performance."
            )
        })

    elif (
        technical_direction in ("bullish", "bearish")
        and forecast_direction == technical_direction
    ):
        observations.append(
            "Technical analysis and the prediction model indicate "
            "the same broad direction."
        )

    elif forecast_direction == "neutral":
        observations.append(
            "The prediction model forecasts a relatively neutral "
            "21-session direction."
        )

    else:
        observations.append(
            "No clear technical-prediction disagreement could be "
            "established from the available information."
        )

    # -----------------------------------------------------
    # 5. RETURN RESULTS
    # -----------------------------------------------------

    return {
        "analysis_status": "completed",
        "technical_direction": technical_direction,
        "prediction_direction": forecast_direction,
        "prediction_model_beats_baseline": (
            model_beats_baseline
            if isinstance(model_beats_baseline, bool)
            else None
        ),
        "conflict_detected": len(conflicts) > 0,
        "conflict_count": len(conflicts),
        "conflicts": conflicts,
        "observations": observations,
        "missing_data": list(dict.fromkeys(missing_data))
    }


# =========================================================
# MAIN RISK ANALYSIS ENTRY POINT
# =========================================================

def analyze_agent_conflicts(
    combined_report: dict
) -> dict:
    """
    Main entry point for the Risk Analysis Agent.

    Compares:
    1. Technical Analysis vs Fundamental Analysis
    2. Technical Analysis vs Stock Prediction
    """

    if not isinstance(combined_report, dict):
        return {
            "analysis_status": "failed",
            "message": "Invalid research report."
        }

    technical_analysis = combined_report.get(
        "technical_analysis_data"
    )

    fundamental_analysis = combined_report.get(
        "fundamental_analysis"
    )

    prediction_analysis = combined_report.get(
        "prediction_analysis"
    )

    if not isinstance(technical_analysis, dict):
        technical_analysis = {}

    if not isinstance(fundamental_analysis, dict):
        fundamental_analysis = {}

    if not isinstance(prediction_analysis, dict):
        prediction_analysis = {}

    if (
        not technical_analysis
        and not fundamental_analysis
        and not prediction_analysis
    ):
        return {
            "analysis_status": "failed",
            "message": (
                "Technical, fundamental and prediction "
                "analysis are unavailable."
            )
        }

    # -----------------------------------------------------
    # 1. TECHNICAL VS FUNDAMENTAL
    # -----------------------------------------------------

    fundamental_result = analyze_technical_fundamental_conflict(
        technical_analysis,
        fundamental_analysis
    )

    # -----------------------------------------------------
    # 2. TECHNICAL VS PREDICTION
    # -----------------------------------------------------

    prediction_result = analyze_technical_prediction_conflict(
        technical_analysis,
        prediction_analysis
    )

    # -----------------------------------------------------
    # 3. COMBINE RESULTS
    # -----------------------------------------------------

    all_conflicts = (
        fundamental_result.get("conflicts", [])
        +
        prediction_result.get("conflicts", [])
    )

    all_observations = (
        fundamental_result.get("observations", [])
        +
        prediction_result.get("observations", [])
    )

    all_missing_data = list(dict.fromkeys(
        fundamental_result.get("missing_data", [])
        +
        prediction_result.get("missing_data", [])
    ))

    # -----------------------------------------------------
    # 4. FINAL RESULT
    # -----------------------------------------------------

    return {
        "analysis_status": "completed",

        "conflict_detected": len(all_conflicts) > 0,

        "conflict_count": len(all_conflicts),

        "conflicts": all_conflicts,

        "technical_fundamental_analysis": (
            fundamental_result
        ),

        "technical_prediction_analysis": (
            prediction_result
        ),

        "observations": all_observations,

        "missing_data": all_missing_data
    }
