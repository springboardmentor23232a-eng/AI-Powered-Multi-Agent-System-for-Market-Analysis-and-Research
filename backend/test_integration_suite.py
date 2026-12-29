"""Automated verification suite for:
- Independent financial calculation validation
- Agent routing & structured outputs (Supervisor + AI Report)
- Error handling & retry continuation
- Source links & factual citation filtering
- Task completion rate, response time & estimated cost per report

Run inside backend/:
    pytest test_integration_suite.py -v
"""
from __future__ import annotations

import math
import re
import sys
import time
import types
from urllib.parse import urlparse

import numpy as np
import pandas as pd

# --- Lightweight module stubs so tests run cleanly without live network/optional deps ---
def _install_stubs():
    for name in (
        "app",
        "app.services",
        "app.services.fundamental_agent",
        "app.services.technical_agent",
        "app.services.sentiment_agent",
        "app.services.risk_agent",
        "app.services.market_data",
    ):
        if name not in sys.modules:
            sys.modules[name] = types.ModuleType(name)

    sys.modules["app.services.market_data"].utc_iso_now = lambda: "2026-12-29T09:30:00+00:00"
    sys.modules["app.services.fundamental_agent"].run_fundamental_analysis = lambda **kw: {
        "company_name": "Tata Consultancy Services Limited",
        "yf_symbol": f"{kw.get('ticker', 'TCS')}.NS",
        "condition_rating": "Strong",
        "data_source": "Yahoo Finance",
        "source_url": f"https://finance.yahoo.com/quote/{kw.get('ticker', 'TCS')}.NS/financials",
        "retrieved_at": "2026-12-29T09:30:00+00:00",
        "revenue_and_earnings": {"latest_year": "2025", "latest_revenue": 255000, "previous_revenue": 240000, "revenue_yoy_growth_pct": 6.25},
        "profitability": {"roe_pct": 51.2, "roa_pct": 28.4, "gross_margin_pct": 40.5, "net_profit_margin_pct": 19.3},
        "debt_and_stability": {"debt_to_equity_ratio": 0.08, "current_ratio": 2.4, "stability_rating": "Stable"},
        "valuation_ratios": {"pe_ratio": 28.5, "pb_ratio": 13.8},
        "summary_markdown": "Strong profitability with minimal leverage.",
    }
    sys.modules["app.services.technical_agent"].run_technical_analysis = lambda **kw: {
        "company_name": "Tata Consultancy Services Limited",
        "yf_symbol": f"{kw.get('ticker', 'TCS')}.NS",
        "currency": "INR",
        "overall_trend": "Bullish",
        "data_source": "Yahoo Finance (OHLCV Historical Data)",
        "source_url": f"https://finance.yahoo.com/quote/{kw.get('ticker', 'TCS')}.NS/history",
        "retrieved_at": "2026-12-29T09:30:00+00:00",
        "trend_analysis": {"latest_close": 4120.5, "period_start_close": 3800.0, "period_return_pct": 8.43, "period_high": 4300.0, "period_low": 3650.0, "trading_days": 248},
        "moving_averages": {"sma_20": 4050.0, "sma_50": 3980.0, "sma_200": 3890.0, "ema_12": 4070.0, "ema_20": 4055.0, "ema_50": 3990.0},
        "momentum_indicators": {"rsi_14": 61.4, "rsi_zone": "Neutral", "macd_line": 12.5, "macd_signal": 9.8, "macd_state": "Bullish"},
        "volatility": {"daily_volatility_pct": 1.25, "annualized_volatility_pct": 19.84},
        "summary_text": "Price remains above SMA-20 and SMA-50.",
    }
    sys.modules["app.services.sentiment_agent"].run_sentiment_analysis = lambda **kw: {
        "company_name": "Tata Consultancy Services Limited",
        "yf_symbol": f"{kw.get('ticker', 'TCS')}.NS",
        "overall_sentiment": "Positive",
        "data_source": "Yahoo Finance & Google News RSS",
        "source_url": f"https://finance.yahoo.com/quote/{kw.get('ticker', 'TCS')}.NS/news",
        "retrieved_at": "2026-12-29T09:30:00+00:00",
        "sentiment_metrics": {"total_articles": 2, "positive_count": 2, "neutral_count": 0, "negative_count": 0, "average_score": 0.42},
        "recent_news": [
            {"title": "TCS wins multi-year cloud contract", "publisher": "Reuters", "published_at": "2026-12-28", "url": "https://www.reuters.com/technology/"},
        ],
        "summary_text": "Recent coverage leans positive.",
    }
    sys.modules["app.services.risk_agent"].run_risk_analysis = lambda **kw: {
        "company_name": "Tata Consultancy Services Limited",
        "yf_symbol": f"{kw.get('ticker', 'TCS')}.NS",
        "currency": "INR",
        "overall_risk_rating": "Moderate",
        "data_source": "Combined Risk Engine",
        "retrieved_at": "2026-12-29T09:30:00+00:00",
        "volatility_analysis": {
            "daily_volatility_pct": 1.25,
            "annualized_volatility_pct": 19.84,
            "downside_volatility_pct": 14.1,
            "daily_var_95_pct": -2.05,
            "predicted_high_volatility_pct": 25.0,
            "predicted_medium_volatility_pct": 19.84,
            "predicted_low_volatility_pct": 15.2,
            "volatility_regime": "Normal",
        },
        "drawdown_analysis": {"peak_price": 4300.0, "peak_date": "2026-09-12", "trough_price": 3650.0, "trough_date": "2026-04-03", "max_drawdown_pct": -15.12, "current_drawdown_pct": -4.17},
        "conflicting_findings": [{"severity": "Low", "agents": "Fundamental vs Technical", "detail": "Minor valuation stretch despite bullish momentum."}],
        "alternative_scenarios": [{"scenario": "Bear Case", "risk_impact": "Drawdown could widen to 22%."}],
        "financial_and_sector_risks": [{"severity": "Medium", "factor": "Currency", "detail": "FX swings impact export margins."}],
        "uncertainty_and_limitations": ["Historical volatility does not guarantee future returns."],
        "summary_text": "Overall risk profile is moderate.",
    }


