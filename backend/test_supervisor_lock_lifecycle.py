
import getpass
import time
import requests

from concurrent.futures import ThreadPoolExecutor
from sqlalchemy import text

from database import SessionLocal
from models import ResearchTask


# =====================================================
# CONFIGURATION
# =====================================================

BASE_URL = "http://127.0.0.1:8000"

USER_ID = 3

LOCK_NAMESPACE = 71001

LOCK_WAIT_SECONDS = 60

REQUEST_TIMEOUT = 900

COMPANY_NAME = "Tata Consultancy Services"
TICKER = "TCS.NS"
MARKET = "NSI"
ANALYSIS_PERIOD = "1mo"


# =====================================================
# DATABASE HELPERS
# =====================================================

def create_temporary_research():

    db = SessionLocal()

    try:

        research = ResearchTask(
            user_id=USER_ID,
            company_name=COMPANY_NAME,
            ticker=TICKER,
            market=MARKET,
            analysis_period=ANALYSIS_PERIOD,
            status="Pending",
        )

        db.add(research)
        db.commit()
        db.refresh(research)

        return research.research_id

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()


def is_advisory_lock_active(research_id):

    db = SessionLocal()

    try:

        result = db.execute(
            text(
                """
                SELECT EXISTS (
                    SELECT 1
                    FROM pg_locks
                    WHERE locktype = 'advisory'
                    AND classid = :lock_namespace
                    AND objid = :research_id
                    AND objsubid = 2
                    AND granted = TRUE
                )
                """
            ),
            {
                "lock_namespace": LOCK_NAMESPACE,
                "research_id": research_id,
            },
        ).scalar()

        return bool(result)

    finally:

        db.rollback()
        db.close()


def wait_for_lock(research_id, timeout=LOCK_WAIT_SECONDS):

    start_time = time.monotonic()

    while time.monotonic() - start_time < timeout:

        if is_advisory_lock_active(research_id):
            return True

        time.sleep(0.05)

    return False


def wait_for_lock_release(research_id, timeout=10):

    start_time = time.monotonic()

    while time.monotonic() - start_time < timeout:

        if not is_advisory_lock_active(research_id):
            return True

        time.sleep(0.05)

    return False


def cleanup_research(research_id):

    db = SessionLocal()

    try:

        research = db.query(ResearchTask).filter(
            ResearchTask.research_id == research_id,
            ResearchTask.user_id == USER_ID,
        ).first()

        if research is not None:

            db.delete(research)
            db.commit()

            print("Temporary research cleaned up.")

    except Exception as error:

        db.rollback()

        print("Cleanup error:", error)

    finally:
        db.close()


# =====================================================
# API HELPERS
# =====================================================

def login():

    email = input("Email: ").strip()

    password = getpass.getpass("Password: ")

    response = requests.post(
        f"{BASE_URL}/auth/login",
        json={
            "email": email,
            "password": password,
        },
        timeout=30,
    )

    if response.status_code != 200:

        raise RuntimeError(
            f"Login failed: {response.status_code} "
            f"{response.text[:500]}"
        )

    token = response.json().get("access_token")

    if not token:
        raise RuntimeError("Access token missing from login response.")

    return {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
    }


def execute_supervisor(research_id, headers):

    payload = {
        "company_name": COMPANY_NAME,
        "ticker": TICKER,
        "market": MARKET,
        "analysis_period": ANALYSIS_PERIOD,
    }

    return requests.post(
        f"{BASE_URL}/agents/{research_id}/supervisor",
        json=payload,
        headers=headers,
        timeout=REQUEST_TIMEOUT,
    )


def execute_independent_agent(research_id, headers):

    payload = {
        "company_name": COMPANY_NAME,
        "ticker": TICKER,
        "market": MARKET,
        "analysis_period": ANALYSIS_PERIOD,
        "agent_name": "technical",
    }

    return requests.post(
        f"{BASE_URL}/agents/{research_id}/execute",
        json=payload,
        headers=headers,
        timeout=REQUEST_TIMEOUT,
    )


# =====================================================
# MAIN TEST
# =====================================================

