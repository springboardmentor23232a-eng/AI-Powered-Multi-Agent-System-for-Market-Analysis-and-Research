import html
import math
from datetime import datetime
from typing import Any, Dict, List, Optional, Sequence, Tuple
from fpdf import FPDF
from app.models.research import ResearchReport
from app.services.ai_report_generator import AIReportGenerator

DISCLAIMER_TEXT = (
    "DISCLAIMER: This automated equity research report separates verified provider facts, calculated agent "
    "metrics, and AI-generated interpretations for analytical and informational purposes. AI interpretations "
    "are not verified financial facts and do not constitute personalized investment, legal, or tax advice. "
    "Past performance does not guarantee future returns. All investments involve substantial risk of loss."
)


def _safe_str(val: Any, default: str = "Unavailable") -> str:
    """Convert arbitrary values to stripped display strings safely."""
    if val is None or val == "":
        return default
    return str(val).strip()


def _safe_float(val: Any) -> Optional[float]:
    """Convert numeric values to finite float or None."""
    if val is None or isinstance(val, bool):
        return None
    try:
        f = float(val)
        return f if math.isfinite(f) else None
    except (ValueError, TypeError):
        return None


def _safe_num(val: Any, prefix: str = "", suffix: str = "", decimals: int = 2) -> str:
    """Format numerical figures safely."""
    f = _safe_float(val)
    if f is None:
        return "Unavailable"
    return f"{prefix}{f:,.{decimals}f}{suffix}"


def _format_large_money(val: Any, currency: str = "USD", ascii_only: bool = False) -> str:
    """Format large monetary values into readable units such as ₹105.66B INR or $105.66B USD."""
    f = _safe_float(val)
    if f is None:
        return "Unavailable"
    abs_f = abs(f)
    sign = "-" if f < 0 else ""
    if ascii_only:
        sym = "INR " if currency == "INR" else "$"
        code = "" if currency == "INR" else " USD"
    else:
        sym = "₹" if currency == "INR" else "$"
        code = " INR" if currency == "INR" else " USD"
    if abs_f >= 1e12:
        return f"{sign}{sym}{abs_f / 1e12:.2f}T{code}"
    if abs_f >= 1e9:
        return f"{sign}{sym}{abs_f / 1e9:.2f}B{code}"
    if abs_f >= 1e6:
        return f"{sign}{sym}{abs_f / 1e6:.2f}M{code}"
    if abs_f >= 1e3:
        return f"{sign}{sym}{abs_f / 1e3:.2f}K{code}"
    return f"{sign}{sym}{abs_f:,.2f}{code}"


def _format_margin_pct(val: Any) -> str:
    """Format decimal margin/ROE ratios into percentage strings like 28.0%."""
    f = _safe_float(val)
    if f is None:
        return "Unavailable"
    return f"{f * 100:.1f}%"


def _format_ratio_pct(val: Any) -> str:
    """Format already-scaled percentage figures into strings like 18.42%."""
    f = _safe_float(val)
    if f is None:
        return "Unavailable"
    return f"{f:.2f}%"


def _format_signed_pct(val: Any, decimals: int = 1) -> str:
    """Format signed percentage figures such as +12.4%."""
    f = _safe_float(val)
    if f is None:
        return "Unavailable"
    return f"{f:+.{decimals}f}%"


def _format_dividend_yield_pct(val: Any) -> str:
    """Format dividend yield cleanly whether stored as decimal (<0.20) or percentage points (>=0.20)."""
    f = _safe_float(val)
    if f is None:
        return "Unavailable"
    pct = f * 100.0 if f < 0.20 else f
    return f"{pct:.2f}%"


def _sanitize_url(raw_url: Any) -> Optional[str]:
    """Allow only http/https external links."""
    if not raw_url or not isinstance(raw_url, str):
        return None
    cleaned = raw_url.strip()
    if cleaned.lower().startswith(("https://", "http://")):
        return cleaned
    return None


def _md_cell(val: Any) -> str:
    """Escape Markdown pipe characters and collapse newlines for table cells."""
    return str(val).replace("|", "\\|").replace("\r\n", " ").replace("\n", " ").strip()


def _deduplicate_limitations(raw_items: Sequence[Any]) -> List[str]:
    """Deduplicate limitations and collapse overlapping missing-field disclosures."""
    seen: set[str] = set()
    normalized_missing: set[str] = set()
    out: List[str] = []
    for item in raw_items or []:
        text = str(item or "").strip()
        if not text or text in seen:
            continue
        lower = text.lower()
        if lower.startswith("missing market metrics:"):
            suffix = lower.replace("missing market metrics:", "").strip()
            if f"missing:{suffix}" in normalized_missing:
                continue
        if lower.startswith("missing financial/provider fields:"):
            suffix = lower.replace("missing financial/provider fields:", "").strip()
            normalized_missing.add(f"missing:{suffix}")
        seen.add(text)
        out.append(text)
    return out


def _is_financial_sector_report(market_res: Dict[str, Any], f_sup: Dict[str, Any]) -> bool:
    if f_sup.get("is_financial_institution"):
        return True
    sec = str(market_res.get("sector") or "").lower()
    ind = str(market_res.get("industry") or "").lower()
    return "financial" in sec or any(tok in ind for tok in ("bank", "insurance", "credit", "capital markets"))


