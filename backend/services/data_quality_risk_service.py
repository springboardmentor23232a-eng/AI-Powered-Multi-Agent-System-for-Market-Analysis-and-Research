
"""
Data Quality Risk Service

Identifies missing, incomplete and potentially outdated
information in the combined MarketMind AI research report.
"""

from datetime import datetime, timezone
from typing import Any


# Maximum age thresholds
FINANCIAL_DATA_MAX_AGE_DAYS = 550
NEWS_DATA_MAX_AGE_DAYS = 30


def _parse_date(value: Any) -> datetime | None:
    """
    Converts supported date values into timezone-aware datetime.
    """

    if not isinstance(value, str) or not value.strip():
        return None

    try:
        parsed = datetime.fromisoformat(
            value.strip().replace("Z", "+00:00")
        )

        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)

        return parsed

    except (ValueError, TypeError):
        return None


def _check_date(
    value: Any,
    max_age_days: int
) -> str:
    """
    Checks whether a date is recent, outdated or unavailable.
    """

    parsed_date = _parse_date(value)

    if parsed_date is None:
        return "date_unavailable"

    current_date = datetime.now(timezone.utc)

    age_days = (current_date - parsed_date).days

    if age_days < 0:
        return "invalid_future_date"

    if age_days > max_age_days:
        return "outdated"

    return "recent"


def _get_latest_date(records: Any) -> Any:
    """
    Finds the latest available date in a list of records.
    """

    if not isinstance(records, list):
        return None

    date_keys = (
        "published_datetime_utc",
        "published_at",
        "date",
        "timestamp",
        "updated_at",
        "report_date"
    )

    valid_dates = []

    for record in records:

        if not isinstance(record, dict):
            continue

        for key in date_keys:

            if record.get(key):
                parsed = _parse_date(record[key])

                if parsed is not None:
                    valid_dates.append(parsed)

    if not valid_dates:
        return None

    return max(valid_dates)


def _add_issue(
    issues: list,
    category: str,
    severity: str,
    message: str
) -> None:
    """
    Adds a structured data-quality issue.
    """

    issues.append({
        "category": category,
        "severity": severity,
        "message": message
    })


