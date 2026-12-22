
from unittest.mock import patch

from database import SessionLocal
from models import ResearchTask, AgentTask
from agents.supervisor import run_supervisor


# =====================================================
# TEST CONFIGURATION
# =====================================================

USER_ID = 3

TEST_COMPANY = "Supervisor Preparation Failure Test"

SIMULATED_ERROR = (
    "Simulated stock data collection failure."
)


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

        print("\n========== SUPERVISOR PREPARATION FAILURE TEST ==========\n")
        print("Temporary Research ID:", research_id)

        research_request = {
            "research_id": research_id,
            "user_id": USER_ID,
            "company_name": TEST_COMPANY,
            "ticker": "TEST",
            "market": "USA",
            "analysis_period": "1mo",
        }

        print("\nStarting Supervisor workflow...\n")

        # Simulate failure during stock data collection.
        with patch(
            "agents.supervisor.collect_stock_data",
            side_effect=RuntimeError(SIMULATED_ERROR),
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

        skipped_agents = agent_execution.get(
            "skipped_agents", []
        )

        failed_agents = result.get(
            "failed_agents",
            agent_execution.get("failed_agents", []),
        )

        pending_agents = agent_execution.get(
            "pending_agents", []
        )

        overall_status = result.get("overall_status")

        error_message = (
            result.get("error_message")
            or final_report.get("error_message")
            or ""
        )

        # -------------------------------------------------
        # DISPLAY RESULTS
        # -------------------------------------------------

        print("\n========== SUPERVISOR RESULTS ==========")

        print("Overall status:", overall_status)
        print("Agent statuses:", statuses)
        print("Agent errors:", errors)
        print("Retry counts:", retry_counts)
        print("Skipped agents:", skipped_agents)
        print("Failed agents:", failed_agents)
        print("Pending agents:", pending_agents)
        print("Error message:", error_message)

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
        print("AgentTask records created:", len(agent_tasks))

        # -------------------------------------------------
        # ASSERTIONS
        # -------------------------------------------------

        expected_agents = {
            "technical",
            "fundamental",
            "news",
            "risk",
        }

        checks = {}

        checks["Final report exists"] = (
            isinstance(final_report, dict)
            and bool(final_report)
        )

        checks["Overall status is Failed"] = (
            overall_status == "Failed"
        )

        checks["All four agents marked Skipped"] = (
            set(statuses.keys()) == expected_agents
            and all(
                statuses.get(agent) == "Skipped"
                for agent in expected_agents
            )
        )

        checks["All four agents listed as skipped"] = (
            set(skipped_agents) == expected_agents
        )

        checks["No specialist agents listed as failed"] = (
            failed_agents == []
        )

        checks["No agents remain pending"] = (
            pending_agents == []
        )

        checks["Preparation error preserved"] = (
            SIMULATED_ERROR in str(error_message)
        )

        checks["No specialist retry attempts recorded"] = (
            all(
                retry_counts.get(agent, 0) == 0
                for agent in expected_agents
            )
        )

        checks["No AgentTask records created"] = (
            len(agent_tasks) == 0
        )

        checks["Final report contains preparation error"] = (
            SIMULATED_ERROR in str(
                final_report.get("error_message", "")
            )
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
                "One or more Supervisor preparation "
                "failure checks failed."
            )

    finally:

        # -------------------------------------------------
        # CLEANUP TEMPORARY RESEARCH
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
