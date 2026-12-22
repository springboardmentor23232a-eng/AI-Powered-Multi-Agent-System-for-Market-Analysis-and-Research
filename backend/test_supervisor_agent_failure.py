
import agents.supervisor as supervisor

from database import SessionLocal
from models import (
    User,
    ResearchTask,
    AgentTask,
    AgentTaskAttempt,
)


USER_ID = 3

db = SessionLocal()
research_id = None

# Preserve original functions so they can be restored.
original_functions = {
    "collect_stock_data": supervisor.collect_stock_data,
    "extract_historical_data": supervisor.extract_historical_data,
    "extract_closing_prices": supervisor.extract_closing_prices,
    "extract_company_sector": supervisor.extract_company_sector,
    "compare_with_peers": supervisor.compare_with_peers,
    "generate_stock_prediction": supervisor.generate_stock_prediction,
    "run_technical_agent": supervisor.run_technical_agent,
    "run_fundamental_agent": supervisor.run_fundamental_agent,
    "run_news_agent": supervisor.run_news_agent,
    "run_risk_agent": supervisor.run_risk_agent,
}


# -------------------------------------------------
# CONTROLLED TEST DATA AND AGENT FUNCTIONS
# -------------------------------------------------

def fake_collect_stock_data(ticker, market, period):

    return {
        "ticker": ticker,
        "company_name": "Supervisor Failure Test",
        "period": period,
        "history": [{"close": 100}],
    }


def fake_technical_agent(state):

    raise RuntimeError(
        "Simulated Technical Agent failure."
    )


def fake_fundamental_agent(state):

    return {
        "fundamental_result": {
            "summary": "Mock fundamental analysis completed."
        }
    }


def fake_news_agent(state):

    return {
        "news_result": {
            "summary": "Mock news analysis completed."
        }
    }


def fake_risk_agent(state):

    return {
        "risk_result": {
            "summary": "Mock risk analysis completed."
        }
    }


def fake_peer_comparison(ticker):

    return {
        "peer_comparison_available": True,
        "company": {"ticker": ticker},
        "peers": [{"ticker": "MOCKPEER"}],
    }


def fake_prediction(stock_data):

    return {
        "analysis_available": True,
        "predicted_price": 101.0,
        "predicted_return_percentage": 1.0,
        "forecast_direction": "Up",
        "selected_model": "MockModel",
        "backtesting": {
            "status": "Completed"
        },
    }


