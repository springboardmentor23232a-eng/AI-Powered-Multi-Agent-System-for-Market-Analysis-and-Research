
from typing import Any

from agents.state import AgentExecutionState

from services.fundamental_analysis_service import (
    generate_fundamental_report,
)


def run_fundamental_agent(
    state: AgentExecutionState,
) -> dict[str, Any]:
    """
    Execute the Fundamental Analysis Agent.

    Uses the normalized ticker from shared stock data
    when available.

    Returns:
        A LangGraph state update containing:
        - fundamental_result
        - agent_statuses
        - agent_errors
    """

    agent_name = "fundamental"

    # --------------------------------------------------
    # STEP 1: VALIDATE INPUT
    # --------------------------------------------------

    stock_data = state.get("stock_data") or {}

    ticker = (
        stock_data.get("ticker")
        or state.get("ticker")
    )

    if not ticker or not isinstance(ticker, str):
        raise ValueError(
            "Fundamental Agent cannot execute: "
            "valid ticker symbol is missing."
        )

    ticker = ticker.strip().upper()

    # --------------------------------------------------
    # STEP 2: UPDATE EXECUTION STATUS
    # --------------------------------------------------

    agent_statuses = dict(
        state.get("agent_statuses") or {}
    )

    agent_statuses[agent_name] = "Processing"

    # --------------------------------------------------
    # STEP 3: RUN EXISTING FUNDAMENTAL ANALYSIS
    # --------------------------------------------------

    fundamental_result = generate_fundamental_report(
        ticker
    )

    if (
        not isinstance(fundamental_result, dict)
        or not fundamental_result
    ):
        raise ValueError(
            "Fundamental Analysis service returned "
            "an invalid or empty result."
        )

    # --------------------------------------------------
    # STEP 4: VALIDATE REPORT STRUCTURE
    # --------------------------------------------------

    required_sections = [
        "company",
        "revenue_analysis",
        "profitability_analysis",
        "financial_stability",
        "cash_flow_analysis",
        "valuation_analysis",
        "historical_performance",
        "interpretation",
        "data_quality",
    ]

    missing_sections = [
        section
        for section in required_sections
        if section not in fundamental_result
    ]

    if missing_sections:
        raise ValueError(
            "Fundamental report is missing sections: "
            + ", ".join(missing_sections)
        )

    # --------------------------------------------------
    # STEP 5: MARK AGENT COMPLETED
    # --------------------------------------------------

    agent_statuses[agent_name] = "Completed"

    agent_errors = dict(
        state.get("agent_errors") or {}
    )

    agent_errors.pop(agent_name, None)

    # --------------------------------------------------
    # STEP 6: RETURN LANGGRAPH STATE UPDATE
    # --------------------------------------------------

    return {
        "fundamental_result": fundamental_result,
        "agent_statuses": agent_statuses,
        "agent_errors": agent_errors,
    }
