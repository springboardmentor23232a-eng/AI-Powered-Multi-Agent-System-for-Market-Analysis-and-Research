import pytest
from datetime import datetime, timezone
from fastapi.testclient import TestClient

from app.main import app
from app.dependencies import get_current_user
from app.models import User
from app.services.fundamental_analysis import get_fundamental_agent, FundamentalAnalysisAgent

mock_user = User(
    id="test-module3-user-id",
    full_name="Module 3 Analyst",
    email="analyst.m3@example.com",
    auth_provider="local",
    is_active=True,
    created_at=datetime.now(timezone.utc),
)

@pytest.fixture
def auth_client():
    app.dependency_overrides[get_current_user] = lambda: mock_user
    client = TestClient(app)
    yield client
    app.dependency_overrides.clear()

# -------------------------------------------------------------
# 1. Dataset & Agent Lookup Tests
# -------------------------------------------------------------
def test_dataset_loaded_properly():
    agent = get_fundamental_agent()
    assert agent.df is not None
    assert len(agent.df) == 161
    assert "Company" in agent.df.columns
    assert "Year" in agent.df.columns
    assert "Net Profit Margin" in agent.df.columns
    assert "Cash Flow from Operating" in agent.df.columns

def test_company_lookup_and_aliases():
    agent = get_fundamental_agent()
    records_aapl = agent.get_company_records("AAPL")
    assert not records_aapl.empty
    assert len(records_aapl) == 14  # 2010 to 2023

    resolved_googl = agent.resolve_company_symbol("GOOGL", "Alphabet Inc.")
    assert resolved_googl == "GOOG"

    resolved_aapl = agent.resolve_company_symbol("AAPL", "Apple Inc.")
    assert resolved_aapl == "AAPL"

    resolved_unk = agent.resolve_company_symbol("XYZUNKNOWN99", "Unknown Corp")
    assert resolved_unk is None

# -------------------------------------------------------------
# 2. ML Model Prediction Tests
# -------------------------------------------------------------
def test_ml_model_features_and_prediction():
    agent = get_fundamental_agent()
    records_msft = agent.get_company_records("MSFT")
    ml_result = agent.predict_financial_health(records_msft)

    assert ml_result["status"] == "success"
    assert ml_result["predicted_class"] in ["Healthy", "Moderate Risk", "High Risk"]
    expected_features = [
        "Net Profit Margin", "ROE", "ROA", "Current Ratio", "Debt/Equity Ratio", "Cash Flow from Operating"
    ]
    assert list(ml_result["input_features"].keys()) == expected_features
    assert "explanation" in ml_result
    assert "disclaimer" in ml_result
    assert ml_result["probabilities"] is not None
    total_prob = sum(ml_result["probabilities"].values())
    assert abs(total_prob - 1.0) < 0.05

def test_ml_model_high_risk_prediction():
    agent = get_fundamental_agent()
    records_shldq = agent.get_company_records("SHLDQ")
    ml_result = agent.predict_financial_health(records_shldq)
    # Sears Holdings (SHLDQ) has massive historical deficits & negative equity
    assert ml_result["predicted_class"] == "High Risk"

# -------------------------------------------------------------
# 3. Financial Analysis Section Tests
# -------------------------------------------------------------
def test_revenue_and_earnings_analysis():
    agent = get_fundamental_agent()
    records = agent.get_company_records("MSFT")
    rev_analysis = agent.analyze_revenue_and_earnings(records)

    assert "trend" in rev_analysis
    assert "table" in rev_analysis
    assert len(rev_analysis["table"]) > 0
    latest_row = rev_analysis["table"][-1]
    assert "revenue" in latest_row
    assert "revenue_yoy_growth_percent" in latest_row
    assert "net_income" in latest_row
    assert "ebitda" in latest_row
    assert "summary" in rev_analysis