try:

    print("\n========== SUPERVISOR FAILURE INTEGRATION TEST ==========\n")

    # 1. Verify test user.

    user = db.query(User).filter(
        User.id == USER_ID
    ).first()

    if user is None:
        raise RuntimeError("Test user does not exist.")

    # 2. Create temporary research.

    research = ResearchTask(
        user_id=USER_ID,
        company_name="Supervisor Failure Test",
        ticker="TEST",
        market="NSI",
        analysis_period="1mo",
        status="Pending",
    )

    db.add(research)
    db.commit()
    db.refresh(research)

    research_id = research.research_id

    print("Temporary Research ID:", research_id)

    # 3. Replace external services and agents
    # with controlled test functions.

    supervisor.collect_stock_data = fake_collect_stock_data

    supervisor.extract_historical_data = (
        lambda stock_data: [{"close": 100}]
    )

    supervisor.extract_closing_prices = (
        lambda stock_data: [100.0]
    )

    supervisor.extract_company_sector = (
        lambda *args: "Technology"
    )

    supervisor.compare_with_peers = fake_peer_comparison

    supervisor.generate_stock_prediction = fake_prediction

    supervisor.run_technical_agent = fake_technical_agent

    supervisor.run_fundamental_agent = fake_fundamental_agent

    supervisor.run_news_agent = fake_news_agent

    supervisor.run_risk_agent = fake_risk_agent

    # 4. Execute the real Supervisor graph.

    print("\nStarting Supervisor workflow...\n")

    result = supervisor.run_supervisor({

        "research_id": research_id,

        "user_id": USER_ID,

        "company_name": "Supervisor Failure Test",

        "ticker": "TEST",

        "market": "NSI",

        "analysis_period": "1mo",

    })

    print("Supervisor execution finished.")

    # 5. Extract final report.

    final_report = result.get("final_report")

    if not isinstance(final_report, dict):
        raise RuntimeError(
            "Supervisor did not produce a valid final report. "
            f"Result: {result}"
        )

    execution = final_report.get("agent_execution", {})

    statuses = execution.get("statuses", {})
    errors = execution.get("errors", {})
    retry_counts = execution.get("retry_counts", {})

    print("\n========== SUPERVISOR RESULTS ==========")

    print("Overall status:", result.get("overall_status"))

    print("Agent statuses:", statuses)

    print("Failed agents:", execution.get("failed_agents"))

    print("Completed agents:", execution.get("completed_agents"))

    print("Agent errors:", errors)

    print("Retry counts:", retry_counts)

    print(
        "Peer comparison available:",
        final_report["supporting_analysis_status"][
            "peer_comparison_available"
        ],
    )

    print(
        "Prediction available:",
        final_report["supporting_analysis_status"][
            "prediction_available"
        ],
    )

    # 6. Inspect persisted database records.

    db.expire_all()

    agent_tasks = db.query(AgentTask).filter(
        AgentTask.research_id == research_id
    ).all()

    task_by_name = {
        task.agent_name: task
        for task in agent_tasks
    }

    print("\n========== DATABASE VERIFICATION ==========")

    for name in [
        "technical",
        "fundamental",
        "news",
        "risk",
    ]:

        task = task_by_name.get(name)

        if task is None:
            print(name, "AgentTask missing.")
            continue

        attempts = db.query(AgentTaskAttempt).filter(
            AgentTaskAttempt.agent_task_id
            == task.agent_task_id
        ).order_by(
            AgentTaskAttempt.attempt_number
        ).all()

        print(
            name,
            "| Status:", task.status,
            "| Retries:", task.retry_count,
            "| Attempts:", len(attempts),
            "| Attempt statuses:",
            [attempt.status for attempt in attempts],
        )

    # 7. Automated checks.

    technical_task = task_by_name.get("technical")
    fundamental_task = task_by_name.get("fundamental")
    news_task = task_by_name.get("news")
    risk_task = task_by_name.get("risk")

    technical_attempts = []

    if technical_task:

        technical_attempts = db.query(
            AgentTaskAttempt
        ).filter(
            AgentTaskAttempt.agent_task_id
            == technical_task.agent_task_id
        ).order_by(
            AgentTaskAttempt.attempt_number
        ).all()

    checks = {

        "Final report exists":
            isinstance(final_report, dict),

        "Technical agent marked Failed":
            statuses.get("technical") == "Failed",

        "Fundamental agent marked Completed":
            statuses.get("fundamental") == "Completed",

        "News agent marked Completed":
            statuses.get("news") == "Completed",

        "Risk agent marked Completed":
            statuses.get("risk") == "Completed",

        "Technical agent listed as failed":
            "technical" in execution.get("failed_agents", []),

        "Other three agents listed as completed":
            all(
                name in execution.get("completed_agents", [])
                for name in ["fundamental", "news", "risk"]
            ),

        "Technical error preserved":
            bool(errors.get("technical")),

        "Technical retry count equals 2":
            retry_counts.get("technical") == 2,

        "Overall status is Completed with warnings":
            result.get("overall_status") == "Completed with warnings",

        "Technical task persisted as Failed":
            technical_task is not None
            and technical_task.status == "Failed",

        "Technical has three failed attempts":
            len(technical_attempts) == 3
            and all(
                attempt.status == "Failed"
                for attempt in technical_attempts
            ),

        "Fundamental task persisted as Completed":
            fundamental_task is not None
            and fundamental_task.status == "Completed",

        "News task persisted as Completed":
            news_task is not None
            and news_task.status == "Completed",

        "Risk task persisted as Completed":
            risk_task is not None
            and risk_task.status == "Completed",

        "Peer comparison remains available":
            final_report["supporting_analysis_status"][
                "peer_comparison_available"
            ] is True,

        "Prediction remains available":
            final_report["supporting_analysis_status"][
                "prediction_available"
            ] is True,

    }

    print("\n========== TEST RESULTS ==========")

    for description, passed in checks.items():

        print(
            f"{description}: "
            f"{'PASS' if passed else 'FAIL'}"
        )

    if all(checks.values()):
        print("\nRESULT: PASS")
    else:
        print("\nRESULT: FAIL")

finally:

    # Restore original functions.

    for name, original in original_functions.items():
        setattr(supervisor, name, original)

    # Delete only this temporary research record.

    if research_id is not None:

        db.rollback()

        temporary_research = db.query(
            ResearchTask
        ).filter(
            ResearchTask.research_id == research_id
        ).first()

        if temporary_research is not None:

            db.delete(temporary_research)
            db.commit()

        print("\nTemporary research cleaned up.")

    db.close()
