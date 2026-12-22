
from typing import Any
from time import perf_counter

from langgraph.graph import StateGraph, START, END

from database import SessionLocal

from agents.state import AgentExecutionState

from agents.technical_agent import run_technical_agent
from agents.fundamental_agent import run_fundamental_agent
from agents.news_agent import run_news_agent
from agents.risk_agent import run_risk_agent

from agents.execution_service import (
    execute_agent_with_persistence,
)

from agents.utils import (
    extract_historical_data,
    extract_closing_prices,
    extract_company_sector,
)

from services.stock_data_service import collect_stock_data
from services.peer_comparison_service import compare_with_peers
from services.stock_prediction_service import generate_stock_prediction

from services.ml_volatility_forecast_service import (
    predict_ml_volatility,
)

from services.drawdown_analysis_service import (
    analyze_one_year_profit_and_loss,
)


# =====================================================
# CONFIGURATION
# =====================================================

SPECIALIST_AGENTS = [
    "technical",
    "fundamental",
    "news",
    "risk",
]

AGENT_FUNCTIONS = {
    "technical": run_technical_agent,
    "fundamental": run_fundamental_agent,
    "news": run_news_agent,
    "risk": run_risk_agent,
}


# =====================================================
# WORKFLOW STAGE TIMING
# =====================================================

def timed_node(
    node_name: str,
    node_function,
):
    """
    Measure the execution time of a workflow node.
    """

    def measured_node(
        state: AgentExecutionState,
    ) -> dict[str, Any]:

        start_time = perf_counter()

        result = node_function(state)

        duration = round(
            perf_counter() - start_time,
            4,
        )

        if not isinstance(result, dict):
            raise ValueError(
                f"Workflow node '{node_name}' "
                "must return a dictionary."
            )

        return {
            **result,
            "workflow_timings": {
                node_name: duration,
            },
        }

    return measured_node


# =====================================================
# 1. PREPARE RESEARCH
# =====================================================

def prepare_research(
    state: AgentExecutionState,
) -> dict[str, Any]:

    statuses = {
        agent: "Pending"
        for agent in SPECIALIST_AGENTS
    }

    execution_plan = [
        "technical",
        "fundamental",
        "news",
        "risk",
    ]

    try:

        ticker = state.get("ticker")
        market = state.get("market")
        period = state.get("analysis_period", "1y")

        if not isinstance(ticker, str) or not ticker.strip():
            raise ValueError("A valid ticker is required.")

        if not isinstance(market, str) or not market.strip():
            raise ValueError("A valid market is required.")

        if not isinstance(period, str) or not period.strip():
            raise ValueError("A valid analysis period is required.")

        ticker = ticker.strip().upper()
        market = market.strip().upper()
        period = period.strip()

        stock_data = collect_stock_data(
            ticker=ticker,
            market=market,
            period=period,
        )

        if not isinstance(stock_data, dict) or not stock_data:
            raise ValueError(
                "Stock Data Service returned invalid data."
            )

        historical_data = extract_historical_data(stock_data)

        if not historical_data:
            raise ValueError(
                "No historical market data is available."
            )

        company_name = (
            stock_data.get("company_name")
            or state.get("company_name")
            or ticker
        )

        return {
            "stock_data": stock_data,
            "prediction_stock_data": None,

            "ticker": stock_data.get("ticker", ticker),
            "company_name": company_name,
            "market": market,
            "analysis_period": period,

            "historical_data": historical_data,
            "closing_prices": extract_closing_prices(stock_data),

            "agent_statuses": statuses,
            "agent_errors": {},
            "retry_counts": {},

            "agent_durations_sec": {},
            "agent_attempt_durations_sec": {},

            "execution_plan": execution_plan,

            "completed_agents": [],
            "failed_agents": [],

            "conflicts": [],
            "missing_information": [],

            "technical_result": None,
            "fundamental_result": None,
            "news_result": None,
            "risk_result": None,

            "peer_comparison_result": None,
            "prediction_result": None,

            "error_message": None,
            "overall_status": "Processing",
        }

    except Exception as error:

        return {
            "agent_statuses": {
                agent: "Skipped"
                for agent in SPECIALIST_AGENTS
            },

            "agent_errors": {},
            "execution_plan": execution_plan,
            "completed_agents": [],
            "failed_agents": [],
            "conflicts": [],

            "missing_information": [
                "Stock data preparation failed.",
                "Specialist agent execution was skipped.",
            ],

            "error_message": str(error),
            "overall_status": "Failed",
        }


