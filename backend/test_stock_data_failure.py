
from datetime import datetime, timezone

import agents.supervisor as supervisor_module

from database import SessionLocal
from models import ResearchTask, AgentTask, AgentTaskAttempt


# Simulate stock data collection failure
def fail_stock_data(*args, **kwargs):
    raise RuntimeError(
        "TEST FAILURE: Simulated stock data collection failure."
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


# Save original stock data collection function
original_stock_data = supervisor_module.collect_stock_data


try:
    # Temporarily replace stock data collection
    supervisor_module.collect_stock_data = fail_stock_data

    print("\nStarting Stock Data Preparation failure test...")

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

    print("\nSkipped agents:")
    print(execution.get("skipped_agents"))

    print("\nError message:")
    print(report.get("error_message"))

    print("\nMissing information:")
    print(report.get("missing_information"))

    # Inspect persisted research status
    check_db = SessionLocal()

    try:
        saved_research = check_db.query(
            ResearchTask
        ).filter(
            ResearchTask.research_id == research_id
        ).first()

        print("\nPersisted Research Status:")
        print(
            saved_research.status
            if saved_research else "Research not found"
        )

        tasks = check_db.query(AgentTask).filter(
            AgentTask.research_id == research_id
        ).all()

        print("\nAgent Task Records:")
        print("Total records:", len(tasks))

        for task in tasks:
            print(
                task.agent_name,
                "| Status:", task.status,
                "| Retries:", task.retry_count
            )

    finally:
        check_db.close()


finally:
    # Restore original stock data collection function
    supervisor_module.collect_stock_data = original_stock_data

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