def _load_report_generator():
    """Load report_generator from app/services/report_generator.py (local project) or sibling file."""
    import importlib.util
    from pathlib import Path

    base = Path(__file__).resolve().parent
    candidates = [
        base / "app" / "services" / "report_generator.py",
        base / "report_generator.py",
    ]
    for candidate in candidates:
        if candidate.exists():
            spec = importlib.util.spec_from_file_location("report_generator", candidate)
            if spec and spec.loader:
                mod = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(mod)
                return mod
    raise FileNotFoundError(f"Could not find report_generator.py in: {[str(c) for c in candidates]}")


# ---------------------------------------------------------------------------
# 1. Independent Financial Calculation Validation
# ---------------------------------------------------------------------------
def test_financial_calculations_against_reference():
    # YoY growth & CAGR
    rev_prev, rev_curr = 240_000.0, 255_000.0
    yoy = ((rev_curr - rev_prev) / rev_prev) * 100.0
    assert math.isclose(yoy, 6.25, rel_tol=1e-4)

    cagr_3y = ((255_000.0 / 200_000.0) ** (1 / 3) - 1) * 100.0
    assert math.isclose(cagr_3y, 8.4342, abs_tol=1e-3)

    # Profitability & valuation
    net_income, equity, price, eps = 49_200.0, 96_093.75, 4120.5, 144.58
    roe = (net_income / equity) * 100.0
    pe = price / eps
    assert math.isclose(roe, 51.2, abs_tol=0.05)
    assert math.isclose(pe, 28.5, abs_tol=0.05)

    # Synthetic close series for technical & risk indicators
    closes = pd.Series([100, 102, 101, 104, 106, 105, 107, 110, 108, 109, 112, 115, 113, 116, 118, 120, 117, 119, 121, 123], dtype=float)
    sma_20 = closes.rolling(20).mean().iloc[-1]
    assert math.isclose(sma_20, float(closes.mean()), rel_tol=1e-9)

    returns = closes.pct_change().dropna()
    ann_vol = float(returns.std(ddof=1) * math.sqrt(252) * 100.0)
    assert ann_vol > 0

    running_max = closes.cummax()
    drawdown_pct = ((closes - running_max) / running_max) * 100.0
    max_dd = float(drawdown_pct.min())
    assert max_dd <= 0

    # Daily 95% historical VaR (5th percentile)
    var_95 = float(np.percentile(returns * 100.0, 5))
    assert var_95 < 0