# =====================================================
# 2. ROUTE AFTER PREPARATION
# =====================================================

def route_after_preparation(
    state: AgentExecutionState,
) -> str | list[str]:

    if state.get("error_message"):
        return "finalize"

    return [
        "technical",
        "fundamental",
        "news",
    ]


# =====================================================
# 3. EXECUTE AGENT WITH DATABASE PERSISTENCE
# =====================================================

def execute_agent_safely(
    agent_function,
    agent_name: str,
    state: AgentExecutionState,
) -> dict[str, Any]:

    research_id = state.get("research_id")
    user_id = state.get("user_id")

    if not research_id or not user_id:
        return {
            "agent_statuses": {
                agent_name: "Failed"
            },
            "agent_errors": {
                agent_name: (
                    "Research ID or authenticated user ID is missing."
                )
            },
            "retry_counts": {
                agent_name: 0
            },
            "agent_durations_sec": {
                agent_name: 0.0
            },
            "agent_attempt_durations_sec": {
                agent_name: []
            },
        }

    db = SessionLocal()

    try:

        persisted = execute_agent_with_persistence(
            db=db,
            research_id=research_id,
            user_id=user_id,
            agent_name=agent_name,
            agent_function=agent_function,
            agent_state=dict(state),
        )

        agent_status = persisted["status"]
        retry_count = persisted["retry_count"]

        duration_sec = persisted.get(
            "duration_sec", 0.0
        )

        attempt_durations_sec = persisted.get(
            "attempt_durations_sec", []
        )

        if agent_status != "Completed":

            return {
                "agent_statuses": {
                    agent_name: "Failed"
                },
                "agent_errors": {
                    agent_name: persisted.get("error")
                    or f"{agent_name} Agent failed."
                },
                "retry_counts": {
                    agent_name: retry_count
                },
                "agent_durations_sec": {
                    agent_name: duration_sec
                },
                "agent_attempt_durations_sec": {
                    agent_name: attempt_durations_sec
                },
            }

        result = persisted.get("result")

        if not isinstance(result, dict):
            raise ValueError(
                f"{agent_name} Agent returned an invalid persisted result."
            )

        result = dict(result)

        result.pop("agent_statuses", None)
        result.pop("agent_errors", None)
        result.pop("retry_counts", None)
        result.pop("agent_durations_sec", None)
        result.pop("agent_attempt_durations_sec", None)

        return {
            **result,

            "agent_statuses": {
                agent_name: "Completed"
            },

            "agent_errors": {},

            "retry_counts": {
                agent_name: retry_count
            },

            "agent_durations_sec": {
                agent_name: duration_sec
            },

            "agent_attempt_durations_sec": {
                agent_name: attempt_durations_sec
            },
        }

    except Exception as error:

        db.rollback()

        return {
            "agent_statuses": {
                agent_name: "Failed"
            },
            "agent_errors": {
                agent_name: str(error)
            },
            "retry_counts": {
                agent_name: 0
            },
            "agent_durations_sec": {
                agent_name: 0.0
            },
            "agent_attempt_durations_sec": {
                agent_name: []
            },
        }

    finally:
        db.close()


# =====================================================
# 4. TECHNICAL AGENT NODE
# =====================================================

def technical_node(
    state: AgentExecutionState,
) -> dict[str, Any]:

    return execute_agent_safely(
        run_technical_agent,
        "technical",
        state,
    )


# =====================================================
# 5. FUNDAMENTAL AGENT NODE
# =====================================================

def fundamental_node(
    state: AgentExecutionState,
) -> dict[str, Any]:

    return execute_agent_safely(
        run_fundamental_agent,
        "fundamental",
        state,
    )


# =====================================================
# 6. NEWS AGENT NODE
# =====================================================