def analyze_data_quality(
    combined_report: dict
) -> dict:
    """
    Examines the combined research report for:

    1. Missing agent results.
    2. Incomplete analysis sections.
    3. Missing financial records.
    4. Potentially outdated financial information.
    5. Missing or outdated news information.
    """

    if not isinstance(combined_report, dict):
        return {
            "analysis_status": "failed",
            "message": "Invalid research report."
        }

    issues = []
    observations = []
    missing_sections = []
    outdated_sections = []

    # -------------------------------------------------
    # 1. CHECK REQUIRED AGENT RESULTS
    # -------------------------------------------------

    required_sections = {
        "technical_analysis_data": "Technical analysis",
        "fundamental_analysis": "Fundamental analysis",
        "peer_comparison": "Peer comparison",
        "news_sentiment_analysis": "News and sentiment analysis",
        "prediction_analysis": "Stock prediction"
    }

    for key, display_name in required_sections.items():

        section = combined_report.get(key)

        if not isinstance(section, dict) or not section:

            missing_sections.append(display_name)

            _add_issue(
                issues,
                "missing_agent_data",
                "medium",
                f"{display_name} data is missing or unavailable."
            )

    # -------------------------------------------------
    # 2. CHECK TECHNICAL ANALYSIS
    # -------------------------------------------------

    technical = combined_report.get(
        "technical_analysis_data"
    )

    if isinstance(technical, dict) and technical:

        important_fields = (
            "current_price",
            "trend",
            "risk_level",
            "signal",
            "rsi_14",
            "sma_20"
        )

        missing_fields = [
            field
            for field in important_fields
            if technical.get(field) is None
        ]

        if missing_fields:

            _add_issue(
                issues,
                "incomplete_technical_data",
                "low",
                "Technical analysis is missing fields: "
                + ", ".join(missing_fields)
            )

        total_records = technical.get("total_records")

        if (
            isinstance(total_records, (int, float))
            and not isinstance(total_records, bool)
            and total_records < 30
        ):
            _add_issue(
                issues,
                "limited_historical_data",
                "medium",
                "Technical analysis contains fewer than "
                "30 historical records."
            )

    # -------------------------------------------------
    # 3. CHECK FUNDAMENTAL ANALYSIS
    # -------------------------------------------------

    fundamental = combined_report.get(
        "fundamental_analysis"
    )

    if isinstance(fundamental, dict) and fundamental:

        fundamental_sections = (
            "revenue_analysis",
            "profitability_analysis",
            "financial_stability",
            "cash_flow_analysis"
        )

        for section_name in fundamental_sections:

            records = fundamental.get(section_name)

            if not isinstance(records, list) or not records:

                _add_issue(
                    issues,
                    "missing_financial_records",
                    "medium",
                    f"{section_name} contains no financial records."
                )

                continue

            valid_records = [
                record
                for record in records
                if isinstance(record, dict)
            ]

            if not valid_records:

                _add_issue(
                    issues,
                    "invalid_financial_records",
                    "medium",
                    f"{section_name} contains no valid records."
                )

                continue

            if len(valid_records) < 2:

                _add_issue(
                    issues,
                    "limited_financial_history",
                    "low",
                    f"{section_name} contains fewer than "
                    "two valid financial records."
                )

        # Check financial data dates where available.
        financial_dates = []

        for section_name in fundamental_sections:

            records = fundamental.get(section_name)

            latest_date = _get_latest_date(records)

            if latest_date is not None:
                financial_dates.append(latest_date)

        if financial_dates:

            latest_financial_date = max(financial_dates)

            financial_status = _check_date(
                latest_financial_date.isoformat(),
                FINANCIAL_DATA_MAX_AGE_DAYS
            )

            if financial_status == "outdated":

                outdated_sections.append(
                    "Fundamental financial information"
                )

                _add_issue(
                    issues,
                    "outdated_financial_data",
                    "medium",
                    "The latest dated financial information is "
                    "older than the configured freshness threshold."
                )

        else:

            observations.append(
                "Financial record dates were unavailable. "
                "Their freshness could not be verified."
            )

    # -------------------------------------------------
    # 4. CHECK PREDICTION ANALYSIS
    # -------------------------------------------------

    prediction = combined_report.get(
        "prediction_analysis"
    )

    if isinstance(prediction, dict) and prediction:

        required_prediction_fields = (
            "forecast_direction",
            "predicted_price",
            "predicted_return_percentage",
            "model_beats_baseline"
        )

        missing_prediction_fields = [
            field
            for field in required_prediction_fields
            if prediction.get(field) is None
        ]

        if missing_prediction_fields:

            _add_issue(
                issues,
                "incomplete_prediction_data",
                "medium",
                "Prediction analysis is missing fields: "
                + ", ".join(missing_prediction_fields)
            )

        if prediction.get("model_beats_baseline") is False:

            _add_issue(
                issues,
                "prediction_reliability",
                "medium",
                "The prediction model did not outperform all "
                "required baseline models during evaluation."
            )

    # -------------------------------------------------
    # 5. CHECK NEWS AND SENTIMENT ANALYSIS
    # -------------------------------------------------

    news = combined_report.get(
        "news_sentiment_analysis"
    )

    if isinstance(news, dict) and news:

        articles = news.get("articles")

        if isinstance(articles, list):

            if not articles:

                _add_issue(
                    issues,
                    "no_news_articles",
                    "low",
                    "No news articles are available for sentiment analysis."
                )

            else:

                latest_news_date = _get_latest_date(articles)

                if latest_news_date is not None:

                    news_status = _check_date(
                        latest_news_date.isoformat(),
                        NEWS_DATA_MAX_AGE_DAYS
                    )

                    if news_status == "outdated":

                        outdated_sections.append(
                            "News and sentiment information"
                        )

                        _add_issue(
                            issues,
                            "outdated_news",
                            "medium",
                            "The latest dated news article is older "
                            "than the configured news freshness threshold."
                        )

                else:

                    observations.append(
                        "News article dates are unavailable. "
                        "News freshness could not be verified."
                    )

        else:

            observations.append(
                "The news report does not expose an articles list. "
                "News freshness could not be evaluated."
            )

    # -------------------------------------------------
    # 6. CHECK PEER COMPARISON
    # -------------------------------------------------

    peer_comparison = combined_report.get(
        "peer_comparison"
    )

    if isinstance(peer_comparison, dict) and peer_comparison:

        if peer_comparison.get(
            "peer_comparison_available"
        ) is False:

            _add_issue(
                issues,
                "peer_comparison_unavailable",
                "low",
                "Peer comparison could not be completed."
            )

    # -------------------------------------------------
    # 7. DETERMINE OVERALL DATA QUALITY
    # -------------------------------------------------

    high_count = sum(
        1 for issue in issues
        if issue["severity"] == "high"
    )

    medium_count = sum(
        1 for issue in issues
        if issue["severity"] == "medium"
    )

    low_count = sum(
        1 for issue in issues
        if issue["severity"] == "low"
    )

    if high_count > 0:
        quality_status = "poor"

    elif medium_count >= 3:
        quality_status = "poor"

    elif medium_count > 0 or low_count > 0:
        quality_status = "moderate"

    else:
        quality_status = "good"

    # -------------------------------------------------
    # 8. RETURN RESULTS
    # -------------------------------------------------

    return {
        "analysis_status": "completed",

        "data_quality_status": quality_status,

        "total_issues": len(issues),

        "high_severity_issues": high_count,

        "medium_severity_issues": medium_count,

        "low_severity_issues": low_count,

        "issues": issues,

        "missing_sections": missing_sections,

        "outdated_sections": outdated_sections,

        "observations": observations,

        "freshness_thresholds": {
            "financial_data_max_age_days": (
                FINANCIAL_DATA_MAX_AGE_DAYS
            ),
            "news_data_max_age_days": (
                NEWS_DATA_MAX_AGE_DAYS
            )
        }
    }
