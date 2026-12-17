import io
import sys
from openpyxl import load_workbook

from app.utils.supervisor_agent import build_validated_excel_bytes, run_supervised_research
from app.routes.dashboard_routes import generate_synthesis_report


def test_supervisor_full_run():
    state = run_supervised_research("INFY.NS", market="NSE", requested_period="6 Months", max_retries=2)
    assert len(state.get("plan", [])) == 6, "Expected 6 planned steps"
    statuses = state.get("agent_statuses", {})
    for key in ("fundamental", "technical", "news", "risk"):
        assert statuses.get(key) == "Completed", f"Expected {key} Completed, got {statuses.get(key)}"
    val = state.get("validation_report", {})
    assert val.get("all_valid") is True, f"Expected all_valid=True, got {val}"
    assert state.get("report_ready") is True
    assert state.get("final_status") == "Completed"
    print("PASS: test_supervisor_full_run")
    return state


def test_supervisor_retry_and_unavailable_fallback():
    def _failing_news():
        raise RuntimeError("Simulated RSS timeout")

    state = run_supervised_research(
        "INFY.NS",
        market="NSE",
        requested_period="6 Months",
        max_retries=2,
        agent_overrides={
            "fundamental": lambda: {"revenue_earnings": {}, "profitability": {}, "valuation_ratios": {}},
            "technical": lambda: {"moving_averages": {}, "oscillators": {}, "ml_forecast": {}},
            "news": _failing_news,
            "risk": lambda: {"volatility_analysis": {}, "drawdown_and_profit": {}, "alternative_scenarios": {}},
        },
    )
    assert state["attempts"]["news"] == 3, f"Expected 3 attempts (1 + 2 retries), got {state['attempts']['news']}"
    assert state["agent_statuses"]["news"] == "Unavailable", f"Expected Unavailable, got {state['agent_statuses']['news']}"
    assert state.get("news_result") is None, "Must NOT fabricate news data on failure"
    assert state["final_status"] == "Completed with Partial Data"
    assert "News and Sentiment Analysis Agent" in state["validation_report"]["unavailable_agents"]
    print("PASS: test_supervisor_retry_and_unavailable_fallback")


def test_excel_validation_workbook(state):
    xlsx_bytes = build_validated_excel_bytes(
        ticker="INFY.NS",
        company_name="Infosys Limited",
        market="NSE",
        requested_period="6 Months",
        f_res=state.get("fundamental_result"),
        t_res=state.get("technical_result"),
        n_res=state.get("news_result"),
        r_res=state.get("risk_result"),
        orchestration=state,
    )
    wb = load_workbook(io.BytesIO(xlsx_bytes))
    expected_sheets = {"Summary", "Fundamental", "Technical", "News_Sentiment", "Risk_Audit", "Validation_Log"}
    assert expected_sheets.issubset(set(wb.sheetnames)), f"Missing sheets: {expected_sheets - set(wb.sheetnames)}"
    assert wb["Summary"]["D1"].value == "Duration (sec)", "Missing Duration (sec) header in Summary sheet"
    assert wb["Validation_Log"]["C1"].value == "Duration (sec)", "Missing Duration (sec) header in Validation_Log sheet"
    assert "total_duration_sec" in state and state["total_duration_sec"] >= 0
    print("PASS: test_excel_validation_workbook")


def test_synthesis_with_supervisor(state):
    _, summary, content, limitations, *_ = generate_synthesis_report(
        "INFY.NS", "NSE", "6 Months", orchestration_state=state
    )
    assert "### 1. Company Overview" in content
    assert "### 5. Risk Assessment" in content
    assert "### 6. Conflicting Findings" in content
    assert "[COMING SOON]" not in content
    print("PASS: test_synthesis_with_supervisor")


if __name__ == "__main__":
    try:
        full_state = test_supervisor_full_run()
        test_supervisor_retry_and_unavailable_fallback()
        test_excel_validation_workbook(full_state)
        test_synthesis_with_supervisor(full_state)
        print("ALL MODULE 7 TESTS PASSED")
    except Exception as exc:
        print(f"TEST FAILED: {exc}")
        sys.exit(1)