def news_node(
    state: AgentExecutionState,
) -> dict[str, Any]:

    return execute_agent_safely(
        run_news_agent,
        "news",
        state,
    )


# =====================================================
# 7. PEER COMPARISON NODE
# =====================================================

def peer_comparison_node(
    state: AgentExecutionState,
) -> dict[str, Any]:

    ticker = state.get("ticker")

    try:

        if not ticker:
            raise ValueError(
                "Ticker is unavailable for peer comparison."
            )

        result = compare_with_peers(ticker)

        if not isinstance(result, dict):
            raise ValueError(
                "Peer Comparison Service returned an invalid result."
            )

        if result.get("peer_comparison_available") is not True:
            return {
                "peer_comparison_result": result
            }

        company = result.get("company")
        peers = result.get("peers")

        if not isinstance(company, dict):
            raise ValueError(
                "Peer comparison is missing company information."
            )

        if not isinstance(peers, list) or not peers:
            raise ValueError(
                "Peer comparison contains no valid peer records."
            )

        return {
            "peer_comparison_result": result
        }

    except Exception as error:

        return {
            "peer_comparison_result": {
                "company": ticker,
                "peer_comparison_available": False,
                "message": (
                    "Peer comparison could not be completed."
                ),
                "details": str(error),
            }
        }


# =====================================================
# 8. STOCK PREDICTION NODE
# =====================================================

def prediction_node(
    state: AgentExecutionState,
) -> dict[str, Any]:

    ticker = state.get("ticker")
    market = state.get("market")

    try:

        stock_data = state.get("stock_data") or {}

        if state.get("analysis_period") == "5y":
            prediction_stock_data = stock_data
        else:
            prediction_stock_data = collect_stock_data(
                ticker=ticker,
                market=market,
                period="5y",
            )

        if (
            not isinstance(prediction_stock_data, dict)
            or not prediction_stock_data
        ):
            raise ValueError(
                "Five-year historical stock data is unavailable."
            )

        prediction_history = extract_historical_data(
            prediction_stock_data
        )

        if not prediction_history:
            raise ValueError(
                "Five-year historical records are unavailable."
            )

        prediction_report = generate_stock_prediction(
            prediction_stock_data
        )

        if not isinstance(prediction_report, dict):
            raise ValueError(
                "Prediction Service returned an invalid result."
            )

        prediction_report = dict(prediction_report)

        if prediction_report.get("analysis_available") is False:
            raise ValueError(
                prediction_report.get("message")
                or "Prediction analysis is unavailable."
            )

        required_fields = [
            "predicted_price",
            "predicted_return_percentage",
            "forecast_direction",
            "selected_model",
            "backtesting",
        ]

        missing_fields = [
            field
            for field in required_fields
            if field not in prediction_report
            or prediction_report[field] is None
        ]

        if missing_fields:
            raise ValueError(
                "Prediction report is missing required fields: "
                + ", ".join(missing_fields)
            )

        if not isinstance(
            prediction_report["predicted_price"],
            (int, float)
        ) or not isinstance(
            prediction_report["predicted_return_percentage"],
            (int, float)
        ):
            raise ValueError(
                "Prediction report contains invalid numeric values."
            )

        if not isinstance(
            prediction_report["backtesting"],
            dict
        ):
            raise ValueError(
                "Prediction report contains invalid backtesting data."
            )

        prediction_report["analysis_available"] = True

        return {
            "prediction_stock_data": prediction_stock_data,
            "prediction_result": prediction_report,
        }

    except Exception as error:

        return {
            "prediction_result": {
                "analysis_available": False,
                "ticker": ticker,
                "message": (
                    "Stock Prediction Analysis could not be completed."
                ),
                "details": str(error),
            }
        }


# =====================================================
# 9. PREPARE RISK ANALYSIS
# =====================================================

