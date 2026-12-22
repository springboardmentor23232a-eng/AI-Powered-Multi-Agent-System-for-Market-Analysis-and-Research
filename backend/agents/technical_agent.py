
from typing import Any

from agents.state import AgentExecutionState

from services.financial_analysis_service import (
    analyze_stock_data,
    generate_research_report,
)


def run_technical_agent(
    state: AgentExecutionState,
) -> dict[str, Any]:
    """
    Execute the Technical Analysis Agent.

    Uses stock data already collected by the workflow.
    Does not independently download market data.

    Returns:
        A state update containing:
        - technical_result
        - agent_statuses
        - agent_errors
    """

    agent_name = "technical"

    # --------------------------------------------------
    # STEP 1: VALIDATE INPUT
    # --------------------------------------------------

    stock_data = state.get("stock_data")

    if not stock_data:
        raise ValueError(
            "Technical Agent cannot execute: stock data is missing."
        )

    if not stock_data.get("historical_data"):
        raise ValueError(
            "Technical Agent cannot execute: historical data is empty."
        )

    # --------------------------------------------------
    # STEP 2: UPDATE EXECUTION STATUS
    # --------------------------------------------------

    agent_statuses = dict(
        state.get("agent_statuses") or {}
    )

    agent_statuses[agent_name] = "Processing"

    # --------------------------------------------------
    # STEP 3: RUN EXISTING TECHNICAL ANALYSIS
    # --------------------------------------------------

    analysis = analyze_stock_data(stock_data)

    if not isinstance(analysis, dict) or not analysis:
        raise ValueError(
            "Technical Analysis service returned an invalid result."
        )

    # --------------------------------------------------
    # STEP 4: GENERATE READABLE REPORT
    # --------------------------------------------------

    report = generate_research_report(analysis)

    if not isinstance(report, str) or not report.strip():
        raise ValueError(
            "Technical report generation failed."
        )

    # --------------------------------------------------
    # STEP 5: PREPARE AGENT RESULT
    # --------------------------------------------------

    technical_result = {
        **analysis,
        "report": report,
    }

    # --------------------------------------------------
    # STEP 6: MARK AGENT COMPLETED
    # --------------------------------------------------

    agent_statuses[agent_name] = "Completed"

    agent_errors = dict(
        state.get("agent_errors") or {}
    )

    agent_errors.pop(agent_name, None)

    # --------------------------------------------------
    # STEP 7: RETURN LANGGRAPH STATE UPDATE
    # --------------------------------------------------

    return {
        "technical_result": technical_result,
        "agent_statuses": agent_statuses,
        "agent_errors": agent_errors,
    }