def test_profitability_analysis():
    agent = get_fundamental_agent()
    records = agent.get_company_records("AAPL")
    prof = agent.analyze_profitability(records)

    assert "table" in prof
    assert "latest_metrics" in prof
    assert "evaluation" in prof
    latest = prof["latest_metrics"]
    assert "gross_profit_margin_percent" in latest
    assert "net_profit_margin_percent" in latest
    assert "roe_percent" in latest
    assert "roa_percent" in latest

def test_debt_and_stability():
    agent = get_fundamental_agent()
    records = agent.get_company_records("MSFT")
    debt = agent.analyze_debt_and_stability(records)

    assert "table" in debt
    assert "latest_metrics" in debt
    assert "strengths" in debt
    assert "industry_context" in debt
    latest = debt["latest_metrics"]
    assert "current_ratio" in latest
    assert "debt_to_equity_ratio" in latest
    assert "operating_cash_flow" in latest

def test_peer_comparison():
    agent = get_fundamental_agent()
    records = agent.get_company_records("MSFT")
    peer_res = agent.analyze_peer_comparison("MSFT", records)

    assert peer_res["category"] == "IT"
    assert len(peer_res["peers"]) >= 3 # AAPL, MSFT, GOOG
    assert "benchmarks" in peer_res
    assert "net_profit_margin_percent" in peer_res["benchmarks"]

def test_missing_and_inconsistent_data_audit():
    agent = get_fundamental_agent()
    # SHLDQ has negative equity
    records_shldq = agent.get_company_records("SHLDQ")
    audit_shldq = agent.detect_missing_and_inconsistent_data(records_shldq, {}, company_symbol="SHLDQ")
    assert any("Negative" in item for item in audit_shldq["issues"])
    assert audit_shldq["company_level"]["negative_equity_count"] >= 4

    # AAPL has clean dataset
    records_aapl = agent.get_company_records("AAPL")
    audit_aapl = agent.detect_missing_and_inconsistent_data(records_aapl, {}, company_symbol="AAPL")
    assert audit_aapl["quality_rating"] == "High Data Integrity"
    assert audit_aapl["company_level"]["missing_values_count"] == 0
    assert audit_aapl["company_level"]["negative_equity_count"] == 0
    assert audit_aapl["company_level"]["missing_years_count"] == 0
    assert "company_level" in audit_aapl
    assert "dataset_level" in audit_aapl

def test_data_quality_missing_values_detected():
    """Verify that missing values in any financial metric are detected on company-specific records."""
    agent = get_fundamental_agent()
    records = agent.get_company_records("AAPL").copy()
    
    # Allow object dtype to test both None, np.nan, and empty string detection
    records["Cash Flow from Operating"] = records["Cash Flow from Operating"].astype(object)

    # Artificially inject missing values into specific metrics
    records.loc[records["Year"] == 2020, "Net Income"] = None
    records.loc[records["Year"] == 2018, "Revenue"] = float("nan")
    records.loc[records["Year"] == 2016, "Cash Flow from Operating"] = "   "

    audit = agent.detect_missing_and_inconsistent_data(records, {}, company_symbol="AAPL_TEST")
    
    # Must detect the 3 missing metric values
    assert audit["company_level"]["missing_values_count"] == 3
    assert any("Net Income" in iss and "2020" in iss for iss in audit["issues"])
    assert any("Revenue" in iss and "2018" in iss for iss in audit["issues"])
    assert any("Cash Flow from Operating" in iss and "2016" in iss for iss in audit["issues"])

    # Must NOT claim zero missing values
    assert "zero missing metric cells" not in audit["audit_summary"].lower()
    assert "3 missing metric value(s)" in audit["audit_summary"]
    assert audit["quality_rating"] != "High Data Integrity"

