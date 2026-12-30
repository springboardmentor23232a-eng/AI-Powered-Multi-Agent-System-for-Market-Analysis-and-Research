"""Fundamental Analysis Agent with genuine LLM reasoning and validated deterministic fallback."""

import time
from typing import Any
from pydantic import BaseModel, Field

from app.agents import llm_client
from app.agents.llm_client import invoke_structured_llm
from app.schemas.agent import FundamentalAgentOutput


class _FundamentalLLMOutput(BaseModel):
    fundamental_outlook: str = Field(..., min_length=10)
    bullish_factors: list[str] = Field(default_factory=list)
    bearish_factors: list[str] = Field(default_factory=list)
    valuation_observations: list[str] = Field(default_factory=list)
    balance_sheet_assessment: str = ""
    cash_flow_assessment: str = ""
    observations: list[str] = Field(default_factory=list)
    strengths: list[str] = Field(default_factory=list)
    weaknesses: list[str] = Field(default_factory=list)
    explanation: str = Field(..., min_length=20)


def _fmt_pct(val: float | None) -> str:
    return f"{val * 100:.2f}%" if val is not None else "Unavailable"


def _fmt_num(val: float | None, suffix: str = "") -> str:
    if val is None:
        return "Unavailable"
    return f"{val:,.2f}{suffix}"


_TICKER_TOKEN_STOPWORDS = frozenset(
    {
        "A", "I", "AI", "LLM", "ROE", "ROA", "PE", "PB", "EPS", "USD", "INR",
        "YOY", "CEO", "CFO", "SEC", "IPO", "ETF", "GDP", "CAGR", "QOQ", "EBITDA",
        "THE", "AND", "FOR", "NOT", "BUT", "ALL", "RISK", "DATA", "NEWS", "SALES",
    }
)


def _extract_ticker_tokens(
    text: str,
    subject: str | None = None,
    allowed: set[str] | frozenset[str] = frozenset(),
) -> set[str]:
    """Return suspicious exchange-style ticker tokens mentioned in free text.

    Only uppercase, 2-5 letter symbols (optionally NSE/BSE-suffixed) are considered;
    generic finance acronyms and the analysed subject itself are ignored.  Tokens that
    appear in ``allowed`` (retrieved peers) are treated as supported.
    """
    import re as _re

    candidates = set(
        _re.findall(
            r"\b([A-Z]{2,5}(?:\.(?:NS|BO))?)\b",
            str(text or ""),
        )
    )
    subject_tokens: set[str] = set()
    for token in (subject or "").upper().replace(".", " ").split():
        subject_tokens.add(token)
    base_subject = (subject or "").split(".")[0].upper()
    if base_subject:
        subject_tokens.add(base_subject)

    suspicious: set[str] = set()
    for token in candidates:
        root = token.split(".")[0]
        if root in _TICKER_TOKEN_STOPWORDS:
            continue
        if token in allowed or root in allowed:
            continue
        if token in subject_tokens or root in subject_tokens:
            continue
        suspicious.add(token)
    return suspicious


def _has_raw_roe_decimal(text: str) -> bool:
    """Detect a bare ROE decimal (e.g. 'ROE is 1.42') that lacks a percent label."""
    import re as _re

    pattern = r"(?:ROE|return on equity)[^.%]{0,32}?(\d+\.\d{1,4})(?!\s*%)"
    matches = _re.findall(pattern, str(text or ""), flags=_re.IGNORECASE)
    for raw in matches:
        try:
            value = float(raw)
        except ValueError:
            continue
        # Ratios legitimately appear as small decimals (0 < v <= 3); larger values
        # are already percentage-style numbers and are not mislabelled ratios.
        if 0.0 < value <= 3.0:
            return True
    return False


