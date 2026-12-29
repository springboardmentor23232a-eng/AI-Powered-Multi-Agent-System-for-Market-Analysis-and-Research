from datetime import datetime, timezone
import json
import logging
import os
import re
from typing import Any, Callable, Dict, List, Optional
import httpx
from pydantic import BaseModel, Field, field_validator
from app.config import settings

logger = logging.getLogger("fincrew.ai_report")


class LLMSectionInterpretations(BaseModel):
    """
    Strictly validated schema for LLM-generated narrative interpretations.
    The LLM only provides analytical explanations grounded in supplied facts & metrics;
    it never mutates numeric values, stock prices, recommendations, or confidence scores.
    """
    company_overview_interpretation: str = Field(..., min_length=15)
    fundamental_interpretation: str = Field(..., min_length=15)
    technical_interpretation: str = Field(..., min_length=15)
    sentiment_interpretation: str = Field(..., min_length=15)
    risk_interpretation: str = Field(..., min_length=15)
    conflicting_findings_explanation: str = Field(..., min_length=10)
    executive_summary: str = Field(..., min_length=20)
    overall_interpretation: str = Field(..., min_length=20)
    key_strengths: List[str] = Field(default_factory=list, min_length=1)
    key_weaknesses: List[str] = Field(default_factory=list, min_length=1)
    opportunities: List[str] = Field(default_factory=list, min_length=1)
    key_risks: List[str] = Field(default_factory=list, min_length=1)
    recommendation_rationale: str = Field(..., min_length=15)
    confidence_explanation: str = Field(..., min_length=15)

    @field_validator(
        "company_overview_interpretation",
        "fundamental_interpretation",
        "technical_interpretation",
        "sentiment_interpretation",
        "risk_interpretation",
        "conflicting_findings_explanation",
        "executive_summary",
        "overall_interpretation",
        "recommendation_rationale",
        "confidence_explanation",
    )
    @classmethod
    def clean_non_empty_text(cls, v: str) -> str:
        cleaned = str(v).strip()
        if not cleaned:
            raise ValueError("LLM interpretation field cannot be empty.")
        return cleaned

    @field_validator("key_strengths", "key_weaknesses", "opportunities", "key_risks")
    @classmethod
    def clean_string_list(cls, v: List[str]) -> List[str]:
        cleaned = [str(item).strip() for item in (v or []) if str(item).strip()]
        if not cleaned:
            raise ValueError("LLM interpretation bullet list must contain at least one item.")
        return cleaned[:6]


def _resolve_llm_config() -> Dict[str, Any]:
    """Resolves active LLM configuration from Settings and environment variables."""
    provider = (settings.LLM_PROVIDER or "openai").strip().lower()
    model = (settings.LLM_MODEL or "gpt-4o-mini").strip()
    timeout = float(settings.LLM_TIMEOUT_SECONDS or 25.0)
    base_url = settings.LLM_BASE_URL.strip() if settings.LLM_BASE_URL else None

    api_key = settings.LLM_API_KEY
    if not api_key:
        if provider in ("openai", "openai_compatible"):
            api_key = settings.OPENAI_API_KEY or os.getenv("OPENAI_API_KEY")
        elif provider == "gemini":
            api_key = settings.GEMINI_API_KEY or os.getenv("GEMINI_API_KEY")
        elif provider == "anthropic":
            api_key = settings.ANTHROPIC_API_KEY or os.getenv("ANTHROPIC_API_KEY")

    if isinstance(api_key, str):
        api_key = api_key.strip()
        if not api_key or "replace_with" in api_key.lower() or "your_" in api_key.lower():
            api_key = None

    return {
        "provider": provider,
        "model": model,
        "api_key": api_key,
        "base_url": base_url,
        "timeout": max(3.0, timeout),
    }


def _extract_json_object(raw_text: str) -> Dict[str, Any]:
    """Safely extracts a JSON dictionary from raw LLM output (handles ```json blocks)."""
    if not raw_text or not isinstance(raw_text, str):
        raise ValueError("Empty response received from LLM provider.")

    text = raw_text.strip()
    fence_match = re.search(r"```(?:json)?\s*(\{.*\})\s*```", text, flags=re.DOTALL)
    if fence_match:
        text = fence_match.group(1).strip()
    elif not text.startswith("{"):
        brace_match = re.search(r"(\{.*\})", text, flags=re.DOTALL)
        if brace_match:
            text = brace_match.group(1).strip()

    parsed = json.loads(text)
    if not isinstance(parsed, dict):
        raise ValueError("LLM output must be a JSON object matching the report schema.")
    return parsed