def test_data_quality_negative_equity_identified():
    """Verify negative equity anomalies are correctly detected and reported."""
    agent = get_fundamental_agent()
    records_shldq = agent.get_company_records("SHLDQ")
    audit_shldq = agent.detect_missing_and_inconsistent_data(records_shldq, {}, company_symbol="SHLDQ")

    assert audit_shldq["company_level"]["negative_equity_count"] >= 4
    assert any("Negative shareholder equity reported in 2018" in iss for iss in audit_shldq["issues"])
    assert any("Negative shareholder equity reported in 2017" in iss for iss in audit_shldq["issues"])
    assert audit_shldq["quality_rating"] == "Caution: Data Inconsistencies Detected"

def test_data_quality_missing_years_detected():
    """Verify that missing chronological fiscal years are detected as reporting gaps."""
    agent = get_fundamental_agent()
    records = agent.get_company_records("AAPL").copy()
    
    # Remove years 2015 and 2018 to create gaps
    records = records[~records["Year"].isin([2015, 2018])].reset_index(drop=True)

    audit = agent.detect_missing_and_inconsistent_data(records, {}, company_symbol="AAPL_GAP")
    assert audit["company_level"]["missing_years_count"] == 2
    assert audit["company_level"]["missing_years"] == [2015, 2018]
    assert any("Historical reporting gap detected: Missing fiscal year(s) [2015, 2018]" in iss for iss in audit["issues"])

def test_data_quality_company_and_dataset_isolation():
    """Verify dataset-level and company-level are reported separately, and other companies do not affect AAPL."""
    agent = get_fundamental_agent()
    
    # Audit Apple
    records_aapl = agent.get_company_records("AAPL")
    audit_aapl = agent.detect_missing_and_inconsistent_data(records_aapl, {}, company_symbol="AAPL")

    # Apple company-level must be 100% clean
    assert audit_aapl["company_level"]["missing_values_count"] == 0
    assert audit_aapl["company_level"]["negative_equity_count"] == 0
    assert audit_aapl["company_level"]["missing_years_count"] == 0
    assert len(audit_aapl["company_level"]["issues"]) == 0
    assert audit_aapl["company_level"]["quality_rating"] == "High Data Integrity"

    # Dataset-level reports the full dataset universe
    assert audit_aapl["dataset_level"]["total_companies"] == 12
    assert audit_aapl["dataset_level"]["total_records"] == 161
    assert audit_aapl["dataset_level"]["missing_values_count"] == 1  # PYPL 2014 Market Cap
    assert audit_aapl["dataset_level"]["completeness_percent"] == 99.97

    # Audit PayPal directly
    records_pypl = agent.get_company_records("PYPL")
    audit_pypl = agent.detect_missing_and_inconsistent_data(records_pypl, {}, company_symbol="PYPL")
    
    # PayPal company-level DOES show its missing Market Cap
    assert audit_pypl["company_level"]["missing_values_count"] == 1
    assert any("Market Cap" in iss and "2014" in iss for iss in audit_pypl["issues"])
    # But Apple's audit was NOT affected by PayPal!
    assert audit_aapl["company_level"]["missing_values_count"] == 0

# -------------------------------------------------------------
# 4. Master Pipeline & Report Generation
# -------------------------------------------------------------
def test_full_analysis_report_generation():
    agent = get_fundamental_agent()
    report = agent.run_analysis(company_name="Apple Inc.", ticker="AAPL", market="NASDAQ")

    assert report["meta"]["ticker"] == "AAPL"
    assert report["meta"]["is_dataset_company"] is True
    assert "ml_financial_health_classification" in report
    assert "overall_fundamental_assessment" in report
    assert "strengths" in report["overall_fundamental_assessment"]
    assert "weaknesses_and_risks" in report["overall_fundamental_assessment"]
    assert "valuation_disclaimer" in report["overall_fundamental_assessment"]
    assert "revenue_and_earnings" in report
    assert "profitability_analysis" in report
    assert "debt_and_financial_stability" in report
    assert "historical_performance" in report
    assert len(report["historical_performance"]["chart_series"]) > 0

