
from unittest.mock import patch

from database import SessionLocal
from models import ResearchTask, AgentTask, AgentTaskAttempt
from agents.supervisor import run_supervisor


# =====================================================
# CONFIGURATION
# =====================================================

USER_ID = 3
TEST_COMPANY = "Supervisor Supporting Analysis Failure Test"

PEER_ERROR = "Simulated Peer Comparison failure."
PREDICTION_ERROR = "Simulated Prediction failure."

execution_counts = {
    "technical": 0,
    "fundamental": 0,
    "news": 0,
    "risk": 0,
}


# =====================================================
# SIMULATED SPECIALIST AGENTS
# =====================================================

def fake_technical_agent(state):
    execution_counts["technical"] += 1
    return {"agent": "technical", "analysis": "Technical completed."}


def fake_fundamental_agent(state):
    execution_counts["fundamental"] += 1
    return {"agent": "fundamental", "analysis": "Fundamental completed."}


def fake_news_agent(state):
    execution_counts["news"] += 1
    return {"agent": "news", "analysis": "News completed."}


def fake_risk_agent(state):
    execution_counts["risk"] += 1
    return {"agent": "risk", "analysis": "Risk completed."}


# =====================================================
# TEMPORARY RESEARCH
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

        print(
            "\n========== SUPERVISOR SUPPORTING ANALYSIS FAILURE TEST ==========\n"
        )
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
        # EXECUTE SUPERVISOR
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
                side_effect=RuntimeError(PEER_ERROR),
            ),
            patch(
                "agents.supervisor.generate_stock_prediction",
                side_effect=RuntimeError(PREDICTION_ERROR),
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

        peer_result = final_report.get("peer_comparison")
        prediction_result = final_report.get("prediction_analysis")

        supporting_status = final_report.get(
            "supporting_analysis", {}
        )

        # -------------------------------------------------
        # DISPLAY RESULTS
        # -------------------------------------------------

        print("\n========== SUPERVISOR RESULTS ==========")

        print("Overall status:", overall_status)
        print("Agent statuses:", statuses)
        print("Completed agents:", completed_agents)
        print("Failed agents:", failed_agents)
        print("Pending agents:", pending_agents)

        print("\nPeer Comparison result:")
        print(peer_result)

        print("\nPrediction result:")
        print(prediction_result)

        print("\nSupporting analysis status:")
        print(supporting_status)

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

        expected_agents = {
            "technical",
            "fundamental",
            "news",
            "risk",
        }

        checks = {}

        checks["Final report exists"] = bool(final_report)

        checks["All four specialist agents completed"] = (
            set(statuses.keys()) == expected_agents
            and all(
                statuses.get(agent) == "Completed"
                for agent in expected_agents
            )
        )

        checks["All four agents listed as completed"] = (
            expected_agents.issubset(set(completed_agents))
        )

        checks["No specialist agents failed"] = (
            failed_agents == []
        )

        checks["No agents remain pending"] = (
            pending_agents == []
        )

        checks["Peer Comparison result is preserved"] = (
            isinstance(peer_result, dict)
        )

        checks["Peer Comparison failure is recorded"] = (
            PEER_ERROR in str(peer_result)
        )

        checks["Prediction result is preserved"] = (
            isinstance(prediction_result, dict)
        )

        checks["Prediction failure is recorded"] = (
            PREDICTION_ERROR in str(prediction_result)
        )

        checks["Overall status is Completed with warnings"] = (
            overall_status == "Completed with warnings"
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

        checks["Risk executed exactly once"] = (
            execution_counts["risk"] == 1
        )

        checks["Four AgentTask records exist"] = (
            {task.agent_name for task in agent_tasks}
            == expected_agents
        )

        checks["All specialist database tasks completed"] = (
            len(task_details) == 4
            and all(
                task_details.get(agent, {}).get("status")
                == "Completed"
                for agent in expected_agents
            )
        )

        checks["Each specialist has one completed attempt"] = (
            all(
                task_details.get(agent, {}).get(
                    "attempt_statuses"
                ) == ["Completed"]
                for agent in expected_agents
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
                "One or more supporting analysis failure "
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
