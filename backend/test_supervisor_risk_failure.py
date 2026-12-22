
import threading
from unittest.mock import patch

from database import SessionLocal
from models import ResearchTask, AgentTask, AgentTaskAttempt
from agents.supervisor import run_supervisor


# =====================================================
# CONFIGURATION
# =====================================================

USER_ID = 3
TEST_COMPANY = "Supervisor Risk Failure Test"

RISK_ERROR = "Simulated permanent Risk Agent failure."

execution_counts = {
    "technical": 0,
    "fundamental": 0,
    "news": 0,
    "risk": 0,
}

counter_lock = threading.Lock()


# =====================================================
# SIMULATED SPECIALIST AGENTS
# =====================================================

def fake_technical_agent(state):

    with counter_lock:
        execution_counts["technical"] += 1

    return {
        "agent": "technical",
        "analysis": "Technical analysis completed.",
    }


def fake_fundamental_agent(state):

    with counter_lock:
        execution_counts["fundamental"] += 1

    return {
        "agent": "fundamental",
        "analysis": "Fundamental analysis completed.",
    }


def fake_news_agent(state):

    with counter_lock:
        execution_counts["news"] += 1

    return {
        "agent": "news",
        "analysis": "News analysis completed.",
    }


def fake_risk_agent(state):

    with counter_lock:
        execution_counts["risk"] += 1

    raise RuntimeError(RISK_ERROR)


# =====================================================
# TEMPORARY RESEARCH CREATION
# =====================================================

def create_test_research(db):

    research = ResearchTask(
        user_id=USER_ID,
        company_name=TEST_COMPANY,
        ticker="TEST",
        market="USA",
        analysis_period="1mo",
        status="Processing",
    )

    db.add(research)
    db.commit()
    db.refresh(research)

    return research.research_id


# =====================================================
# MAIN TEST
# =====================================================

