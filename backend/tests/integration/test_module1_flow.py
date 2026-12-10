import pytest

from app.api.research import get_llm, get_news_provider
from app.api.stocks import get_provider
from app.evaluation.synthetic import SyntheticMarket, SyntheticNews
from app.main import app
from app.services.llm import TemplateLLM


@pytest.fixture()
def api(file_client):
    app.dependency_overrides[get_provider] = lambda: SyntheticMarket()
    app.dependency_overrides[get_news_provider] = lambda: SyntheticNews()
    app.dependency_overrides[get_llm] = lambda: TemplateLLM()
    yield file_client


def test_full_module1_registration_to_history_flow(api):
    """E2E flow test covering Guide Steps 1-53:
    1. Registration with validation & duplicate prevention (Steps 1-6, 46).
    2. Authentication & JWT token issuance (Steps 7-18, 47-48).
    3. User profile verification & protected route security (Steps 13-18, 48).
    4. Stock search & universe validation (Steps 25-26).
    5. Watchlist add, duplicate prevention, retrieval, and removal (Steps 27-31, 51).
    6. Preferences loading and update with market validation (Steps 32-37, 52).
    7. Research task execution with period applied (Steps 19-22, 50).
    8. User-specific research history and multi-tenant isolation (Steps 23-24, 50).
    """
    user_email = "mentor_eval@veritas.org"
    password = "SecurePassword123!"

    # --- Step 1-6: Registration ---
    # Validation: password mismatch
    mismatch = api.post("/auth/register", json={
        "full_name": "Mentor Evaluator",
        "email": user_email,
        "password": password,
        "confirm_password": "WrongPassword!",
    })
    assert mismatch.status_code == 422

    # Validation: invalid email format
    invalid_email = api.post("/auth/register", json={
        "full_name": "Mentor Evaluator",
        "email": "not-an-email",
        "password": password,
        "confirm_password": password,
    })
    assert invalid_email.status_code == 422

    # Successful registration (returns 201)
    reg = api.post("/auth/register", json={
        "full_name": "Mentor Evaluator",
        "email": user_email,
        "password": password,
        "confirm_password": password,
    })
    assert reg.status_code == 201

    # Duplicate registration prevention (returns 409)
    dup = api.post("/auth/register", json={
        "full_name": "Mentor Evaluator",
        "email": user_email,
        "password": password,
        "confirm_password": password,
    })
    assert dup.status_code == 409

    # --- Step 7-12: Login ---
    # Failed login with wrong password
    bad_login = api.post("/auth/login", json={"email": user_email, "password": "WrongPassword!"})
    assert bad_login.status_code == 401

    # Successful login
    login_res = api.post("/auth/login", json={"email": user_email, "password": password})
    assert login_res.status_code == 200
    token = login_res.json()["access_token"]
    assert token and isinstance(token, str)

    headers = {"Authorization": f"Bearer {token}"}

    # --- Step 13-18: JWT Verification & Protected Endpoints ---
    me = api.get("/auth/me", headers=headers)
    assert me.status_code == 200
    me_data = me.json()
    assert me_data["email"] == user_email
    assert me_data["full_name"] == "Mentor Evaluator"
    user_id = me_data["user_id"]

    # Tampered token rejected
    assert api.get("/auth/me", headers={"Authorization": "Bearer invalid.token.payload"}).status_code == 401
    # Missing token and missing cookies rejected
    api.cookies.clear()
    assert api.get("/auth/me").status_code == 401

    # --- Step 25-26: Stock Search ---
    search_res = api.get("/stocks/search?q=tcs", headers=headers)
    assert search_res.status_code == 200
    hits = search_res.json()["results"]
    assert any(h["ticker"] == "TCS" for h in hits)

    # --- Step 27-31: Watchlist Operations ---
    # Add to watchlist
    w_add = api.post("/watchlist", json={"ticker": "TCS"}, headers=headers)
    assert w_add.status_code == 201
    assert w_add.json()["ticker"] == "TCS"

    # Duplicate watchlist rejection
    w_dup = api.post("/watchlist", json={"ticker": "TCS"}, headers=headers)
    assert w_dup.status_code == 409

    # Add second stock
    api.post("/watchlist", json={"ticker": "INFY"}, headers=headers)

    # Retrieve watchlist
    w_list = api.get("/watchlist", headers=headers).json()
    assert len(w_list) == 2
    assert {item["ticker"] for item in w_list} == {"TCS", "INFY"}

    # Remove stock from watchlist
    del_res = api.delete("/watchlist/TCS", headers=headers)
    assert del_res.status_code == 204

    # Verify removal
    w_list_after = api.get("/watchlist", headers=headers).json()
    assert len(w_list_after) == 1
    assert w_list_after[0]["ticker"] == "INFY"

    # --- Step 32-37: Preferences ---
    # Default preferences
    p_def = api.get("/preferences", headers=headers).json()
    assert p_def["market"] == "NSE"
    assert p_def["analysis_period"] == "2y"

    # Update preferences with supported market and period
    p_up = api.put("/preferences", json={"market": "NSE", "analysis_period": "1y"}, headers=headers)
    assert p_up.status_code == 200
    assert p_up.json()["analysis_period"] == "1y"

    # BSE market also supported
    p_bse = api.put("/preferences", json={"market": "BSE", "analysis_period": "1y"}, headers=headers)
    assert p_bse.status_code == 200
    assert p_bse.json()["market"] == "BSE"

    # Supported US markets (enabled in M2 Stage 4)
    for us_mkt in ["NASDAQ", "NYSE"]:
        ok_mkt = api.put("/preferences", json={"market": us_mkt, "analysis_period": "1y"}, headers=headers)
        assert ok_mkt.status_code == 200
    assert api.put("/preferences", json={"market": "BSE", "analysis_period": "1y"}, headers=headers).status_code == 200

    # Unsupported markets rejected
    bad_mkt = api.put("/preferences", json={"market": "LSE", "analysis_period": "1y"}, headers=headers)
    assert bad_mkt.status_code == 422
    assert "Supported exchanges:" in bad_mkt.json()["detail"]

    # --- Step 19-24, 50: Research Execution & History ---
    # Unlisted BSE symbol is rejected rather than silently redirected to NSE
    assert api.post("/research", json={"ticker": "INFY"}, headers=headers).status_code == 404

    # Start research on a valid BSE-listed ticker (applies user preference "1y" and "BSE")
    r_task = api.post("/research", json={"ticker": "TCS"}, headers=headers)
    assert r_task.status_code == 202
    task_id = r_task.json()["task_id"]

    # Poll / retrieve detail
    detail = api.get(f"/research/{task_id}", headers=headers).json()
    assert detail["status"] == "completed"
    assert detail["period"] == "1y"
    assert detail["ticker"] == "TCS"
    assert detail["evidence"]["percent"] == 100.0

    # Retrieve history
    history = api.get("/research", headers=headers).json()
    assert len(history) >= 1
    h_item = next(h for h in history if h["task_id"] == task_id)
    assert h_item["company_name"] == "Tata Consultancy Services Limited"
    assert h_item["ticker"] == "TCS"
    assert h_item["market"] == "BSE"
    assert h_item["requested_period"] == "1y"
    assert h_item["status"] in ("completed", "partial")

    # Access report
    rep = api.get(f"/research/{task_id}/report", headers=headers)
    assert rep.status_code == 200
    assert "Evidence score" in rep.json()["content"]

    # --- Isolation Check (User 2) ---
    u2_email = "other_user@veritas.org"
    api.post("/auth/register", json={"email": u2_email, "password": password, "full_name": "Other User"})
    u2_token = api.post("/auth/login", json={"email": u2_email, "password": password}).json()["access_token"]
    u2_headers = {"Authorization": f"Bearer {u2_token}"}

    # User 2 sees empty history and watchlist
    assert api.get("/research", headers=u2_headers).json() == []
    assert api.get("/watchlist", headers=u2_headers).json() == []

    # User 2 cannot access User 1's research task
    assert api.get(f"/research/{task_id}", headers=u2_headers).status_code == 404
    # User 2 cannot delete User 1's watchlist item
    assert api.delete("/watchlist/INFY", headers=u2_headers).status_code == 404

