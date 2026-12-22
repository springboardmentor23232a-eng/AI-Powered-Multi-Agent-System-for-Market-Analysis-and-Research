
import threading
from unittest.mock import patch

from database import SessionLocal
from models import ResearchTask, AgentTask, AgentTaskAttempt
from agents.supervisor import run_supervisor


# =====================================================
# CONFIGURATION
# =====================================================

USER_ID = 3
TEST_COMPANY = "Supervisor Multiple Failure Test"

SIMULATED_TECHNICAL_ERROR = (
    "Simulated permanent Technical Agent failure."
)

SIMULATED_FUNDAMENTAL_ERROR = (
    "Simulated temporary Fundamental Agent failure."
)

MAX_ATTEMPTS = {
    "technical": 3,
    "fundamental": 2,
    "news": 1,
    "risk": 1,
}

execution_counts = {
    "technical": 0,
    "fundamental": 0,
    "news": 0,
    "risk": 0,
}

counter_lock = threading.Lock()


# =====================================================
# AGENT SIMULATIONS
# =====================================================

def fake_technical_agent(state):

    with counter_lock:
        execution_counts["technical"] += 1

    raise RuntimeError(SIMULATED_TECHNICAL_ERROR)


def fake_fundamental_agent(state):

    with counter_lock:
        execution_counts["fundamental"] += 1

        current_attempt = execution_counts["fundamental"]

    if current_attempt == 1:
        raise RuntimeError(SIMULATED_FUNDAMENTAL_ERROR)

    return {
        "agent": "fundamental",
        "analysis": "Simulated Fundamental analysis completed.",
    }


def fake_news_agent(state):

    with counter_lock:
        execution_counts["news"] += 1

    return {
        "agent": "news",
        "analysis": "Simulated News analysis completed.",
    }


def fake_risk_agent(state):

    with counter_lock:
        execution_counts["risk"] += 1

    return {
        "agent": "risk",
        "analysis": "Simulated Risk analysis completed.",
    }


# =====================================================
# CREATE TEMPORARY RESEARCH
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

        print("\n========== SUPERVISOR MULTIPLE FAILURE TEST ==========\n")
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
        # MOCK STOCK DATA AND SUPPORTING ANALYSES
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

        print("\nStarting Supervisor workflow...\n")

        # -------------------------------------------------
        # RUN ACTUAL SUPERVISOR WITH CONTROLLED AGENT RESULTS
        # -------------------------------------------------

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
        print(
            "Preparation error:",
            result.get("error_message")
        )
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

        print("\n========== DATABASE VERIFICATION ==========")

        task_details = {}

        for task in agent_tasks:

            attempts = (
                db.query(AgentTaskAttempt)
                .filter(
                    AgentTaskAttempt.agent_task_id == task.agent_task_id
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

        checks = {}

        checks["Final report exists"] = (
            isinstance(final_report, dict)
            and bool(final_report)
        )

        checks["Technical agent marked Failed"] = (
            statuses.get("technical") == "Failed"
        )

        checks["Fundamental agent marked Completed"] = (
            statuses.get("fundamental") == "Completed"
        )

        checks["News agent marked Completed"] = (
            statuses.get("news") == "Completed"
        )

        checks["Risk agent marked Completed"] = (
            statuses.get("risk") == "Completed"
        )

        checks["Technical listed as failed"] = (
            "technical" in failed_agents
        )

        checks["Other three agents listed as completed"] = (
            {"fundamental", "news", "risk"}
            .issubset(set(completed_agents))
        )

        checks["No agents remain pending"] = (
            pending_agents == []
        )

        checks["Technical error preserved"] = (
            SIMULATED_TECHNICAL_ERROR
            in str(errors.get("technical", ""))
        )

        checks["Fundamental retry error cleared"] = (
            "fundamental" not in errors
        )

        checks["Technical retry count equals 2"] = (
            retry_counts.get("technical") == 2
        )

        checks["Fundamental retry count equals 1"] = (
            retry_counts.get("fundamental") == 1
        )

        checks["Technical executed exactly 3 times"] = (
            execution_counts["technical"] == 3
        )

        checks["Fundamental executed exactly 2 times"] = (
            execution_counts["fundamental"] == 2
        )

        checks["News executed exactly once"] = (
            execution_counts["news"] == 1
        )

        checks["Risk executed exactly once"] = (
            execution_counts["risk"] == 1
        )

        checks["Overall status is Completed with warnings"] = (
            overall_status == "Completed with warnings"
        )

        checks["Technical database task is Failed"] = (
            task_details.get("technical", {}).get("status")
            == "Failed"
        )

        checks["Technical has three failed attempts"] = (
            task_details.get("technical", {}).get("attempts") == 3
            and task_details.get(
                "technical", {}
            ).get("attempt_statuses")
            == ["Failed", "Failed", "Failed"]
        )

        checks["Fundamental database task is Completed"] = (
            task_details.get("fundamental", {}).get("status")
            == "Completed"
        )

        checks["Fundamental has Failed then Completed attempts"] = (
            task_details.get(
                "fundamental", {}
            ).get("attempt_statuses")
            == ["Failed", "Completed"]
        )

        checks["News database task is Completed"] = (
            task_details.get("news", {}).get("status")
            == "Completed"
        )

        checks["Risk database task is Completed"] = (
            task_details.get("risk", {}).get("status")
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
                "One or more Supervisor multiple failure "
                "checks failed."
            )

    finally:

        # -------------------------------------------------
        # CLEANUP BY EXACT RESEARCH ID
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