def _validate_fundamental_claims(
    parsed: _FundamentalLLMOutput,
    missing_data: list[str],
    peer_tickers: list[str] | None = None,
    has_pe: bool = True,
    has_pb: bool = True,
) -> None:
    """Reject empty or unsupported claims about metrics explicitly marked missing."""
    text_blob = " ".join(
        str(part or "")
        for part in (
            getattr(parsed, "explanation", ""),
            getattr(parsed, "fundamental_outlook", ""),
            *(getattr(parsed, "valuation_observations", []) or []),
            *(getattr(parsed, "observations", []) or []),
        )
    )

    if _has_raw_roe_decimal(text_blob):
        raise ValueError(
            "ROE must be reported as a labelled percentage (e.g. 'ROE is 142.26%'), not a bare decimal like 1.42."
        )

    if "pe_ratio" in missing_data and "p/e ratio is " in text_blob.lower() and "unavailable" not in text_blob.lower():
        raise ValueError("Unsupported claim: cited a P/E ratio even though pe_ratio is missing.")
    if "pb_ratio" in missing_data and "p/b ratio is " in text_blob.lower() and "unavailable" not in text_blob.lower():
        raise ValueError("Unsupported claim: cited a P/B ratio even though pb_ratio is missing.")
    if "roe" in missing_data and "roe is " in text_blob.lower() and "unavailable" not in text_blob.lower():
        raise ValueError("Unsupported claim: cited ROE even though roe is missing.")

    peers = set(peer_tickers or [])
    unsupported = _extract_ticker_tokens(text_blob, subject=None, allowed=peers)
    if unsupported:
        raise ValueError(
            f"Unsupported peer comparison: explanation mentions ticker(s) {sorted(unsupported)} "
            "that were not part of the retrieved peer-comparison dataset."
        )

    if not has_pe and not has_pb:
        lowered = text_blob.lower()
        valuation_claim_markers = (
            "undervalued", "overvalued", "attractive valuation", "trading at",
            "rich valuation", "discounted valuation",
        )
        if any(marker in lowered for marker in valuation_claim_markers):
            raise ValueError(
                "Unsupported valuation claim: both P/E and P/B were unavailable from the provider."
            )


