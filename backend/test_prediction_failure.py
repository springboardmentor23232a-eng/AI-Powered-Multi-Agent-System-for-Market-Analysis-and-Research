
from datetime import datetime, timezone

import agents.supervisor as supervisor_module

from database import SessionLocal
from models import ResearchTask, AgentTask, AgentTaskAttempt


# Simulate prediction service failure
def fail_prediction(stock_data):
    raise RuntimeError(
        "TEST FAILURE: Simulated prediction service failure."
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

original_prediction = supervisor_module.generate_stock_prediction

try:
    # Temporarily replace prediction service
    supervisor_module.generate_stock_prediction = fail_prediction

    print("\nStarting prediction failure test...")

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

    print("\nSupporting analysis:")
    print(report.get("supporting_analysis_status"))

    print("\nPrediction result:")
    print(report.get("prediction_analysis"))

    risk = report.get("risk_analysis") or {}

    print("\nRisk analysis available:")
    print(risk.get("risk_analysis_available"))

    print("\nMissing information:")
    print(report.get("missing_information"))

finally:
    # Restore original prediction service
    supervisor_module.generate_stock_prediction = original_prediction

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
        print("\nWARNING: Cleanup failed. Check the database.")

    finally:
        cleanup_db.close()
