import json

from app.models.research_report import ResearchReport
from app.models.research_task import ResearchTask
from app.services.report_pdf import render_pdf_report
from app.services.research_engine import render_markdown_report
from tests.test_research import get_auth_token


def _sample_content() -> dict:
    return {
        "meta": {
            "task_id": 101,
            "ticker": "AAPL",
            "company_name": "Apple Inc.",
            "market": "NASDAQ",
            "analysis_period": "1 Year",
            "generated_at": "2026-12-20T10:00:00+00:00",
            "pipeline_version": "LangGraph-Supervisor-Full-Suite",
        },
        "executive_summary": "Apple shows resilient margins with moderate valuation risk.",
        "company_overview": "Apple Inc. designs smartphones, personal computers, and services.",
        "market_metrics": {
            "current_price": 225.5,
            "currency": "USD",
            "period_change_pct": 14.2,
            "market_cap": 3_400_000_000_000,
            "fifty_two_week_low": 165.0,
            "fifty_two_week_high": 237.0,
            "sector": "Technology",
            "industry": "Consumer Electronics",
            "beta": 1.18,
        },
        "fundamental_analysis": {
            "explanation": "Strong profitability and healthy balance sheet.",
            "revenue_and_earnings": {
                "latest_revenue": 391_000_000_000,
                "revenue_yoy_growth_pct": 5.2,
                "latest_net_income": 94_000_000_000,
                "earnings_yoy_growth_pct": 6.1,
            },
            "profitability": {"gross_margin_pct": 46.2, "operating_margin_pct": 31.1, "net_margin_pct": 24.0, "roa_pct": 26.5},
            "debt_and_stability": {"debt_to_equity": 1.45, "current_ratio": 0.99, "free_cash_flow": 108_000_000_000},
            "financial_ratios": {"pe_ratio": {"value": 34.2}, "pb_ratio": {"value": 45.0}, "roe_pct": {"value": 147.0}},
        },
        "technical_analysis": {
            "explanation": "Price remains above SMA-50 and SMA-200.",
            "trend_summary": {"overall_signal": "Upward Trend"},
            "latest_indicators": {"sma_20": 220.1, "sma_50": 212.5, "sma_200": 195.8, "ema_12": 222.0, "ema_26": 217.4, "ema_50": 211.0, "rsi_14": 61.5, "macd": 4.6, "macd_signal": 3.2, "macd_histogram": 1.4},
            "volatility": {"annualized_volatility_pct": 21.8, "volatility_regime": "Moderate"},
        },
        "news_sentiment": {
            "explanation": "Mostly constructive services growth coverage.",
            "overall_sentiment": "Positive",
            "articles": [
                {
                    "title": "Apple services revenue sets quarterly record",
                    "publisher": "Reuters",
                    "sentiment": "Positive",
                    "published_at": "2026-12-18T12:00:00Z",
                    "source_url": "https://example.com/apple-services",
                }
            ],
        },
        "risk_assessment": {
            "overall_risk_level": "Moderate",
            "explanation": "Elevated P/E multiple balanced by strong free cash flow.",
            "risk_metrics": {"annualized_volatility_pct": 21.8, "max_drawdown_pct": -14.3, "daily_var_95_pct": -2.1, "annualized_sharpe_proxy": 0.85},
            "alternative_scenarios": [
                {"scenario": "Bull Case", "assumption": "AI upgrades accelerate cycle", "implication": "Revenue expansion"},
                {"scenario": "Base Case", "assumption": "Steady services growth", "implication": "Range-bound multiple"},
                {"scenario": "Bear Case", "assumption": "Regulatory headwinds", "implication": "Multiple compression"},
            ],
        },
        "conflicting_findings": [
            {"title": "High Valuation vs. Moderate Growth", "severity": "Moderate", "description": "P/E exceeds 34x while YoY revenue grew 5.2%."}
        ],
        "epistemic_classification": {
            "factual_data": ["Current Price: USD 225.5", "Market Cap: 3.4T"],
            "calculated_metrics": ["P/E=34.2", "RSI-14=61.5"],
            "ai_interpretations": ["Executive Summary", "Overall Risk: Moderate"],
        },
        "data_quality": {"quality_status": "VALID", "valid_rows": 252, "total_raw_rows": 252},
        "sources": [
            {
                "source_type": "MARKET_OHLCV",
                "title": "Yahoo Finance OHLCV",
                "source_url": "https://finance.yahoo.com/quote/AAPL",
                "published_at": "2026-12-19",
                "retrieved_at": "2026-12-20T10:00:00Z",
            }
        ],
        "limitations": ["Automated analysis is for informational purposes only."],
    }


def test_markdown_and_pdf_render_with_epistemic_labels():
    task = ResearchTask(
        task_id=101,
        user_id=1,
        company_name="Apple Inc.",
        ticker="AAPL",
        market="NASDAQ",
        analysis_period="1 Year",
        status="Completed",
    )
    content = _sample_content()

    md = render_markdown_report(task, content)
    assert "[FACTUAL DATA]" in md
    assert "[CALCULATED]" in md
    assert "[AI INTERPRETATION]" in md
    assert "Apple services revenue sets quarterly record" in md
    assert "High Valuation vs. Moderate Growth" in md
    assert "Epistemic Classification Summary" in md

    pdf_bytes = render_pdf_report(task, content)
    assert pdf_bytes.startswith(b"%PDF-")
    assert len(pdf_bytes) > 1500


def test_pdf_and_markdown_export_endpoints(client, db_session):
    token = get_auth_token(client, "export_user@example.com")
    headers = {"Authorization": f"Bearer {token}"}

    me = client.get("/api/auth/me", headers=headers)
    user_id = me.json()["user_id"]

    task = ResearchTask(
        user_id=user_id,
        company_name="Apple Inc.",
        ticker="AAPL",
        market="NASDAQ",
        analysis_period="1 Year",
        status="Completed",
    )
    db_session.add(task)
    db_session.commit()
    db_session.refresh(task)

    report = ResearchReport(
        task_id=task.task_id,
        report_content=json.dumps(_sample_content()),
        summary="Apple summary",
        limitations="Informational only.",
    )
    db_session.add(report)
    db_session.commit()

    pdf_res = client.get(f"/api/research/{task.task_id}/export/pdf", headers=headers)
    assert pdf_res.status_code == 200
    assert pdf_res.headers["content-type"] == "application/pdf"
    assert pdf_res.content.startswith(b"%PDF-")
    assert "AAPL_NASDAQ_research_report.pdf" in pdf_res.headers["content-disposition"]

    md_res = client.get(f"/api/research/{task.task_id}/export/markdown", headers=headers)
    assert md_res.status_code == 200
    assert "text/markdown" in md_res.headers["content-type"]
    assert "[FACTUAL DATA]" in md_res.text
    assert "[AI INTERPRETATION]" in md_res.text