def prepare_risk(
    state: AgentExecutionState,
) -> dict[str, Any]:

    stock_data = state.get("stock_data") or {}

    historical_data = extract_historical_data(stock_data)
    closing_prices = extract_closing_prices(stock_data)

    sector = extract_company_sector(
        state.get("technical_result"),
        state.get("fundamental_result"),
        state.get("peer_comparison_result"),
        state.get("news_result"),
    )

    if not sector:
        sector = state.get("sector") or "unknown"

    missing_information = list(
        state.get("missing_information") or []
    )

    agent_statuses = state.get("agent_statuses") or {}

    specialist_agents = {
        "technical": "Technical Analysis",
        "fundamental": "Fundamental Analysis",
        "news": "News Sentiment Analysis",
    }

    for agent_name, display_name in specialist_agents.items():

        if agent_statuses.get(agent_name) != "Completed":
            missing_information.append(
                f"{display_name} is unavailable or incomplete."
            )

    missing_information = list(
        dict.fromkeys(missing_information)
    )

    return {
        "historical_data": historical_data,
        "closing_prices": closing_prices,
        "sector": sector,
        "missing_information": missing_information,
    }


# =====================================================
# 10. RISK AGENT NODE
# =====================================================

def risk_node(
    state: AgentExecutionState,
) -> dict[str, Any]:

    return execute_agent_safely(
        run_risk_agent,
        "risk",
        state,
    )


# =====================================================
# 11. FINALIZE RESEARCH
# =====================================================

