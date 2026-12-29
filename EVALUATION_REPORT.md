# Multi-Agent Stock Research Analyst — Evaluation Report

**Generated At:** 2026-12-29T12:38:24.650839+00:00

## Summary Scorecard

| Metric | Measured Value | Target | Status |
| --- | --- | --- | --- |
| Calculation Accuracy | 100.0% (5/5) | 100% | PASS |
| Citation Coverage | 100.0% | >= 90% | PASS |
| Citation Correctness | 100.0% (3/3 valid URLs) | >= 90% | PASS |
| Agent Completion Rate | 100.0% (6/6) | 100% | PASS |
| Report Completeness | 100.0% (11/11 sections) | 100% | PASS |
| Error Recovery (LangGraph Retry) | Recovered (2 attempts) | Recovered | PASS |
| End-to-End Response Time (benchmark) | 950.67 ms | < 5000 ms | PASS |
| Operational Cost per Report | $0.00 | Minimal | PASS |

## Calculation Accuracy Details

| Metric | Expected | Actual | Match |
| --- | --- | --- | --- |
| P/E Ratio | 20.0 | 20.0 | PASS |
| P/B Ratio | 4.0 | 4.0 | PASS |
| ROE (%) | 20.0 | 20.0 | PASS |
| SMA-5 | 103.0 | 103.0 | PASS |
| Max Drawdown (%) | -25.0 | -25.0 | PASS |

## Export Verification
- **Markdown Report Size:** 7,660 bytes
- **PDF Report Size:** 9,952 bytes (`valid_header=True`)

## Operational Cost Notes
- Uses deterministic Python calculations, LangGraph orchestration, and open market/news feeds (zero paid LLM API calls required).

## Raw JSON Snapshot
```json
{
  "calculation_accuracy": {
    "checks": [
      {
        "metric": "P/E Ratio",
        "expected": 20.0,
        "actual": 20.0,
        "match": true
      },
      {
        "metric": "P/B Ratio",
        "expected": 4.0,
        "actual": 4.0,
        "match": true
      },
      {
        "metric": "ROE (%)",
        "expected": 20.0,
        "actual": 20.0,
        "match": true
      },
      {
        "metric": "SMA-5",
        "expected": 103.0,
        "actual": 103.0,
        "match": true
      },
      {
        "metric": "Max Drawdown (%)",
        "expected": -25.0,
        "actual": -25.0,
        "match": true
      }
    ],
    "passed": 5,
    "total": 5,
    "accuracy_pct": 100.0
  },
  "report_quality": {
    "completeness_pct": 100.0,
    "present_sections": 11,
    "required_sections": 11,
    "total_sources": 3,
    "valid_url_sources": 3,
    "hashed_sources": 3,
    "timestamped_sources": 3,
    "citation_coverage_pct": 100.0,
    "citation_correctness_pct": 100.0,
    "agent_completion_rate_pct": 100.0,
    "active_agents_count": 6,
    "completed_agents_count": 6
  },
  "performance": {
    "total_pipeline_ms": 950.67,
    "markdown_bytes": 7660,
    "pdf_bytes": 9952,
    "pdf_valid_header": true
  },
  "error_recovery": {
    "bounded_retry_triggered": true,
    "attempts_used": 2,
    "recovered_successfully": true
  },
  "operational_cost": {
    "llm_token_cost_usd_per_report": 0.0,
    "external_api_cost_usd_per_report": 0.0,
    "notes": "Uses deterministic Python calculations, LangGraph orchestration, and open market/news feeds (zero paid LLM API calls required)."
  }
}
```