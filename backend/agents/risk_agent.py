
from typing import Any

from agents.state import AgentExecutionState

from agents.utils import (
    extract_closing_prices,
    extract_historical_data,
    extract_company_sector,
)

from services.risk_analysis_service import analyze_risk


def run_risk_agent(
    state: AgentExecutionState,
) -> dict[str, Any]:
    """
    Execute the Hybrid ML-Based Risk Analysis Agent.

    Supports:
    1. Supervisor mode:
       Uses results from the upstream agents.

    2. Independent mode:
       Uses available stock data and explicitly marks
       missing upstream research as unavailable.

    Existing risk-analysis services are reused without
    duplicating their implementation.
    """

    agent_name = "risk"

    # -------------------------------------------------
    # 1. READ EXECUTION MODE AND SHARED INPUTS
    # -------------------------------------------------

    execution_mode = state.get(
        "execution_mode",
        "independent"
    )

    stock_data = state.get("stock_data") or {}

    if not isinstance(stock_data, dict) or not stock_data:
        raise ValueError(
            "Risk Agent cannot execute: stock data is missing."
        )

    # -------------------------------------------------
    # 2. UPDATE EXECUTION STATUS
    # -------------------------------------------------

    agent_statuses = dict(
        state.get("agent_statuses") or {}
    )

    agent_statuses[agent_name] = "Processing"

    # -------------------------------------------------
    # 3. GET UPSTREAM AGENT RESULTS
    # -------------------------------------------------

    technical_result = state.get("technical_result")
    fundamental_result = state.get("fundamental_result")
    news_result = state.get("news_result")

    peer_comparison_result = state.get(
        "peer_comparison_result"
    )

    prediction_result = state.get(
        "prediction_result"
    )

    # -------------------------------------------------
    # 4. PREPARE TECHNICAL REPORT
    # -------------------------------------------------

    technical_report = (
        technical_result.get("report")
        if isinstance(technical_result, dict)
        else None
    )

    if not technical_report:
        technical_report = {
            "analysis_available": False,
            "message": (
                "Technical Analysis results were not supplied."
            )
        }

    technical_analysis_data = (
        technical_result
        if isinstance(technical_result, dict)
        else {
            "analysis_available": False,
            "message": (
                "Structured technical analysis is unavailable."
            )
        }
    )

    # -------------------------------------------------
    # 5. PREPARE FUNDAMENTAL REPORT
    # -------------------------------------------------

    fundamental_report = (
        fundamental_result
        if isinstance(fundamental_result, dict)
        else {
            "analysis_available": False,
            "message": (
                "Fundamental Analysis results were not supplied."
            )
        }
    )

    # -------------------------------------------------
    # 6. PREPARE NEWS REPORT
    # -------------------------------------------------

    news_sentiment_report = (
        news_result
        if isinstance(news_result, dict)
        else {
            "analysis_available": False,
            "message": (
                "News Sentiment Analysis results were not supplied."
            )
        }
    )

    # -------------------------------------------------
    # 7. PREPARE SUPPORTING RESULTS
    # -------------------------------------------------

    peer_comparison_report = (
        peer_comparison_result
        if isinstance(peer_comparison_result, dict)
        else {
            "analysis_available": False,
            "message": (
                "Peer Comparison results were not supplied."
            )
        }
    )

    prediction_report = (
        prediction_result
        if isinstance(prediction_result, dict)
        else {
            "analysis_available": False,
            "message": (
                "Stock Prediction results were not supplied."
            )
        }
    )

    # -------------------------------------------------
    # 8. CONSTRUCT COMBINED REPORT
    # -------------------------------------------------

    combined_report = {

        "technical_analysis": technical_report,

        "technical_analysis_data": technical_analysis_data,

        "fundamental_analysis": fundamental_report,

        "peer_comparison": peer_comparison_report,

        "news_sentiment_analysis": news_sentiment_report,

        "prediction_analysis": prediction_report,

    }

    # -------------------------------------------------
    # 9. EXTRACT HISTORICAL CLOSING PRICES
    # -------------------------------------------------

    closing_prices = extract_closing_prices(
        stock_data
    )

    if not isinstance(closing_prices, list):
        closing_prices = []

    # -------------------------------------------------
    # 10. PREPARE HISTORICAL OHLCV DATA
    # -------------------------------------------------

    historical_data = state.get("historical_data")

    if not isinstance(historical_data, list) or not historical_data:

        historical_data = extract_historical_data(
            stock_data
        )

    if not isinstance(historical_data, list):
        historical_data = []

    # -------------------------------------------------
    # 11. IDENTIFY COMPANY SECTOR
    # -------------------------------------------------

    sector = state.get("sector")

    if not isinstance(sector, str) or not sector.strip():

        sector = extract_company_sector(

            technical_result or {},

            fundamental_report,

            peer_comparison_report,

            news_sentiment_report

        )

    if not isinstance(sector, str) or not sector.strip():
        sector = "unknown"

    sector = sector.strip()

    # -------------------------------------------------
    # 12. GET MARKET AND ANALYSIS PERIOD
    # -------------------------------------------------

    market = state.get("market")

    analysis_period = state.get("analysis_period")

    # -------------------------------------------------
    # 13. EXECUTE EXISTING RISK ANALYSIS SERVICE
    # -------------------------------------------------

    risk_result = analyze_risk(

        combined_report=combined_report,

        closing_prices=closing_prices,

        sector=sector,

        historical_data=historical_data,

        market=market,

        analysis_period=analysis_period

    )

    # -------------------------------------------------
    # 14. VALIDATE RESULT
    # -------------------------------------------------

    if not isinstance(risk_result, dict) or not risk_result:

        raise ValueError(
            "Risk Analysis service returned an invalid result."
        )

    if "analysis_status" not in risk_result:

        raise ValueError(
            "Risk Analysis result is missing its execution status."
        )

    # -------------------------------------------------
    # 15. MARK AGENT COMPLETED
    # -------------------------------------------------

    agent_statuses[agent_name] = "Completed"

    agent_errors = dict(
        state.get("agent_errors") or {}
    )

    agent_errors.pop(agent_name, None)

    # -------------------------------------------------
    # 16. RETURN LANGGRAPH STATE UPDATE
    # -------------------------------------------------

    return {

        "risk_result": risk_result,

        "agent_statuses": agent_statuses,

        "agent_errors": agent_errors,

    }
