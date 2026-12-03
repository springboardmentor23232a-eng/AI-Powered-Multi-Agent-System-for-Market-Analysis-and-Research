import sys
import os
sys.path.insert(0, os.path.abspath(os.path.dirname(__file__)))

from fastapi.testclient import TestClient
from app.main import app
from app.utils.technical_agent import analyze_technicals
from app.routes.dashboard_routes import generate_synthesis_report

client = TestClient(app)


def test_module_4():
    print("=" * 70)
    print("MODULE 4: TECHNICAL ANALYSIS AGENT VERIFICATION SUITE")
    print("=" * 70)

    # 1. Direct agent test on INFY.NS
    res_in = analyze_technicals("INFY.NS", "1y")
    assert res_in["ticker"] == "INFY.NS"
    assert res_in["model_used"] == "Random Forest Classifier", f"Expected Random Forest, got {res_in['model_used']}"
    assert res_in["currency_symbol"] == "₹"
    assert res_in["trend_verdict"] in ("Upward Trend", "Downward Trend", "Mixed Signals")
    assert "Technical indicators describe historical market conditions" in res_in["disclaimer"]
    assert res_in["moving_averages"]["sma_20"] is not None
    assert res_in["moving_averages"]["sma_50"] is not None
    assert res_in["moving_averages"]["ema_12"] is not None
    assert res_in["oscillators"]["rsi_14"] is not None
    assert res_in["oscillators"]["macd_line"] is not None
    assert res_in["volatility"]["volatility_20d_pct"] is not None
    assert len(res_in["conditions"]) >= 4
    assert len(res_in["chart_series"]) > 100
    print(f"[PASS 1] INFY.NS Technicals: {res_in['trend_verdict']} ({res_in['confidence_score']}) | RSI={res_in['oscillators']['rsi_14']}")

    # 2. Direct agent test on AAPL
    res_us = analyze_technicals("AAPL", "6mo")
    assert res_us["ticker"] == "AAPL"
    assert res_us["currency_symbol"] == "$"
    assert len(res_us["chart_series"]) >= 100
    print(f"[PASS 2] AAPL Technicals: {res_us['trend_verdict']} ({res_us['confidence_score']}) | Vol={res_us['volatility']['volatility_20d_pct']}%")

    # 3. API Endpoint test
    resp = client.get("/api/stocks/INFY.NS/technical?period=1y")
    assert resp.status_code == 200, f"Unexpected status: {resp.status_code} {resp.text}"
    data = resp.json()
    assert data["ticker"] == "INFY.NS"
    assert "chart_series" in data and len(data["chart_series"]) > 0
    print("[PASS 3] GET /api/stocks/INFY.NS/technical -> HTTP 200 OK")

    # 4. Synthesis Report & DB payload test
    company, summary, content, limitations, f_res, f_err, t_res, t_err = generate_synthesis_report("INFY.NS", "NSE", "6 Months")
    assert "### 3. Technical Analysis\n" in content
    assert "### 3. Technical Analysis [COMING SOON]" not in content
    assert "Technical Trend Verdict" in content
    assert t_res is not None and t_err is None
    print("[PASS 4] Synthesis report includes live '### 3. Technical Analysis' & DB payload")

    print("\nALL MODULE 4 TESTS PASSED!")


if __name__ == "__main__":
    test_module_4()