def main():

    research_id = None
    db = SessionLocal()

    try:

        research_id = create_test_research(db)

        print("\n========== SUPERVISOR RISK FAILURE TEST ==========\n")
        print("Temporary Research ID:", research_id)

        research_request = {
            "research_id": research_id,
            "user_id": USER_ID,
            "company_name": TEST_COMPANY,
            "ticker": "TEST",
            "market": "USA",
            "analysis_period": "1mo",
        }

        # -------------------------------------------------
        # MOCK STOCK DATA
        # -------------------------------------------------

        fake_stock_data = {
            "ticker": "TEST",
            "historical_data": [],
        }

        def fake_collect_stock_data(*args, **kwargs):
            return fake_stock_data

        def fake_extract_historical_data(*args, **kwargs):
            return [
                {"Close": 100.0},
                {"Close": 101.0},
                {"Close": 102.0},
            ]

        def fake_extract_closing_prices(*args, **kwargs):
            return [100.0, 101.0, 102.0]

        def fake_extract_company_sector(*args, **kwargs):
            return "Technology"

        # -------------------------------------------------
        # EXECUTE ACTUAL SUPERVISOR
        # -------------------------------------------------

        print("\nStarting Supervisor workflow...\n")

        with (
            patch(
                "agents.supervisor.collect_stock_data",
                side_effect=fake_collect_stock_data,
            ),
            patch(
                "agents.supervisor.extract_historical_data",
                side_effect=fake_extract_historical_data,
            ),
            patch(
                "agents.supervisor.extract_closing_prices",
                side_effect=fake_extract_closing_prices,
            ),
            patch(
                "agents.supervisor.extract_company_sector",
                side_effect=fake_extract_company_sector,
            ),
            patch(
                "agents.supervisor.compare_with_peers",
                return_value={},
            ),
            patch(
                "agents.supervisor.generate_stock_prediction",
                return_value={},
            ),
            patch(
                "agents.supervisor.run_technical_agent",
                side_effect=fake_technical_agent,
            ),
            patch(
                "agents.supervisor.run_fundamental_agent",
                side_effect=fake_fundamental_agent,
            ),
            patch(
                "agents.supervisor.run_news_agent",
                side_effect=fake_news_agent,
            ),
            patch(
                "agents.supervisor.run_risk_agent",
                side_effect=fake_risk_agent,
            ),
        ):

            result = run_supervisor(research_request)

        print("Supervisor execution finished.")

        # -------------------------------------------------
        # EXTRACT RESULTS
        # -------------------------------------------------

        final_report = result.get("final_report") or {}

        agent_execution = final_report.get(
            "agent_execution", {}
        )

        statuses = result.get(
            "agent_statuses",
            agent_execution.get("statuses", {}),
        )

        errors = result.get(
            "agent_errors",
            agent_execution.get("errors", {}),
        )

        retry_counts = result.get(
            "retry_counts",
            agent_execution.get("retry_counts", {}),
        )

        completed_agents = result.get(
            "completed_agents",
            agent_execution.get("completed_agents", []),
        )

        failed_agents = result.get(
            "failed_agents",
            agent_execution.get("failed_agents", []),
        )

        pending_agents = agent_execution.get(
            "pending_agents", []
        )

        overall_status = result.get("overall_status")

        # -------------------------------------------------
        # DISPLAY RESULTS
        # -------------------------------------------------

        print("\n========== SUPERVISOR RESULTS ==========")

        print("Overall status:", overall_status)
        print("Agent statuses:", statuses)
        print("Completed agents:", completed_agents)
        print("Failed agents:", failed_agents)
        print("Pending agents:", pending_agents)
        print("Agent errors:", errors)
        print("Retry counts:", retry_counts)

        print("\nAgent execution counts:")

        for agent, count in execution_counts.items():
            print(f"{agent}: {count}")

        # -------------------------------------------------
        # DATABASE VERIFICATION
        # -------------------------------------------------

        agent_tasks = (
            db.query(AgentTask)
            .filter(
                AgentTask.research_id == research_id
            )
            .all()
        )

        task_details = {}

        print("\n========== DATABASE VERIFICATION ==========")

        for task in agent_tasks:

            attempts = (
                db.query(AgentTaskAttempt)
                .filter(
                    AgentTaskAttempt.agent_task_id
                    == task.agent_task_id
                )
                .order_by(
                    AgentTaskAttempt.attempt_number
                )
                .all()
            )

            attempt_statuses = [
                attempt.status for attempt in attempts
            ]

            task_details[task.agent_name] = {
                "status": task.status,
                "retry_count": task.retry_count,
                "attempts": len(attempts),
                "attempt_statuses": attempt_statuses,
            }

            print(
                f"{task.agent_name} | "
                f"Status: {task.status} | "
                f"Retries: {task.retry_count} | "
                f"Attempts: {len(attempts)} | "
                f"Attempt statuses: {attempt_statuses}"
            )

        # -------------------------------------------------
        # ASSERTIONS
        # -------------------------------------------------

        expected_completed = {
            "technical",
            "fundamental",
            "news",
        }

        checks = {}

        checks["Final report exists"] = (
            isinstance(final_report, dict)
            and bool(final_report)
        )

        checks["Technical agent completed"] = (
            statuses.get("technical") == "Completed"
        )

        checks["Fundamental agent completed"] = (
            statuses.get("fundamental") == "Completed"
        )

        checks["News agent completed"] = (
            statuses.get("news") == "Completed"
        )

        checks["Risk agent marked Failed"] = (
            statuses.get("risk") == "Failed"
        )

        checks["Three upstream agents listed as completed"] = (
            expected_completed.issubset(
                set(completed_agents)
            )
        )

        checks["Risk listed as failed"] = (
            "risk" in failed_agents
        )

        checks["No agents remain pending"] = (
            pending_agents == []
        )

        checks["Risk error preserved"] = (
            RISK_ERROR in str(errors.get("risk", ""))
        )

        checks["Risk retry count equals 2"] = (
            retry_counts.get("risk") == 2
        )

        checks["Technical executed exactly once"] = (
            execution_counts["technical"] == 1
        )

        checks["Fundamental executed exactly once"] = (
            execution_counts["fundamental"] == 1
        )

        checks["News executed exactly once"] = (
            execution_counts["news"] == 1
        )

        checks["Risk executed exactly 3 times"] = (
            execution_counts["risk"] == 3
        )

        checks["Overall status is Completed with warnings"] = (
            overall_status == "Completed with warnings"
        )

        checks["All four AgentTask records exist"] = (
            {task.agent_name for task in agent_tasks}
            == {
                "technical",
                "fundamental",
                "news",
                "risk",
            }
        )

        checks["Risk database task is Failed"] = (
            task_details.get("risk", {}).get("status")
            == "Failed"
        )

        checks["Risk has three failed attempts"] = (
            task_details.get("risk", {}).get("attempts") == 3
            and task_details.get(
                "risk", {}
            ).get("attempt_statuses")
            == ["Failed", "Failed", "Failed"]
        )

        checks["Technical database task is Completed"] = (
            task_details.get("technical", {}).get("status")
            == "Completed"
        )

        checks["Fundamental database task is Completed"] = (
            task_details.get("fundamental", {}).get("status")
            == "Completed"
        )

        checks["News database task is Completed"] = (
            task_details.get("news", {}).get("status")
            == "Completed"
        )

        # -------------------------------------------------
        # DISPLAY TEST RESULTS
        # -------------------------------------------------

        print("\n========== TEST RESULTS ==========\n")

        for description, passed in checks.items():

            print(
                f"{description}: "
                f"{'PASS' if passed else 'FAIL'}"
            )

        all_passed = all(checks.values())

        print("\nRESULT:", "PASS" if all_passed else "FAIL")

        if not all_passed:

            raise AssertionError(
                "One or more Supervisor Risk failure "
                "checks failed."
            )

    finally:

        # -------------------------------------------------
        # CLEANUP
        # -------------------------------------------------

        if research_id is not None:

            research = db.get(
                ResearchTask,
                research_id,
            )

            if research is not None:

                db.delete(research)
                db.commit()

                print("\nTemporary research cleaned up.")

        db.close()


if __name__ == "__main__":
    main()
