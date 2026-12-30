"""Deterministic evaluation metrics for multi-agent research quality and reliability."""

import math
from typing import Any


def _finite_number(value: Any) -> float | None:
    """Return the value as a finite float, or None for missing/NaN/Infinity/non-numeric input."""
    if value is None or isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    try:
        num = float(value)
    except (TypeError, ValueError):
        return None
    return num if math.isfinite(num) else None


def compute_evaluation_metrics(
    agent_outputs: dict[str, dict[str, Any]],
    report_content: dict[str, Any],
    sources: list[dict[str, Any]],
    retry_counts: dict[str, int] | None = None,
    workflow_warnings: list[str] | None = None,
    response_time_seconds: float = 0.0,
) -> dict[str, Any]:
    """Compute transparent quality, accuracy, citation, reliability, and cost metrics."""
    # 1. Calculation accuracy: cross-check deterministic formulas across numerical outputs
    checks_total = 0
    checks_passed = 0

    fund_metrics = (agent_outputs.get("fundamental") or {}).get("financial_metrics") or {}
    rev = _finite_number(fund_metrics.get("revenue"))
    ni = _finite_number(fund_metrics.get("net_income"))
    pm = _finite_number(fund_metrics.get("profit_margin"))
    if rev is not None and rev != 0.0 and ni is not None and pm is not None:
        checks_total += 1
        # Profit margin is stored rounded to 4 dp; tolerate that drift while still
        # flagging genuinely divergent margins (>= ~2% relative error).
        if math.isclose((ni / rev), pm, rel_tol=0.02, abs_tol=1e-3):
            checks_passed += 1

    tech_ind = (agent_outputs.get("technical") or {}).get("indicator_values") or {}
    macd = _finite_number(tech_ind.get("macd"))
    macd_sig = _finite_number(tech_ind.get("macd_signal"))
    macd_hist = _finite_number(tech_ind.get("macd_histogram"))
    if macd is not None and macd_sig is not None and macd_hist is not None:
        checks_total += 1
        # Each MACD component is rounded to 4 dp before persistence; allow that drift.
        if math.isclose((macd - macd_sig), macd_hist, rel_tol=0.02, abs_tol=1e-2):
            checks_passed += 1

    risk_out = agent_outputs.get("risk") or {}
    risk_score = _finite_number(risk_out.get("risk_score"))
    finite_contributions = []
    for factor in risk_out.get("risk_factors") or []:
        if isinstance(factor, dict):
            contribution = _finite_number(factor.get("score_contribution"))
            if contribution is not None:
                finite_contributions.append(contribution)
    if risk_score is not None and finite_contributions:
        checks_total += 1
        factor_sum = sum(finite_contributions)
        expected_bounded = round(min(100.0, max(0.0, factor_sum)), 2)
        if math.isclose(expected_bounded, risk_score, abs_tol=0.5):
            checks_passed += 1

    calc_accuracy_pct = round((checks_passed / checks_total) * 100.0, 2) if checks_total > 0 else 100.0

    # 2. Citation coverage & correctness (relevance-aware)
    def _company_tokens() -> set[str]:
        tokens: set[str] = set()
        ticker = str(report_content.get("ticker") or "").strip().upper()
        if ticker:
            tokens.add(ticker.lower())
            root = ticker.split(".")[0]
            if root:
                tokens.add(root.lower())
        for word in str(report_content.get("company_name") or "").replace(",", " ").split():
            cleaned = word.strip(".,:;()").lower()
            if len(cleaned) > 3:
                tokens.add(cleaned)
        return {t for t in tokens if len(t) >= 2}

    tokens = _company_tokens()

    def _source_is_relevant(src: dict) -> bool:
        """News/announcement sources must reference the analysed company to count.

        Market-data and financials sources are fetched per-ticker and are always
        relevant. When no company identity is available in the report content,
        relevance cannot be judged and news sources are conservatively accepted.
        """
        source_type = str(src.get("source_type") or "")
        if source_type not in ("news", "announcement"):
            return True
        if not tokens:
            return True
        haystack = f"{src.get('title') or ''} {src.get('source_url') or ''}".lower()
        return any(token in haystack for token in tokens)

    expected_claims = 0
    covered_claims = 0
    if (agent_outputs.get("fundamental") or {}).get("status") == "completed":
        expected_claims += 1
        if any(s.get("source_type") == "financials" for s in sources):
            covered_claims += 1
    if (agent_outputs.get("technical") or {}).get("status") == "completed":
        expected_claims += 1
        if any(s.get("source_type") == "market_data" for s in sources):
            covered_claims += 1
    news_out = agent_outputs.get("news") or {}
    news_items_count = (
        len(news_out.get("positive_news") or [])
        + len(news_out.get("negative_news") or [])
        + len(news_out.get("neutral_news") or [])
    )
    if news_items_count > 0:
        expected_claims += news_items_count
        relevant_news_sources = [
            s
            for s in sources
            if s.get("source_type") in ("news", "announcement") and _source_is_relevant(s)
        ]
        covered_claims += min(news_items_count, len(relevant_news_sources))

    citation_coverage_pct = (
        round((covered_claims / expected_claims) * 100.0, 2) if expected_claims > 0 else 100.0
    )

    def _source_is_structurally_valid(src: dict) -> bool:
        has_title = bool(src.get("title"))
        has_ts = bool(src.get("retrieved_at"))
        has_hash = bool(src.get("content_hash"))
        url = str(src.get("source_url") or "")
        has_url = url.startswith("http://") or url.startswith("https://")
        return has_title and has_ts and has_hash and has_url

    valid_relevant_sources = sum(
        1 for src in sources if _source_is_structurally_valid(src) and _source_is_relevant(src)
    )
    citation_correctness_pct = (
        round((valid_relevant_sources / len(sources)) * 100.0, 2) if sources else 0.0
    )

    # 3. Agent completion rate
    expected_agents = ["fundamental", "technical", "news", "risk"]
    completed_agents = sum(
        1 for name in expected_agents if (agent_outputs.get(name) or {}).get("status") == "completed"
    )
    agent_completion_rate_pct = round((completed_agents / len(expected_agents)) * 100.0, 2)

    # 4. Error recovery summary
    total_retries = sum((retry_counts or {}).values())
    warnings_count = len(workflow_warnings or [])
    if total_retries == 0 and warnings_count == 0 and completed_agents == len(expected_agents):
        error_recovery = "clean_execution"
    elif completed_agents > 0 and (total_retries > 0 or warnings_count > 0):
        error_recovery = f"recovered_gracefully (retries={total_retries}, warnings={warnings_count})"
    else:
        error_recovery = "failed"

    # 5. Operational cost (local Ollama is free; estimate paid API usage)
    llm_agents = sum(
        1 for name in expected_agents if (agent_outputs.get(name) or {}).get("generation_mode") == "llm"
    )
    if report_content.get("generation_mode") == "llm":
        llm_agents += 1
    model_names = [
        str((agent_outputs.get(name) or {}).get("llm_model") or "").lower()
        for name in expected_agents
    ]
    model_names += [
        str(meta.get("llm_model") or "").lower()
        for meta in (report_content.get("agent_execution_modes") or {}).values()
    ]
    local_llm = any(
        any(
            tok in model
            for tok in (
                "llama",
                "ollama",
                "qwen",
                "mistral",
                "gemma",
                "phi",
                "deepseek",
                # Open-weight models served under an openai/ namespace (e.g.
                # Groq's openai/gpt-oss-120b) carry no per-token licence cost,
                # so they are treated like the other local/open-weight families.
                "gpt-oss",
            )
        )
        for model in model_names
    )
    operational_cost_usd = 0.0 if local_llm else round(llm_agents * 0.002, 4)

    # 6. Report completeness across required sections
    required_sections = [
        "executive_summary",
        "company_overview",
        "fundamental_analysis",
        "technical_analysis",
        "news_and_sentiment_analysis",
        "risk_assessment",
        "conflicting_evidence",
        "bullish_factors",
        "bearish_factors",
        "missing_information",
        "data_source_references",
        "research_timestamp",
        "overall_research_conclusion",
        "disclaimer",
    ]
    present_sections = 0
    for field in required_sections:
        val = report_content.get(field)
        if val is not None and val != "":
            present_sections += 1
    report_completeness_pct = round((present_sections / len(required_sections)) * 100.0, 2)

    safe_elapsed = round(float(response_time_seconds), 3) if math.isfinite(response_time_seconds) else 0.0

    return {
        "calculation_accuracy_pct": calc_accuracy_pct,
        "calculation_checks": f"{checks_passed}/{checks_total} verified" if checks_total else "N/A",
        "citation_coverage_pct": citation_coverage_pct,
        "citation_correctness_pct": citation_correctness_pct,
        "agent_completion_rate_pct": agent_completion_rate_pct,
        "error_recovery": error_recovery,
        "response_time_seconds": safe_elapsed,
        "operational_cost_usd": operational_cost_usd,
        "report_completeness_pct": report_completeness_pct,
    }