def _normalize_scenarios(raw_scenarios: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Normalize risk scenarios across live and fixture payload shapes."""
    labels = {
        "base_case": "Base Case",
        "bear_case": "Bear Case",
        "severe_stress_case": "Severe Stress Case",
    }
    ordered: List[Dict[str, Any]] = []
    for key in ("base_case", "bear_case", "severe_stress_case"):
        sc = (raw_scenarios or {}).get(key)
        if not isinstance(sc, dict):
            continue
        ret_pct = _safe_float(sc.get("expected_return_pct"))
        ret_display = (
            f"{ret_pct:+.1f}%"
            if ret_pct is not None
            else _safe_str(sc.get("expected_move"), default="Unavailable")
        )
        ordered.append(
            {
                "key": key,
                "label": _safe_str(sc.get("label"), default=labels[key]),
                "projected_price": _safe_float(sc.get("projected_price")),
                "expected_return_pct": ret_pct,
                "expected_return_display": ret_display,
                "drivers": _safe_str(sc.get("drivers"), default="Scenario assumptions based on volatility & valuation bounds."),
            }
        )
    return ordered


def _compute_sentiment_counts(articles: List[Dict[str, Any]], s_sup: Dict[str, Any]) -> Dict[str, int]:
    """Count positive, negative, and neutral articles accurately from persisted articles."""
    if articles:
        pos = sum(1 for a in articles if str(a.get("sentiment") or "").upper() in ("BULLISH", "POSITIVE"))
        neg = sum(1 for a in articles if str(a.get("sentiment") or "").upper() in ("BEARISH", "NEGATIVE"))
        neu = max(0, len(articles) - pos - neg)
        return {"positive": pos, "negative": neg, "neutral": neu}
    pos = int(s_sup.get("positive_count") or s_sup.get("positive_headlines_count") or 0)
    neg = int(s_sup.get("negative_count") or s_sup.get("negative_headlines_count") or 0)
    return {"positive": pos, "negative": neg, "neutral": 0}


def _resolve_module8_dossier(report: ResearchReport) -> Dict[str, Any]:
    """
    Return persisted Module 8 structured dossier if present; otherwise deterministically
    assemble all factual & calculated sections without inventing AI prose.
    """
    fundamental = report.fundamental_data or {}
    market_res = fundamental.get("market_research", {})
    technical = report.technical_data or {}
    sentiment = report.sentiment_data or {}
    risk = report.risk_data or {}
    supervisor = getattr(report, "supervisor_data", None) or {}
    fetched_iso = (
        report.data_fetched_at.isoformat()
        if getattr(report, "data_fetched_at", None) and hasattr(report.data_fetched_at, "isoformat")
        else None
    )

    if getattr(report, "ai_report_data", None) and isinstance(report.ai_report_data, dict):
        return report.ai_report_data

    is_inr = report.ticker.endswith((".NS", ".BO")) or market_res.get("currency") == "INR"
    fallback_ev = AIReportGenerator.build_structured_evidence(
        ticker=report.ticker,
        company_name=report.company_name,
        market="IN" if is_inr else "US",
        currency="INR" if is_inr else "USD",
        exchange=None,
        analysis_period=(supervisor.get("request_understanding") or {}).get("analysis_period") or "1y",
        current_price=report.current_price,
        target_price=report.target_price,
        recommendation=report.recommendation,
        confidence_score=report.confidence_score,
        executive_summary_facts=report.executive_summary,
        fundamental_data=fundamental,
        market_research_data=market_res,
        technical_data=technical,
        sentiment_data=sentiment,
        risk_data=risk,
        supervisor_data=supervisor,
        data_source=getattr(report, "data_source", None) or "Yahoo Finance (yfinance)",
        data_fetched_at=fetched_iso,
    )
    return {
        "schema_version": "module8.v1",
        "ai_status": "UNAVAILABLE",
        "ai_provider": None,
        "ai_model": None,
        "ai_generated_at": None,
        "ai_error": "AI narrative interpretation has not been generated for this report.",
        **fallback_ev,
    }


def _normalize_sources(sources: Sequence[Dict[str, Any]], articles: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Produce normalized supporting source items preserving links, summaries, publishers, and timestamps."""
    raw_items = list(sources or []) or list(articles or [])
    normalized: List[Dict[str, Any]] = []
    for item in raw_items:
        if not isinstance(item, dict):
            continue
        url = _sanitize_url(item.get("url") or item.get("link"))
        normalized.append(
            {
                "title": _safe_str(item.get("title"), default="Untitled Article"),
                "summary": _safe_str(item.get("summary"), default="") or None,
                "publisher": _safe_str(item.get("publisher"), default="Unavailable"),
                "published_at": _safe_str(item.get("published_at"), default="Unavailable"),
                "url": url,
                "source_type": _safe_str(item.get("source_type"), default="NEWS"),
                "event_category": _safe_str(item.get("event_category"), default="GENERAL"),
                "sentiment": _safe_str(item.get("sentiment"), default="NEUTRAL"),
                "sentiment_score": _safe_float(item.get("sentiment_score")),
            }
        )
    return normalized


class ReportPDF(FPDF):
    """Custom FPDF subclass with branded FinCrew running headers and page footers."""

    def __init__(self, ticker: str, company_name: str, currency: str):
        super().__init__(orientation="P", unit="mm", format="A4")
        self.ticker = ticker
        self.company_name = company_name
        self.currency = currency
        self.set_margins(15, 16, 15)

    @staticmethod
    def _clean(text: str) -> str:
        if not text:
            return ""
        s = str(text)
        s = s.replace("\u20b9", "INR ").replace("Rs.", "INR ")
        s = s.replace("\u2014", "--").replace("\u2013", "-").replace("\u2026", "...")
        s = (
            s.replace("\u201c", '"')
            .replace("\u201d", '"')
            .replace("\u2018", "'")
            .replace("\u2019", "'")
            .replace("\u02bc", "'")
        )
        s = s.replace("\u2022", "*").replace("\u2192", "->")
        return s.encode("latin-1", "replace").decode("latin-1")

    def header(self):
        # Cover page handles its own full-bleed dark branding header
        if self.page_no() == 1:
            return
        self.set_fill_color(197, 245, 0)  # FinCrew lime #C5F500
        self.rect(15, 9, 3, 5.5, style="F")
        self.set_xy(20, 8.5)
        self.set_font("Helvetica", "B", 8.5)
        self.set_text_color(17, 19, 24)
        self.cell(
            125,
            6,
            self._clean(f"FINCREW EQUITY RESEARCH  |  {self.ticker} - {self.company_name}"),
        )
        self.set_font("Helvetica", "B", 8)
        self.set_text_color(100, 116, 139)
        self.cell(0, 6, self._clean(f"Currency: {self.currency}"), align="R", new_x="LMARGIN", new_y="NEXT")
        self.set_draw_color(226, 232, 240)
        self.line(15, 15.5, 195, 15.5)
        self.ln(3)

    def footer(self):
        self.set_y(-13)
        self.set_draw_color(226, 232, 240)
        self.line(15, self.get_y(), 195, self.get_y())
        self.set_font("Helvetica", "I", 7.5)
        self.set_text_color(148, 163, 184)
        self.cell(125, 8, self._clean("FinCrew Multi-Agent Research | Confidential & Institutional Analytical Use"))
        self.set_font("Helvetica", "B", 7.5)
        self.set_text_color(100, 116, 139)
        self.cell(0, 8, f"Page {self.page_no()} / {{nb}}", align="R")


class ReportExporter:
    """
    Exports synthesized Module 8 multi-agent research reports consistently across 4 formats:
      1. Structured JSON (.json)
      2. Clean Markdown (.md)
      3. Interactive Responsive HTML (.html)
      4. Branded Institutional PDF (.pdf)
    """

    @classmethod
    def _build_canonical_data(cls, report: ResearchReport) -> Dict[str, Any]:
        """Build a unified, single-source-of-truth view-model for all four exports."""
        fundamental = report.fundamental_data or {}
        market_res = fundamental.get("market_research", {})
        technical = report.technical_data or {}
        sentiment = report.sentiment_data or {}
        risk = report.risk_data or {}
        supervisor = getattr(report, "supervisor_data", None) or {}
        dossier = _resolve_module8_dossier(report)

        f_sup = fundamental.get("supporting_data") or {}
        t_sup = technical.get("supporting_data") or {}
        s_sup = sentiment.get("supporting_data") or {}
        r_sup = risk.get("supporting_data") or {}

        is_inr = report.ticker.endswith((".NS", ".BO")) or market_res.get("currency") == "INR"
        currency = "INR" if is_inr else "USD"
        curr_sym = "₹" if is_inr else "$"
        market_code = "IN" if is_inr else "US"
        exchange = (
            (dossier.get("report_sections") or {}).get("A_company_overview", {}).get("factual_data", {}).get("exchange")
            or ("NSE" if report.ticker.endswith(".NS") else ("BSE" if report.ticker.endswith(".BO") else "US Equity"))
        )

        created_iso = report.created_at.isoformat() if hasattr(report.created_at, "isoformat") else str(report.created_at)
        fetched_at = dossier.get("data_fetched_at") or (
            report.data_fetched_at.isoformat()
            if getattr(report, "data_fetched_at", None) and hasattr(report.data_fetched_at, "isoformat")
            else None
        )
        data_source = dossier.get("data_source") or getattr(report, "data_source", None) or "Yahoo Finance (yfinance)"
        analysis_period = dossier.get("analysis_period") or (supervisor.get("request_understanding") or {}).get("analysis_period") or "1y"

        current_price = _safe_float(report.current_price)
        target_price = _safe_float(report.target_price)
        confidence_score = _safe_float(report.confidence_score)
        implied_upside = (
            round(((target_price - current_price) / current_price) * 100, 1)
            if (target_price is not None and current_price is not None and current_price > 0)
            else None
        )

        sections = dossier.get("report_sections") or {}
        sec_a = sections.get("A_company_overview") or {}
        sec_b = sections.get("B_fundamental_analysis") or {}
        sec_c = sections.get("C_technical_analysis") or {}
        sec_d = sections.get("D_news_and_sentiment") or {}
        sec_e = sections.get("E_risk_assessment") or {}
        sec_f = sections.get("F_conflicting_findings") or {}
        sec_g = sections.get("G_final_ai_interpretation") or {}

        raw_articles = sentiment.get("articles") or s_sup.get("articles") or []
        sources = _normalize_sources(dossier.get("supporting_sources") or [], raw_articles)
        limitations = _deduplicate_limitations(
            list(dossier.get("data_limitations_and_uncertainty") or risk.get("data_limitations") or [])
        )
        conflicts = list((sec_f.get("factual_data") or {}).get("conflicts") or supervisor.get("detected_conflicts") or risk.get("conflicting_findings") or [])

        is_bank = _is_financial_sector_report(market_res, f_sup)
        net_debt = _safe_float(f_sup.get("net_debt"))
        if net_debt is None and f_sup.get("total_debt") is not None and f_sup.get("total_cash") is not None:
            net_debt = float(f_sup["total_debt"]) - float(f_sup["total_cash"])

        historical_statements = list(f_sup.get("historical_comparison") or [])
        peers = list((f_sup.get("peer_comparison") or {}).get("peers") or [])
        ohlcv_history = [row for row in (t_sup.get("ohlcv_history") or []) if isinstance(row, dict) and row.get("close") is not None]
        sent_counts = _compute_sentiment_counts(raw_articles or sources, s_sup)
        scenarios = _normalize_scenarios(risk.get("scenarios") or r_sup.get("scenarios") or {})

        raw_earnings_date = (s_sup.get("earnings_calendar") or {}).get("Earnings Date")
        if isinstance(raw_earnings_date, list) and raw_earnings_date:
            upcoming_earnings = str(raw_earnings_date[0])
        elif raw_earnings_date:
            upcoming_earnings = str(raw_earnings_date)
        else:
            upcoming_earnings = None

        metadata = {
            "report_id": report.id,
            "session_id": report.session_id,
            "ticker": report.ticker,
            "company_name": report.company_name,
            "market": market_code,
            "exchange": exchange,
            "currency": currency,
            "currency_symbol": curr_sym,
            "generated_at": created_iso,
            "data_source": data_source,
            "data_fetched_at": fetched_at,
            "analysis_period": analysis_period,
            "ai_status": dossier.get("ai_status", "UNAVAILABLE"),
            "ai_provider": dossier.get("ai_provider"),
            "ai_model": dossier.get("ai_model"),
            "ai_generated_at": dossier.get("ai_generated_at"),
            "ai_error": dossier.get("ai_error"),
            "generator": "FinCrew Multi-Agent Research System",
            "schema_version": dossier.get("schema_version", "module8.v1"),
            "version": "2.1",
        }

        summary = {
            "recommendation": report.recommendation,
            "confidence_score": confidence_score,
            "current_price": current_price,
            "target_price": target_price,
            "implied_upside_percent": implied_upside,
            "executive_summary": report.executive_summary,
        }

        canonical_sections = {
            "company_overview": {
                "factual_data": {
                    "ticker": report.ticker,
                    "company_name": report.company_name,
                    "market": market_code,
                    "exchange": exchange,
                    "sector": market_res.get("sector"),
                    "industry": market_res.get("industry"),
                    "currency": currency,
                    "current_price": current_price,
                    "data_source": data_source,
                    "data_fetched_at": fetched_at,
                },
                "calculated_metrics": {
                    "market_cap_category": market_res.get("market_cap_category"),
                    "key_findings": list(market_res.get("key_findings") or []),
                },
                "ai_interpretation": sec_a.get("ai_interpretation"),
            },
            "executive_summary": {
                "factual_data": {
                    "current_price": current_price,
                    "currency": currency,
                },
                "calculated_metrics": {
                    "recommendation": report.recommendation,
                    "confidence_score": confidence_score,
                    "target_price": target_price,
                    "implied_upside_percent": implied_upside,
                    "committee_summary": report.executive_summary,
                },
                "ai_interpretation": (sec_g.get("ai_interpretation") or {}).get("executive_summary")
                if isinstance(sec_g.get("ai_interpretation"), dict)
                else None,
            },
            "fundamental_analysis": {
                "factual_data": {
                    "currency": currency,
                    "is_financial_institution": is_bank,
                    "total_revenue": _safe_float(f_sup.get("total_revenue")),
                    "ebitda": None if (is_bank and f_sup.get("ebitda") is None) else _safe_float(f_sup.get("ebitda")),
                    "free_cash_flow": _safe_float(f_sup.get("free_cash_flow")),
                    "total_cash": _safe_float(f_sup.get("total_cash")),
                    "total_debt": _safe_float(f_sup.get("total_debt")),
                    "dividend_yield": _safe_float(f_sup.get("dividend_yield")),
                },
                "calculated_metrics": {
                    "valuation_status": fundamental.get("valuation_status"),
                    "financial_health_score": _safe_float(fundamental.get("financial_health_score")),
                    "profitability_grade": fundamental.get("profitability_grade"),
                    "solvency_risk": fundamental.get("solvency_risk"),
                    "pe_ratio": _safe_float(f_sup.get("pe_ratio")),
                    "pe_source": f_sup.get("pe_source"),
                    "forward_pe": _safe_float(f_sup.get("forward_pe")),
                    "price_to_book": _safe_float(f_sup.get("price_to_book")),
                    "pb_source": f_sup.get("pb_source"),
                    "return_on_equity": _safe_float(f_sup.get("return_on_equity")),
                    "roe_source": f_sup.get("roe_source"),
                    "profit_margins": _safe_float(f_sup.get("profit_margins")),
                    "operating_margins": _safe_float(f_sup.get("operating_margins")),
                    "gross_margins": None
                    if (is_bank and (f_sup.get("gross_margins") is None or _safe_float(f_sup.get("gross_margins")) == 0.0))
                    else _safe_float(f_sup.get("gross_margins")),
                    "debt_to_equity": _safe_float(f_sup.get("debt_to_equity")),
                    "net_debt": net_debt,
                    "current_ratio": _safe_float(f_sup.get("current_ratio")),
                    "revenue_growth": _safe_float(f_sup.get("revenue_growth")),
                    "earnings_growth": _safe_float(f_sup.get("earnings_growth")),
                    "yoy_revenue_change_pct": _safe_float(f_sup.get("yoy_revenue_change_pct")),
                    "yoy_earnings_change_pct": _safe_float(f_sup.get("yoy_earnings_change_pct")),
                    "key_findings": list(fundamental.get("key_findings") or []),
                    "warnings_and_limitations": list(fundamental.get("warnings_and_limitations") or []),
                },
                "ai_interpretation": sec_b.get("ai_interpretation"),
            },
            "financial_statements": {
                "factual_data": {
                    "currency": currency,
                    "periods": historical_statements,
                },
                "calculated_metrics": {
                    "period_count": len(historical_statements),
                    "yoy_revenue_change_pct": _safe_float(f_sup.get("yoy_revenue_change_pct")),
                    "yoy_earnings_change_pct": _safe_float(f_sup.get("yoy_earnings_change_pct")),
                },
                "ai_interpretation": None,
            },
            "sector_peer_benchmarking": {
                "factual_data": {
                    "sector": market_res.get("sector"),
                    "peers": peers,
                },
                "calculated_metrics": {
                    "peer_count": len(peers),
                },
                "ai_interpretation": None,
            },
            "technical_analysis": {
                "factual_data": {
                    "currency": currency,
                    "history_bars_analyzed": len(ohlcv_history),
                    "date_range": {
                        "start": ohlcv_history[0].get("date") if ohlcv_history else None,
                        "end": ohlcv_history[-1].get("date") if ohlcv_history else None,
                    },
                    "ohlcv_history": ohlcv_history,
                },
                "calculated_metrics": {
                    "trend_direction": technical.get("trend_direction"),
                    "momentum_state": technical.get("momentum_state"),
                    "rsi_14": _safe_float(t_sup.get("rsi_14")),
                    "sma_50": _safe_float(t_sup.get("sma_50")),
                    "sma_200": _safe_float(t_sup.get("sma_200")),
                    "ema_12": _safe_float(t_sup.get("ema_12")),
                    "ema_20": _safe_float(t_sup.get("ema_20")),
                    "ema_26": _safe_float(t_sup.get("ema_26")),
                    "ema_50": _safe_float(t_sup.get("ema_50")),
                    "macd_line": _safe_float(t_sup.get("macd_line")),
                    "macd_signal": _safe_float(t_sup.get("macd_signal")),
                    "macd_histogram": _safe_float(t_sup.get("macd_histogram")),
                    "macd_crossover": t_sup.get("macd_crossover"),
                    "annualized_volatility_pct": _safe_float(t_sup.get("annualized_volatility_pct")),
                    "max_drawdown_pct": _safe_float(t_sup.get("max_drawdown_pct")),
                    "price_change_30d_pct": _safe_float(t_sup.get("price_change_30d_pct")),
                    "price_change_90d_pct": _safe_float(t_sup.get("price_change_90d_pct")),
                    "key_support": _safe_float(technical.get("key_support")),
                    "key_resistance": _safe_float(technical.get("key_resistance")),
                    "detected_conditions": list(technical.get("detected_conditions") or t_sup.get("detected_conditions") or []),
                    "key_findings": list(technical.get("key_findings") or []),
                },
                "ai_interpretation": sec_c.get("ai_interpretation"),
            },
            "news_and_sentiment": {
                "factual_data": {
                    "news_sample_size": sentiment.get("news_sample_size") or len(sources),
                    "positive_count": sent_counts["positive"],
                    "negative_count": sent_counts["negative"],
                    "neutral_count": sent_counts["neutral"],
                    "positive_catalysts": list(sentiment.get("positive_catalysts") or []),
                    "negative_concerns": list(sentiment.get("negative_concerns") or []),
                    "upcoming_earnings_date": upcoming_earnings,
                    "official_announcements": list(s_sup.get("official_announcements") or []),
                },
                "calculated_metrics": {
                    "sentiment_label": sentiment.get("sentiment_label"),
                    "sentiment_score": _safe_float(sentiment.get("sentiment_score")),
                    "conflicting_news_detected": bool(sentiment.get("conflicting_news_detected")),
                    "event_breakdown": sentiment.get("event_breakdown") or s_sup.get("event_breakdown") or {},
                    "key_findings": list(sentiment.get("key_findings") or []),
                },
                "ai_interpretation": sec_d.get("ai_interpretation"),
            },
            "supporting_sources": {
                "factual_data": {
                    "data_source": data_source,
                    "data_fetched_at": fetched_at,
                    "articles": sources,
                },
                "calculated_metrics": {
                    "article_count": len(sources),
                },
                "ai_interpretation": None,
            },
            "risk_assessment": {
                "factual_data": {
                    "currency": currency,
                    "sector_risks": list(risk.get("sector_risks") or r_sup.get("sector_risks") or []),
                    "primary_risk_factors": list(risk.get("primary_risk_factors") or []),
                    "bear_case_scenario": risk.get("bear_case_scenario"),
                },
                "calculated_metrics": {
                    "risk_level": risk.get("risk_level"),
                    "risk_score": _safe_float(risk.get("risk_score")),
                    "historical_volatility_pct": _safe_float(risk.get("historical_volatility_pct") or r_sup.get("historical_volatility_pct")),
                    "max_drawdown_pct": _safe_float(risk.get("max_drawdown_pct") or r_sup.get("max_drawdown_pct")),
                    "beta": _safe_float(r_sup.get("beta")),
                    "key_findings": list(risk.get("key_findings") or []),
                },
                "ai_interpretation": sec_e.get("ai_interpretation"),
            },
            "risk_scenarios": {
                "factual_data": {"currency": currency},
                "calculated_metrics": {
                    "scenarios": scenarios,
                },
                "ai_interpretation": None,
            },
            "cross_agent_conflicts": {
                "factual_data": {
                    "conflicts": conflicts,
                },
                "calculated_metrics": {
                    "conflict_count": len(conflicts),
                },
                "ai_interpretation": sec_f.get("ai_interpretation"),
            },
            "data_limitations_and_uncertainty": {
                "factual_data": {
                    "limitations": limitations,
                },
                "calculated_metrics": {
                    "limitation_count": len(limitations),
                },
                "ai_interpretation": None,
            },
            "final_ai_interpretation": {
                "factual_data": {
                    "ai_status": dossier.get("ai_status", "UNAVAILABLE"),
                    "ai_provider": dossier.get("ai_provider"),
                    "ai_model": dossier.get("ai_model"),
                    "ai_generated_at": dossier.get("ai_generated_at"),
                },
                "calculated_metrics": {
                    "consensus_recommendation": report.recommendation,
                    "confidence_score": confidence_score,
                    "target_price": target_price,
                },
                "ai_interpretation": sec_g.get("ai_interpretation") if isinstance(sec_g.get("ai_interpretation"), dict) else None,
            },
            "disclaimer": DISCLAIMER_TEXT,
        }

        return {
            "metadata": metadata,
            "summary": summary,
            "sections": canonical_sections,
            "module8_sections": sections,
            "supporting_sources": sources,
            "data_limitations_and_uncertainty": limitations,
            "specialist_analyses": {
                "market_research": market_res,
                "fundamental_analysis": {k: v for k, v in fundamental.items() if k != "market_research"},
                "technical_analysis": technical,
                "sentiment_analysis": sentiment,
                "risk_analysis": risk,
            },
            "disclaimer": DISCLAIMER_TEXT,
        }

    @classmethod
    def export_json(cls, report: ResearchReport) -> Dict[str, Any]:
        """Return structured, backward-compatible, strictly typed JSON report."""
        canonical = cls._build_canonical_data(report)
        # Keep top-level technical supporting_data clean in JSON while still exposing canonical ohlcv_history
        return canonical

    @classmethod
    def export_markdown(cls, report: ResearchReport) -> str:
        """Render a clean, structured, GitHub-Flavored Markdown institutional research report."""
        data = cls._build_canonical_data(report)
        meta = data["metadata"]
        summ = data["summary"]
        secs = data["sections"]
        m8 = data["module8_sections"] or {}
        spec = data["specialist_analyses"]

        currency = meta["currency"]
        curr_sym = meta["currency_symbol"]
        curr_p = _safe_num(summ["current_price"], prefix=curr_sym)
        targ_p = _safe_num(summ["target_price"], prefix=curr_sym)
        upside = _format_signed_pct(summ["implied_upside_percent"], decimals=1) if summ["implied_upside_percent"] is not None else "N/A"
        conf = f"{int((summ['confidence_score'] or 0) * 100)}%"
        retrieved = _safe_str(meta.get("data_fetched_at"))
        ai_status_label = meta.get("ai_status", "UNAVAILABLE")
        ai_model_label = f"{meta.get('ai_provider')}/{meta.get('ai_model')}" if meta.get("ai_model") else "Not Configured"

        co = secs["company_overview"]
        fa = secs["fundamental_analysis"]
        fs = secs["financial_statements"]
        pr = secs["sector_peer_benchmarking"]
        ta = secs["technical_analysis"]
        ns = secs["news_and_sentiment"]
        ss = secs["supporting_sources"]
        ra = secs["risk_assessment"]
        rs = secs["risk_scenarios"]
        cf = secs["cross_agent_conflicts"]
        dl = secs["data_limitations_and_uncertainty"]
        fi = secs["final_ai_interpretation"]

        fa_f = fa["factual_data"]
        fa_c = fa["calculated_metrics"]
        is_bank = fa_f["is_financial_institution"]
        ebitda_str = "Not Applicable (Banking)" if (is_bank and fa_f["ebitda"] is None) else _format_large_money(fa_f["ebitda"], currency=currency)
        gross_str = "Not Applicable (Banking)" if (is_bank and fa_c["gross_margins"] is None) else _format_margin_pct(fa_c["gross_margins"])
        div_str = _format_dividend_yield_pct(fa_f["dividend_yield"])

        md: List[str] = [
            f"# Institutional Equity Research: {report.company_name} ({report.ticker})",
            "",
            f"**Generated:** {meta['generated_at'][:19]} | **Market:** {meta['market']} ({meta['exchange']}) | **Currency:** {currency} ({curr_sym}) | **Data Source:** {meta['data_source']} | **Data Retrieved:** {retrieved} | **Analysis Period:** {meta['analysis_period']} | **AI Status:** {ai_status_label} ({ai_model_label})",
            "",
            "> **Provenance Legend:** `[FACTUAL DATA]` = verified provider figures & retrieved sources | `[CALCULATED METRICS]` = FinCrew deterministic calculations | `[AI-GENERATED INTERPRETATION]` = analytical narrative synthesized strictly from supplied evidence.",
            "",
            "---",
            "",
            "## Table of Contents",
            "1. [Company Overview](#a-company-overview--1-market-positioning--industry-dynamics)",
            "2. [Investment Committee Executive Summary](#investment-committee-executive-summary)",
            "3. [Fundamental Analysis](#b-fundamental-analysis--2-fundamental-health--valuation-assessment)",
            "4. [Historical Financial Statements](#4-historical-financial-statements)",
            "5. [Sector Peer Benchmarking](#5-sector-peer-benchmarking)",
            "6. [Technical Analysis](#c-technical-analysis--3-technical-momentum--key-levels)",
            "7. [News and Sentiment Summary](#d-news-and-sentiment-summary--4-market-sentiment--media-digest)",
            "8. [Supporting Sources & Timestamps](#supporting-sources--timestamps-factual-data)",
            "9. [Risk Assessment](#e-risk-assessment--5-downside-risk-analysis--bear-case)",
            "10. [Risk Scenarios](#10-risk-scenario-modeling)",
            "11. [Cross-Agent Conflicting Findings](#f-conflicting-findings)",
            "12. [Data Limitations & Uncertainty](#data-limitations--uncertainty)",
            "13. [Final AI Research Interpretation](#g-final-ai-research-interpretation)",
            "14. [Regulatory & Investment Disclaimer](#regulatory--investment-disclaimer)",
            "",
            "---",
            "",
            "## Investment Committee Executive Summary",
            "",
            "| Metric | Classification | Value |",
            "| :--- | :--- | :--- |",
            f"| **Ticker** | `[FACTUAL DATA]` | `{_md_cell(report.ticker)}` |",
            f"| **Company Name** | `[FACTUAL DATA]` | {_md_cell(report.company_name)} |",
            f"| **Market & Exchange** | `[FACTUAL DATA]` | {_md_cell(meta['market'])} / {_md_cell(meta['exchange'])} |",
            f"| **Consensus Recommendation** | `[CALCULATED METRICS]` | **{_md_cell(report.recommendation)}** |",
            f"| **Committee Confidence** | `[CALCULATED METRICS]` | {conf} |",
            f"| **Current Trading Price** | `[FACTUAL DATA]` | {curr_p} ({currency}) |",
            f"| **12-Month Target Price** | `[CALCULATED METRICS]` | {targ_p} ({currency}) |",
            f"| **Implied Return Potential** | `[CALCULATED METRICS]` | {upside} |",
            "",
            "### Deterministic Committee Summary [CALCULATED METRICS]",
            "",
            (report.executive_summary or "Executive summary unavailable.").replace("\n", "\n\n"),
            "",
            "---",
            "",
            "## A. Company Overview — 1. Market Positioning & Industry Dynamics",
            "",
            "**[FACTUAL DATA]**",
            f"- **Market / Exchange:** {_safe_str(co['factual_data'].get('market'))} / {_safe_str(co['factual_data'].get('exchange'))}",
            f"- **Sector:** {_safe_str(co['factual_data'].get('sector'))}",
            f"- **Industry:** {_safe_str(co['factual_data'].get('industry'))}",
            f"- **Current Price & Currency:** {curr_p} {currency}",
            f"- **Data Retrieval Timestamp:** {retrieved}",
            "",
            "**[CALCULATED METRICS]**",
            f"- **Market Cap Classification:** {_safe_str(co['calculated_metrics'].get('market_cap_category'))}",
            *[f"- {f}" for f in co["calculated_metrics"]["key_findings"]],
        ]

        if co.get("ai_interpretation"):
            md.extend(["", "**[AI-GENERATED INTERPRETATION]**", "", str(co["ai_interpretation"])])

        md.extend([
            "",
            "---",
            "",
            "## B. Fundamental Analysis — 2. Fundamental Health & Valuation Assessment",
            "",
            "**[FACTUAL DATA]**",
            f"- **Total Revenue:** {_format_large_money(fa_f['total_revenue'], currency=currency)}",
            f"- **EBITDA:** {ebitda_str}",
            f"- **Free Cash Flow:** {_format_large_money(fa_f['free_cash_flow'], currency=currency)}",
            f"- **Total Cash Reserves:** {_format_large_money(fa_f['total_cash'], currency=currency)}",
            f"- **Total Debt:** {_format_large_money(fa_f['total_debt'], currency=currency)}",
            f"- **Dividend Yield:** {div_str}",
            "",
            "**[CALCULATED METRICS]**",
            "",
            "| Metric | Classification | Value | Source / Basis |",
            "| :--- | :--- | :--- | :--- |",
            f"| **Valuation Assessment** | `[CALCULATED METRICS]` | {_md_cell(_safe_str(fa_c['valuation_status']))} | Multi-Factor Scoring |",
            f"| **Financial Health Score** | `[CALCULATED METRICS]` | {_safe_num(fa_c['financial_health_score'], suffix='/100', decimals=1)} | Solvency & Margin Composite |",
            f"| **Trailing P/E Ratio** | `[CALCULATED METRICS]` | {_safe_num(fa_c['pe_ratio'], suffix='x')} | {_md_cell(_safe_str(fa_c['pe_source'], default='Provider'))} |",
            f"| **Forward P/E Ratio** | `[CALCULATED METRICS]` | {_safe_num(fa_c['forward_pe'], suffix='x')} | Provider Estimate |",
            f"| **Price-to-Book (P/B)** | `[CALCULATED METRICS]` | {_safe_num(fa_c['price_to_book'], suffix='x')} | {_md_cell(_safe_str(fa_c['pb_source'], default='Provider'))} |",
            f"| **Return on Equity (ROE)** | `[CALCULATED METRICS]` | {_format_margin_pct(fa_c['return_on_equity'])} | {_md_cell(_safe_str(fa_c['roe_source'], default='Provider'))} |",
            f"| **Profitability Grade** | `[CALCULATED METRICS]` | {_md_cell(_safe_str(fa_c['profitability_grade']))} | Margin Benchmark |",
            f"| **Solvency Risk** | `[CALCULATED METRICS]` | {_md_cell(_safe_str(fa_c['solvency_risk']))} | Balance Sheet Leverage |",
            f"| **Debt-to-Equity Ratio** | `[CALCULATED METRICS]` | {_format_ratio_pct(fa_c['debt_to_equity'])} | Balance Sheet |",
            f"| **Current Ratio** | `[CALCULATED METRICS]` | {'Not Applicable (Banking)' if (is_bank and fa_c['current_ratio'] is None) else _safe_num(fa_c['current_ratio'], suffix='x')} | Liquidity Ratio |",
            f"| **Net Cash / Net Debt** | `[CALCULATED METRICS]` | {_format_large_money(fa_c['net_debt'], currency=currency)} | Debt Minus Cash |",
            f"| **Net / Operating / Gross Margins** | `[CALCULATED METRICS]` | {_format_margin_pct(fa_c['profit_margins'])} / {_format_margin_pct(fa_c['operating_margins'])} / {gross_str} | Income Statement |",
            f"| **Revenue / Earnings Growth** | `[CALCULATED METRICS]` | {_format_margin_pct(fa_c['revenue_growth'])} / {_format_margin_pct(fa_c['earnings_growth'])} | YoY Provider Growth |",
            "",
            "**Fundamental Findings:**",
            *([f"- {f}" for f in fa_c["key_findings"]] or ["- No specific fundamental findings logged."]),
        ])

        if fa.get("ai_interpretation"):
            md.extend(["", "**[AI-GENERATED INTERPRETATION]**", "", str(fa["ai_interpretation"])])

        # 4. Financial Statements
        md.extend(["", "---", "", "## 4. Historical Financial Statements", "", "**[FACTUAL DATA]**", ""])
        if fs["factual_data"]["periods"]:
            md.extend([
                f"| Fiscal Period | Total Revenue ({currency}) | Operating Income ({currency}) | Net Income ({currency}) |",
                "| :--- | :--- | :--- | :--- |",
            ])
            for row in fs["factual_data"]["periods"]:
                md.append(
                    f"| {_md_cell(_safe_str(row.get('period'), default='Period'))} "
                    f"| {_md_cell(_format_large_money(row.get('total_revenue'), currency=currency))} "
                    f"| {_md_cell(_format_large_money(row.get('operating_income'), currency=currency))} "
                    f"| {_md_cell(_format_large_money(row.get('net_income'), currency=currency))} |"
                )
        else:
            md.append("- Multi-period historical financial statement rows were unavailable from the provider for this report.")

        # 5. Sector Peer Benchmarking
        md.extend(["", "---", "", "## 5. Sector Peer Benchmarking", "", "**[FACTUAL DATA] & [CALCULATED METRICS]**", ""])
        if pr["factual_data"]["peers"]:
            md.extend([
                "| Peer Ticker | Company Name | Trailing P/E | P/B Ratio | ROE |",
                "| :--- | :--- | :--- | :--- | :--- |",
            ])
            for p in pr["factual_data"]["peers"]:
                md.append(
                    f"| `{_md_cell(_safe_str(p.get('ticker')))}` "
                    f"| {_md_cell(_safe_str(p.get('company_name')))} "
                    f"| {_safe_num(p.get('pe_ratio'), suffix='x', decimals=1)} "
                    f"| {_safe_num(p.get('price_to_book'), suffix='x', decimals=1)} "
                    f"| {_format_margin_pct(p.get('roe'))} |"
                )
        else:
            md.append("- Automated sector peer comparison data was unavailable for this report.")

        # 6. Technical Analysis
        ta_f = ta["factual_data"]
        ta_c = ta["calculated_metrics"]
        date_span = (
            f"{ta_f['date_range']['start']} to {ta_f['date_range']['end']} ({ta_f['history_bars_analyzed']} trading bars)"
            if ta_f["history_bars_analyzed"] > 0
            else "Unavailable"
        )
        md.extend([
            "",
            "---",
            "",
            "## C. Technical Analysis — 3. Technical Momentum & Key Levels",
            "",
            "**[FACTUAL DATA]**",
            f"- **Historical Window Analyzed:** {date_span}",
            "",
            "**[CALCULATED METRICS]**",
            "",
            "| Technical Indicator | Value |",
            "| :--- | :--- |",
            f"| **Trend Direction** | {_md_cell(_safe_str(ta_c['trend_direction']))} |",
            f"| **Momentum State** | {_md_cell(_safe_str(ta_c['momentum_state']))} |",
            f"| **Wilder RSI-14** | {_safe_num(ta_c['rsi_14'], decimals=2)} |",
            f"| **SMA-50 / SMA-200** | {_safe_num(ta_c['sma_50'], prefix=curr_sym)} / {_safe_num(ta_c['sma_200'], prefix=curr_sym)} |",
            f"| **EMA-12 / EMA-20 / EMA-26 / EMA-50** | {_safe_num(ta_c['ema_12'], prefix=curr_sym)} / {_safe_num(ta_c['ema_20'], prefix=curr_sym)} / {_safe_num(ta_c['ema_26'], prefix=curr_sym)} / {_safe_num(ta_c['ema_50'], prefix=curr_sym)} |",
            f"| **MACD (Line / Signal / Histogram)** | {_safe_num(ta_c['macd_line'], decimals=4)} / {_safe_num(ta_c['macd_signal'], decimals=4)} / {_safe_num(ta_c['macd_histogram'], decimals=4)} |",
            f"| **Annualized Volatility** | {_format_ratio_pct(ta_c['annualized_volatility_pct'])} |",
            f"| **Maximum Historical Drawdown** | {_format_ratio_pct(ta_c['max_drawdown_pct'])} |",
            f"| **Key Support / Resistance** | {_safe_num(ta_c['key_support'], prefix=curr_sym)} / {_safe_num(ta_c['key_resistance'], prefix=curr_sym)} |",
            f"| **30-Day / 90-Day Return** | {_format_signed_pct(ta_c['price_change_30d_pct'])} / {_format_signed_pct(ta_c['price_change_90d_pct'])} |",
            "",
            "**Technical Findings:**",
            *([f"- {f}" for f in ta_c["key_findings"]] or ["- No technical findings logged."]),
        ])

        if ta.get("ai_interpretation"):
            md.extend(["", "**[AI-GENERATED INTERPRETATION]**", "", str(ta["ai_interpretation"])])

        # 7. News and Sentiment
        ns_f = ns["factual_data"]
        ns_c = ns["calculated_metrics"]
        md.extend([
            "",
            "---",
            "",
            "## D. News and Sentiment Summary — 4. Market Sentiment & Media Digest",
            "",
            "**[FACTUAL DATA]**",
            f"- **Publications Sampled:** {ns_f['news_sample_size']} (Positive: {ns_f['positive_count']} | Negative: {ns_f['negative_count']} | Neutral: {ns_f['neutral_count']})",
            f"- **Tracked Upcoming Earnings Event:** {ns_f['upcoming_earnings_date'] or 'None flagged in feed'}",
            "",
            "**[CALCULATED METRICS]**",
            f"- **Sentiment Stance:** {_safe_str(ns_c['sentiment_label'])}",
            f"- **Normalized Score:** {_safe_num(ns_c['sentiment_score'], decimals=2)} (-1.0 to +1.0)",
            f"- **Conflicting News Detected:** {'Yes' if ns_c['conflicting_news_detected'] else 'No'}",
            "",
            "**Positive Growth Catalysts:**",
            *([f"- {c}" for c in ns_f["positive_catalysts"]] or ["- No positive catalysts flagged."]),
            "",
            "**Headline & Market Concerns:**",
            *([f"- {c}" for c in ns_f["negative_concerns"]] or ["- No negative headline concerns flagged."]),
            "",
            "**Sentiment Findings:**",
            *([f"- {f}" for f in ns_c["key_findings"]] or ["- No sentiment findings logged."]),
        ])

        if ns.get("ai_interpretation"):
            md.extend(["", "**[AI-GENERATED INTERPRETATION]**", "", str(ns["ai_interpretation"])])

        # 8. Supporting Sources & Timestamps
        md.extend([
            "",
            "---",
            "",
            "## Supporting Sources & Timestamps [FACTUAL DATA]",
            "",
            f"- **Primary Market Data Source:** {meta['data_source']}",
            f"- **Data Retrieval Timestamp:** {retrieved}",
            "",
        ])
        if ss["factual_data"]["articles"]:
            md.extend([
                "| Article | Publisher | Published (UTC) | Sentiment | Category |",
                "| :--- | :--- | :--- | :--- | :--- |",
            ])
            for src in ss["factual_data"]["articles"][:12]:
                title_txt = _md_cell(src["title"])
                link_md = f"[{title_txt}]({src['url']})" if src["url"] else f"{title_txt} *(URL unavailable)*"
                md.append(
                    f"| {link_md} | {_md_cell(src['publisher'])} | {_md_cell(src['published_at'])} | {_md_cell(src['sentiment'])} | {_md_cell(src['event_category'])} |"
                )
            md.append("")
            for src in ss["factual_data"]["articles"][:12]:
                if src.get("summary"):
                    md.append(f"- **{src['title']}** — {src['summary']}")
        else:
            md.append("- Source articles: Unavailable for this session.")

        # 9. Risk Assessment
        ra_f = ra["factual_data"]
        ra_c = ra["calculated_metrics"]
        md.extend([
            "",
            "---",
            "",
            "## E. Risk Assessment — 5. Downside Risk Analysis & Bear Case",
            "",
            "**[CALCULATED METRICS]**",
            f"- **Assessed Risk Level:** {_safe_str(ra_c['risk_level'])}",
            f"- **Risk Score:** {_safe_num(ra_c['risk_score'], suffix='/10', decimals=1)}",
            f"- **Historical Volatility:** {_format_ratio_pct(ra_c['historical_volatility_pct'])}",
            f"- **Maximum Drawdown:** {_format_ratio_pct(ra_c['max_drawdown_pct'])}",
            f"- **Bear Case Scenario:** {_safe_str(ra_f['bear_case_scenario'])}",
            "",
            "**Risk Findings & Sector Exposure:**",
            *([f"- {f}" for f in ra_c["key_findings"]] or ["- No key risk findings logged."]),
            *[f"- Sector Risk: {sr}" for sr in ra_f["sector_risks"]],
            *[f"- Primary Downside Factor: {rf}" for rf in ra_f["primary_risk_factors"]],
        ])

        if ra.get("ai_interpretation"):
            md.extend(["", "**[AI-GENERATED INTERPRETATION]**", "", str(ra["ai_interpretation"])])

        # 10. Risk Scenarios
        md.extend(["", "---", "", "## 10. Risk Scenario Modeling", "", "**[CALCULATED METRICS]**", ""])
        if rs["calculated_metrics"]["scenarios"]:
            md.extend([
                f"| Scenario | Projected Price ({currency}) | Expected Return | Scenario Drivers |",
                "| :--- | :--- | :--- | :--- |",
            ])
            for sc in rs["calculated_metrics"]["scenarios"]:
                p_str = _safe_num(sc["projected_price"], prefix=curr_sym) if sc["projected_price"] is not None else "Unavailable"
                md.append(
                    f"| **{_md_cell(sc['label'])}** | {_md_cell(p_str)} | {_md_cell(sc['expected_return_display'])} | {_md_cell(sc['drivers'])} |"
                )
        else:
            md.append("- Stress-test scenario projections unavailable.")

        # 11. Cross-Agent Conflicts
        md.extend(["", "---", "", "## F. Conflicting Findings", "", "**[FACTUAL DATA]**", ""])
        if cf["factual_data"]["conflicts"]:
            for c in cf["factual_data"]["conflicts"]:
                if isinstance(c, dict):
                    md.append(f"- **[{c.get('severity', 'MODERATE')}] {c.get('summary')}:** {c.get('explanation')}")
                else:
                    md.append(f"- {c}")
        else:
            md.append("- No material conflicting findings detected across specialist agents.")

        if cf.get("ai_interpretation"):
            md.extend(["", "**[AI-GENERATED INTERPRETATION]**", "", str(cf["ai_interpretation"])])

        # 12. Data Limitations & Uncertainty
        md.extend(["", "---", "", "## Data Limitations & Uncertainty", "", "**[FACTUAL DATA]**", ""])
        if dl["factual_data"]["limitations"]:
            for lim in dl["factual_data"]["limitations"]:
                md.append(f"- {lim}")
        else:
            md.append("- No significant data limitations recorded.")

        # 13. Final AI Interpretation
        ai_final = fi.get("ai_interpretation")
        md.extend(["", "---", "", "## G. Final AI Research Interpretation", ""])
        if isinstance(ai_final, dict):
            md.extend([
                f"**[AI-GENERATED INTERPRETATION]** *(Model: {ai_model_label} | Timestamp: {meta.get('ai_generated_at')})*",
                "",
                "### Executive Summary",
                ai_final.get("executive_summary", ""),
                "",
                "### Overall Research Interpretation",
                ai_final.get("overall_interpretation", ""),
                "",
                "### Recommendation & Confidence Explanation",
                f"- **Recommendation Rationale:** {ai_final.get('recommendation_rationale', '')}",
                f"- **Confidence Score Explanation:** {ai_final.get('confidence_explanation', '')}",
                "",
                "**Key Strengths:**",
                *[f"- {x}" for x in ai_final.get("key_strengths", [])],
                "",
                "**Key Weaknesses:**",
                *[f"- {x}" for x in ai_final.get("key_weaknesses", [])],
                "",
                "**Opportunities:**",
                *[f"- {x}" for x in ai_final.get("opportunities", [])],
                "",
                "**Key Risks:**",
                *[f"- {x}" for x in ai_final.get("key_risks", [])],
            ])
        else:
            md.append(f"- **[AI-GENERATED INTERPRETATION UNAVAILABLE]:** {meta.get('ai_error') or 'No LLM narrative generated.'}")

        # 14. Disclaimer
        md.extend([
            "",
            "---",
            "",
            "## Regulatory & Investment Disclaimer",
            "",
            f"> {DISCLAIMER_TEXT}",
            "",
        ])

        return "\n".join(md)

    @staticmethod
    def _build_svg_technical_charts(
        ohlcv_history: List[Dict[str, Any]],
        curr_sym: str,
        currency: str,
        support: Optional[float],
        resistance: Optional[float],
    ) -> str:
        """Build responsive self-contained SVG charts (Price + SMA-50 + Volume & RSI-14) with zero external JS."""
        if len(ohlcv_history) < 3:
            return "<p class='text-muted'>Historical OHLCV chart series unavailable for this session.</p>"

        series = ohlcv_history[-120:]
        closes = [_safe_float(d.get("close")) for d in series]
        closes_clean = [c for c in closes if c is not None]
        if len(closes_clean) < 3:
            return "<p class='text-muted'>Insufficient closing prices for chart rendering.</p>"

        w, h = 760, 220
        pad_l, pad_r, pad_t, pad_b = 58, 18, 18, 28
        plot_w = w - pad_l - pad_r
        plot_h = h - pad_t - pad_b

        y_candidates = list(closes_clean)
        sma50_vals = [_safe_float(d.get("sma_50")) for d in series]
        y_candidates.extend([v for v in sma50_vals if v is not None])
        if support is not None:
            y_candidates.append(support)
        if resistance is not None:
            y_candidates.append(resistance)

        y_min = min(y_candidates) * 0.985
        y_max = max(y_candidates) * 1.015
        if y_max <= y_min:
            y_max = y_min + 1.0

        n = len(series)
        def sx(idx: int) -> float:
            return pad_l + (idx / max(1, n - 1)) * plot_w

        def sy(val: float) -> float:
            return pad_t + (1.0 - (val - y_min) / (y_max - y_min)) * plot_h

        price_pts = []
        sma_pts = []
        hover_dots = []
        step_dot = max(1, n // 18)
        for i, row in enumerate(series):
            c = _safe_float(row.get("close"))
            if c is not None:
                x_i, y_i = sx(i), sy(c)
                price_pts.append(f"{x_i:.1f},{y_i:.1f}")
                if i % step_dot == 0 or i == n - 1:
                    dt_lbl = html.escape(_safe_str(row.get("date"), default=""))
                    hover_dots.append(
                        f'<circle cx="{x_i:.1f}" cy="{y_i:.1f}" r="3.2" fill="#17191F" stroke="#C5F500" stroke-width="1.5">'
                        f"<title>{dt_lbl}: {html.escape(curr_sym)}{c:.2f} {html.escape(currency)}</title></circle>"
                    )
            s50 = _safe_float(row.get("sma_50"))
            if s50 is not None:
                sma_pts.append(f"{sx(i):.1f},{sy(s50):.1f}")

        grid_lines = []
        for t in range(5):
            frac = t / 4.0
            y_pos = pad_t + frac * plot_h
            tick_val = y_max - frac * (y_max - y_min)
            grid_lines.append(
                f'<line x1="{pad_l}" y1="{y_pos:.1f}" x2="{w - pad_r}" y2="{y_pos:.1f}" stroke="#E2E8F0" stroke-dasharray="3,3" stroke-width="1"/>'
                f'<text x="{pad_l - 6}" y="{y_pos + 3:.1f}" text-anchor="end" font-size="10" fill="#64748B">{html.escape(curr_sym)}{tick_val:,.0f}</text>'
            )

        ref_lines = []
        if support is not None:
            ys = sy(support)
            ref_lines.append(
                f'<line x1="{pad_l}" y1="{ys:.1f}" x2="{w - pad_r}" y2="{ys:.1f}" stroke="#16A34A" stroke-dasharray="5,4" stroke-width="1.2"/>'
                f'<text x="{w - pad_r}" y="{ys - 4:.1f}" text-anchor="end" font-size="9" font-weight="700" fill="#15803D">Support {html.escape(curr_sym)}{support:.2f}</text>'
            )
        if resistance is not None:
            yr = sy(resistance)
            ref_lines.append(
                f'<line x1="{pad_l}" y1="{yr:.1f}" x2="{w - pad_r}" y2="{yr:.1f}" stroke="#DC2626" stroke-dasharray="5,4" stroke-width="1.2"/>'
                f'<text x="{w - pad_r}" y="{yr - 4:.1f}" text-anchor="end" font-size="9" font-weight="700" fill="#B91C1C">Resistance {html.escape(curr_sym)}{resistance:.2f}</text>'
            )

        start_dt = html.escape(_safe_str(series[0].get("date"), default=""))
        mid_dt = html.escape(_safe_str(series[n // 2].get("date"), default=""))
        end_dt = html.escape(_safe_str(series[-1].get("date"), default=""))

        area_poly = (
            f'<polygon points="{pad_l:.1f},{pad_t + plot_h:.1f} {" ".join(price_pts)} {w - pad_r:.1f},{pad_t + plot_h:.1f}" fill="rgba(197,245,0,0.16)"/>'
            if len(price_pts) >= 2
            else ""
        )
        sma_line = (
            f'<polyline fill="none" stroke="#0EA5E9" stroke-width="1.6" stroke-dasharray="4,3" points="{" ".join(sma_pts)}"/>'
            if len(sma_pts) >= 2
            else ""
        )

        price_svg = f"""
        <div class="chart-card">
            <div class="chart-head">
                <strong>Price Action, SMA-50 &amp; Key Levels ({html.escape(currency)})</strong>
                <span class="chart-legend"><span class="dot-dark"></span>Close {f'&nbsp;<span class="dot-blue"></span>SMA-50' if sma_pts else ''}</span>
            </div>
            <svg viewBox="0 0 {w} {h}" width="100%" role="img" aria-label="Closing price chart">
                {''.join(grid_lines)}
                {area_poly}
                {''.join(ref_lines)}
                {sma_line}
                <polyline fill="none" stroke="#111318" stroke-width="2.2" points="{' '.join(price_pts)}"/>
                {''.join(hover_dots)}
                <text x="{pad_l}" y="{h - 8}" font-size="10" fill="#64748B">{start_dt}</text>
                <text x="{pad_l + plot_w / 2:.1f}" y="{h - 8}" text-anchor="middle" font-size="10" fill="#64748B">{mid_dt}</text>
                <text x="{w - pad_r}" y="{h - 8}" text-anchor="end" font-size="10" fill="#64748B">{end_dt}</text>
            </svg>
        </div>
        """

        # Volume & RSI-14 compact subcharts side by side
        vols = [(_safe_float(d.get("volume")) or 0.0) for d in series]
        max_vol = max(vols) if vols else 0.0
        vw, vh = 368, 120
        v_bars = []
        if max_vol > 0:
            bar_w = max(1.5, (vw - 36) / max(1, n) - 0.8)
            for i, v in enumerate(vols):
                bh = (v / max_vol) * (vh - 28)
                vx = 20 + (i / max(1, n)) * (vw - 36)
                vy = (vh - 18) - bh
                v_bars.append(f'<rect x="{vx:.1f}" y="{vy:.1f}" width="{bar_w:.1f}" height="{bh:.1f}" fill="#17191F" rx="1"/>')

        rsi_pairs = [(i, _safe_float(d.get("rsi_14"))) for i, d in enumerate(series) if _safe_float(d.get("rsi_14")) is not None]
        rsi_pts = []
        for idx, rval in rsi_pairs:
            rx = 28 + (idx / max(1, n - 1)) * (vw - 44)
            ry = 12 + (1.0 - max(0.0, min(100.0, rval)) / 100.0) * (vh - 30)
            rsi_pts.append(f"{rx:.1f},{ry:.1f}")
        y70 = 12 + 0.30 * (vh - 30)
        y30 = 12 + 0.70 * (vh - 30)

        subcharts_html = f"""
        <div class="subcharts-grid">
            <div class="chart-card">
                <div class="chart-head"><strong>Trading Volume</strong><span class="text-muted">{n} sessions</span></div>
                {f'<svg viewBox="0 0 {vw} {vh}" width="100%">{"".join(v_bars)}<text x="20" y="{vh - 4}" font-size="9" fill="#64748B">{start_dt}</text><text x="{vw - 16}" y="{vh - 4}" text-anchor="end" font-size="9" fill="#64748B">{end_dt}</text></svg>' if max_vol > 0 else '<p class="text-muted">Volume history unavailable.</p>'}
            </div>
            <div class="chart-card">
                <div class="chart-head"><strong>Wilder RSI-14 Oscillator</strong><span class="text-muted">30 / 70 bounds</span></div>
                {f'<svg viewBox="0 0 {vw} {vh}" width="100%"><rect x="28" y="{y70:.1f}" width="{vw - 44}" height="{y30 - y70:.1f}" fill="rgba(22,163,74,0.06)"/><line x1="28" y1="{y70:.1f}" x2="{vw - 16}" y2="{y70:.1f}" stroke="#DC2626" stroke-dasharray="3,3"/><line x1="28" y1="{y30:.1f}" x2="{vw - 16}" y2="{y30:.1f}" stroke="#16A34A" stroke-dasharray="3,3"/><text x="24" y="{y70 + 3:.1f}" text-anchor="end" font-size="9" fill="#DC2626">70</text><text x="24" y="{y30 + 3:.1f}" text-anchor="end" font-size="9" fill="#16A34A">30</text><polyline fill="none" stroke="#111318" stroke-width="1.8" points="{" ".join(rsi_pts)}"/></svg>' if len(rsi_pts) >= 2 else '<p class="text-muted">RSI series unavailable.</p>'}
            </div>
        </div>
        """
        return price_svg + subcharts_html

    @classmethod
    def export_html(cls, report: ResearchReport) -> str:
        """Render a responsive, print-friendly, XSS-sanitized FinCrew HTML institutional report."""
        data = cls._build_canonical_data(report)
        meta = data["metadata"]
        summ = data["summary"]
        secs = data["sections"]

        currency = meta["currency"]
        curr_sym = meta["currency_symbol"]
        rec = str(report.recommendation).upper()
        if "BUY" in rec:
            rec_bg, rec_fg = "#C5F500", "#111318"
        elif "SELL" in rec:
            rec_bg, rec_fg = "#FEE2E2", "#B91C1C"
        else:
            rec_bg, rec_fg = "#FEF3C7", "#92400E"

        curr_p = _safe_num(summ["current_price"], prefix=curr_sym)
        targ_p = _safe_num(summ["target_price"], prefix=curr_sym)
        upside = _format_signed_pct(summ["implied_upside_percent"]) if summ["implied_upside_percent"] is not None else "N/A"
        conf = f"{int((summ['confidence_score'] or 0) * 100)}%"

        co = secs["company_overview"]
        fa = secs["fundamental_analysis"]
        fs = secs["financial_statements"]
        pr = secs["sector_peer_benchmarking"]
        ta = secs["technical_analysis"]
        ns = secs["news_and_sentiment"]
        ss = secs["supporting_sources"]
        ra = secs["risk_assessment"]
        rs = secs["risk_scenarios"]
        cf = secs["cross_agent_conflicts"]
        dl = secs["data_limitations_and_uncertainty"]
        fi = secs["final_ai_interpretation"]

        fa_f, fa_c = fa["factual_data"], fa["calculated_metrics"]
        is_bank = fa_f["is_financial_institution"]
        ebitda_str = "Not Applicable (Banking)" if (is_bank and fa_f["ebitda"] is None) else _format_large_money(fa_f["ebitda"], currency=currency)
        gross_str = "Not Applicable (Banking)" if (is_bank and fa_c["gross_margins"] is None) else _format_margin_pct(fa_c["gross_margins"])

        def render_list(items: Sequence[Any], empty_msg: str = "None logged.") -> str:
            if not items:
                return f"<p class='text-muted'>{html.escape(empty_msg)}</p>"
            return "<ul class='clean-list'>" + "".join(f"<li>{html.escape(str(item))}</li>" for item in items) + "</ul>"

        def render_ai_box(ai_val: Any, title: str = "AI-Generated Interpretation") -> str:
            if not ai_val:
                return ""
            return (
                "<div class='ai-box'>"
                f"<span class='tag tag-ai'>{html.escape(title)}</span>"
                f"<p>{html.escape(str(ai_val))}</p>"
                "</div>"
            )

        summary_paragraphs = "".join(
            f"<p>{html.escape(p)}</p>" for p in (report.executive_summary or "").split("\n\n") if p.strip()
        ) or "<p class='text-muted'>Executive summary unavailable.</p>"

        # Financial Statements table
        stmt_rows_html = ""
        if fs["factual_data"]["periods"]:
            rows = "".join(
                "<tr>"
                f"<td><strong>{html.escape(_safe_str(r.get('period'), default='Period'))}</strong></td>"
                f"<td>{html.escape(_format_large_money(r.get('total_revenue'), currency=currency))}</td>"
                f"<td>{html.escape(_format_large_money(r.get('operating_income'), currency=currency))}</td>"
                f"<td><strong>{html.escape(_format_large_money(r.get('net_income'), currency=currency))}</strong></td>"
                "</tr>"
                for r in fs["factual_data"]["periods"]
            )
            stmt_rows_html = (
                "<div class='table-wrap'><table><thead><tr>"
                f"<th>Fiscal Period</th><th>Total Revenue ({html.escape(currency)})</th><th>Operating Income ({html.escape(currency)})</th><th>Net Income ({html.escape(currency)})</th>"
                f"</tr></thead><tbody>{rows}</tbody></table></div>"
            )
        else:
            stmt_rows_html = "<p class='text-muted'>Multi-period financial statements unavailable for this session.</p>"

        # Peer Benchmarking cards
        peers_html = ""
        if pr["factual_data"]["peers"]:
            peer_cards = "".join(
                "<div class='peer-card'>"
                f"<div class='peer-ticker'>{html.escape(_safe_str(p.get('ticker')))}</div>"
                f"<div class='peer-name'>{html.escape(_safe_str(p.get('company_name')))}</div>"
                "<div class='peer-strip'>"
                f"<div><span>P/E</span><strong>{html.escape(_safe_num(p.get('pe_ratio'), suffix='x', decimals=1))}</strong></div>"
                f"<div><span>P/B</span><strong>{html.escape(_safe_num(p.get('price_to_book'), suffix='x', decimals=1))}</strong></div>"
                f"<div><span>ROE</span><strong>{html.escape(_format_margin_pct(p.get('roe')))}</strong></div>"
                "</div></div>"
                for p in pr["factual_data"]["peers"]
            )
            peers_html = f"<div class='peers-grid'>{peer_cards}</div>"
        else:
            peers_html = "<p class='text-muted'>Sector peer comparison metrics unavailable for this session.</p>"

        # Charts SVG
        charts_html = cls._build_svg_technical_charts(
            ta["factual_data"]["ohlcv_history"], curr_sym, currency, ta["calculated_metrics"]["key_support"], ta["calculated_metrics"]["key_resistance"]
        )

        # Sources Cards
        sources_html = ""
        if ss["factual_data"]["articles"]:
            art_cards = []
            for art in ss["factual_data"]["articles"][:12]:
                t = html.escape(art["title"])
                pub = html.escape(art["publisher"])
                dt = html.escape(art["published_at"])
                sent = html.escape(art["sentiment"])
                cat = html.escape(art["event_category"])
                url = art["url"]
                sum_p = f"<p class='art-sum'>{html.escape(art['summary'])}</p>" if art.get("summary") else ""
                link_el = f'<a class="src-link" href="{html.escape(url, quote=True)}" target="_blank" rel="noopener noreferrer">Open Source &rarr;</a>' if url else "<span class='text-muted'>URL unavailable</span>"
                art_cards.append(
                    "<div class='news-card'>"
                    f"<div class='news-title'>{t}</div>{sum_p}"
                    f"<div class='news-meta'><span>{pub} &bull; {dt} &bull; <strong>{sent}</strong> ({cat})</span>{link_el}</div>"
                    "</div>"
                )
            sources_html = f"<div class='two-col-grid'>{''.join(art_cards)}</div>"
        else:
            sources_html = "<p class='text-muted'>No retrieved news sources or links recorded for this session.</p>"

        # Risk Scenarios
        scenarios_html = ""
        if rs["calculated_metrics"]["scenarios"]:
            sc_cards = []
            for sc in rs["calculated_metrics"]["scenarios"]:
                cls_mod = "sc-stress" if sc["key"] == "severe_stress_case" else ("sc-bear" if sc["key"] == "bear_case" else "sc-base")
                p_txt = _safe_num(sc["projected_price"], prefix=curr_sym) if sc["projected_price"] is not None else "N/A"
                sc_cards.append(
                    f"<div class='sc-card {cls_mod}'>"
                    f"<div class='sc-lbl'>{html.escape(sc['label'])}</div>"
                    f"<div class='sc-val'>{html.escape(p_txt)} <span>({html.escape(sc['expected_return_display'])})</span></div>"
                    f"<p>{html.escape(sc['drivers'])}</p></div>"
                )
            scenarios_html = f"<div class='scenarios-grid'>{''.join(sc_cards)}</div>"
        else:
            scenarios_html = "<p class='text-muted'>Scenario projections unavailable.</p>"

        # Conflicts
        conflicts = cf["factual_data"]["conflicts"]
        conflicts_html = (
            "<ul class='clean-list'>"
            + "".join(
                f"<li><strong>[{html.escape(str(c.get('severity', 'MODERATE')))}] {html.escape(str(c.get('summary', '')))}:</strong> {html.escape(str(c.get('explanation', '')))}</li>"
                if isinstance(c, dict)
                else f"<li>{html.escape(str(c))}</li>"
                for c in conflicts
            )
            + "</ul>"
            if conflicts
            else "<p class='text-muted'>No material conflicting findings detected across specialist agents.</p>"
        )

        # Final AI Interpretation
        ai_final = fi.get("ai_interpretation")
        if isinstance(ai_final, dict):
            final_ai_html = (
                "<div class='ai-box ai-box-lg'>"
                "<span class='tag tag-ai'>AI-Generated Final Interpretation</span>"
                f"<p><strong>Executive Summary:</strong> {html.escape(str(ai_final.get('executive_summary', '')))}</p>"
                f"<p><strong>Overall Research Interpretation:</strong> {html.escape(str(ai_final.get('overall_interpretation', '')))}</p>"
                f"<p><strong>Recommendation Rationale:</strong> {html.escape(str(ai_final.get('recommendation_rationale', '')))}</p>"
                f"<p><strong>Confidence Explanation:</strong> {html.escape(str(ai_final.get('confidence_explanation', '')))}</p>"
                "<div class='swot-grid'>"
                f"<div class='swot-card swot-pos'><strong>Key Strengths</strong>{render_list(ai_final.get('key_strengths', []))}</div>"
                f"<div class='swot-card swot-warn'><strong>Key Weaknesses</strong>{render_list(ai_final.get('key_weaknesses', []))}</div>"
                f"<div class='swot-card swot-info'><strong>Opportunities</strong>{render_list(ai_final.get('opportunities', []))}</div>"
                f"<div class='swot-card swot-risk'><strong>Key Risks</strong>{render_list(ai_final.get('key_risks', []))}</div>"
                "</div></div>"
            )
        else:
            final_ai_html = f"<p class='text-muted'>AI interpretation unavailable: {html.escape(_safe_str(meta.get('ai_error')))}</p>"

        ta_c = ta["calculated_metrics"]
        ns_f, ns_c = ns["factual_data"], ns["calculated_metrics"]
        ra_f, ra_c = ra["factual_data"], ra["calculated_metrics"]

        return f"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>FinCrew Institutional Report - {html.escape(report.company_name)} ({html.escape(report.ticker)})</title>
    <style>
        *, *::before, *::after {{ box-sizing: border-box; }}
        html {{ scroll-behavior: smooth; }}
        body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Inter, Roboto, Helvetica, Arial, sans-serif; line-height: 1.55; color: #111318; background: #F4F6FA; margin: 0; padding: 20px 14px; }}
        .shell {{ max-width: 1120px; margin: 0 auto; }}
        .hero {{ background: #111318; color: #FFFFFF; border-radius: 24px; padding: 28px 32px; margin-bottom: 18px; display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 20px; border: 1px solid rgba(255,255,255,0.08); }}
        .brand {{ display: inline-flex; align-items: center; gap: 10px; font-weight: 900; font-size: 13px; letter-spacing: 0.08em; color: #C5F500; text-transform: uppercase; margin-bottom: 8px; }}
        .brand-mark {{ width: 22px; height: 22px; border-radius: 6px; background: #C5F500; color: #111318; display: inline-flex; align-items: center; justify-content: center; font-weight: 900; font-size: 12px; }}
        .hero h1 {{ margin: 0 0 6px 0; font-size: clamp(22px, 3vw, 30px); line-height: 1.15; letter-spacing: -0.02em; }}
        .hero-meta {{ font-size: 12px; color: #94A3B8; margin: 0; word-break: break-word; }}
        .hero-actions {{ display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }}
        .rec-pill {{ padding: 8px 18px; border-radius: 999px; font-weight: 900; font-size: 13px; letter-spacing: 0.04em; background: {rec_bg}; color: {rec_fg}; }}
        .print-btn {{ padding: 8px 16px; border-radius: 999px; border: 1px solid rgba(255,255,255,0.2); background: #1E222B; color: #FFFFFF; font-weight: 700; font-size: 12px; cursor: pointer; }}
        .print-btn:hover {{ background: #C5F500; color: #111318; border-color: #C5F500; }}
        .toc {{ background: #FFFFFF; border: 1px solid #E2E8F0; border-radius: 16px; padding: 12px 16px; margin-bottom: 18px; display: flex; flex-wrap: wrap; gap: 8px; align-items: center; position: sticky; top: 10px; z-index: 20; box-shadow: 0 4px 16px rgba(17,19,24,0.05); }}
        .toc a {{ text-decoration: none; font-size: 11px; font-weight: 800; color: #334155; padding: 5px 10px; border-radius: 999px; background: #F1F5F9; white-space: nowrap; }}
        .toc a:hover {{ background: #C5F500; color: #111318; }}
        .kpi-strip {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(190px, 1fr)); gap: 14px; margin-bottom: 18px; }}
        .kpi-card {{ background: #FFFFFF; border: 1px solid #E2E8F0; border-radius: 18px; padding: 16px 18px; }}
        .kpi-card.dark {{ background: #17191F; color: #FFFFFF; border-color: #2A2E39; }}
        .kpi-lbl {{ font-size: 11px; font-weight: 800; text-transform: uppercase; letter-spacing: 0.05em; color: #64748B; }}
        .kpi-card.dark .kpi-lbl {{ color: #94A3B8; }}
        .kpi-val {{ font-size: 22px; font-weight: 900; margin-top: 4px; color: #111318; }}
        .kpi-card.dark .kpi-val {{ color: #C5F500; }}
        .card {{ background: #FFFFFF; border: 1px solid #E2E8F0; border-radius: 22px; padding: 24px 26px; margin-bottom: 18px; box-shadow: 0 2px 12px rgba(17,19,24,0.03); }}
        .sec-head {{ display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 10px; border-bottom: 1px solid #E2E8F0; padding-bottom: 10px; margin-bottom: 16px; }}
        .sec-head h2 {{ margin: 0; font-size: 18px; font-weight: 900; color: #111318; }}
        .tag {{ display: inline-block; font-size: 10px; font-weight: 800; text-transform: uppercase; letter-spacing: 0.05em; padding: 3px 9px; border-radius: 999px; }}
        .tag-fact {{ background: #E2E8F0; color: #334155; }}
        .tag-calc {{ background: #DCFCE7; color: #166534; }}
        .tag-ai {{ background: #E0E7FF; color: #3730A3; }}
        .mini-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(165px, 1fr)); gap: 10px; margin: 12px 0; }}
        .mini-tile {{ background: #F8FAFC; border: 1px solid #E2E8F0; border-radius: 12px; padding: 11px 13px; }}
        .mini-tile.dark {{ background: #17191F; border-color: #2A2E39; color: #FFFFFF; }}
        .mini-tile span {{ font-size: 10px; font-weight: 800; text-transform: uppercase; color: #64748B; display: block; }}
        .mini-tile.dark span {{ color: #94A3B8; }}
        .mini-tile strong {{ font-size: 14px; font-weight: 900; color: #111318; display: block; margin-top: 2px; word-break: break-word; }}
        .mini-tile.dark strong {{ color: #C5F500; }}
        .table-wrap {{ overflow-x: auto; border: 1px solid #E2E8F0; border-radius: 14px; margin: 12px 0; }}
        table {{ width: 100%; border-collapse: collapse; font-size: 13px; text-align: left; }}
        th {{ background: #17191F; color: #FFFFFF; padding: 10px 12px; font-size: 11px; text-transform: uppercase; letter-spacing: 0.04em; }}
        td {{ padding: 10px 12px; border-top: 1px solid #E2E8F0; color: #334155; }}
        tr:nth-child(even) td {{ background: #F8FAFC; }}
        .clean-list {{ padding-left: 18px; margin: 8px 0; color: #334155; font-size: 13.5px; }}
        .clean-list li {{ margin-bottom: 6px; }}
        .ai-box {{ background: #F5F7FF; border-left: 4px solid #4F46E5; border-radius: 0 14px 14px 0; padding: 14px 16px; margin-top: 14px; }}
        .ai-box p {{ margin: 8px 0 0 0; font-size: 13.5px; color: #1E1B4B; }}
        .ai-box-lg {{ border: 1px solid #C7D2FE; border-radius: 16px; }}
        .peers-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(230px, 1fr)); gap: 14px; }}
        .peer-card {{ background: #F8FAFC; border: 1px solid #E2E8F0; border-radius: 16px; padding: 14px; }}
        .peer-ticker {{ font-weight: 900; font-size: 15px; color: #111318; }}
        .peer-name {{ font-size: 12px; color: #64748B; margin-bottom: 10px; }}
        .peer-strip {{ background: #17191F; border-radius: 10px; padding: 10px; display: grid; grid-template-columns: repeat(3, 1fr); text-align: center; gap: 6px; }}
        .peer-strip span {{ font-size: 10px; color: #94A3B8; display: block; font-weight: 700; }}
        .peer-strip strong {{ font-size: 13px; color: #C5F500; font-weight: 900; }}
        .chart-card {{ background: #F8FAFC; border: 1px solid #E2E8F0; border-radius: 16px; padding: 14px; margin: 12px 0; }}
        .chart-head {{ display: flex; justify-content: space-between; align-items: center; margin-bottom: 8px; font-size: 12px; }}
        .chart-legend {{ font-size: 11px; color: #475569; }}
        .dot-dark, .dot-blue {{ width: 8px; height: 8px; border-radius: 50%; display: inline-block; margin-right: 4px; }}
        .dot-dark {{ background: #111318; }}
        .dot-blue {{ background: #0EA5E9; }}
        .subcharts-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(280px, 1fr)); gap: 14px; }}
        .two-col-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(300px, 1fr)); gap: 12px; }}
        .news-card {{ background: #F8FAFC; border: 1px solid #E2E8F0; border-radius: 14px; padding: 13px 14px; display: flex; flex-direction: column; justify-content: space-between; gap: 8px; }}
        .news-title {{ font-weight: 800; font-size: 13px; color: #111318; }}
        .art-sum {{ margin: 0; font-size: 12px; color: #475569; }}
        .news-meta {{ display: flex; justify-content: space-between; align-items: center; gap: 8px; font-size: 11px; color: #64748B; border-top: 1px solid #E2E8F0; padding-top: 7px; flex-wrap: wrap; }}
        .src-link {{ font-weight: 800; color: #15803D; text-decoration: none; white-space: nowrap; }}
        .src-link:hover {{ text-decoration: underline; }}
        .scenarios-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 12px; margin-top: 10px; }}
        .sc-card {{ border-radius: 16px; padding: 14px; border: 1px solid #E2E8F0; font-size: 12.5px; }}
        .sc-base {{ background: #F0FDF4; border-color: #BBF7D0; }}
        .sc-bear {{ background: #FFFBEB; border-color: #FDE68A; }}
        .sc-stress {{ background: #FEF2F2; border-color: #FECACA; }}
        .sc-lbl {{ font-size: 10px; font-weight: 900; text-transform: uppercase; letter-spacing: 0.05em; color: #334155; }}
        .sc-val {{ font-size: 17px; font-weight: 900; margin: 4px 0; color: #111318; }}
        .swot-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 12px; margin-top: 12px; }}
        .swot-card {{ background: #FFFFFF; border-radius: 12px; padding: 12px; border: 1px solid #E2E8F0; font-size: 12.5px; }}
        .disclaimer {{ background: #17191F; color: #CBD5E1; border-radius: 16px; padding: 18px 22px; font-size: 12px; border-left: 5px solid #C5F500; }}
        .text-muted {{ color: #64748B; font-style: italic; font-size: 13px; }}
        @media (max-width: 640px) {{ .hero, .card {{ padding: 18px 16px; }} .toc {{ position: static; }} }}
        @media print {{
            body {{ background: #FFFFFF; padding: 0; }}
            .toc, .print-btn {{ display: none !important; }}
            .card, .peer-card, .news-card, .sc-card, .hero {{ break-inside: avoid; box-shadow: none; }}
            a {{ color: #111318; text-decoration: underline; }}
        }}
    </style>
</head>
<body>
    <div class="shell">
        <div class="hero">
            <div>
                <div class="brand"><span class="brand-mark">F</span> FinCrew Multi-Agent Research</div>
                <h1>{html.escape(report.company_name)} ({html.escape(report.ticker)})</h1>
                <p class="hero-meta">Market: {html.escape(meta['market'])} ({html.escape(meta['exchange'])}) &bull; Currency: {html.escape(currency)} &bull; Source: {html.escape(_safe_str(meta['data_source']))} &bull; Retrieved: {html.escape(_safe_str(meta['data_fetched_at']))}</p>
            </div>
            <div class="hero-actions">
                <span class="rec-pill">{html.escape(report.recommendation)}</span>
                <button type="button" class="print-btn" onclick="window.print()">Print Report</button>
            </div>
        </div>

        <nav class="toc" aria-label="Report Sections">
            <a href="#overview">1. Overview</a>
            <a href="#summary">2. Summary</a>
            <a href="#fundamental">3. Fundamental</a>
            <a href="#statements">4. Statements</a>
            <a href="#peers">5. Peers</a>
            <a href="#technical">6. Technical</a>
            <a href="#sentiment">7. Sentiment</a>
            <a href="#sources">8. Sources</a>
            <a href="#risk">9. Risk</a>
            <a href="#scenarios">10. Scenarios</a>
            <a href="#conflicts">11. Conflicts</a>
            <a href="#limitations">12. Limitations</a>
            <a href="#final-ai">13. AI Thesis</a>
            <a href="#disclaimer">14. Disclaimer</a>
        </nav>

        <div class="kpi-strip">
            <div class="kpi-card"><div class="kpi-lbl">Current Price ({html.escape(currency)})</div><div class="kpi-val">{html.escape(curr_p)}</div></div>
            <div class="kpi-card"><div class="kpi-lbl">12-Mo Target ({html.escape(currency)})</div><div class="kpi-val">{html.escape(targ_p)}</div></div>
            <div class="kpi-card"><div class="kpi-lbl">Implied Change</div><div class="kpi-val">{html.escape(upside)}</div></div>
            <div class="kpi-card dark"><div class="kpi-lbl">Committee Confidence</div><div class="kpi-val">{html.escape(conf)}</div></div>
        </div>

        <div class="card" id="overview">
            <div class="sec-head"><h2>A. Company Overview</h2><span class="tag tag-fact">Factual Data</span></div>
            <div class="mini-grid">
                <div class="mini-tile"><span>Market / Exchange</span><strong>{html.escape(_safe_str(co['factual_data'].get('market')))} &bull; {html.escape(_safe_str(co['factual_data'].get('exchange')))}</strong></div>
                <div class="mini-tile"><span>Sector</span><strong>{html.escape(_safe_str(co['factual_data'].get('sector')))}</strong></div>
                <div class="mini-tile"><span>Industry</span><strong>{html.escape(_safe_str(co['factual_data'].get('industry')))}</strong></div>
                <div class="mini-tile"><span>Market Cap Tier</span><strong>{html.escape(_safe_str(co['calculated_metrics'].get('market_cap_category')))}</strong></div>
            </div>
            {render_list(co['calculated_metrics']['key_findings'])}
            {render_ai_box(co.get('ai_interpretation'))}
        </div>

        <div class="card" id="summary">
            <div class="sec-head"><h2>Executive Committee Summary</h2><span class="tag tag-calc">Calculated Metrics</span></div>
            {summary_paragraphs}
        </div>

        <div class="card" id="fundamental">
            <div class="sec-head"><h2>B. Fundamental Analysis</h2><span class="tag tag-calc">Calculated Metrics</span></div>
            <div class="mini-grid">
                <div class="mini-tile"><span>Valuation Status</span><strong>{html.escape(_safe_str(fa_c['valuation_status']))}</strong></div>
                <div class="mini-tile"><span>Profitability Grade</span><strong>{html.escape(_safe_str(fa_c['profitability_grade']))}</strong></div>
                <div class="mini-tile"><span>Solvency Risk</span><strong>{html.escape(_safe_str(fa_c['solvency_risk']))}</strong></div>
                <div class="mini-tile dark"><span>Health Score</span><strong>{html.escape(_safe_num(fa_c['financial_health_score'], suffix=' / 100', decimals=1))}</strong></div>
            </div>
            <div class="table-wrap"><table><thead><tr><th>Metric</th><th>Value</th><th>Metric</th><th>Value</th></tr></thead><tbody>
                <tr><td>Trailing P/E Ratio</td><td>{html.escape(_safe_num(fa_c['pe_ratio'], suffix='x'))}</td><td>Free Cash Flow</td><td>{html.escape(_format_large_money(fa_f['free_cash_flow'], currency=currency))}</td></tr>
                <tr><td>Price-to-Book (P/B)</td><td>{html.escape(_safe_num(fa_c['price_to_book'], suffix='x'))}</td><td>Total Cash / Total Debt</td><td>{html.escape(_format_large_money(fa_f['total_cash'], currency=currency))} / {html.escape(_format_large_money(fa_f['total_debt'], currency=currency))}</td></tr>
                <tr><td>Return on Equity (ROE)</td><td>{html.escape(_format_margin_pct(fa_c['return_on_equity']))}</td><td>Net Debt Position</td><td>{html.escape(_format_large_money(fa_c['net_debt'], currency=currency))}</td></tr>
                <tr><td>Net / Operating Margin</td><td>{html.escape(_format_margin_pct(fa_c['profit_margins']))} / {html.escape(_format_margin_pct(fa_c['operating_margins']))}</td><td>Debt-to-Equity / Current</td><td>{html.escape(_format_ratio_pct(fa_c['debt_to_equity']))} / {html.escape('Not Applicable (Banking)' if (is_bank and fa_c['current_ratio'] is None) else _safe_num(fa_c['current_ratio'], suffix='x'))}</td></tr>
                <tr><td>Gross Margin / EBITDA</td><td>{html.escape(gross_str)} / {html.escape(ebitda_str)}</td><td>Dividend Yield</td><td>{html.escape(_format_dividend_yield_pct(fa_f['dividend_yield']))}</td></tr>
            </tbody></table></div>
            {render_list(fa_c['key_findings'], "No fundamental findings logged.")}
            {render_ai_box(fa.get('ai_interpretation'))}
        </div>

        <div class="card" id="statements">
            <div class="sec-head"><h2>Historical Financial Statements</h2><span class="tag tag-fact">Factual Data</span></div>
            {stmt_rows_html}
        </div>

        <div class="card" id="peers">
            <div class="sec-head"><h2>Sector Peer Benchmarking</h2><span class="tag tag-calc">Calculated Metrics</span></div>
            {peers_html}
        </div>

        <div class="card" id="technical">
            <div class="sec-head"><h2>C. Technical Analysis</h2><span class="tag tag-calc">Calculated Metrics</span></div>
            <div class="mini-grid">
                <div class="mini-tile"><span>Trend Direction</span><strong>{html.escape(_safe_str(ta_c['trend_direction']))}</strong></div>
                <div class="mini-tile"><span>Momentum State</span><strong>{html.escape(_safe_str(ta_c['momentum_state']))}</strong></div>
                <div class="mini-tile dark"><span>Wilder RSI-14</span><strong>{html.escape(_safe_num(ta_c['rsi_14'], decimals=2))}</strong></div>
                <div class="mini-tile"><span>Support / Resistance</span><strong>{html.escape(_safe_num(ta_c['key_support'], prefix=curr_sym))} / {html.escape(_safe_num(ta_c['key_resistance'], prefix=curr_sym))}</strong></div>
                <div class="mini-tile"><span>SMA-50 / SMA-200</span><strong>{html.escape(_safe_num(ta_c['sma_50'], prefix=curr_sym))} / {html.escape(_safe_num(ta_c['sma_200'], prefix=curr_sym))}</strong></div>
                <div class="mini-tile"><span>MACD (Line / Signal)</span><strong>{html.escape(_safe_num(ta_c['macd_line'], decimals=2))} / {html.escape(_safe_num(ta_c['macd_signal'], decimals=2))}</strong></div>
            </div>
            {charts_html}
            {render_list(ta_c['key_findings'], "No technical findings logged.")}
            {render_ai_box(ta.get('ai_interpretation'))}
        </div>

        <div class="card" id="sentiment">
            <div class="sec-head"><h2>D. News &amp; Sentiment Summary</h2><span class="tag tag-calc">Calculated Metrics</span></div>
            <div class="mini-grid">
                <div class="mini-tile"><span>Sentiment Stance</span><strong>{html.escape(_safe_str(ns_c['sentiment_label']))}</strong></div>
                <div class="mini-tile dark"><span>Sentiment Score</span><strong>{html.escape(_safe_num(ns_c['sentiment_score'], decimals=2))}</strong></div>
                <div class="mini-tile"><span>Coverage Breakdown</span><strong>+{ns_f['positive_count']} / -{ns_f['negative_count']} / {ns_f['neutral_count']} Neu</strong></div>
                <div class="mini-tile"><span>Upcoming Earnings</span><strong>{html.escape(ns_f['upcoming_earnings_date'] or 'None flagged')}</strong></div>
            </div>
            {render_list(ns_c['key_findings'], "No sentiment findings logged.")}
            {render_ai_box(ns.get('ai_interpretation'))}
        </div>

        <div class="card" id="sources">
            <div class="sec-head"><h2>Supporting Sources &amp; Timestamps</h2><span class="tag tag-fact">Factual Data</span></div>
            <p class="hero-meta" style="margin-bottom:12px;">Provider: {html.escape(_safe_str(meta['data_source']))} &bull; Retrieved: {html.escape(_safe_str(meta['data_fetched_at']))}</p>
            {sources_html}
        </div>

        <div class="card" id="risk">
            <div class="sec-head"><h2>E. Risk Assessment</h2><span class="tag tag-calc">Calculated Metrics</span></div>
            <div class="mini-grid">
                <div class="mini-tile"><span>Risk Classification</span><strong>{html.escape(_safe_str(ra_c['risk_level']))}</strong></div>
                <div class="mini-tile dark"><span>Risk Severity Score</span><strong>{html.escape(_safe_num(ra_c['risk_score'], suffix=' / 10', decimals=1))}</strong></div>
                <div class="mini-tile"><span>Annualized Volatility</span><strong>{html.escape(_format_ratio_pct(ra_c['historical_volatility_pct']))}</strong></div>
                <div class="mini-tile"><span>Maximum Drawdown</span><strong>{html.escape(_format_ratio_pct(ra_c['max_drawdown_pct']))}</strong></div>
            </div>
            <p><strong>Bear Case Scenario:</strong> {html.escape(_safe_str(ra_f['bear_case_scenario']))}</p>
            {render_list(ra_c['key_findings'], "No risk findings logged.")}
            {render_ai_box(ra.get('ai_interpretation'))}
        </div>

        <div class="card" id="scenarios">
            <div class="sec-head"><h2>Risk Scenario Modeling</h2><span class="tag tag-calc">Calculated Metrics</span></div>
            {scenarios_html}
        </div>

        <div class="card" id="conflicts">
            <div class="sec-head"><h2>F. Cross-Agent Conflicting Findings</h2><span class="tag tag-fact">Factual Disclosure</span></div>
            {conflicts_html}
            {render_ai_box(cf.get('ai_interpretation'), "AI-Generated Conflict Resolution")}
        </div>

        <div class="card" id="limitations">
            <div class="sec-head"><h2>Data Limitations &amp; Uncertainty</h2><span class="tag tag-fact">Factual Disclosure</span></div>
            {render_list(dl['factual_data']['limitations'], "No significant data limitations recorded.")}
        </div>

        <div class="card" id="final-ai">
            <div class="sec-head"><h2>G. Final AI Research Interpretation</h2><span class="tag tag-ai">AI-Generated Interpretation</span></div>
            {final_ai_html}
        </div>

        <div class="disclaimer" id="disclaimer">
            <strong>Legal Notice:</strong> {html.escape(DISCLAIMER_TEXT)}
        </div>
    </div>
</body>
</html>"""

    @classmethod
    def export_pdf(cls, report: ResearchReport) -> bytes:
        """
        Generate an institutional-grade FinCrew PDF equity research report with:
          - Branded dark charcoal & lime-green cover page
          - Running headers and page numbers
          - Native vector OHLCV price & volume charts
          - Formatted tables with zebra striping and clean page breaks
          - Complete 14-section parity with JSON, Markdown, and HTML exports
        """
        data = cls._build_canonical_data(report)
        meta = data["metadata"]
        summ = data["summary"]
        secs = data["sections"]

        currency = meta["currency"]
        pdf_curr_sym = "INR " if currency == "INR" else "$"

        pdf = ReportPDF(ticker=report.ticker, company_name=report.company_name, currency=currency)
        pdf.alias_nb_pages()
        pdf.set_auto_page_break(auto=True, margin=16)
        clean = pdf._clean

        def ensure_space(height_mm: float):
            if pdf.get_y() + height_mm > pdf.page_break_trigger:
                pdf.add_page()

        def section_heading(num_title: str, badge_label: str):
            ensure_space(34)
            pdf.ln(2)
            y0 = pdf.get_y()
            pdf.set_fill_color(197, 245, 0)
            pdf.rect(15, y0 + 0.5, 2.5, 6, style="F")
            pdf.set_xy(19.5, y0)
            pdf.set_font("Helvetica", "B", 11)
            pdf.set_text_color(17, 19, 24)
            pdf.cell(132, 7, clean(num_title))
            pdf.set_font("Helvetica", "B", 7.5)
            pdf.set_text_color(71, 85, 105)
            pdf.cell(0, 7, clean(f"[{badge_label}]"), align="R", new_x="LMARGIN", new_y="NEXT")
            pdf.set_draw_color(226, 232, 240)
            pdf.line(15, pdf.get_y(), 195, pdf.get_y())
            pdf.ln(2.5)

        def draw_kpi_row(items: List[Tuple[str, str, bool]]):
            ensure_space(16)
            w = pdf.epw / len(items)
            x_start = pdf.get_x()
            y_start = pdf.get_y()
            for idx, (lbl, val, is_dark) in enumerate(items):
                x = x_start + idx * w
                if is_dark:
                    pdf.set_fill_color(23, 25, 31)
                    pdf.set_draw_color(23, 25, 31)
                else:
                    pdf.set_fill_color(248, 250, 252)
                    pdf.set_draw_color(226, 232, 240)
                pdf.rect(x + (1 if idx > 0 else 0), y_start, w - (1.5 if idx > 0 else 0.5), 14, style="DF")
                pdf.set_xy(x + 2.5, y_start + 2)
                pdf.set_font("Helvetica", "B", 7)
                pdf.set_text_color(148, 163, 184) if is_dark else pdf.set_text_color(100, 116, 139)
                pdf.cell(w - 5, 4, clean(lbl.upper()))
                pdf.set_xy(x + 2.5, y_start + 7)
                pdf.set_font("Helvetica", "B", 9.5)
                pdf.set_text_color(197, 245, 0) if is_dark else pdf.set_text_color(17, 19, 24)
                pdf.cell(w - 5, 5, clean(val))
            pdf.set_xy(15, y_start + 16.5)

        def draw_table(headers: List[str], rows: List[List[str]], col_widths: List[float]):
            if not rows:
                return
            ensure_space(24)
            pdf.set_fill_color(23, 25, 31)
            pdf.set_text_color(255, 255, 255)
            pdf.set_font("Helvetica", "B", 8)
            for h_txt, cw in zip(headers, col_widths):
                pdf.cell(cw, 6.5, clean(h_txt), border=1, fill=True, align="L")
            pdf.ln()

            for r_idx, row in enumerate(rows):
                # Estimate wrapped line count safely
                max_lines = 1
                pdf.set_font("Helvetica", "", 8)
                for cell_txt, cw in zip(row, col_widths):
                    est_chars = max(12, int((cw - 3) / 1.75))
                    lines = max(1, math.ceil(len(str(cell_txt)) / est_chars))
                    max_lines = max(max_lines, lines)
                row_h = max(6.0, max_lines * 4.2 + 2.0)
                if pdf.get_y() + row_h > pdf.page_break_trigger:
                    pdf.add_page()
                    pdf.set_fill_color(23, 25, 31)
                    pdf.set_text_color(255, 255, 255)
                    pdf.set_font("Helvetica", "B", 8)
                    for h_txt, cw in zip(headers, col_widths):
                        pdf.cell(cw, 6.5, clean(h_txt), border=1, fill=True, align="L")
                    pdf.ln()

                y_top = pdf.get_y()
                x_cur = 15.0
                if r_idx % 2 == 1:
                    pdf.set_fill_color(248, 250, 252)
                else:
                    pdf.set_fill_color(255, 255, 255)
                pdf.set_draw_color(226, 232, 240)
                pdf.set_text_color(51, 65, 85)
                pdf.set_font("Helvetica", "", 8)
                for cell_txt, cw in zip(row, col_widths):
                    pdf.rect(x_cur, y_top, cw, row_h, style="DF")
                    pdf.set_xy(x_cur + 1.5, y_top + 1.2)
                    pdf.multi_cell(cw - 3, 4.0, clean(cell_txt))
                    x_cur += cw
                pdf.set_xy(15, y_top + row_h)
            pdf.ln(2.5)

        def draw_ai_callout(title: str, body: Any):
            if not body:
                return
            ensure_space(16)
            pdf.set_fill_color(245, 247, 255)
            pdf.set_draw_color(199, 210, 254)
            pdf.set_font("Helvetica", "B", 7.8)
            pdf.set_text_color(67, 56, 202)
            pdf.cell(pdf.epw, 5, clean(f"  [{title}]"), border="LTR", fill=True, new_x="LMARGIN", new_y="NEXT")
            pdf.set_font("Helvetica", "", 8.5)
            pdf.set_text_color(30, 27, 75)
            pdf.multi_cell(pdf.epw, 4.4, clean(str(body)), border="LBR", fill=True, new_x="LMARGIN", new_y="NEXT")
            pdf.ln(2)

        def draw_bullets(items: Sequence[Any]):
            pdf.set_font("Helvetica", "", 8.5)
            pdf.set_text_color(51, 65, 85)
            for item in items:
                ensure_space(6)
                pdf.multi_cell(pdf.epw, 4.4, clean(f"* {item}"), new_x="LMARGIN", new_y="NEXT")
            pdf.ln(1.5)

        def draw_vector_price_chart(ohlcv_history: List[Dict[str, Any]], support: Optional[float], resistance: Optional[float]):
            series = ohlcv_history[-90:]
            closes = [_safe_float(d.get("close")) for d in series if _safe_float(d.get("close")) is not None]
            if len(closes) < 5:
                return
            ensure_space(64)
            x0, y0, cw, ch = 15.0, pdf.get_y(), pdf.epw, 56.0
            pad_l, pad_r, pad_t, pad_b = 18.0, 4.0, 8.0, 8.0
            pw, ph = cw - pad_l - pad_r, ch - pad_t - pad_b

            pdf.set_fill_color(248, 250, 252)
            pdf.set_draw_color(226, 232, 240)
            pdf.rect(x0, y0, cw, ch, style="DF")
            pdf.set_xy(x0 + 3, y0 + 1.5)
            pdf.set_font("Helvetica", "B", 7.8)
            pdf.set_text_color(17, 19, 24)
            pdf.cell(cw * 0.52, 4.5, clean(f"Closing Price & SMA-50 Trend ({len(series)} Sessions | {currency})"))
            pdf.set_font("Helvetica", "", 6.8)
            pdf.set_text_color(71, 85, 105)
            pdf.cell(
                cw * 0.48 - 6,
                4.5,
                clean("Close (Black)  |  SMA-50 (Blue)  |  Support (Green)  |  Resistance (Red)"),
                align="R",
            )

            y_vals = list(closes)
            sma_vals = [_safe_float(d.get("sma_50")) for d in series]
            y_vals.extend([s for s in sma_vals if s is not None])
            y_min, y_max = min(y_vals) * 0.985, max(y_vals) * 1.015
            if y_max <= y_min:
                y_max = y_min + 1.0

            n = len(series)
            px = lambda i: x0 + pad_l + (i / max(1, n - 1)) * pw
            py = lambda v: y0 + pad_t + (1.0 - (v - y_min) / (y_max - y_min)) * ph

            pdf.set_draw_color(226, 232, 240)
            pdf.set_font("Helvetica", "", 6.8)
            pdf.set_text_color(100, 116, 139)
            for k in range(4):
                frac = k / 3.0
                gy = y0 + pad_t + frac * ph
                val = y_max - frac * (y_max - y_min)
                pdf.line(x0 + pad_l, gy, x0 + cw - pad_r, gy)
                pdf.set_xy(x0 + 1, gy - 2)
                pdf.cell(pad_l - 2, 4, clean(f"{pdf_curr_sym}{val:,.0f}"), align="R")

            if support is not None and y_min <= support <= y_max:
                pdf.set_draw_color(22, 163, 74)
                pdf.line(x0 + pad_l, py(support), x0 + cw - pad_r, py(support))
            if resistance is not None and y_min <= resistance <= y_max:
                pdf.set_draw_color(220, 38, 38)
                pdf.line(x0 + pad_l, py(resistance), x0 + cw - pad_r, py(resistance))

            # SMA-50 line
            pdf.set_draw_color(14, 165, 233)
            pdf.set_line_width(0.35)
            prev_s = None
            for i, s_val in enumerate(sma_vals):
                if s_val is not None:
                    cur = (px(i), py(s_val))
                    if prev_s is not None:
                        pdf.line(prev_s[0], prev_s[1], cur[0], cur[1])
                    prev_s = cur

            # Close polyline
            pdf.set_draw_color(17, 19, 24)
            pdf.set_line_width(0.55)
            prev_p = None
            for i, row in enumerate(series):
                c = _safe_float(row.get("close"))
                if c is not None:
                    cur = (px(i), py(c))
                    if prev_p is not None:
                        pdf.line(prev_p[0], prev_p[1], cur[0], cur[1])
                    prev_p = cur

            pdf.set_line_width(0.2)
            pdf.set_font("Helvetica", "", 6.8)
            pdf.set_text_color(100, 116, 139)
            pdf.set_xy(x0 + pad_l, y0 + ch - 6)
            pdf.cell(pw / 2, 4, clean(_safe_str(series[0].get("date"), default="")))
            pdf.set_xy(x0 + pad_l + pw / 2, y0 + ch - 6)
            pdf.cell(pw / 2, 4, clean(_safe_str(series[-1].get("date"), default="")), align="R")
            pdf.set_xy(15, y0 + ch + 3)

        # =====================================================================
        # PAGE 1: BRANDED INSTITUTIONAL COVER PAGE
        # =====================================================================
        pdf.add_page()
        pdf.set_fill_color(17, 19, 24)  # #111318
        pdf.rect(0, 0, 210, 82, style="F")

        # Lime accent logo mark
        pdf.set_fill_color(197, 245, 0)  # #C5F500
        pdf.rect(15, 16, 9, 9, style="F")
        pdf.set_xy(15, 16)
        pdf.set_font("Helvetica", "B", 11)
        pdf.set_text_color(17, 19, 24)
        pdf.cell(9, 9, "F", align="C")

        pdf.set_xy(27, 17)
        pdf.set_font("Helvetica", "B", 12)
        pdf.set_text_color(197, 245, 0)
        pdf.cell(0, 6, "FINCREW  |  INSTITUTIONAL EQUITY RESEARCH", new_x="LMARGIN", new_y="NEXT")

        pdf.set_xy(15, 32)
        pdf.set_font("Helvetica", "B", 23)
        pdf.set_text_color(255, 255, 255)
        pdf.multi_cell(180, 9.5, clean(report.company_name), new_x="LMARGIN", new_y="NEXT")

        pdf.set_x(15)
        pdf.set_font("Helvetica", "B", 12)
        pdf.set_text_color(197, 245, 0)
        pdf.cell(
            180,
            7,
            clean(f"{report.ticker}   |   {meta['market']} ({meta['exchange']})   |   Currency: {currency}"),
            new_x="LMARGIN",
            new_y="NEXT",
        )

        # Lime accent divider below cover masthead
        pdf.set_fill_color(197, 245, 0)
        pdf.rect(0, 82, 210, 2.2, style="F")

        pdf.set_xy(15, 92)
        rec_str = str(report.recommendation).upper()
        conf_pct = int((summ["confidence_score"] or 0) * 100)
        if "BUY" in rec_str:
            pdf.set_fill_color(23, 25, 31)
            pdf.set_text_color(197, 245, 0)
        elif "SELL" in rec_str:
            pdf.set_fill_color(254, 226, 226)
            pdf.set_text_color(153, 27, 27)
        else:
            pdf.set_fill_color(254, 243, 199)
            pdf.set_text_color(146, 64, 14)

        pdf.set_font("Helvetica", "B", 12)
        pdf.cell(
            pdf.epw,
            11,
            clean(f"   COMMITTEE RATING: {rec_str}   |   CONFIDENCE SCORE: {conf_pct}%"),
            fill=True,
            new_x="LMARGIN",
            new_y="NEXT",
        )
        pdf.ln(4)

        curr_p = _safe_num(summ["current_price"], prefix=pdf_curr_sym)
        targ_p = _safe_num(summ["target_price"], prefix=pdf_curr_sym)
        upside = _format_signed_pct(summ["implied_upside_percent"]) if summ["implied_upside_percent"] is not None else "N/A"
        draw_kpi_row([
            (f"Current Price ({currency})", curr_p, False),
            (f"12-Month Target ({currency})", targ_p, False),
            ("Implied Return", upside, False),
            ("Confidence", f"{conf_pct}%", True),
        ])
        pdf.ln(2)

        # Cover Metadata Table
        draw_table(
            ["Report Metadata", "Details", "Market & Pipeline Scope", "Details"],
            [
                ["Report / Session ID", f"#{meta['report_id']} / #{meta['session_id']}", "Market & Exchange", f"{meta['market']} / {meta['exchange']}"],
                ["Data Provider", _safe_str(meta["data_source"]), "Analysis Window", _safe_str(meta["analysis_period"])],
                ["Data Retrieved (UTC)", _safe_str(meta["data_fetched_at"]), "Report Generated", _safe_str(meta["generated_at"])[:19]],
                ["AI Synthesis Status", _safe_str(meta["ai_status"]), "AI Model", f"{meta.get('ai_provider')}/{meta.get('ai_model')}" if meta.get("ai_model") else "Not Configured"],
            ],
            [38, 52, 42, 48],
        )

        # Cover Table of Contents
        pdf.set_font("Helvetica", "B", 9.5)
        pdf.set_text_color(17, 19, 24)
        pdf.cell(pdf.epw, 6, "DOSSIER CONTENTS", new_x="LMARGIN", new_y="NEXT")
        pdf.set_draw_color(226, 232, 240)
        pdf.line(15, pdf.get_y(), 195, pdf.get_y())
        pdf.ln(2)
        toc_rows = [
            ["1. Company Overview (Section A)", "8. Supporting Sources & Timestamps"],
            ["2. Executive Committee Summary", "9. Risk Assessment (Section E)"],
            ["3. Fundamental Analysis (Section B)", "10. Risk Scenario Modeling"],
            ["4. Historical Financial Statements", "11. Cross-Agent Conflicts (Section F)"],
            ["5. Sector Peer Benchmarking", "12. Data Limitations & Uncertainty"],
            ["6. Technical Analysis & Charts (Section C)", "13. Final AI Research Interpretation (Section G)"],
            ["7. News & Sentiment Digest (Section D)", "14. Regulatory & Investment Disclaimer"],
        ]
        draw_table(["Research Sections", "Additional Sections"], toc_rows, [90, 90])

        pdf.set_fill_color(248, 250, 252)
        pdf.set_draw_color(226, 232, 240)
        pdf.set_font("Helvetica", "", 8)
        pdf.set_text_color(71, 85, 105)
        pdf.multi_cell(
            pdf.epw,
            4.2,
            clean(
                "PROVENANCE STANDARD: [FACTUAL DATA] marks provider figures and retrieved links; "
                "[CALCULATED METRICS] marks quantitative agent outputs; [AI-GENERATED INTERPRETATION] "
                "marks evidence-grounded narrative synthesis."
            ),
            border=1,
            fill=True,
            new_x="LMARGIN",
            new_y="NEXT",
        )

        # =====================================================================
        # BODY PAGES (SECTIONS 1 TO 14)
        # =====================================================================
        pdf.add_page()

        co = secs["company_overview"]
        fa = secs["fundamental_analysis"]
        fs = secs["financial_statements"]
        pr = secs["sector_peer_benchmarking"]
        ta = secs["technical_analysis"]
        ns = secs["news_and_sentiment"]
        ss = secs["supporting_sources"]
        ra = secs["risk_assessment"]
        rs = secs["risk_scenarios"]
        cf = secs["cross_agent_conflicts"]
        dl = secs["data_limitations_and_uncertainty"]
        fi = secs["final_ai_interpretation"]

        # 1. Company Overview
        section_heading("1. A. Company Overview", "FACTUAL DATA & CALCULATED")
        draw_table(
            ["Attribute", "Value", "Attribute", "Value"],
            [
                ["Market / Exchange", f"{co['factual_data'].get('market')} / {co['factual_data'].get('exchange')}", "Sector", _safe_str(co["factual_data"].get("sector"))],
                ["Industry", _safe_str(co["factual_data"].get("industry")), "Cap Tier", _safe_str(co["calculated_metrics"].get("market_cap_category"))],
            ],
            [35, 55, 30, 60],
        )
        if co["calculated_metrics"]["key_findings"]:
            draw_bullets(co["calculated_metrics"]["key_findings"])
        draw_ai_callout("AI-GENERATED INTERPRETATION", co.get("ai_interpretation"))

        # 2. Executive Committee Summary
        section_heading("2. Executive Committee Summary", "CALCULATED METRICS")
        pdf.set_font("Helvetica", "", 8.8)
        pdf.set_text_color(51, 65, 85)
        pdf.multi_cell(pdf.epw, 4.6, clean(report.executive_summary or "Unavailable."), new_x="LMARGIN", new_y="NEXT")
        pdf.ln(3)

        # 3. Fundamental Analysis
        fa_f, fa_c = fa["factual_data"], fa["calculated_metrics"]
        is_bank = fa_f["is_financial_institution"]
        ebitda_str = "Not Applicable (Banking)" if (is_bank and fa_f["ebitda"] is None) else _format_large_money(fa_f["ebitda"], currency=currency, ascii_only=True)
        gross_str = "Not Applicable (Banking)" if (is_bank and fa_c["gross_margins"] is None) else _format_margin_pct(fa_c["gross_margins"])

        section_heading("3. B. Fundamental Analysis", "CALCULATED METRICS")
        draw_kpi_row([
            ("Valuation", _safe_str(fa_c["valuation_status"]), False),
            ("Profitability", _safe_str(fa_c["profitability_grade"]), False),
            ("Solvency Risk", _safe_str(fa_c["solvency_risk"]), False),
            ("Health Score", _safe_num(fa_c["financial_health_score"], suffix="/100", decimals=1), True),
        ])
        draw_table(
            ["Metric", "Value", "Metric", "Value"],
            [
                ["Trailing P/E", _safe_num(fa_c["pe_ratio"], suffix="x"), "Free Cash Flow", _format_large_money(fa_f["free_cash_flow"], currency=currency, ascii_only=True)],
                ["Forward P/E", _safe_num(fa_c["forward_pe"], suffix="x"), "Total Cash", _format_large_money(fa_f["total_cash"], currency=currency, ascii_only=True)],
                ["Price-to-Book", _safe_num(fa_c["price_to_book"], suffix="x"), "Total Debt", _format_large_money(fa_f["total_debt"], currency=currency, ascii_only=True)],
                ["Return on Equity", _format_margin_pct(fa_c["return_on_equity"]), "Net Debt", _format_large_money(fa_c["net_debt"], currency=currency, ascii_only=True)],
                ["Net Margin", _format_margin_pct(fa_c["profit_margins"]), "Debt-to-Equity", _format_ratio_pct(fa_c["debt_to_equity"])],
                ["Operating Margin", _format_margin_pct(fa_c["operating_margins"]), "Current Ratio", "Not Applicable" if (is_bank and fa_c["current_ratio"] is None) else _safe_num(fa_c["current_ratio"], suffix="x")],
                ["Gross Margin", gross_str, "EBITDA", ebitda_str],
                ["Total Revenue", _format_large_money(fa_f["total_revenue"], currency=currency, ascii_only=True), "Dividend Yield", _format_dividend_yield_pct(fa_f["dividend_yield"])],
            ],
            [40, 50, 40, 50],
        )
        if fa_c["key_findings"]:
            draw_bullets(fa_c["key_findings"])
        draw_ai_callout("AI-GENERATED INTERPRETATION", fa.get("ai_interpretation"))

        # 4. Financial Statements
        section_heading("4. Historical Financial Statements", "FACTUAL DATA")
        if fs["factual_data"]["periods"]:
            stmt_rows = [
                [
                    _safe_str(r.get("period"), default="Period"),
                    _format_large_money(r.get("total_revenue"), currency=currency, ascii_only=True),
                    _format_large_money(r.get("operating_income"), currency=currency, ascii_only=True),
                    _format_large_money(r.get("net_income"), currency=currency, ascii_only=True),
                ]
                for r in fs["factual_data"]["periods"]
            ]
            draw_table(["Fiscal Period", "Total Revenue", "Operating Income", "Net Income"], stmt_rows, [45, 45, 45, 45])
        else:
            draw_bullets(["Multi-period historical financial statements were unavailable for this report."])

        # 5. Sector Peer Benchmarking
        section_heading("5. Sector Peer Benchmarking", "FACTUAL & CALCULATED")
        if pr["factual_data"]["peers"]:
            peer_rows = [
                [
                    _safe_str(p.get("ticker")),
                    _safe_str(p.get("company_name")),
                    _safe_num(p.get("pe_ratio"), suffix="x", decimals=1),
                    _safe_num(p.get("price_to_book"), suffix="x", decimals=1),
                    _format_margin_pct(p.get("roe")),
                ]
                for p in pr["factual_data"]["peers"]
            ]
            draw_table(["Peer Ticker", "Company Name", "P/E", "P/B", "ROE"], peer_rows, [32, 76, 24, 24, 24])
        else:
            draw_bullets(["Sector peer comparison data was unavailable for this report."])

        # 6. Technical Analysis
        ta_c = ta["calculated_metrics"]
        section_heading("6. C. Technical Analysis", "CALCULATED METRICS")
        draw_kpi_row([
            ("Trend", _safe_str(ta_c["trend_direction"]), False),
            ("Momentum", _safe_str(ta_c["momentum_state"]), False),
            ("Wilder RSI-14", _safe_num(ta_c["rsi_14"], decimals=1), True),
            ("Ann. Volatility", _format_ratio_pct(ta_c["annualized_volatility_pct"]), False),
        ])
        draw_vector_price_chart(ta["factual_data"]["ohlcv_history"], ta_c["key_support"], ta_c["key_resistance"])
        draw_table(
            ["Indicator", "Value", "Indicator", "Value"],
            [
                ["SMA-50", _safe_num(ta_c["sma_50"], prefix=pdf_curr_sym), "SMA-200", _safe_num(ta_c["sma_200"], prefix=pdf_curr_sym)],
                ["EMA-12 / EMA-20", f"{_safe_num(ta_c['ema_12'], prefix=pdf_curr_sym)} / {_safe_num(ta_c['ema_20'], prefix=pdf_curr_sym)}", "EMA-26 / EMA-50", f"{_safe_num(ta_c['ema_26'], prefix=pdf_curr_sym)} / {_safe_num(ta_c['ema_50'], prefix=pdf_curr_sym)}"],
                ["MACD Line / Signal", f"{_safe_num(ta_c['macd_line'], decimals=3)} / {_safe_num(ta_c['macd_signal'], decimals=3)}", "Support / Resistance", f"{_safe_num(ta_c['key_support'], prefix=pdf_curr_sym)} / {_safe_num(ta_c['key_resistance'], prefix=pdf_curr_sym)}"],
            ],
            [38, 52, 40, 50],
        )
        if ta_c["key_findings"]:
            draw_bullets(ta_c["key_findings"])
        draw_ai_callout("AI-GENERATED INTERPRETATION", ta.get("ai_interpretation"))

        # 7. News & Sentiment
        ns_f, ns_c = ns["factual_data"], ns["calculated_metrics"]
        section_heading("7. D. News & Sentiment Summary", "FACTUAL & CALCULATED")
        draw_kpi_row([
            ("Stance", _safe_str(ns_c["sentiment_label"]), False),
            ("Score (-1 to +1)", _safe_num(ns_c["sentiment_score"], decimals=2), True),
            ("Articles", str(ns_f["news_sample_size"]), False),
            ("Breakdown", f"+{ns_f['positive_count']} / -{ns_f['negative_count']} / {ns_f['neutral_count']}N", False),
        ])
        if ns_c["key_findings"]:
            draw_bullets(ns_c["key_findings"])
        draw_ai_callout("AI-GENERATED INTERPRETATION", ns.get("ai_interpretation"))

        # 8. Supporting Sources & Timestamps (clickable links)
        section_heading("8. Supporting Sources & Timestamps", "FACTUAL DATA")
        if ss["factual_data"]["articles"]:
            src_rows = [
                [
                    src["title"][:68] + ("..." if len(src["title"]) > 68 else ""),
                    src["publisher"],
                    src["published_at"],
                    src["sentiment"],
                ]
                for src in ss["factual_data"]["articles"][:10]
            ]
            draw_table(["Headline", "Publisher", "Published (UTC)", "Sentiment"], src_rows, [84, 38, 36, 22])
            # Compact clickable link directory
            pdf.set_font("Helvetica", "", 7.5)
            for idx, src in enumerate(ss["factual_data"]["articles"][:10], start=1):
                if src.get("url"):
                    ensure_space(5)
                    pdf.set_text_color(21, 128, 61)
                    pdf.write(4.2, clean(f"[{idx}] {src['title']}  (Open Source)"), link=src["url"])
                    pdf.ln(4.2)
            pdf.ln(2)
        else:
            draw_bullets(["No retrieved news source links recorded."])

        # 9. Risk Assessment
        ra_f, ra_c = ra["factual_data"], ra["calculated_metrics"]
        section_heading("9. E. Risk Assessment", "CALCULATED METRICS")
        draw_kpi_row([
            ("Risk Level", _safe_str(ra_c["risk_level"]), False),
            ("Severity Score", _safe_num(ra_c["risk_score"], suffix="/10", decimals=1), True),
            ("Ann. Volatility", _format_ratio_pct(ra_c["historical_volatility_pct"]), False),
            ("Max Drawdown", _format_ratio_pct(ra_c["max_drawdown_pct"]), False),
        ])
        pdf.set_font("Helvetica", "B", 8.5)
        pdf.set_text_color(17, 19, 24)
        pdf.cell(pdf.epw, 5, "Bear Case Stress Scenario:", new_x="LMARGIN", new_y="NEXT")
        pdf.set_font("Helvetica", "", 8.5)
        pdf.set_text_color(51, 65, 85)
        pdf.multi_cell(pdf.epw, 4.4, clean(_safe_str(ra_f["bear_case_scenario"])), new_x="LMARGIN", new_y="NEXT")
        pdf.ln(1.5)
        if ra_c["key_findings"]:
            draw_bullets(ra_c["key_findings"])
        if ra_f["sector_risks"]:
            draw_bullets([f"Sector Risk: {s}" for s in ra_f["sector_risks"]])
        draw_ai_callout("AI-GENERATED INTERPRETATION", ra.get("ai_interpretation"))

        # 10. Risk Scenarios
        section_heading("10. Risk Scenario Modeling", "CALCULATED METRICS")
        if rs["calculated_metrics"]["scenarios"]:
            sc_rows = [
                [
                    sc["label"],
                    _safe_num(sc["projected_price"], prefix=pdf_curr_sym) if sc["projected_price"] is not None else "Unavailable",
                    sc["expected_return_display"],
                    sc["drivers"],
                ]
                for sc in rs["calculated_metrics"]["scenarios"]
            ]
            draw_table(["Scenario", "Projected Price", "Expected Return", "Key Drivers"], sc_rows, [36, 32, 28, 84])
        else:
            draw_bullets(["Scenario projections unavailable."])

        # 11. Cross-Agent Conflicts
        section_heading("11. F. Cross-Agent Conflicting Findings", "FACTUAL DISCLOSURE")
        if cf["factual_data"]["conflicts"]:
            conflict_lines = [
                f"[{c.get('severity', 'MODERATE')}] {c.get('summary')}: {c.get('explanation')}"
                if isinstance(c, dict)
                else str(c)
                for c in cf["factual_data"]["conflicts"]
            ]
            draw_bullets(conflict_lines)
        else:
            draw_bullets(["No material conflicting findings detected across specialist agents."])
        draw_ai_callout("AI-GENERATED INTERPRETATION", cf.get("ai_interpretation"))

        # 12. Data Limitations & Uncertainty
        section_heading("12. Data Limitations & Uncertainty", "FACTUAL DISCLOSURE")
        if dl["factual_data"]["limitations"]:
            draw_bullets(dl["factual_data"]["limitations"][:12])
        else:
            draw_bullets(["No significant data limitations recorded."])

        # 13. Final AI Interpretation
        section_heading("13. G. Final AI Research Interpretation", "AI-GENERATED INTERPRETATION")
        ai_final = fi.get("ai_interpretation")
        if isinstance(ai_final, dict):
            draw_ai_callout("AI-GENERATED EXECUTIVE SUMMARY", ai_final.get("executive_summary"))
            draw_ai_callout("AI-GENERATED OVERALL INTERPRETATION", ai_final.get("overall_interpretation"))
            draw_ai_callout(
                "AI-GENERATED RATIONALE & CONFIDENCE BASIS",
                f"{ai_final.get('recommendation_rationale', '')} Confidence Basis: {ai_final.get('confidence_explanation', '')}",
            )
            swot_rows = []
            for label, key in (
                ("Key Strengths", "key_strengths"),
                ("Key Weaknesses", "key_weaknesses"),
                ("Opportunities", "opportunities"),
                ("Key Risks", "key_risks"),
            ):
                items = ai_final.get(key) or []
                if items:
                    swot_rows.append([label, " | ".join(items)])
            if swot_rows:
                draw_table(["Analytical Dimension", "AI-Synthesized Points"], swot_rows, [45, 135])
        else:
            draw_ai_callout("AI STATUS", meta.get("ai_error") or "AI narrative interpretation unavailable for this report.")

        # 14. Regulatory Disclaimer
        ensure_space(22)
        section_heading("14. Regulatory & Institutional Disclaimer", "LEGAL NOTICE")
        pdf.set_fill_color(23, 25, 31)
        pdf.set_text_color(226, 232, 240)
        pdf.set_font("Helvetica", "I", 7.8)
        pdf.multi_cell(pdf.epw, 4.4, clean(DISCLAIMER_TEXT), fill=True, border=1, new_x="LMARGIN", new_y="NEXT")

        return bytes(pdf.output())