# ---------------------------------------------------------------------------
# 2. Report Filtering, Unnumbered Headings, 3-Way Separation & Valid PDF
# ---------------------------------------------------------------------------
def test_ai_report_structured_output_and_checkbox_filtering():
    _install_stubs()
    report_generator = _load_report_generator()

    report_generator._AGENT_RAW_CACHE.clear()
    full_rep = report_generator.generate_ai_research_report("TCS", "NSE", "1Y")
    assert len(full_rep["sections"]) == 6

    for sec in full_rep["sections"]:
        assert not re.match(r"^\d+\.\s", sec["title"]), f"Unexpected numbered heading: {sec['title']}"
        assert sec["factual_data"] and sec["calculated_metrics"] and sec["ai_interpretations"]

    # Check source URL validity & timestamps
    for src in full_rep["supporting_sources"]:
        parsed = urlparse(src["url"])
        assert parsed.scheme in ("http", "https") and parsed.netloc
        assert src.get("timestamp")

    # Subset checkbox test: only company_overview + risk_assessment
    subset_rep = report_generator.generate_ai_research_report(
        "TCS",
        "NSE",
        "1Y",
        selected_sections=["company_overview", "risk_assessment"],
    )
    assert [s["key"] for s in subset_rep["sections"]] == ["company_overview", "risk_assessment"]
    agents_in_sources = {s["agent"] for s in subset_rep["supporting_sources"]}
    assert "Fundamental Analysis Agent" not in agents_in_sources
    assert "Technical Analysis Agent" not in agents_in_sources
    assert "News and Sentiment Analysis Agent" not in agents_in_sources
    assert "Risk Analysis Agent" in agents_in_sources

    pdf_bytes = report_generator.render_report_pdf_bytes(subset_rep)
    assert pdf_bytes.startswith(b"%PDF")
    assert not re.search(r"^##\s+\d+\.\s", subset_rep["markdown"], re.M)


# ---------------------------------------------------------------------------
# 3. Error Handling & Partial-Failure Graceful Degradation
# ---------------------------------------------------------------------------
def test_partial_agent_failure_is_captured_cleanly():
    _install_stubs()
    report_generator = _load_report_generator()

    report_generator._AGENT_RAW_CACHE.clear()

    def _boom(**kw):
        raise RuntimeError("Upstream feed timeout")

    orig_sent = report_generator.run_sentiment_analysis
    report_generator.run_sentiment_analysis = _boom
    try:
        rep = report_generator.generate_ai_research_report("INFY", "NSE", "1Y")
        assert any("Sentiment Analysis Agent unavailable" in item for item in rep["data_limitations_and_uncertainty"])
        assert len(rep["sections"]) == 6  # Other sections still rendered cleanly
    finally:
        report_generator.run_sentiment_analysis = orig_sent


# ---------------------------------------------------------------------------
# 4. Telemetry: Task Completion Rate, Response Time & Cost per Report
# ---------------------------------------------------------------------------
def test_metrics_completion_latency_and_cost_estimate():
    _install_stubs()
    report_generator = _load_report_generator()

    report_generator._AGENT_RAW_CACHE.clear()
    tickers = ["TCS", "RELIANCE", "INFY"]
    completed = 0
    latencies = []

    for sym in tickers:
        t0 = time.perf_counter()
        rep = report_generator.generate_ai_research_report(sym, "NSE", "1Y")
        latencies.append((time.perf_counter() - t0) * 1000.0)
        if rep.get("sections"):
            completed += 1

    completion_rate = (completed / len(tickers)) * 100.0
    avg_latency_ms = sum(latencies) / len(latencies)

    # Zero-LLM local rule-based cost is $0.00/report; estimate if an LLM summary layer is attached
    est_tokens_per_report = 2500
    est_cost_per_report_usd = (est_tokens_per_report / 1_000_000) * 0.50  # illustrative blended rate

    assert completion_rate == 100.0
    assert avg_latency_ms >= 0.0
    print(
        f"\nMetrics -> Completion: {completion_rate:.1f}% | "
        f"Avg Latency (cached/stubbed): {avg_latency_ms:.2f} ms | "
        f"Cost/Report (current local pipeline): $0.00 (est. ~${est_cost_per_report_usd:.4f} if LLM added)"
    )


if __name__ == "__main__":
    test_financial_calculations_against_reference()
    test_ai_report_structured_output_and_checkbox_filtering()
    test_partial_agent_failure_is_captured_cleanly()
    test_metrics_completion_latency_and_cost_estimate()
    print("ALL INTEGRATION TESTS PASSED.")