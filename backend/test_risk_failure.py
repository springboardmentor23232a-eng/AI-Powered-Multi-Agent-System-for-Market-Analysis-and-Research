
from datetime import datetime, timezone

import agents.supervisor as supervisor_module

from database import SessionLocal
from models import ResearchTask, AgentTask, AgentTaskAttempt


# Simulate Risk Agent failure
def fail_risk_agent(state):
    raise RuntimeError(
        "TEST FAILURE: Simulated Risk Agent failure."
    )


# Create temporary research task
db = SessionLocal()
research_id = None

try:
    research = ResearchTask(
        user_id=3,
        company_name="Infosys Limited",
        ticker="INFY",
        market="NYQ",
        analysis_period="1y",
        status="Pending",
        research_date=datetime.now(timezone.utc),
    )

    db.add(research)
    db.commit()
    db.refresh(research)

    research_id = research.research_id

    print("Temporary Research ID:", research_id)

finally:
    db.close()


# Save original Risk Agent function
original_risk_agent = supervisor_module.run_risk_agent


try:
    # Temporarily replace Risk Agent function
    supervisor_module.run_risk_agent = fail_risk_agent

    print("\nStarting Risk Agent failure test...")

    result = supervisor_module.run_supervisor({
        "research_id": research_id,
        "user_id": 3,
        "company_name": "Infosys Limited",
        "ticker": "INFY",
        "market": "NYQ",
        "analysis_period": "1y",
    })

    report = result.get("final_report") or {}
    execution = report.get("agent_execution", {})

    print("\n========== SUPERVISOR RESULT ==========")

    print("Overall status:", result.get("overall_status"))

    print("\nAgent statuses:")
    print(execution.get("statuses"))

    print("\nCompleted agents:")
    print(execution.get("completed_agents"))

    print("\nFailed agents:")
    print(execution.get("failed_agents"))

    print("\nAgent errors:")
    print(execution.get("errors"))

    print("\nRetry counts:")
    print(execution.get("retry_counts"))

    print("\nSupporting analysis:")
    print(report.get("supporting_analysis_status"))

    print("\nPrediction result:")

    prediction = report.get("prediction_analysis") or {}

    print({
        "analysis_available": prediction.get("analysis_available"),
        "predicted_price": prediction.get("predicted_price"),
        "forecast_direction": prediction.get("forecast_direction"),
    })

    print("\nPeer Comparison result:")

    peer_comparison = report.get("peer_comparison") or {}

    print({
        "peer_comparison_available":
            peer_comparison.get("peer_comparison_available"),
        "peer_count": len(peer_comparison.get("peers", [])),
    })

    risk = report.get("risk_analysis") or {}

    print("\nRisk analysis result:")
    print(risk)

    print("\nMissing information:")
    print(report.get("missing_information"))


finally:
    # Restore original Risk Agent function
    supervisor_module.run_risk_agent = original_risk_agent

    # Inspect persisted agent records
    check_db = SessionLocal()

    try:
        tasks = check_db.query(AgentTask).filter(
            AgentTask.research_id == research_id
        ).all()

        print("\n========== AGENT TASK RECORDS ==========")

        for task in tasks:

            print(
                task.agent_name,
                "| Status:", task.status,
                "| Retries:", task.retry_count
            )

            attempts = check_db.query(
                AgentTaskAttempt
            ).filter(
                AgentTaskAttempt.agent_task_id
                == task.agent_task_id
            ).all()

            print("   Recorded attempts:", len(attempts))

            for attempt in attempts:
                print(
                    "   Attempt:", attempt.attempt_number,
                    "| Status:", attempt.status,
                    "| Error:", attempt.error
                )

    finally:
        check_db.close()

    # Clean up temporary test records
    cleanup_db = SessionLocal()

    try:
        tasks = cleanup_db.query(AgentTask).filter(
            AgentTask.research_id == research_id
        ).all()

        for task in tasks:

            cleanup_db.query(AgentTaskAttempt).filter(
                AgentTaskAttempt.agent_task_id
                == task.agent_task_id
            ).delete(synchronize_session=False)

            cleanup_db.delete(task)

        research = cleanup_db.query(ResearchTask).filter(
            ResearchTask.research_id == research_id
        ).first()

        if research:
            cleanup_db.delete(research)

        cleanup_db.commit()

        print("\nTemporary test records cleaned up.")

    except Exception:
        cleanup_db.rollback()

        print(
            "\nWARNING: Cleanup failed. "
            "Check the database."
        )

    finally:
        cleanup_db.close()
