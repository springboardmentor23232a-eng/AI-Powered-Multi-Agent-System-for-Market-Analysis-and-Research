import pytest

from app.services.evaluation_service import evaluate_calculation_accuracy, run_full_evaluation


def test_evaluation_calculation_accuracy_is_100_percent():
    res = evaluate_calculation_accuracy()
    assert res["accuracy_pct"] == 100.0
    assert res["passed"] == res["total"]
    assert res["total"] >= 5


@pytest.mark.asyncio
async def test_full_evaluation_pipeline_metrics():
    results = await run_full_evaluation()

    assert results["calculation_accuracy"]["accuracy_pct"] == 100.0
    assert results["report_quality"]["completeness_pct"] == 100.0
    assert results["report_quality"]["citation_coverage_pct"] == 100.0
    assert results["report_quality"]["citation_correctness_pct"] == 100.0
    assert results["report_quality"]["agent_completion_rate_pct"] == 100.0
    assert results["performance"]["pdf_valid_header"] is True
    assert results["performance"]["markdown_bytes"] > 500
    assert results["error_recovery"]["bounded_retry_triggered"] is True
    assert results["error_recovery"]["recovered_successfully"] is True
    assert results["operational_cost"]["llm_token_cost_usd_per_report"] == 0.0