def finalize_research(
    state: AgentExecutionState,
) -> dict[str, Any]:

    # -----------------------------------------------------
    # 1. AGENT EXECUTION STATUS
    # -----------------------------------------------------

    statuses = dict(state.get("agent_statuses") or {})
    errors = dict(state.get("agent_errors") or {})

    retry_counts = dict(state.get("retry_counts") or {})

    agent_durations_sec = dict(
        state.get("agent_durations_sec") or {}
    )

    agent_attempt_durations_sec = dict(
        state.get("agent_attempt_durations_sec") or {}
    )

    completed_agents = [
        name for name in SPECIALIST_AGENTS
        if statuses.get(name) == "Completed"
    ]

    failed_agents = [
        name for name in SPECIALIST_AGENTS
        if statuses.get(name) == "Failed"
    ]

    skipped_agents = [
        name for name in SPECIALIST_AGENTS
        if statuses.get(name) == "Skipped"
    ]

    pending_agents = [
        name for name in SPECIALIST_AGENTS
        if statuses.get(name) in (
            None, "Pending", "Processing"
        )
    ]

    # -----------------------------------------------------
    # 2. COLLECT RESULTS
    # -----------------------------------------------------

    stock_data = state.get("stock_data") or {}

    missing_information = list(
        state.get("missing_information") or []
    )

    peer_result = state.get("peer_comparison_result")
    prediction_result = state.get("prediction_result")
    risk_result = state.get("risk_result")

    # -----------------------------------------------------
    # 3. VALIDATE PEER COMPARISON
    # -----------------------------------------------------

    peer_available = (
        isinstance(peer_result, dict)
        and peer_result.get("peer_comparison_available") is True
        and isinstance(peer_result.get("company"), dict)
        and isinstance(peer_result.get("peers"), list)
        and len(peer_result.get("peers")) > 0
    )

    if not peer_available:
        missing_information.append(
            "Peer Comparison Analysis is unavailable or incomplete."
        )

    # -----------------------------------------------------
    # 4. VALIDATE PREDICTION
    # -----------------------------------------------------

    prediction_available = (
        isinstance(prediction_result, dict)
        and prediction_result.get("analysis_available") is True
        and prediction_result.get("predicted_price") is not None
        and prediction_result.get(
            "predicted_return_percentage"
        ) is not None
        and prediction_result.get("forecast_direction") is not None
        and isinstance(
            prediction_result.get("backtesting"), dict
        )
    )

    if not prediction_available:
        missing_information.append(
            "Stock Prediction Analysis is unavailable or incomplete."
        )

    # -----------------------------------------------------
    # 5. EXTRACT AND VALIDATE AGENT CONFLICTS
    # -----------------------------------------------------

    conflicts = []
    conflict_analysis_available = False
    conflict_analysis_status = "unavailable"

    if isinstance(risk_result, dict):

        analyses = risk_result.get("analyses")

        if isinstance(analyses, dict):

            conflict_result = analyses.get("agent_conflicts")

            if isinstance(conflict_result, dict):

                conflict_analysis_status = (
                    conflict_result.get("analysis_status")
                    or "unknown"
                )

                if conflict_analysis_status == "completed":

                    conflict_list = conflict_result.get("conflicts")

                    if isinstance(conflict_list, list):

                        conflicts = [
                            item
                            for item in conflict_list
                            if isinstance(item, dict)
                        ]

                        conflict_analysis_available = True

    if not conflict_analysis_available:
        missing_information.append(
            "Agent conflict analysis is unavailable or incomplete; "
            "no conclusion about the absence of conflicts can be made."
        )

    # -----------------------------------------------------
    # 6. CHECK SPECIALIST AGENT AVAILABILITY
    # -----------------------------------------------------

    agent_display_names = {
        "technical": "Technical Analysis",
        "fundamental": "Fundamental Analysis",
        "news": "News Sentiment Analysis",
        "risk": "Risk Analysis",
    }

    for agent_name, display_name in agent_display_names.items():

        if statuses.get(agent_name) != "Completed":
            missing_information.append(
                f"{display_name} is unavailable or incomplete."
            )

    missing_information = list(
        dict.fromkeys(missing_information)
    )

    # -----------------------------------------------------
    # 7. SUPPORTING ANALYSIS STATUS
    # -----------------------------------------------------

    supporting_analysis_status = {
        "peer_comparison_available": peer_available,
        "prediction_available": prediction_available,
        "conflict_analysis_available": conflict_analysis_available,
        "conflict_analysis_status": conflict_analysis_status,
        "detected_conflict_count": len(conflicts),
    }

    # -----------------------------------------------------
    # 8. AGENT EXECUTION SUMMARY
    # -----------------------------------------------------

    total_agent_execution_duration_sec = round(
        sum(
            float(agent_durations_sec.get(agent, 0.0) or 0.0)
            for agent in SPECIALIST_AGENTS
        ),
        4
    )

    agent_execution = {
        "statuses": statuses,
        "errors": errors,
        "retry_counts": retry_counts,
        "agent_durations_sec": agent_durations_sec,
        "agent_attempt_durations_sec": (
            agent_attempt_durations_sec
        ),
        "total_agent_execution_duration_sec": (
            total_agent_execution_duration_sec
        ),
        "completed_agents": completed_agents,
        "failed_agents": failed_agents,
        "skipped_agents": skipped_agents,
        "pending_agents": pending_agents,
        "total_agents": len(SPECIALIST_AGENTS),
        "completed_count": len(completed_agents),
        "failed_count": len(failed_agents),
        "skipped_count": len(skipped_agents),
    }

    # -----------------------------------------------------
    # 9. EXPERIMENTAL ML VOLATILITY FORECAST
    # -----------------------------------------------------

    try:

        print(
            f"Starting Experimental ML Volatility Forecast "
            f"for {state.get('ticker')}."
        )

        historical_data = extract_historical_data(stock_data)

        volatility_forecast = predict_ml_volatility(
            historical_data
        )

        if not isinstance(volatility_forecast, dict):
            raise ValueError(
                "ML Volatility Forecast returned an invalid result."
            )

        print(
            "ML Volatility Forecast Status:",
            volatility_forecast.get("analysis_status")
        )

        print(
            "Predicted Annualized Volatility:",
            volatility_forecast.get(
                "predicted_annualized_volatility_percent",
                "Unavailable"
            )
        )

    except Exception as volatility_error:

        print(
            "Experimental ML Volatility Forecast unavailable:",
            volatility_error
        )

        volatility_forecast = {
            "analysis_status": "failed",
            "analysis_available": False,
            "forecast_type": "experimental_ml_regression",
            "model_name": "HistGradientBoosting",
            "forecast_horizon_trading_sessions": 20,
            "deployment_ready": False,
            "message": (
                "Experimental ML Volatility Forecast "
                "could not be completed."
            ),
            "details": str(volatility_error),
        }

    # -----------------------------------------------------
    # 10. ONE-YEAR DRAWDOWN AND PROFIT/LOSS ANALYSIS
    # -----------------------------------------------------

    try:

        print(
            f"Starting One-Year Drawdown and Profit/Loss "
            f"Analysis for {state.get('ticker')}."
        )

        drawdown_historical_data = extract_historical_data(
            stock_data
        )

        if not isinstance(drawdown_historical_data, list):
            raise ValueError(
                "Historical stock data is unavailable."
            )

        drawdown_prices = []
        drawdown_dates = []

        for item in drawdown_historical_data:

            if not isinstance(item, dict):
                continue

            close_price = item.get(
                "close",
                item.get("Close")
            )

            observation_date = item.get(
                "date",
                item.get("Date")
            )

            if close_price is None or observation_date is None:
                continue

            drawdown_prices.append(close_price)
            drawdown_dates.append(observation_date)

        if len(drawdown_prices) < 2:
            raise ValueError(
                "Insufficient dated closing prices for drawdown analysis."
            )

        drawdown_profit_loss_analysis = (
            analyze_one_year_profit_and_loss(
                closing_prices=drawdown_prices,
                dates=drawdown_dates,
            )
        )

        if not isinstance(drawdown_profit_loss_analysis, dict):
            raise ValueError(
                "Drawdown analysis returned an invalid result."
            )

        if drawdown_profit_loss_analysis.get("status") == "success":

            analysis_metrics = (
                drawdown_profit_loss_analysis.get("analysis", {})
            )

            print(
                "One-Year Maximum Drawdown:",
                analysis_metrics.get("maximum_drawdown"),
                "%"
            )

            print(
                "One-Year Maximum Profit Run-Up:",
                analysis_metrics.get("maximum_profit_runup"),
                "%"
            )

            print(
                "Maximum Single-Day Gain:",
                analysis_metrics.get("maximum_single_day_gain"),
                "%"
            )

            print(
                "Maximum Single-Day Loss:",
                analysis_metrics.get("maximum_single_day_loss"),
                "%"
            )

            print(
                "Drawdown Chart Observations:",
                drawdown_profit_loss_analysis.get(
                    "chart", {}
                ).get("number_of_observations", 0)
            )

        else:

            print(
                "Drawdown Analysis Status:",
                drawdown_profit_loss_analysis.get("status")
            )

    except Exception as drawdown_error:

        print(
            "Drawdown and Profit/Loss Analysis unavailable:",
            drawdown_error
        )

        drawdown_profit_loss_analysis = {
            "status": "failed",
            "message": (
                "One-Year Drawdown and Profit/Loss Analysis "
                "could not be completed."
            ),
            "details": str(drawdown_error),
            "analysis": None,
            "chart": {
                "status": "failed",
                "chart_data": [],
            },
        }

    # -----------------------------------------------------
    # 11. FINAL RESEARCH REPORT
    # -----------------------------------------------------

    final_report = {
        "company_name": state.get("company_name"),
        "ticker": state.get("ticker"),
        "market": state.get("market"),
        "analysis_period": state.get("analysis_period"),

        "stock_data": stock_data,

        "technical_analysis": (
            (state.get("technical_result") or {}).get("report")
            if isinstance(state.get("technical_result"), dict)
            else None
        ),

        "technical_analysis_data": state.get("technical_result"),
        "fundamental_analysis": state.get("fundamental_result"),
        "peer_comparison": peer_result,
        "news_sentiment_analysis": state.get("news_result"),
        "prediction_analysis": prediction_result,
        "risk_analysis": risk_result,

        "volatility_forecast": volatility_forecast,

        "drawdown_profit_loss_analysis": (
            drawdown_profit_loss_analysis
        ),

        "agent_execution": agent_execution,
        "supporting_analysis_status": supporting_analysis_status,
        "conflicts": conflicts,
        "missing_information": missing_information,
        "error_message": state.get("error_message"),
    }

    # -----------------------------------------------------
    # 12. DETERMINE OVERALL STATUS
    # -----------------------------------------------------

    if state.get("error_message"):

        overall_status = "Failed"

    elif (
        failed_agents
        or skipped_agents
        or pending_agents
        or not peer_available
        or not prediction_available
    ):

        overall_status = "Completed with warnings"

    elif len(completed_agents) == len(SPECIALIST_AGENTS):

        overall_status = "Completed"

    else:

        overall_status = "Completed with warnings"

    # -----------------------------------------------------
    # 13. RETURN FINAL STATE
    # -----------------------------------------------------

    return {
        "final_report": final_report,
        "completed_agents": completed_agents,
        "failed_agents": failed_agents,
        "missing_information": missing_information,
        "conflicts": conflicts,
        "overall_status": overall_status,
    }