def default_http_llm_caller(
    system_prompt: str,
    user_prompt: str,
    config: Dict[str, Any],
) -> str:
    """
    Calls the configured LLM provider REST API via httpx with strict timeouts.
    Supports: openai, openai_compatible, gemini, anthropic.
    Raises RuntimeError / httpx.TimeoutException on transport or HTTP failures.
    """
    provider = config["provider"]
    model = config["model"]
    api_key = config["api_key"]
    timeout = config["timeout"]

    if provider == "disabled":
        raise ValueError("LLM report generation is disabled (LLM_PROVIDER=disabled).")

    if not api_key and provider != "openai_compatible":
        raise ValueError(
            f"No API key configured for LLM_PROVIDER='{provider}'. Set LLM_API_KEY in backend/.env to enable AI-generated interpretations."
        )

    if provider in ("openai", "openai_compatible"):
        base = (config.get("base_url") or "https://api.openai.com/v1").rstrip("/")
        url = f"{base}/chat/completions"
        headers = {"Content-Type": "application/json"}
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"
        payload = {
            "model": model,
            "temperature": 0.2,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        with httpx.Client(timeout=timeout) as client:
            resp = client.post(url, headers=headers, json=payload)
            resp.raise_for_status()
            data = resp.json()
            return data["choices"][0]["message"]["content"]

    if provider == "gemini":
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
        headers = {"Content-Type": "application/json", "x-goog-api-key": api_key}
        payload = {
            "systemInstruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"parts": [{"text": user_prompt}]}],
            "generationConfig": {
                "temperature": 0.2,
                "responseMimeType": "application/json",
            },
        }
        with httpx.Client(timeout=timeout) as client:
            resp = client.post(url, headers=headers, json=payload)
            resp.raise_for_status()
            data = resp.json()
            return data["candidates"][0]["content"]["parts"][0]["text"]

    if provider == "anthropic":
        url = (config.get("base_url") or "https://api.anthropic.com").rstrip("/") + "/v1/messages"
        headers = {
            "Content-Type": "application/json",
            "x-api-key": api_key,
            "anthropic-version": "2023-06-01",
        }
        payload = {
            "model": model,
            "max_tokens": 2200,
            "temperature": 0.2,
            "system": system_prompt,
            "messages": [{"role": "user", "content": user_prompt}],
        }
        with httpx.Client(timeout=timeout) as client:
            resp = client.post(url, headers=headers, json=payload)
            resp.raise_for_status()
            data = resp.json()
            return data["content"][0]["text"]

    raise ValueError(f"Unsupported LLM_PROVIDER '{provider}'.")


class AIReportGenerator:
    """
    Module 8: AI-Powered Research Report Generator.

    Strictly separates:
      1. FACTUAL DATA (provider facts, news sources, URLs, timestamps, statements)
      2. CALCULATED METRICS (agent ratios, indicators, volatility, risk scores, supervisor consensus)
      3. AI-GENERATED INTERPRETATIONS (validated LLM prose consuming supplied evidence only)

    Never allows the LLM to mutate metrics, invent citations, or fabricate conclusions
    when credentials are missing or an external LLM call fails.
    """

    @staticmethod
    def build_structured_evidence(
        *,
        ticker: str,
        company_name: str,
        market: Optional[str],
        currency: Optional[str],
        exchange: Optional[str],
        analysis_period: str,
        current_price: Optional[float],
        target_price: Optional[float],
        recommendation: str,
        confidence_score: float,
        executive_summary_facts: str,
        fundamental_data: Dict[str, Any],
        market_research_data: Dict[str, Any],
        technical_data: Dict[str, Any],
        sentiment_data: Dict[str, Any],
        risk_data: Dict[str, Any],
        supervisor_data: Dict[str, Any],
        data_source: Optional[str],
        data_fetched_at: Optional[str],
        business_summary: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Deterministically extracts FACTUAL DATA and CALCULATED METRICS from
        the 5 specialist agents & LangGraph supervisor into all 7 Module 8 sections.
        """
        is_indian = ticker.endswith((".NS", ".BO")) or market == "IN" or currency == "INR"
        resolved_market = market or ("IN" if is_indian else "US")
        resolved_currency = currency or ("INR" if is_indian else "USD")
        resolved_exchange = exchange or (
            "NSE" if ticker.endswith(".NS") else ("BSE" if ticker.endswith(".BO") else "US Equity Exchange")
        )

        mkt_sup = market_research_data.get("supporting_data") or {}
        fin_sup = fundamental_data.get("supporting_data") or {}
        tech_sup = technical_data.get("supporting_data") or {}
        sent_sup = sentiment_data.get("supporting_data") or {}
        risk_sup = risk_data.get("supporting_data") or {}
        data_quality = supervisor_data.get("data_quality") or {}

        # Extract verified articles & source metadata
        raw_articles = sentiment_data.get("articles") or sent_sup.get("articles") or []
        supporting_sources: List[Dict[str, Any]] = []
        for art in raw_articles:
            if not isinstance(art, dict):
                continue
            supporting_sources.append({
                "title": art.get("title") or "Untitled Article",
                "publisher": art.get("publisher") or "Unavailable",
                "url": art.get("link"),
                "published_at": art.get("published_at") or "Unavailable",
                "source_type": art.get("source_type") or "NEWS",
                "event_category": art.get("event_category") or "GENERAL",
                "sentiment": art.get("sentiment") or "NEUTRAL",
                "summary": art.get("summary"),
            })

        # Conflicts aggregated across Supervisor & Risk Agent
        raw_conflicts = supervisor_data.get("detected_conflicts") or risk_data.get("conflicting_findings") or []
        normalized_conflicts: List[Dict[str, str]] = []
        for c in raw_conflicts:
            if isinstance(c, dict):
                normalized_conflicts.append({
                    "type": str(c.get("type") or "AGENT_CONFLICT"),
                    "severity": str(c.get("severity") or "MODERATE"),
                    "summary": str(c.get("summary") or "Conflicting findings detected."),
                    "explanation": str(c.get("explanation") or c.get("summary") or ""),
                })
            elif isinstance(c, str) and c.strip():
                normalized_conflicts.append({
                    "type": "AGENT_CONFLICT",
                    "severity": "MODERATE",
                    "summary": c.strip(),
                    "explanation": c.strip(),
                })

        # Consolidated Data Limitations & Uncertainty
        limitations: List[str] = []
        missing_fields = data_quality.get("missing_fields") or []
        if missing_fields:
            limitations.append(f"Missing financial/provider fields: {', '.join(missing_fields)}.")
        for warn in data_quality.get("validation_warnings") or []:
            limitations.append(f"Data Validation: {warn}")
        for lim in risk_data.get("data_limitations") or []:
            if lim not in limitations:
                limitations.append(lim)
        for warn in sentiment_data.get("warnings_and_limitations") or []:
            if warn not in limitations:
                limitations.append(warn)
        for warn in fundamental_data.get("warnings_and_limitations") or []:
            if warn not in limitations:
                limitations.append(warn)
        for warn in technical_data.get("warnings_and_limitations") or []:
            if warn not in limitations:
                limitations.append(warn)

        agent_status = supervisor_data.get("agent_status") or {}
        degraded = [k for k, v in agent_status.items() if v == "FAILED_DEGRADED"]
        if degraded:
            limitations.append(
                f"Incomplete/Degraded Specialist Coverage: {', '.join(degraded)} failed after bounded retries."
            )

        if not supporting_sources:
            limitations.append("No recent financial news articles or press releases were returned for sentiment verification.")
        if normalized_conflicts:
            limitations.append(
                f"{len(normalized_conflicts)} cross-agent conflict(s) detected; conflicting signals reduce interpretive certainty."
            )
        limitations.append(
            f"Historical price and volatility indicators reflect the selected '{analysis_period}' analysis window only."
        )

        # Deduplicate preserving order
        unique_limitations = list(dict.fromkeys([str(x) for x in limitations if str(x).strip()]))

        # Implied upside calculated deterministically
        implied_upside = (
            round(((target_price - current_price) / current_price) * 100.0, 2)
            if (current_price and target_price and current_price > 0)
            else None
        )

        # Build the 7 required report sections cleanly separating FACTUAL vs CALCULATED vs AI
        sections = {
            "A_company_overview": {
                "title": "A. Company Overview",
                "factual_data": {
                    "company_name": company_name,
                    "ticker": ticker,
                    "market": resolved_market,
                    "exchange": resolved_exchange,
                    "currency": resolved_currency,
                    "sector": market_research_data.get("sector") or "Unavailable",
                    "industry": market_research_data.get("industry") or "Unavailable",
                    "country": mkt_sup.get("country") or "Unavailable",
                    "website": mkt_sup.get("website"),
                    "current_price": current_price,
                    "market_cap": mkt_sup.get("market_cap"),
                    "beta": mkt_sup.get("beta"),
                    "business_summary": business_summary or market_research_data.get("analysis"),
                    "data_source": data_source or "Yahoo Finance (yfinance)",
                    "data_fetched_at": data_fetched_at or "Unavailable",
                },
                "calculated_metrics": {
                    "market_cap_category": market_research_data.get("market_cap_category") or "Unknown",
                    "agent_confidence": market_research_data.get("confidence_level"),
                    "key_findings": market_research_data.get("key_findings") or [],
                },
                "ai_interpretation": None,
            },
            "B_fundamental_analysis": {
                "title": "B. Fundamental Analysis",
                "factual_data": {
                    "currency": resolved_currency,
                    "total_revenue": fin_sup.get("total_revenue"),
                    "ebitda": fin_sup.get("ebitda"),
                    "total_cash": fin_sup.get("total_cash"),
                    "total_debt": fin_sup.get("total_debt"),
                    "free_cash_flow": fin_sup.get("free_cash_flow"),
                    "eps": fin_sup.get("eps"),
                    "book_value_per_share": fin_sup.get("book_value_per_share"),
                    "dividend_yield": fin_sup.get("dividend_yield"),
                    "historical_statements": fin_sup.get("historical_comparison") or [],
                    "peer_benchmarks": (fin_sup.get("peer_comparison") or {}).get("peers") or [],
                },
                "calculated_metrics": {
                    "valuation_status": fundamental_data.get("valuation_status"),
                    "financial_health_score": fundamental_data.get("financial_health_score"),
                    "profitability_grade": fundamental_data.get("profitability_grade"),
                    "solvency_risk": fundamental_data.get("solvency_risk"),
                    "pe_ratio": fin_sup.get("pe_ratio"),
                    "pe_source": fin_sup.get("pe_source"),
                    "forward_pe": fin_sup.get("forward_pe"),
                    "price_to_book": fin_sup.get("price_to_book"),
                    "pb_source": fin_sup.get("pb_source"),
                    "return_on_equity": fin_sup.get("return_on_equity"),
                    "roe_source": fin_sup.get("roe_source"),
                    "profit_margins": fin_sup.get("profit_margins"),
                    "operating_margins": fin_sup.get("operating_margins"),
                    "gross_margins": fin_sup.get("gross_margins"),
                    "debt_to_equity": fin_sup.get("debt_to_equity"),
                    "net_debt": fin_sup.get("net_debt"),
                    "current_ratio": fin_sup.get("current_ratio"),
                    "yoy_revenue_change_pct": fin_sup.get("yoy_revenue_change_pct"),
                    "yoy_earnings_change_pct": fin_sup.get("yoy_earnings_change_pct"),
                    "key_findings": fundamental_data.get("key_findings") or [],
                },
                "ai_interpretation": None,
            },
            "C_technical_analysis": {
                "title": "C. Technical Analysis",
                "factual_data": {
                    "currency": resolved_currency,
                    "analysis_period": analysis_period,
                    "current_price": tech_sup.get("current_price") or current_price,
                    "history_bars_analyzed": tech_sup.get("history_bars_analyzed") or 0,
                    "latest_volume": (tech_sup.get("unusual_volume") or {}).get("latest_volume"),
                },
                "calculated_metrics": {
                    "trend_direction": technical_data.get("trend_direction"),
                    "momentum_state": technical_data.get("momentum_state"),
                    "sma_50": tech_sup.get("sma_50"),
                    "sma_200": tech_sup.get("sma_200"),
                    "ema_12": tech_sup.get("ema_12"),
                    "ema_20": tech_sup.get("ema_20"),
                    "ema_26": tech_sup.get("ema_26"),
                    "ema_50": tech_sup.get("ema_50"),
                    "rsi_14": tech_sup.get("rsi_14"),
                    "macd_line": tech_sup.get("macd_line"),
                    "macd_signal": tech_sup.get("macd_signal"),
                    "macd_histogram": tech_sup.get("macd_histogram"),
                    "annualized_volatility_pct": tech_sup.get("annualized_volatility_pct"),
                    "key_support": technical_data.get("key_support"),
                    "key_resistance": technical_data.get("key_resistance"),
                    "price_change_30d_pct": tech_sup.get("price_change_30d_pct"),
                    "price_change_90d_pct": tech_sup.get("price_change_90d_pct"),
                    "detected_conditions": technical_data.get("detected_conditions") or tech_sup.get("detected_conditions") or [],
                    "key_findings": technical_data.get("key_findings") or [],
                },
                "ai_interpretation": None,
            },
            "D_news_and_sentiment": {
                "title": "D. News and Sentiment Summary",
                "factual_data": {
                    "news_sample_size": sentiment_data.get("news_sample_size") or 0,
                    "articles": supporting_sources,
                    "earnings_calendar": sent_sup.get("earnings_calendar") or {},
                    "official_announcements": sent_sup.get("official_announcements") or [],
                    "data_fetched_at": data_fetched_at or "Unavailable",
                },
                "calculated_metrics": {
                    "sentiment_label": sentiment_data.get("sentiment_label"),
                    "sentiment_score": sentiment_data.get("sentiment_score"),
                    "positive_count": len(sentiment_data.get("positive_catalysts") or []),
                    "negative_count": len(sentiment_data.get("negative_concerns") or []),
                    "event_breakdown": sentiment_data.get("event_breakdown") or sent_sup.get("event_breakdown") or {},
                    "conflicting_news_detected": bool(sentiment_data.get("conflicting_news_detected")),
                    "key_findings": sentiment_data.get("key_findings") or [],
                },
                "ai_interpretation": None,
            },
            "E_risk_assessment": {
                "title": "E. Risk Assessment",
                "factual_data": {
                    "sector": risk_sup.get("sector") or market_research_data.get("sector") or "Unavailable",
                    "beta": risk_sup.get("beta"),
                    "sector_risks": risk_data.get("sector_risks") or risk_sup.get("sector_risks") or [],
                },
                "calculated_metrics": {
                    "risk_level": risk_data.get("risk_level"),
                    "risk_score": risk_data.get("risk_score"),
                    "historical_volatility_pct": risk_data.get("historical_volatility_pct") or risk_sup.get("historical_volatility_pct"),
                    "max_drawdown_pct": risk_data.get("max_drawdown_pct") or risk_sup.get("max_drawdown_pct"),
                    "primary_risk_factors": risk_data.get("primary_risk_factors") or [],
                    "scenarios": risk_data.get("scenarios") or risk_sup.get("scenarios") or {},
                    "bear_case_scenario": risk_data.get("bear_case_scenario"),
                },
                "ai_interpretation": None,
            },
            "F_conflicting_findings": {
                "title": "F. Conflicting Findings",
                "factual_data": {
                    "conflict_count": len(normalized_conflicts),
                    "conflicts": normalized_conflicts,
                },
                "calculated_metrics": {
                    "agent_status_summary": agent_status,
                    "validation_passed": supervisor_data.get("validation_passed", True),
                },
                "ai_interpretation": None,
            },
            "G_final_ai_interpretation": {
                "title": "G. Final AI Research Interpretation",
                "factual_data": {
                    "currency": resolved_currency,
                    "current_price": current_price,
                    "data_source": data_source or "Yahoo Finance (yfinance)",
                    "data_fetched_at": data_fetched_at or "Unavailable",
                },
                "calculated_metrics": {
                    "consensus_recommendation": recommendation,
                    "confidence_score": confidence_score,
                    "target_price": target_price,
                    "implied_upside_pct": implied_upside,
                    "deterministic_committee_brief": executive_summary_facts,
                },
                "ai_interpretation": None,
            },
        }

        return {
            "report_sections": sections,
            "supporting_sources": supporting_sources,
            "data_limitations_and_uncertainty": unique_limitations,
            "data_source": data_source or "Yahoo Finance (yfinance)",
            "data_fetched_at": data_fetched_at or "Unavailable",
            "analysis_period": analysis_period,
        }

    @classmethod
    def generate(
        cls,
        *,
        ticker: str,
        company_name: str,
        market: Optional[str],
        currency: Optional[str],
        exchange: Optional[str],
        analysis_period: str,
        current_price: Optional[float],
        target_price: Optional[float],
        recommendation: str,
        confidence_score: float,
        executive_summary_facts: str,
        fundamental_data: Dict[str, Any],
        market_research_data: Dict[str, Any],
        technical_data: Dict[str, Any],
        sentiment_data: Dict[str, Any],
        risk_data: Dict[str, Any],
        supervisor_data: Dict[str, Any],
        data_source: Optional[str],
        data_fetched_at: Optional[str],
        llm_caller: Optional[Callable[[str, str, Dict[str, Any]], str]] = None,
    ) -> Dict[str, Any]:
        """
        Generates the complete Module 8 structured AI Research Report payload.
        Attempts real LLM generation using configured provider & model; handles
        missing keys, timeouts, HTTP errors, and schema errors without fabrication.
        """
        evidence = cls.build_structured_evidence(
            ticker=ticker,
            company_name=company_name,
            market=market,
            currency=currency,
            exchange=exchange,
            analysis_period=analysis_period,
            current_price=current_price,
            target_price=target_price,
            recommendation=recommendation,
            confidence_score=confidence_score,
            executive_summary_facts=executive_summary_facts,
            fundamental_data=fundamental_data,
            market_research_data=market_research_data,
            technical_data=technical_data,
            sentiment_data=sentiment_data,
            risk_data=risk_data,
            supervisor_data=supervisor_data,
            data_source=data_source,
            data_fetched_at=data_fetched_at,
        )

        config = _resolve_llm_config()
        caller = llm_caller or default_http_llm_caller

        system_prompt = (
            "You are FinCrew's Lead Institutional Equity Research Editor.\n"
            "STRICT RULES:\n"
            "1. Interpret ONLY the factual data, calculated metrics, news sources, conflicts, and limitations provided below.\n"
            "2. NEVER invent stock prices, financial ratios, news articles, URLs, publishers, dates, or numerical values.\n"
            "3. NEVER contradict or alter the consensus recommendation, target price, or confidence score.\n"
            "4. Clearly acknowledge unavailable or conflicting data where present.\n"
            "5. Respond strictly with a valid JSON object matching these exact keys:\n"
            "{\n"
            '  "company_overview_interpretation": string,\n'
            '  "fundamental_interpretation": string,\n'
            '  "technical_interpretation": string,\n'
            '  "sentiment_interpretation": string,\n'
            '  "risk_interpretation": string,\n'
            '  "conflicting_findings_explanation": string,\n'
            '  "executive_summary": string,\n'
            '  "overall_interpretation": string,\n'
            '  "key_strengths": [string, ...],\n'
            '  "key_weaknesses": [string, ...],\n'
            '  "opportunities": [string, ...],\n'
            '  "key_risks": [string, ...],\n'
            '  "recommendation_rationale": string,\n'
            '  "confidence_explanation": string\n'
            "}"
        )

        # Keep prompt bounded & factual (omit huge OHLCV bar arrays)
        prompt_evidence = {
            "ticker": ticker,
            "company_name": company_name,
            "consensus": evidence["report_sections"]["G_final_ai_interpretation"]["calculated_metrics"],
            "company_overview": evidence["report_sections"]["A_company_overview"],
            "fundamental_analysis": evidence["report_sections"]["B_fundamental_analysis"],
            "technical_analysis": evidence["report_sections"]["C_technical_analysis"],
            "news_and_sentiment": evidence["report_sections"]["D_news_and_sentiment"],
            "risk_assessment": evidence["report_sections"]["E_risk_assessment"],
            "conflicting_findings": evidence["report_sections"]["F_conflicting_findings"],
            "data_limitations_and_uncertainty": evidence["data_limitations_and_uncertainty"],
        }

        user_prompt = (
            "Synthesize an objective, evidence-grounded institutional investment interpretation JSON from the following verified FinCrew multi-agent state:\n\n"
            + json.dumps(prompt_evidence, default=str)
        )

        ai_status = "UNAVAILABLE"
        ai_error: Optional[str] = None
        ai_generated_at: Optional[str] = None
        validated_llm: Optional[LLMSectionInterpretations] = None

        # Pre-check unconfigured credentials when using default caller
        if llm_caller is None and (config["provider"] == "disabled" or (not config["api_key"] and config["provider"] != "openai_compatible")):
            if config["provider"] == "disabled":
                ai_status = "UNAVAILABLE"
                ai_error = "AI report generation is disabled (LLM_PROVIDER=disabled)."
            else:
                ai_status = "UNAVAILABLE"
                ai_error = (
                    f"AI report generation unavailable: no API key configured for provider '{config['provider']}' "
                    f"(set LLM_API_KEY in backend/.env). Verified factual data and calculated agent metrics remain displayed."
                )
        else:
            try:
                raw_response = caller(system_prompt, user_prompt, config)
                parsed_json = _extract_json_object(raw_response)
                validated_llm = LLMSectionInterpretations.model_validate(parsed_json)
                ai_status = "COMPLETED"
                ai_generated_at = datetime.now(timezone.utc).isoformat()
            except httpx.TimeoutException:
                ai_status = "FAILED"
                ai_error = f"LLM provider request timed out after {config['timeout']}s."
                logger.warning("LLM generation timeout for %s (%s/%s)", ticker, config["provider"], config["model"])
            except httpx.HTTPStatusError as exc:
                ai_status = "FAILED"
                ai_error = f"LLM provider HTTP error ({exc.response.status_code})."
                logger.warning("LLM HTTP error for %s: %s", ticker, exc)
            except Exception as exc:
                ai_status = "FAILED"
                ai_error = f"AI report generation failed validation or transport: {str(exc)}"
                logger.warning("LLM report generation error for %s: %s", ticker, exc)

        sections = evidence["report_sections"]
        limitations = list(evidence["data_limitations_and_uncertainty"])

        if validated_llm is not None:
            sections["A_company_overview"]["ai_interpretation"] = validated_llm.company_overview_interpretation
            sections["B_fundamental_analysis"]["ai_interpretation"] = validated_llm.fundamental_interpretation
            sections["C_technical_analysis"]["ai_interpretation"] = validated_llm.technical_interpretation
            sections["D_news_and_sentiment"]["ai_interpretation"] = validated_llm.sentiment_interpretation
            sections["E_risk_assessment"]["ai_interpretation"] = validated_llm.risk_interpretation
            sections["F_conflicting_findings"]["ai_interpretation"] = validated_llm.conflicting_findings_explanation
            sections["G_final_ai_interpretation"]["ai_interpretation"] = {
                "executive_summary": validated_llm.executive_summary,
                "overall_interpretation": validated_llm.overall_interpretation,
                "key_strengths": validated_llm.key_strengths,
                "key_weaknesses": validated_llm.key_weaknesses,
                "opportunities": validated_llm.opportunities,
                "key_risks": validated_llm.key_risks,
                "recommendation_rationale": validated_llm.recommendation_rationale,
                "confidence_explanation": validated_llm.confidence_explanation,
            }
            limitations.append(
                "AI Interpretation Limitation: Narrative insights above were generated by an external LLM strictly from the supplied quantitative evidence and remain analytical interpretations rather than verified facts or investment advice."
            )
        else:
            limitations.append(
                f"AI Interpretation Limitation: {ai_error or 'LLM interpretation unavailable.'}"
            )

        return {
            "schema_version": "module8.v1",
            "ai_status": ai_status,
            "ai_provider": config["provider"],
            "ai_model": config["model"],
            "ai_generated_at": ai_generated_at,
            "ai_error": ai_error,
            "data_source": evidence["data_source"],
            "data_fetched_at": evidence["data_fetched_at"],
            "analysis_period": evidence["analysis_period"],
            "report_sections": sections,
            "supporting_sources": evidence["supporting_sources"],
            "data_limitations_and_uncertainty": list(dict.fromkeys(limitations)),
        }
