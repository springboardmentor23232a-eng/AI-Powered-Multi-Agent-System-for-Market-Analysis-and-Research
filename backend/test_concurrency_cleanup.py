
from sqlalchemy import text

from database import SessionLocal
from models import ResearchTask, AgentTask, AgentTaskAttempt


TEST_RESEARCH_IDS = [110, 111, 112, 113, 114, 115, 116]

db = SessionLocal()

try:

    print("\n========== CONCURRENCY CLEANUP VERIFICATION ==========\n")

    # 1. Check temporary research records.

    research_records = db.query(ResearchTask).filter(
        ResearchTask.research_id.in_(TEST_RESEARCH_IDS)
    ).all()

    print(
        "Remaining temporary research records:",
        len(research_records),
    )

    # 2. Check associated agent tasks.

    agent_tasks = db.query(AgentTask).filter(
        AgentTask.research_id.in_(TEST_RESEARCH_IDS)
    ).all()

    print(
        "Remaining temporary agent tasks:",
        len(agent_tasks),
    )

    # 3. Check associated agent attempts.

    agent_task_ids = [
        task.agent_task_id
        for task in agent_tasks
    ]

    if agent_task_ids:

        attempts = db.query(AgentTaskAttempt).filter(
            AgentTaskAttempt.agent_task_id.in_(agent_task_ids)
        ).all()

    else:

        attempts = []

    print(
        "Remaining temporary agent attempts:",
        len(attempts),
    )

    # 4. Check for active advisory locks
    # associated with these research IDs.

    active_locks = db.execute(
        text(
            """
            SELECT objid
            FROM pg_locks
            WHERE locktype = 'advisory'
              AND classid = 71001
              AND objid = ANY(:research_ids)
              AND objsubid = 2
              AND granted = TRUE
            """
        ),
        {
            "research_ids": TEST_RESEARCH_IDS,
        },
    ).fetchall()

    print(
        "Remaining temporary advisory locks:",
        len(active_locks),
    )

    # 5. Final result.

    if (
        len(research_records) == 0
        and len(agent_tasks) == 0
        and len(attempts) == 0
        and len(active_locks) == 0
    ):

        print("\nRESULT: PASS")
        print("Temporary concurrency test data is clean.")

    else:

        print("\nRESULT: REVIEW REQUIRED")
        print("Some temporary records or locks remain.")

finally:

    db.close()