def main():

    research_id = None

    supervisor_response = None

    lock_observed = False

    competing_request_rejected = False

    lock_active_after_competitor = False

    lock_released_after_completion = False

    supervisor_future = None

    print("\n========== SUPERVISOR LOCK LIFECYCLE TEST ==========\n")

    try:

        # -------------------------------------------------
        # STEP 1: LOGIN
        # -------------------------------------------------

        headers = login()

        print("Login successful.")

        # -------------------------------------------------
        # STEP 2: CREATE TEMPORARY RESEARCH
        # -------------------------------------------------

        research_id = create_temporary_research()

        print("Temporary Research ID:", research_id)

        # -------------------------------------------------
        # STEP 3: START REAL SUPERVISOR REQUEST
        # -------------------------------------------------

        executor = ThreadPoolExecutor(max_workers=1)

        try:

            supervisor_future = executor.submit(
                execute_supervisor,
                research_id,
                headers,
            )

            print("\nSupervisor workflow started.")

            # -------------------------------------------------
            # STEP 4: WAIT FOR SUPERVISOR LOCK
            # -------------------------------------------------

            lock_observed = wait_for_lock(research_id)

            print(
                "Supervisor advisory lock observed:",
                lock_observed,
            )

            if not lock_observed:

                print(
                    "Could not observe the Supervisor lock "
                    "within the allowed time."
                )

            else:

                # -------------------------------------------------
                # STEP 5: TRY INDEPENDENT EXECUTION WHILE LOCKED
                # -------------------------------------------------

                print(
                    "\nSending independent agent request "
                    "while Supervisor lock is active..."
                )

                independent_response = execute_independent_agent(
                    research_id,
                    headers,
                )

                print(
                    "Independent agent HTTP status:",
                    independent_response.status_code,
                )

                print(
                    "Independent agent response:",
                    independent_response.text[:1000],
                )

                competing_request_rejected = (
                    independent_response.status_code == 409
                )

                # Check whether the Supervisor lock remains active.
                # The Supervisor may finish naturally before this
                # check, so this is an additional observation.

                if not supervisor_future.done():

                    lock_active_after_competitor = (
                        is_advisory_lock_active(research_id)
                    )

                print(
                    "Lock active after competing request:",
                    lock_active_after_competitor,
                )

            # -------------------------------------------------
            # STEP 6: WAIT FOR SUPERVISOR COMPLETION
            # -------------------------------------------------

            supervisor_response = supervisor_future.result(
                timeout=REQUEST_TIMEOUT + 30
            )

            print(
                "\nSupervisor HTTP status:",
                supervisor_response.status_code,
            )

            print(
                "Supervisor response:",
                supervisor_response.text[:1200],
            )

        finally:

            executor.shutdown(wait=True)

        # -------------------------------------------------
        # STEP 7: VERIFY LOCK RELEASE
        # -------------------------------------------------

        lock_released_after_completion = wait_for_lock_release(
            research_id,
            timeout=10,
        )

        print(
            "\nLock released after Supervisor completion:",
            lock_released_after_completion,
        )

        # -------------------------------------------------
        # STEP 8: FINAL RESULTS
        # -------------------------------------------------

        supervisor_success = (
            supervisor_response is not None
            and supervisor_response.status_code == 200
        )

        print("\n========== TEST RESULTS ==========")

        print(
            "Supervisor request successful:",
            supervisor_success,
        )

        print(
            "Supervisor lock observed:",
            lock_observed,
        )

        print(
            "Competing independent request rejected:",
            competing_request_rejected,
        )

        print(
            "Lock released after completion:",
            lock_released_after_completion,
        )

        if (
            supervisor_success
            and lock_observed
            and competing_request_rejected
            and lock_released_after_completion
        ):

            print("\nRESULT: PASS")

            print(
                "The Supervisor lock protected the research "
                "during execution and was released afterward."
            )

        else:

            print("\nRESULT: FAIL / REVIEW REQUIRED")

            print(
                "Inspect the individual results above "
                "before changing production code."
            )

    except Exception as error:

        print("\nTEST ERROR:", str(error))

    finally:

        if research_id is not None:

            # Do not delete research while the Supervisor request
            # may still be running.

            cleanup_research(research_id)


if __name__ == "__main__":
    main()