# -------------------------------------------------------------
# 5. Research API Integration Tests
# -------------------------------------------------------------
def test_create_and_retrieve_research_report(auth_client):
    create_payload = {
        "company_name": "Microsoft Corporation",
        "ticker": "MSFT",
        "market": "NASDAQ",
        "analysis_period": "1 Year"
    }
    response = auth_client.post("/api/research/", json=create_payload)
    assert response.status_code == 201
    task_data = response.json()
    assert task_data["ticker"] == "MSFT"
    assert task_data["status"] == "completed"
    task_id = task_data["id"]

    # Retrieve report via GET /api/research/{task_id}/report
    report_resp = auth_client.get(f"/api/research/{task_id}/report")
    assert report_resp.status_code == 200
    report_data = report_resp.json()
    assert "company_overview" in report_data
    assert report_data["company_overview"]["ticker"] == "MSFT"
    assert "ml_financial_health_classification" in report_data
    assert report_data["ml_financial_health_classification"]["predicted_class"] in [
        "Healthy", "Moderate Risk", "High Risk"
    ]

# -------------------------------------------------------------
# 6. Peer Comparison Tests (Target Excluded from Benchmarks)
# -------------------------------------------------------------
def test_peer_comparison_excludes_target_company_and_matches_expected():
    """Verify target company (AAPL) is excluded from peer benchmark calculation,
    benchmarks use only comparable peers (GOOG, MSFT), and exact expected values match."""
    agent = get_fundamental_agent()
    records_aapl = agent.get_company_records("AAPL")
    peer_res = agent.analyze_peer_comparison("AAPL", records_aapl)

    # 1. Target company row is preserved in peer table
    target_row = next((p for p in peer_res["peers"] if p["company"] == "AAPL"), None)
    assert target_row is not None
    assert target_row["is_target"] is True

    # 2. Peers list contains AAPL, GOOG, and MSFT
    peer_symbols = [p["company"] for p in peer_res["peers"]]
    assert "AAPL" in peer_symbols
    assert "GOOG" in peer_symbols
    assert "MSFT" in peer_symbols

    # 3. Target company is excluded from the benchmark calculations
    benchmarks = peer_res["benchmarks"]
    assert benchmarks is not None

    # Expected AAPL test result using GOOG and MSFT:
    # Revenue: 240,553 ($M)
    # Net Margin: 28.95%
    # ROE: 33.55%
    # ROA: 18.18%
    # Debt/Equity: 0.18
    # Current Ratio: 2.08
    assert benchmarks["revenue"] == 240553.0
    assert benchmarks["net_profit_margin_percent"] == 28.95
    assert benchmarks["roe_percent"] == 33.55
    assert benchmarks["roa_percent"] == 18.18
    assert benchmarks["debt_to_equity_ratio"] == 0.18
    assert benchmarks["current_ratio"] == 2.08

    # Verify AAPL's own values were NOT factored in (AAPL ROE was 196.96%, if included average would be ~88%)
    assert benchmarks["roe_percent"] < 50.0

    # 4. Commentary references peer-only benchmarks
    assert "against comparable peers" in peer_res["commentary"]
    assert "28.9%" in peer_res["commentary"] or "33.5%" in peer_res["commentary"]

def test_peer_comparison_single_company_sector_handles_gracefully():
    """Verify that when a target company has no cohort peers, benchmarks return None without misleading values."""
    agent = get_fundamental_agent()
    records_amzn = agent.get_company_records("AMZN")
    peer_res = agent.analyze_peer_comparison("AMZN", records_amzn)

    assert len(peer_res["peers"]) == 1
    assert peer_res["peers"][0]["company"] == "AMZN"
    assert peer_res["peers"][0]["is_target"] is True

    # All benchmark metrics must be None to prevent misleading averages
    benchmarks = peer_res["benchmarks"]
    for m in ["revenue", "net_profit_margin_percent", "roe_percent", "roa_percent", "debt_to_equity_ratio", "current_ratio"]:
        assert benchmarks[m] is None

    # Commentary explains target company is the sole representative
    assert "sole designated representative" in peer_res["commentary"].lower()
