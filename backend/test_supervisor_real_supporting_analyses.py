
from sqlalchemy.orm import Session

from database import SessionLocal
from models import ResearchTask

from agents.supervisor import run_supervisor


# =====================================================
# TEST CONFIGURATION
# =====================================================

USER_ID = 3

COMPANY_NAME = "TCS Real Supporting Analysis Test"
TICKER = "TCS.NS"
MARKET = "NSI"
ANALYSIS_PERIOD = "1y"

SPECIALIST_AGENTS = [
    "technical",
    "fundamental",
    "news",
    "risk",
]


# =====================================================
# MAIN TEST
# =====================================================

def main():

    db: Session = SessionLocal()
    research_id = None

    try:

        print("\n========== REAL SUPPORTING ANALYSIS TEST ==========")

        # -------------------------------------------------
        # 1. CREATE TEMPORARY RESEARCH RECORD
        # -------------------------------------------------

        task = ResearchTask(
            user_id=USER_ID,
            company_name=COMPANY_NAME,
            ticker=TICKER,
            market=MARKET,
            analysis_period=ANALYSIS_PERIOD,
            status="Pending",
        )

        db.add(task)
        db.commit()
        db.refresh(task)

        research_id = task.research_id

        print(f"\nTemporary Research ID: {research_id}")

        # -------------------------------------------------
        # 2. RUN REAL SUPERVISOR
        # -------------------------------------------------

        research_request = {
            "research_id": research_id,
            "user_id": USER_ID,
            "company_name": COMPANY_NAME,
            "ticker": TICKER,
            "market": MARKET,
            "analysis_period": ANALYSIS_PERIOD,
        }

        print("\nStarting real Supervisor workflow...")
        print("No specialist or supporting-analysis functions are mocked.")

        result = run_supervisor(research_request)

        # -------------------------------------------------
        # 3. SUPERVISOR RESULT
        # -------------------------------------------------

        print("\n========== SUPERVISOR RESULT ==========")

        print("Overall Status:", result.get("overall_status"))
        print("Error:", result.get("error_message"))

        statuses = result.get("agent_statuses") or {}

        print("\nAgent Statuses:")

        for name, status in statuses.items():
            print(f"{name}: {status}")

        # -------------------------------------------------
        # 4. EXTRACT FINAL REPORT
        # -------------------------------------------------

        report = result.get("final_report") or {}

        if not isinstance(report, dict):
            report = {}

        # -------------------------------------------------
        # 5. INSPECT AGENT CONFLICT ANALYSIS
        # -------------------------------------------------

        print("\n========== AGENT CONFLICT ANALYSIS ==========")

        conflicts = report.get("conflicts") or []

        supporting_status = (
            report.get("supporting_analysis_status") or {}
        )

        if not isinstance(supporting_status, dict):
            supporting_status = {}

        conflict_available = supporting_status.get(
            "conflict_analysis_available"
        )

        conflict_status = supporting_status.get(
            "conflict_analysis_status"
        )

        conflict_count = supporting_status.get(
            "detected_conflict_count"
        )

        print(
            "Conflict Analysis Available:",
            conflict_available
        )

        print(
            "Conflict Analysis Status:",
            conflict_status
        )

        print(
            "Detected Conflict Count:",
            conflict_count
        )

        print("Conflicts:")

        if isinstance(conflicts, list) and conflicts:

            for index, conflict in enumerate(conflicts, start=1):

                if not isinstance(conflict, dict):
                    continue

                print(f"\nConflict {index}")

                print(
                    "Type:",
                    conflict.get("conflict_type")
                )

                print(
                    "Severity:",
                    conflict.get("severity")
                )

                print(
                    "Explanation:",
                    conflict.get("explanation")
                )

        else:
            print("No conflicts reported.")

        # -------------------------------------------------
        # 6. INSPECT PEER COMPARISON
        # -------------------------------------------------

        peer = report.get("peer_comparison")

        print("\n========== PEER COMPARISON ==========")

        if isinstance(peer, dict):

            peer_available = peer.get(
                "peer_comparison_available"
            )

            print("Availability:", peer_available)
            print("Result:", peer)

        else:

            peer_available = False

            print(
                "Peer Comparison returned no dictionary."
            )

        # -------------------------------------------------
        # 7. INSPECT STOCK PREDICTION
        # -------------------------------------------------

        prediction = report.get("prediction_analysis")

        print("\n========== PREDICTION ==========")

        if isinstance(prediction, dict):

            prediction_available = prediction.get(
                "analysis_available"
            )

            print("Availability:", prediction_available)
            print("Result:", prediction)

        else:

            prediction_available = False

            print(
                "Prediction returned no dictionary."
            )

        # -------------------------------------------------
        # 8. VERIFY SPECIALIST AGENTS
        # -------------------------------------------------

        print("\n========== SPECIALIST AGENTS ==========")

        for agent in SPECIALIST_AGENTS:

            print(
                f"{agent}: {statuses.get(agent, 'Missing')}"
            )

        all_agents_completed = all(
            statuses.get(agent) == "Completed"
            for agent in SPECIALIST_AGENTS
        )

        # -------------------------------------------------
        # 9. VERIFY AGENT EXECUTION DURATIONS
        # -------------------------------------------------

        print("\n========== AGENT EXECUTION DURATIONS ==========")

        agent_execution = report.get("agent_execution") or {}

        durations = agent_execution.get(
            "agent_durations_sec", {}
        )

        attempt_durations = agent_execution.get(
            "agent_attempt_durations_sec", {}
        )

        total_duration = agent_execution.get(
            "total_agent_execution_duration_sec"
        )

        for agent in SPECIALIST_AGENTS:

            print(f"\nAgent: {agent}")

            print(
                "Total Duration:",
                durations.get(agent, "Missing"),
                "seconds"
            )

            print(
                "Attempt Durations:",
                attempt_durations.get(agent, "Missing"),
                "seconds"
            )

        print(
            "\nSum of Agent Durations:",
            total_duration,
            "seconds"
        )
        # -------------------------------------------------
        # 9. FINAL TEST SUMMARY
        # -------------------------------------------------

        print("\n========== TEST SUMMARY ==========")

        supervisor_completed = (
            result.get("overall_status")
            in [
                "Completed",
                "Completed with warnings",
            ]
        )

        print(
            "Supervisor completed:",
            supervisor_completed
        )

        print(
            "Peer Comparison available:",
            peer_available
        )

        print(
            "Prediction available:",
            prediction_available
        )

        print(
            "All specialist agents completed:",
            all_agents_completed
        )

        print(
            "Conflict analysis available:",
            conflict_available
        )

        print(
            "Conflict count matches final report:",
            isinstance(conflicts, list)
            and isinstance(conflict_count, int)
            and len(conflicts) == conflict_count
        )

        # -------------------------------------------------
        # 10. OVERALL VERIFICATION
        # -------------------------------------------------

        print("\n========== REQUIREMENT 7 VERIFICATION ==========")

        checks = {
            "Supervisor workflow completed": supervisor_completed,
            "All specialist agents completed": all_agents_completed,
            "Peer comparison returned a result": peer_available is True,
            "Prediction returned a result": prediction_available is True,
            "Conflict analysis completed": conflict_available is True,
            "Conflict count matches final report": (
                isinstance(conflicts, list)
                and isinstance(conflict_count, int)
                and len(conflicts) == conflict_count
            ),
        }

        for check_name, passed in checks.items():

            print(
                f"{'[PASS]' if passed else '[FAIL]'} {check_name}"
            )

        print(
            "\nAll verification checks passed:",
            all(checks.values())
        )

    except Exception as exc:

        db.rollback()

        print("\nTEST EXECUTION ERROR:")
        print(type(exc).__name__, str(exc))

    finally:

        # -------------------------------------------------
        # 11. CLEANUP TEMPORARY RESEARCH
        # -------------------------------------------------

        if research_id is not None:

            try:

                task = db.get(
                    ResearchTask,
                    research_id
                )

                if task is not None:

                    db.delete(task)
                    db.commit()

                print(
                    "\nTemporary research cleaned up."
                )

            except Exception as cleanup_error:

                db.rollback()

                print(
                    "Cleanup error:",
                    cleanup_error
                )

        db.close()


# =====================================================
# ENTRY POINT
# =====================================================

if __name__ == "__main__":
    main()