# =====================================================
# 14. BUILD SUPERVISOR GRAPH
# =====================================================

def build_supervisor_graph():

    workflow = StateGraph(AgentExecutionState)

    workflow.add_node(
        "prepare_research",
        timed_node("prepare_research", prepare_research),
    )

    workflow.add_node(
        "technical",
        timed_node("technical", technical_node),
    )

    workflow.add_node(
        "fundamental",
        timed_node("fundamental", fundamental_node),
    )

    workflow.add_node(
        "news",
        timed_node("news", news_node),
    )

    workflow.add_node(
        "peer_comparison",
        timed_node("peer_comparison", peer_comparison_node),
    )

    workflow.add_node(
        "prediction",
        timed_node("prediction", prediction_node),
    )

    workflow.add_node(
        "prepare_risk",
        timed_node("prepare_risk", prepare_risk),
    )

    workflow.add_node(
        "risk",
        timed_node("risk", risk_node),
    )

    workflow.add_node(
        "finalize",
        timed_node("finalize", finalize_research),
    )

    # -------------------------------------------------
    # GRAPH CONNECTIONS — UNCHANGED
    # -------------------------------------------------

    workflow.add_edge(
        START,
        "prepare_research",
    )

    workflow.add_conditional_edges(
        "prepare_research",
        route_after_preparation,
        {
            "technical": "technical",
            "fundamental": "fundamental",
            "news": "news",
            "finalize": "finalize",
        },
    )

    workflow.add_edge(
        ["technical", "fundamental", "news"],
        "peer_comparison",
    )

    workflow.add_edge(
        ["technical", "fundamental", "news"],
        "prediction",
    )

    workflow.add_edge(
        ["peer_comparison", "prediction"],
        "prepare_risk",
    )

    workflow.add_edge(
        "prepare_risk",
        "risk",
    )

    workflow.add_edge(
        "risk",
        "finalize",
    )

    return workflow.compile()


