import sys
from fastapi.testclient import TestClient

from app.main import app
from app.utils.risk_agent import analyze_risk
from app.routes.dashboard_routes import generate_synthesis_report


def test_analyze_risk():
    res = analyze_risk("INFY.NS")
    assert isinstance(res, dict), "analyze_risk should return a dict"
    assert "overall_risk_level" in res, "Missing overall_risk_level"
    assert "volatility_analysis" in res, "Missing volatility_analysis"

    dp = res.get("drawdown_and_profit", {})
    assert "max_drawdown_pct" in dp, "Missing max_drawdown_pct"
    assert "max_profit_pct" in dp, "Missing max_profit_pct"

    assert "cross_agent_conflicts" in res, "Missing cross_agent_conflicts"

    audit = res.get("data_freshness_audit", {})
    assert audit.get("outdated_threshold_days") == 30, (
        f"Expected outdated_threshold_days == 30, got {audit.get('outdated_threshold_days')}"
    )

    scenarios = res.get("alternative_scenarios", {}).get("summary", {})
    for key in ("high", "mixed", "low"):
        assert key in scenarios, f"Missing scenario key '{key}' in alternative_scenarios.summary"

    assert res.get("disclaimer"), "Missing disclaimer"
    print("PASS: test_analyze_risk")


def test_risk_endpoint():
    client = TestClient(app)
    resp = client.get("/api/stocks/INFY.NS/risk")
    assert resp.status_code == 200, f"Expected HTTP 200, got {resp.status_code}: {resp.text}"
    data = resp.json()
    assert data.get("ticker") == "INFY.NS" or "overall_risk_level" in data
    print("PASS: test_risk_endpoint")


def test_synthesis_report():
    (
        resolved_company,
        summary,
        content,
        limitations,
        f_res,
        f_error,
        t_res,
        t_error,
        n_res,
        n_error,
        r_res,
        r_error,
    ) = generate_synthesis_report("INFY.NS", "NSE", "6 Months")
    assert "### 5. Risk Assessment\n" in content, "Missing Section 5 in synthesis report"
    assert "### 6. Conflicting Findings\n" in content, "Missing Section 6 in synthesis report"
    assert r_res is not None, f"Expected r_res to be non-null (r_error={r_error})"
    assert "[COMING SOON]" not in content, "Synthesis report still contains [COMING SOON]"
    print("PASS: test_synthesis_report")


if __name__ == "__main__":
    try:
        test_analyze_risk()
        test_risk_endpoint()
        test_synthesis_report()
        print("ALL MODULE 6 TESTS PASSED")
    except Exception as exc:
        print(f"TEST FAILED: {exc}")
        sys.exit(1)