def run_fundamental_analysis(
    ticker: str,
    quote_data: dict[str, Any],
    financials_data: dict[str, Any],
    preflight_status: dict[str, Any] | None = None,
) -> FundamentalAgentOutput:
    """Evaluate company fundamentals using verified metrics, LLM reasoning, and deterministic fallback."""
    t0 = time.perf_counter()
    metrics = {
        "company_name": financials_data.get("company_name") or quote_data.get("company_name"),
        "currency": financials_data.get("currency") or quote_data.get("currency"),
        "market_cap": financials_data.get("market_cap"),
        "revenue": financials_data.get("revenue"),
        "net_income": financials_data.get("net_income"),
        "operating_cash_flow": financials_data.get("operating_cash_flow"),
        "free_cash_flow": financials_data.get("free_cash_flow"),
        "total_debt": financials_data.get("total_debt"),
        "total_assets": financials_data.get("total_assets"),
        "total_equity": financials_data.get("total_equity"),
        "earnings_per_share": financials_data.get("earnings_per_share"),
        "pe_ratio": financials_data.get("pe_ratio"),
        "pb_ratio": financials_data.get("pb_ratio"),
        "roe": financials_data.get("roe"),
        "roa": financials_data.get("roa"),
        "profit_margin": financials_data.get("profit_margin"),
        "debt_to_equity": financials_data.get("debt_to_equity"),
        "current_ratio": financials_data.get("current_ratio"),
        "revenue_growth_yoy": financials_data.get("revenue_growth_yoy"),
        "net_income_growth_yoy": financials_data.get("net_income_growth_yoy"),
        "historical_periods": financials_data.get("historical_periods", []),
        "peer_comparison": financials_data.get("peer_comparison", []),
    }
    missing_data = list(financials_data.get("missing_data", []))

    observations: list[str] = []
    valuation_observations: list[str] = []
    strengths: list[str] = []
    weaknesses: list[str] = []

    rev_growth = metrics["revenue_growth_yoy"]
    if rev_growth is not None:
        observations.append(f"YoY revenue growth is {_fmt_pct(rev_growth)}.")
        if rev_growth >= 0.10:
            strengths.append(f"Double-digit revenue growth ({_fmt_pct(rev_growth)} YoY).")
        elif rev_growth < 0:
            weaknesses.append(f"Revenue contracted by {_fmt_pct(rev_growth)} YoY.")

    ni_growth = metrics["net_income_growth_yoy"]
    if ni_growth is not None:
        observations.append(f"YoY net income growth is {_fmt_pct(ni_growth)}.")
        if ni_growth >= 0.10:
            strengths.append(f"Strong bottom-line earnings growth ({_fmt_pct(ni_growth)} YoY).")
        elif ni_growth < 0:
            weaknesses.append(f"Net income declined by {_fmt_pct(ni_growth)} YoY.")

    margin = metrics["profit_margin"]
    if margin is not None:
        observations.append(f"Net profit margin stands at {_fmt_pct(margin)}.")
        if margin >= 0.15:
            strengths.append(f"Healthy net profitability margin ({_fmt_pct(margin)}).")
        elif margin < 0.05:
            weaknesses.append(f"Thin or negative profit margin ({_fmt_pct(margin)}).")

    roe = metrics["roe"]
    if roe is not None:
        observations.append(f"Return on equity (ROE) is {_fmt_pct(roe)}.")
        if roe >= 0.15:
            strengths.append(f"Strong capital efficiency with ROE of {_fmt_pct(roe)}.")
        elif roe < 0.08:
            weaknesses.append(f"Below-average ROE ({_fmt_pct(roe)}).")

    roa = metrics["roa"]
    if roa is not None:
        observations.append(f"Return on assets (ROA) is {_fmt_pct(roa)}.")

    dte = metrics["debt_to_equity"]
    if dte is not None:
        observations.append(f"Debt-to-equity ratio is {_fmt_num(dte, 'x')}.")
        if dte <= 0.8:
            strengths.append(f"Conservative balance sheet leverage (D/E: {_fmt_num(dte, 'x')}).")
        elif dte > 2.0:
            weaknesses.append(f"Elevated financial leverage (D/E: {_fmt_num(dte, 'x')}).")

    pe = metrics["pe_ratio"]
    if pe is not None:
        valuation_observations.append(f"Trailing P/E ratio is {_fmt_num(pe, 'x')}.")
        observations.append(f"Trailing P/E ratio is {_fmt_num(pe, 'x')}.")
        if pe > 35:
            weaknesses.append(f"Rich earnings valuation multiple (P/E: {_fmt_num(pe, 'x')}).")
        elif 0 < pe <= 20:
            strengths.append(f"Moderate trailing valuation multiple (P/E: {_fmt_num(pe, 'x')}).")

    pb = metrics["pb_ratio"]
    if pb is not None:
        valuation_observations.append(f"Price-to-Book ratio is {_fmt_num(pb, 'x')}.")
        observations.append(f"Price-to-Book ratio is {_fmt_num(pb, 'x')}.")

    ocf = metrics["operating_cash_flow"]
    fcf = metrics["free_cash_flow"]
    if fcf is not None:
        cash_flow_assessment = (
            f"Operating cash flow: {_fmt_num(ocf)}, Free cash flow: {_fmt_num(fcf)}."
        )
        if fcf > 0:
            strengths.append("Positive free cash flow generation.")
        else:
            weaknesses.append("Negative free cash flow reported.")
    elif ocf is not None:
        cash_flow_assessment = f"Operating cash flow: {_fmt_num(ocf)}; free cash flow unavailable."
    else:
        cash_flow_assessment = "Cash flow statement metrics unavailable from provider."

    curr_ratio = metrics["current_ratio"]
    balance_sheet_assessment = (
        f"Debt-to-Equity: {_fmt_num(dte, 'x')}, Current Ratio: {_fmt_num(curr_ratio, 'x')}."
    )

    periods = metrics["historical_periods"]
    if len(periods) >= 2:
        observations.append(
            f"Multi-period statement comparison covers {len(periods)} annual reporting periods "
            f"({periods[-1].get('period_end')} to {periods[0].get('period_end')})."
        )

    peers = metrics["peer_comparison"]
    if peers:
        peer_names = ", ".join(p.get("ticker", "") for p in peers if p.get("ticker"))
        observations.append(f"Sector peer comparison data retrieved for: {peer_names}.")

    if not observations:
        observations.append("Limited fundamental figures were available from the market data provider.")

    outlook = (
        "constructive"
        if len(strengths) > len(weaknesses)
        else "cautious"
        if len(weaknesses) > len(strengths)
        else "balanced"
    )
    deterministic_explanation = (
        f"Fundamental review for {metrics['company_name'] or ticker} ({ticker}): "
        f"Profit margin is {_fmt_pct(margin)}, ROE is {_fmt_pct(roe)}, "
        f"ROA is {_fmt_pct(roa)}, Debt-to-Equity is {_fmt_num(dte, 'x')}, "
        f"and trailing P/E is {_fmt_num(pe, 'x')}. "
        + (
            f"Missing fields from provider: {', '.join(missing_data)}."
            if missing_data
            else "Core fundamental metrics were retrieved."
        )
    )

    # 1. Attempt genuine LLM-powered structured analysis first
    if llm_client.get_settings().is_local_ollama:
        llm_payload = {
            "ticker": ticker,
            "verified_metrics": {
                k: v
                for k, v in metrics.items()
                if k not in ("historical_periods", "peer_comparison")
            },
            "period_count": len(periods),
            "peer_tickers": [p.get("ticker") for p in peers if p.get("ticker")],
            "missing_data": missing_data,
            "baseline_observations": observations[:5],
        }
    else:
        llm_payload = {
            "ticker": ticker,
            "verified_metrics": metrics,
            "missing_data": missing_data,
            "baseline_observations": observations,
        }

    llm_res = invoke_structured_llm(
        _FundamentalLLMOutput,
        (
            "You are a Senior Fundamental Equity Analyst. Analyze the verified metrics "
            "(revenue/net income growth, profit margins, ROE, ROA, debt-to-equity, P/E, P/B, "
            "cash flow, balance sheet strength, multi-period history, and peers). "
            "Express every ratio with an explicit unit: ROE and margins as percentages "
            "(e.g. 'ROE is 142.26%'), multiples and leverage as '38.24x'. Reference ONLY peer "
            "tickers present in the supplied peer data, and never issue valuation verdicts "
            "(undervalued/overvalued) when P/E or P/B are unavailable. "
            "Generate fundamental_outlook, bullish_factors, bearish_factors, valuation_observations, "
            "balance_sheet_assessment, cash_flow_assessment, strengths, weaknesses, observations, "
            "and a concise evidence-based explanation (2-3 sentences). NEVER invent missing numbers."
        ),
        llm_payload,
        validator_fn=lambda p: _validate_fundamental_claims(
            p,
            missing_data,
            peer_tickers=[str(p_.get("ticker")) for p_ in peers if p_.get("ticker")],
            has_pe=metrics.get("pe_ratio") is not None,
            has_pb=metrics.get("pb_ratio") is not None,
        ),
        preflight_status=preflight_status,
    )

    if llm_res.mode == "REAL_LLM" and isinstance(llm_res.data, _FundamentalLLMOutput):
        parsed = llm_res.data
        execution_mode = "REAL_LLM"
        generation_mode = "llm"
        outlook = parsed.fundamental_outlook
        bullish_factors = parsed.bullish_factors or list(strengths)
        bearish_factors = parsed.bearish_factors or list(weaknesses)
        valuation_observations = parsed.valuation_observations or valuation_observations
        balance_sheet_assessment = parsed.balance_sheet_assessment or balance_sheet_assessment
        cash_flow_assessment = parsed.cash_flow_assessment or cash_flow_assessment
        observations = parsed.observations or observations
        strengths = parsed.strengths or strengths
        weaknesses = parsed.weaknesses or weaknesses
        explanation = parsed.explanation
        fallback_reason = None
    else:
        execution_mode = "DETERMINISTIC_FALLBACK"
        generation_mode = "deterministic_fallback"
        bullish_factors = list(strengths)
        bearish_factors = list(weaknesses)
        explanation = deterministic_explanation
        fallback_reason = llm_res.error_detail

    total_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    sources = [
        {
            "source_type": "financials",
            "title": f"{ticker} Financial Statements ({financials_data.get('provider', 'yfinance')})",
            "source_url": financials_data.get("source_url"),
            "retrieved_at": financials_data.get("retrieved_at"),
        }
    ]

    return FundamentalAgentOutput(
        agent_name="Fundamental Analysis",
        status="completed",
        execution_mode=execution_mode,
        llm_model=llm_res.model_name,
        duration_ms=total_ms,
        retry_count=llm_res.retries_used,
        schema_validation_status=llm_res.validation_status,
        fallback_reason=fallback_reason,
        financial_metrics=metrics,
        fundamental_outlook=outlook,
        bullish_factors=bullish_factors,
        bearish_factors=bearish_factors,
        valuation_observations=valuation_observations,
        balance_sheet_assessment=balance_sheet_assessment,
        cash_flow_assessment=cash_flow_assessment,
        observations=observations,
        strengths=strengths,
        weaknesses=weaknesses,
        missing_data=missing_data,
        explanation=explanation,
        sources=sources,
        generation_mode=generation_mode,
    )