# =====================================================
# 15. PUBLIC SUPERVISOR EXECUTION
# =====================================================

def run_supervisor(
    research_request: dict[str, Any],
) -> dict[str, Any]:

    if not isinstance(research_request, dict):
        raise ValueError(
            "Research request must be a dictionary."
        )

    required_fields = [
        "research_id",
        "user_id",
        "company_name",
        "ticker",
        "market",
        "analysis_period",
    ]

    for field in required_fields:

        if research_request.get(field) is None:
            raise ValueError(
                f"Missing required Supervisor field: {field}"
            )

    initial_state = {
        **research_request,

        "execution_mode": "supervisor",

        "agent_statuses": {},
        "agent_errors": {},
        "retry_counts": {},

        "agent_durations_sec": {},
        "agent_attempt_durations_sec": {},

        "workflow_timings": {},

        "completed_agents": [],
        "failed_agents": [],
        "conflicts": [],
        "missing_information": [],
    }

    try:

        graph = build_supervisor_graph()

        start_time = perf_counter()

        result = graph.invoke(initial_state)

        total_elapsed_sec = round(
            perf_counter() - start_time,
            4,
        )

        workflow_timing = {
            "total_elapsed_sec": total_elapsed_sec,

            "stage_durations_sec": (
                result.get("workflow_timings") or {}
            ),

            "timing_note": (
                "Parallel workflow stages overlap. "
                "Their durations should not be added together."
            ),
        }

        result["workflow_timing"] = workflow_timing

        if isinstance(result.get("final_report"), dict):

            result["final_report"]["workflow_timing"] = (
                workflow_timing
            )

        return result

    except Exception as error:

        return {
            "overall_status": "Failed",
            "final_report": None,
            "error_message": str(error),
            "agent_statuses": (
                initial_state["agent_statuses"]
            ),
            "agent_errors": (
                initial_state["agent_errors"]
            ),
            "retry_counts": (
                initial_state["retry_counts"]
            ),
        }
