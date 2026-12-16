import logging
import math
from datetime import datetime, timezone
from typing import Any

import numpy as np
import pandas as pd

from app.services.technical_analysis import (
    SUPPORTED_PERIODS,
    TRADING_DAYS_PER_YEAR,
    get_technical_service,
)

logger = logging.getLogger(__name__)

# Freshness thresholds (calendar days)
MARKET_PRICE_STALE_DAYS = 7
TECHNICAL_REPORT_STALE_DAYS = 7
NEWS_REPORT_STALE_DAYS = 7
FUNDAMENTAL_REPORT_STALE_DAYS = 90

# Historical volatility thresholds (% annualized, 252 trading days)
LOW_VOL_MAX_PCT = 20.0
MODERATE_VOL_MAX_PCT = 35.0

# Drawdown magnitude thresholds (%)
LOW_DRAWDOWN_MAX_PCT = 15.0
MODERATE_DRAWDOWN_MAX_PCT = 30.0

# Minimum trading sessions needed for reliable quantitative risk scoring
MIN_RETURN_OBSERVATIONS = 2
MIN_SESSIONS_FOR_OVERALL_RATING = 10


def _safe_float(val: Any, decimals: int = 2) -> float | None:
    if val is None:
        return None
    try:
        num = float(val)
        if math.isnan(num) or math.isinf(num):
            return None
        return round(num, decimals)
    except (TypeError, ValueError):
        return None


def _parse_iso_dt(raw: Any) -> datetime | None:
    if raw is None:
        return None
    if isinstance(raw, datetime):
        return raw.astimezone(timezone.utc) if raw.tzinfo else raw.replace(tzinfo=timezone.utc)
    txt = str(raw).strip()
    if not txt:
        return None
    for candidate in (txt, txt.replace("Z", "+00:00")):
        try:
            dt = datetime.fromisoformat(candidate)
            return dt.astimezone(timezone.utc) if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
        except Exception:
            continue
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d"):
        try:
            return datetime.strptime(txt[:19], fmt).replace(tzinfo=timezone.utc)
        except Exception:
            continue
    return None


class RiskAnalysisService:
    """Module 6 Risk Analysis Agent evaluating market, fundamental, business, and cross-agent risk."""

    # ------------------------------------------------------------------
    # A. Historical Volatility Analysis
    # ------------------------------------------------------------------
    @staticmethod
    def calculate_historical_volatility(
        frame: pd.DataFrame | None,
        currency: str | None = None,
    ) -> dict[str, Any]:
        """Compute daily returns, daily std dev, 252-day annualized volatility, and rolling 20D series."""
        if frame is None or not isinstance(frame, pd.DataFrame) or frame.empty:
            return {
                "status": "insufficient_data",
                "daily_volatility_percent": None,
                "annualized_volatility_percent": None,
                "trading_days_analyzed": 0,
                "return_observations": 0,
                "classification": "Insufficient Data",
                "risk_level": "Insufficient Data",
                "explanation": "Historical price series is empty or unavailable; volatility could not be calculated.",
                "series": [],
                "thresholds_note": f"Low < {LOW_VOL_MAX_PCT:.0f}%, Moderate {LOW_VOL_MAX_PCT:.0f}%–{MODERATE_VOL_MAX_PCT:.0f}%, High >= {MODERATE_VOL_MAX_PCT:.0f}% annualized (252 trading days).",
            }

        price_col = "_primary_price" if "_primary_price" in frame.columns else ("Adj Close" if "Adj Close" in frame.columns else "Close")
        if price_col not in frame.columns:
            return {
                "status": "insufficient_data",
                "daily_volatility_percent": None,
                "annualized_volatility_percent": None,
                "trading_days_analyzed": 0,
                "return_observations": 0,
                "classification": "Insufficient Data",
                "risk_level": "Insufficient Data",
                "explanation": "Closing price column is missing from historical market data.",
                "series": [],
                "thresholds_note": f"Low < {LOW_VOL_MAX_PCT:.0f}%, Moderate {LOW_VOL_MAX_PCT:.0f}%–{MODERATE_VOL_MAX_PCT:.0f}%, High >= {MODERATE_VOL_MAX_PCT:.0f}% annualized (252 trading days).",
            }

        work = frame.copy()
        work["_price"] = pd.to_numeric(work[price_col], errors="coerce")
        work = work.dropna(subset=["_price"])
        work = work[work["_price"] > 0].reset_index(drop=True)

        n_days = len(work)
        if n_days < 3:
            return {
                "status": "insufficient_data",
                "daily_volatility_percent": None,
                "annualized_volatility_percent": None,
                "trading_days_analyzed": n_days,
                "return_observations": max(0, n_days - 1),
                "classification": "Insufficient Data",
                "risk_level": "Insufficient Data",
                "explanation": f"Only {n_days} valid trading session(s) retrieved; at least 3 valid sessions (2 daily return observations) are required.",
                "series": [],
                "thresholds_note": f"Low < {LOW_VOL_MAX_PCT:.0f}%, Moderate {LOW_VOL_MAX_PCT:.0f}%–{MODERATE_VOL_MAX_PCT:.0f}%, High >= {MODERATE_VOL_MAX_PCT:.0f}% annualized (252 trading days).",
            }

        prices = work["_price"].astype(float)
        returns = prices.pct_change().dropna()
        n_ret = len(returns)

        daily_std = float(returns.std(ddof=1))
        daily_vol_pct = daily_std * 100.0
        ann_vol_pct = daily_std * math.sqrt(TRADING_DAYS_PER_YEAR) * 100.0

        if ann_vol_pct < LOW_VOL_MAX_PCT:
            classification = "Low Volatility"
            risk_level = "Low"
            fluct_desc = "relatively low historical daily price fluctuations"
        elif ann_vol_pct < MODERATE_VOL_MAX_PCT:
            classification = "Moderate Volatility"
            risk_level = "Moderate"
            fluct_desc = "moderate historical price fluctuations typical of standard equity trading"
        else:
            classification = "High Volatility"
            risk_level = "High"
            fluct_desc = "high historical daily price swings and elevated return dispersion"

        rolling_20 = (returns * 100.0).rolling(20).std() * math.sqrt(TRADING_DAYS_PER_YEAR)
        dates_col = work["_date_str"] if "_date_str" in work.columns else work.index.astype(str)
        dt_col = work["_dt"] if "_dt" in work.columns else pd.to_datetime(dates_col, errors="coerce")

        series: list[dict[str, Any]] = []
        for idx in range(n_days):
            r_vol = rolling_20.loc[idx] if idx in rolling_20.index else np.nan
            if pd.isna(r_vol):
                continue
            dt_val = dt_col.iloc[idx]
            fmt_date = dt_val.strftime("%d %b %Y") if pd.notna(dt_val) and hasattr(dt_val, "strftime") else str(dates_col.iloc[idx])
            series.append({
                "date": str(dates_col.iloc[idx]),
                "formatted_date": fmt_date,
                "rolling_20d_volatility": _safe_float(r_vol, 2),
                "price": _safe_float(prices.iloc[idx], 4),
            })

        short_note = (
            f" Note: Only {n_ret} daily return observations are available (< 20), so annualized volatility carries wider estimation error."
            if n_ret < 20
            else ""
        )

        explanation = (
            f"Over {n_ret} trading-day return observation(s), daily return standard deviation is {daily_vol_pct:.3f}%, "
            f"corresponding to {ann_vol_pct:.2f}% annualized volatility (scaled by sqrt(252)). "
            f"This reflects {fluct_desc}.{short_note}"
        )

        return {
            "status": "ready",
            "daily_volatility_percent": _safe_float(daily_vol_pct, 4),
            "annualized_volatility_percent": _safe_float(ann_vol_pct, 2),
            "latest_rolling_20d_volatility": _safe_float(rolling_20.dropna().iloc[-1], 2) if not rolling_20.dropna().empty else None,
            "trading_days_analyzed": n_days,
            "return_observations": n_ret,
            "currency": currency,
            "classification": classification,
            "risk_level": risk_level,
            "explanation": explanation,
            "series": series,
            "thresholds_note": f"Low < {LOW_VOL_MAX_PCT:.0f}%, Moderate {LOW_VOL_MAX_PCT:.0f}%–{MODERATE_VOL_MAX_PCT:.0f}%, High >= {MODERATE_VOL_MAX_PCT:.0f}% annualized (252 trading days).",
        }

    # ------------------------------------------------------------------
    # B. Maximum Drawdown Calculation
    # ------------------------------------------------------------------
    @staticmethod
    def calculate_maximum_drawdown(
        frame: pd.DataFrame | None,
        currency: str | None = None,
    ) -> dict[str, Any]:
        """Compute running peak and worst peak-to-trough percentage decline: ((Trough - Peak) / Peak) * 100."""
        if frame is None or not isinstance(frame, pd.DataFrame) or frame.empty:
            return {
                "status": "insufficient_data",
                "maximum_drawdown_percent": None,
                "drawdown_magnitude_percent": None,
                "peak_price": None,
                "peak_date": None,
                "trough_price": None,
                "trough_date": None,
                "risk_level": "Insufficient Data",
                "explanation": "Historical price series is unavailable; maximum drawdown could not be calculated.",
                "series": [],
            }

        price_col = "_primary_price" if "_primary_price" in frame.columns else ("Adj Close" if "Adj Close" in frame.columns else "Close")
        if price_col not in frame.columns:
            return {
                "status": "insufficient_data",
                "maximum_drawdown_percent": None,
                "drawdown_magnitude_percent": None,
                "peak_price": None,
                "peak_date": None,
                "trough_price": None,
                "trough_date": None,
                "risk_level": "Insufficient Data",
                "explanation": "Closing price column missing; maximum drawdown could not be computed.",
                "series": [],
            }

        work = frame.copy()
        work["_price"] = pd.to_numeric(work[price_col], errors="coerce")
        work = work.dropna(subset=["_price"])
        work = work[work["_price"] > 0].reset_index(drop=True)

        if len(work) < 2:
            return {
                "status": "insufficient_data",
                "maximum_drawdown_percent": None,
                "drawdown_magnitude_percent": None,
                "peak_price": None,
                "peak_date": None,
                "trough_price": None,
                "trough_date": None,
                "risk_level": "Insufficient Data",
                "explanation": f"Only {len(work)} valid price observation(s) available; at least 2 sessions are needed to measure peak-to-trough decline.",
                "series": [],
            }

        prices = work["_price"].astype(float)
        running_peak = prices.cummax()
        dd_pct = ((prices - running_peak) / running_peak) * 100.0

        trough_pos = int(np.argmin(dd_pct.to_numpy()))
        trough_price = float(prices.iloc[trough_pos])
        peak_val_at_trough = float(running_peak.iloc[trough_pos])
        # Find earliest index up to trough where running peak occurred
        peak_candidates = prices.iloc[: trough_pos + 1]
        peak_pos = int(peak_candidates[peak_candidates == peak_val_at_trough].index[0])
        peak_price = float(prices.iloc[peak_pos])

        mdd_pct = ((trough_price - peak_price) / peak_price) * 100.0
        magnitude_pct = abs(mdd_pct)

        dates_col = work["_date_str"] if "_date_str" in work.columns else work.index.astype(str)
        dt_col = work["_dt"] if "_dt" in work.columns else pd.to_datetime(dates_col, errors="coerce")

        def _fmt(pos: int) -> tuple[str, str]:
            d_raw = str(dates_col.iloc[pos])
            dt_v = dt_col.iloc[pos]
            d_fmt = dt_v.strftime("%d %b %Y") if pd.notna(dt_v) and hasattr(dt_v, "strftime") else d_raw
            return d_raw, d_fmt

        peak_date_raw, peak_date_fmt = _fmt(peak_pos)
        trough_date_raw, trough_date_fmt = _fmt(trough_pos)

        if magnitude_pct < LOW_DRAWDOWN_MAX_PCT:
            risk_level = "Low"
            severity_phrase = "modest historical peak-to-trough downside risk"
        elif magnitude_pct < MODERATE_DRAWDOWN_MAX_PCT:
            risk_level = "Moderate"
            severity_phrase = "moderate historical downside drawdown exposure"
        else:
            risk_level = "High"
            severity_phrase = "severe historical downside drawdown exposure"

        curr_str = f"{currency} " if currency else ""
        if abs(mdd_pct) < 1e-9:
            explanation = (
                f"Maximum Drawdown was 0.00% over this period ({len(work)} trading sessions), "
                "as prices did not fall below any prior peak in the selected window."
            )
        else:
            explanation = (
                f"Maximum Drawdown of {mdd_pct:.2f}% occurred between the running peak of {curr_str}{peak_price:,.2f} "
                f"on {peak_date_fmt} and the subsequent trough of {curr_str}{trough_price:,.2f} on {trough_date_fmt}. "
                f"This indicates {severity_phrase} for investors holding through adverse market swings."
            )

        series: list[dict[str, Any]] = []
        # Downsample very long Max/5Y series only for chart payload keeping peak & trough points preserved cleanly
        step = max(1, len(work) // 260) if len(work) > 300 else 1
        keep_indices = set(range(0, len(work), step)) | {0, peak_pos, trough_pos, len(work) - 1}
        for idx in sorted(keep_indices):
            d_raw, d_fmt = _fmt(idx)
            series.append({
                "date": d_raw,
                "formatted_date": d_fmt,
                "price": _safe_float(prices.iloc[idx], 4),
                "running_peak": _safe_float(running_peak.iloc[idx], 4),
                "drawdown_percent": _safe_float(dd_pct.iloc[idx], 2),
            })

        return {
            "status": "ready",
            "maximum_drawdown_percent": _safe_float(mdd_pct, 2),
            "drawdown_magnitude_percent": _safe_float(magnitude_pct, 2),
            "peak_price": _safe_float(peak_price, 4),
            "peak_date": peak_date_raw,
            "peak_date_formatted": peak_date_fmt,
            "trough_price": _safe_float(trough_price, 4),
            "trough_date": trough_date_raw,
            "trough_date_formatted": trough_date_fmt,
            "currency": currency,
            "risk_level": risk_level,
            "explanation": explanation,
            "series": series,
        }

    # ------------------------------------------------------------------
    # C. Financial Risk Identification (from Module 3 Fundamental Agent)
    # ------------------------------------------------------------------
    @staticmethod
    def extract_financial_risks(fundamental_report: dict[str, Any] | None) -> dict[str, Any]:
        """Identify balance-sheet, profitability, cash-flow, and data risks from Fundamental Analysis output."""
        if not fundamental_report or not isinstance(fundamental_report, dict) or fundamental_report.get("error"):
            return {
                "status": "unavailable",
                "risk_level": "Unavailable",
                "financial_health_status": None,
                "risks": [],
                "strengths_noted": [],
                "summary": "Fundamental Analysis report is unavailable; balance-sheet and profitability risks could not be evaluated.",
            }

        risks: list[dict[str, Any]] = []
        seen_keys: set[str] = set()

        def _add_risk(key: str, title: str, severity: str, metric: str, observed: str, explanation: str) -> None:
            if key in seen_keys:
                return
            seen_keys.add(key)
            risks.append({
                "title": title,
                "severity": severity,
                "metric_name": metric,
                "observed_value": observed,
                "explanation": explanation,
                "source": "Fundamental Analysis Agent",
            })

        rev = fundamental_report.get("revenue_and_earnings") or {}
        prof = fundamental_report.get("profitability_analysis") or {}
        stab = fundamental_report.get("debt_and_financial_stability") or {}
        ml = fundamental_report.get("ml_financial_health_classification") or {}
        audit = fundamental_report.get("data_quality_audit") or {}
        overall = fundamental_report.get("overall_fundamental_assessment") or {}

        rev_trend = str(rev.get("trend") or "").lower()
        rev_table = rev.get("table") or []
        if "decreasing" in rev_trend:
            _add_risk(
                "rev_decline",
                "Contracting Revenue Trend",
                "High" if "consistently" in rev_trend else "Moderate",
                "Revenue Trajectory",
                rev.get("trend", "Decreasing"),
                rev.get("summary") or "Historical revenue exhibits a downward multi-period trajectory.",
            )
        if len(rev_table) >= 2:
            latest_ni = rev_table[-1].get("net_income")
            prev_ni = rev_table[-2].get("net_income")
            if latest_ni is not None and prev_ni is not None and prev_ni > 0 and latest_ni < prev_ni * 0.85:
                chg_pct = ((latest_ni - prev_ni) / prev_ni) * 100.0
                _add_risk(
                    "ni_drop",
                    "Declining Net Profitability",
                    "High" if latest_ni <= 0 else "Moderate",
                    "Net Income YoY",
                    f"{chg_pct:+.1f}%",
                    f"Net income declined from {prev_ni:,.1f}M to {latest_ni:,.1f}M in the latest reported period.",
                )

        latest_prof = prof.get("latest_metrics") or {}
        npm = latest_prof.get("net_profit_margin_percent")
        roe = latest_prof.get("roe_percent")
        roa = latest_prof.get("roa_percent")
        prof_table = prof.get("table") or []
        if len(prof_table) >= 2 and npm is not None:
            prev_npm = prof_table[-2].get("net_profit_margin_percent")
            if prev_npm is not None and npm < prev_npm - 3.0 and "ni_drop" not in seen_keys:
                _add_risk(
                    "margin_comp",
                    "Declining Net Profit Margin",
                    "Moderate",
                    "Net Profit Margin",
                    f"{npm:.2f}% (prev {prev_npm:.2f}%)",
                    f"Net profit margin compressed by {prev_npm - npm:.2f} percentage points in the latest period.",
                )

        if npm is not None:
            if npm < 0:
                _add_risk(
                    "neg_npm",
                    "Negative Operating / Net Margin",
                    "High",
                    "Net Profit Margin",
                    f"{npm:.2f}%",
                    "Company reported negative net profit margin, signaling bottom-line losses.",
                )
            elif npm < 5.0:
                _add_risk(
                    "thin_npm",
                    "Thin Net Profit Margin",
                    "Moderate",
                    "Net Profit Margin",
                    f"{npm:.2f}%",
                    "Low net profit margin leaves limited buffer against cost inflation or pricing pressure.",
                )

        if roe is not None:
            if roe <= 0:
                _add_risk(
                    "neg_roe",
                    "Negative Return on Equity (ROE)",
                    "High",
                    "ROE",
                    f"{roe:.2f}%",
                    "Negative ROE indicates shareholder capital erosion from net losses.",
                )
            elif roe < 10.0:
                _add_risk(
                    "low_roe",
                    "Subdued Return on Equity (ROE)",
                    "Moderate",
                    "ROE",
                    f"{roe:.2f}%",
                    "ROE below 10% points to modest capital efficiency relative to equity employed.",
                )

        if roa is not None and roa < 3.0:
            _add_risk(
                "low_roa",
                "Weak Return on Assets (ROA)",
                "Moderate" if roa >= 0 else "High",
                "ROA",
                f"{roa:.2f}%",
                "Low or negative ROA indicates limited earnings generation relative to total asset base.",
            )

        latest_stab = stab.get("latest_metrics") or {}
        de = latest_stab.get("debt_to_equity_ratio")
        cr = latest_stab.get("current_ratio")
        cfo = latest_stab.get("operating_cash_flow")

        if de is not None:
            if de < 0:
                _add_risk(
                    "neg_equity",
                    "Negative Shareholder Equity / Deficit",
                    "High",
                    "Debt/Equity Ratio",
                    f"{de:.2f}",
                    "Negative Debt/Equity stems from negative shareholder equity (accumulated deficit).",
                )
            elif de > 2.0:
                _add_risk(
                    "high_de",
                    "High Debt-to-Equity Leverage",
                    "High",
                    "Debt/Equity Ratio",
                    f"{de:.2f}",
                    "Debt/Equity above 2.0 reflects substantial financial leverage and debt-servicing obligations.",
                )
            elif de > 1.2:
                _add_risk(
                    "elev_de",
                    "Elevated Debt-to-Equity Leverage",
                    "Moderate",
                    "Debt/Equity Ratio",
                    f"{de:.2f}",
                    "Debt/Equity exceeds 1.2, warranting monitoring of interest coverage and refinancing needs.",
                )

        if cr is not None and cr < 1.0:
            _add_risk(
                "weak_cr",
                "Weak Short-Term Liquidity (Current Ratio < 1.0)",
                "High" if cr < 0.75 else "Moderate",
                "Current Ratio",
                f"{cr:.2f}",
                "Current liabilities exceed current assets, creating short-term working capital strain.",
            )

        if cfo is not None and cfo <= 0:
            _add_risk(
                "neg_ocf",
                "Negative Operating Cash Flow",
                "High",
                "Operating Cash Flow",
                f"${cfo:,.1f}M",
                "Core operations burned cash rather than generating internal liquidity in the latest period.",
            )

        ml_cls = ml.get("predicted_class") if ml.get("status") == "success" else None
        if ml_cls == "High Risk" and "ml_high" not in seen_keys:
            _add_risk(
                "ml_high",
                "Fundamental ML Health Flag: High Risk",
                "High",
                "Financial Health Classification",
                "High Risk",
                ml.get("explanation") or "Decision Tree financial-health classifier flagged High Risk based on profitability/leverage thresholds.",
            )

        # Include any non-redundant weaknesses noted in stability/overall report
        for idx, wk in enumerate(overall.get("key_risks_and_weaknesses") or []):
            wk_str = str(wk).strip()
            if not wk_str:
                continue
            low = wk_str.lower()
            if any(k in low for k in ("current ratio", "debt/equity", "operating cash flow", "negative net profit", "contracting revenue")):
                continue
            _add_risk(
                f"fund_note_{idx}",
                "Fundamental Weakness Observation",
                "Moderate",
                "Fundamental Assessment",
                overall.get("verdict") or "Flagged",
                wk_str,
            )

        comp_audit = audit.get("company_level") or {}
        if comp_audit.get("missing_values_count", 0) > 0:
            _add_risk(
                "audit_missing",
                "Incomplete Financial Statement Metrics",
                "Low",
                "Company Data Audit",
                f"{comp_audit['missing_values_count']} missing field(s)",
                comp_audit.get("audit_summary") or "Certain historical financial cells were unavailable in source records.",
            )

        high_cnt = sum(1 for r in risks if r["severity"] == "High")
        mod_cnt = sum(1 for r in risks if r["severity"] == "Moderate")
        if high_cnt >= 2 or ml_cls == "High Risk" or (high_cnt >= 1 and mod_cnt >= 2):
            risk_level = "High"
        elif high_cnt >= 1 or mod_cnt >= 1 or ml_cls == "Moderate Risk":
            risk_level = "Moderate"
        else:
            risk_level = "Low"

        if not risks:
            summary = "Fundamental metrics indicate healthy profitability, manageable leverage, and positive operating cash generation with no major financial weaknesses triggered."
        else:
            summary = f"Identified {len(risks)} financial risk indicator(s) ({high_cnt} High, {mod_cnt} Moderate severity) from verified Fundamental Analysis metrics."

        return {
            "status": "ready",
            "risk_level": risk_level,
            "financial_health_status": overall.get("financial_health_status") or ml_cls,
            "fundamental_verdict": overall.get("verdict"),
            "risks": risks,
            "strengths_noted": list(overall.get("key_strengths") or [])[:4],
            "summary": summary,
        }

    # ------------------------------------------------------------------
    # D. Sector and Business Risk Identification (from Module 5 News + Sector Context)
    # ------------------------------------------------------------------
    @staticmethod
    def extract_sector_and_business_risks(
        news_report: dict[str, Any] | None,
        fundamental_report: dict[str, Any] | None = None,
        company_meta: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Extract supported regulatory, industry, operational, and corporate risks without inventing news."""
        sector = (
            (fundamental_report or {}).get("company_overview", {}).get("sector")
            or (news_report or {}).get("meta", {}).get("sector")
            or (company_meta or {}).get("sector")
        )
        industry = (
            (fundamental_report or {}).get("company_overview", {}).get("industry")
            or (company_meta or {}).get("industry")
        )

        if not news_report or not isinstance(news_report, dict):
            return {
                "status": "unavailable",
                "risk_level": "Unavailable",
                "sector": sector,
                "industry": industry,
                "risks": [],
                "summary": (
                    f"News & Sentiment Agent results are unavailable; recent regulatory, corporate, and sector headlines "
                    f"{f'for {sector} ' if sector else ''}could not be evaluated."
                ),
            }

        risks: list[dict[str, Any]] = []
        seen_headlines: set[str] = set()

        def _push(category: str, severity: str, title: str, item: dict[str, Any], detail: str) -> None:
            hl = str(item.get("headline") or item.get("event_title") or title).strip()
            key = f"{category}:{hl.lower()}"
            if key in seen_headlines:
                return
            seen_headlines.add(key)
            risks.append({
                "category": category,
                "severity": severity,
                "title": hl,
                "detail": detail,
                "sentiment": item.get("sentiment"),
                "source_name": item.get("source_name") or "News & Disclosures",
                "published_at": item.get("published_display") or item.get("published_at") or "Date Unavailable",
                "source_url": item.get("source_url") or "",
            })

        official_items = news_report.get("official_announcements") or []
        news_items = news_report.get("news_articles") or []
        peer_items = news_report.get("peer_and_industry_news") or []
        all_company = official_items + news_items

        for item in all_company:
            cat = item.get("event_category") or ""
            sub = item.get("event_subtype") or ""
            sent = str(item.get("sentiment") or "neutral").lower()
            hl_low = f"{item.get('headline', '')} {item.get('description', '')}".lower()

            # 1. Regulatory & Litigation Risks
            if cat == "Regulatory Developments":
                is_adverse = sent in {"negative", "mixed"} or any(
                    w in hl_low for w in ("countersuit", "lawsuit", "penalty", "antitrust", "sued", "investigation", "infringement", "fine", "warning", "sanction")
                )
                sev = "High" if is_adverse else "Moderate"
                _push(
                    "Regulatory Risk",
                    sev,
                    item.get("headline") or "Regulatory / Legal Filing",
                    item,
                    f"{sub or 'Regulatory / legal development'} identified in company coverage.",
                )

            # 2. Official Debt Financing / Balance-Sheet Commitment Disclosures
            elif sub == "Debt Financing / Securities Issuance" or "debt financing" in hl_low:
                terms = item.get("extracted_terms") or {}
                tot = terms.get("total_principal")
                mat = terms.get("maturities")
                detail = (
                    f"Official filing discloses additional debt issuance"
                    f"{f' totaling {tot}' if tot else ''}"
                    f"{f' (maturities {mat})' if mat else ''}, increasing future interest/refinancing obligations."
                )
                _push("Business & Financing Risk", "Moderate", item.get("headline") or "Debt Issuance", item, detail)

            # 3. Negative Operational / Corporate / M&A / Leadership Risks
            elif sent in {"negative", "mixed"}:
                if cat in {"Management and Leadership Changes"}:
                    risk_cat = "Governance & Leadership Risk"
                elif cat in {"Acquisitions and Mergers"}:
                    risk_cat = "Corporate / M&A Execution Risk"
                elif cat in {"Analyst Opinions and Price Targets", "Stock-Price Movement and Market Commentary"}:
                    risk_cat = "Market / Valuation Risk"
                else:
                    risk_cat = "Business & Operational Risk"

                sev = "High" if any(w in hl_low for w in ("outage", "downgrade", "sell rating", "cut", "missed", "margin crunch", "memory crunch", "chaos")) else "Moderate"
                _push(
                    risk_cat,
                    sev,
                    item.get("headline") or "Negative Corporate News",
                    item,
                    item.get("sentiment_evidence") or f"Negative/mixed {cat.lower()} report identified.",
                )

        # 4. Negative Industry / Peer developments (kept explicitly labeled as Industry/Sector)
        for p_item in peer_items:
            if str(p_item.get("sentiment") or "").lower() == "negative":
                _push(
                    "Industry & Sector Risk",
                    "Moderate",
                    p_item.get("headline") or "Sector Risk",
                    p_item,
                    f"Negative peer/industry coverage in {sector or 'sector'}: {p_item.get('relevance_reason') or 'Sector headwind'}",
                )

        # 5. Internal factual news conflicts
        conflict_rep = news_report.get("conflicts_and_uncertainties") or {}
        if conflict_rep.get("conflict_count", 0) > 0:
            risks.append({
                "category": "Information Reliability Risk",
                "severity": "Moderate",
                "title": f"{conflict_rep['conflict_count']} factual conflict group(s) within news sources",
                "detail": conflict_rep.get("summary_note") or "Conflicting factual claims across retained reports.",
                "sentiment": "mixed",
                "source_name": "News Conflict Detector",
                "published_at": (news_report.get("meta") or {}).get("generated_at") or "Latest",
                "source_url": "",
            })

        high_cnt = sum(1 for r in risks if r["severity"] == "High")
        mod_cnt = sum(1 for r in risks if r["severity"] == "Moderate")
        news_ov = (news_report.get("sentiment_overview") or {}).get("overall_sentiment", "Neutral")
        if high_cnt >= 2 or ("Negative" in str(news_ov) and len(risks) >= 2):
            risk_level = "High"
        elif high_cnt >= 1 or mod_cnt >= 1 or "Slightly Negative" in str(news_ov):
            risk_level = "Moderate"
        else:
            risk_level = "Low"

        if not risks:
            summary = f"No material negative regulatory, legal, or operational developments were identified in the analyzed news window{f' for {sector}' if sector else ''}."
        else:
            summary = f"Identified {len(risks)} sector/business risk signal(s) ({high_cnt} High, {mod_cnt} Moderate) across news and official disclosures."

        return {
            "status": "ready",
            "risk_level": risk_level,
            "sector": sector,
            "industry": industry,
            "news_sentiment_overall": news_ov,
            "risks": risks[:10],
            "summary": summary,
        }

    # ------------------------------------------------------------------
    # E. Conflicting Findings Across Agents
    # ------------------------------------------------------------------
    @staticmethod
    def detect_cross_agent_conflicts(
        fundamental_report: dict[str, Any] | None,
        technical_report: dict[str, Any] | None,
        news_report: dict[str, Any] | None,
        financial_risks: dict[str, Any] | None = None,
        sector_risks: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Compare directional outputs of Fundamental, Technical, and News agents cleanly."""
        stances: dict[str, dict[str, Any]] = {}

        # 1. Fundamental stance
        if fundamental_report and not fundamental_report.get("error"):
            ov = fundamental_report.get("overall_fundamental_assessment") or {}
            verdict = ov.get("verdict") or "Unknown"
            health = ov.get("financial_health_status") or "Unknown"
            f_risk_lvl = (financial_risks or {}).get("risk_level", "Moderate")
            n_risks = len((financial_risks or {}).get("risks") or [])

            has_material_fund_weakness = any(
                r.get("severity") == "High" or (health != "Healthy" and r.get("metric_name") in {"Net Income YoY", "Net Profit Margin", "Operating Cash Flow"})
                for r in ((financial_risks or {}).get("risks") or [])
            )
            if health == "Healthy" and f_risk_lvl == "Low":
                f_dir = "positive"
            elif health == "High Risk" or f_risk_lvl == "High" or n_risks >= 2 or has_material_fund_weakness:
                f_dir = "negative"
            else:
                f_dir = "mixed"

            stances["fundamental"] = {
                "agent": "Fundamental Analysis Agent",
                "stance": f_dir,
                "label": f"{verdict} ({health})",
                "finding": ov.get("synopsis") or f"Verdict: {verdict}, Financial Health: {health}.",
            }

        # 2. Technical stance
        if technical_report and not technical_report.get("error"):
            sig = technical_report.get("technical_signals") or {}
            fc = technical_report.get("forecast") or {}
            vol = technical_report.get("volatility") or {}
            trend = sig.get("overall_trend") or "Mixed Signals"
            fc_outlook = fc.get("forecast_outlook") or "Unknown"
            rsi_cond = sig.get("rsi_condition") or "Neutral"

            if trend == "Upward Trend":
                t_dir = "positive"
            elif trend == "Downward Trend":
                t_dir = "negative"
            elif fc_outlook == "Positive" and trend != "Downward Trend":
                t_dir = "mixed"
            else:
                t_dir = "mixed"

            fc_detail = (
                f"; {fc.get('horizon')}d forecast: {fc.get('expected_direction')}"
                if fc.get("status") == "ready"
                else ""
            )
            stances["technical"] = {
                "agent": "Technical Analysis Agent",
                "stance": t_dir,
                "trend": trend,
                "forecast_outlook": fc_outlook,
                "rsi_condition": rsi_cond,
                "is_high_vol": vol.get("is_stable") is False,
                "label": f"{trend}{fc_detail}",
                "finding": sig.get("explanation") or f"Technical trend: {trend}{fc_detail}.",
            }

        # 3. News & Sentiment stance
        if news_report and not news_report.get("error"):
            nov = news_report.get("sentiment_overview") or {}
            overall_s = str(nov.get("overall_sentiment") or "Neutral")
            net_s = nov.get("net_sentiment_score")
            s_low = overall_s.lower()
            s_risk_lvl = (sector_risks or {}).get("risk_level", "Low")

            if "positive" in s_low:
                n_dir = "positive"
            elif "negative" in s_low or s_risk_lvl == "High":
                n_dir = "negative"
            else:
                n_dir = "neutral"

            stances["news"] = {
                "agent": "News & Sentiment Agent",
                "stance": n_dir,
                "label": f"{overall_s} ({net_s:+.2f} net)" if isinstance(net_s, (int, float)) else overall_s,
                "finding": nov.get("executive_summary") or f"News sentiment classified as {overall_s}.",
            }

        conflicts: list[dict[str, Any]] = []
        non_conflict_notes: list[str] = []

        # Helper for clean opposing pairs (Never mark Neutral/Mixed alone as a conflict!)
        f_st = stances.get("fundamental")
        t_st = stances.get("technical")
        n_st = stances.get("news")

        # Pair 1: Fundamental vs Technical
        if f_st and t_st:
            # Check Upward Trend or Positive Forecast vs Negative Fundamentals
            t_bullish = t_st["stance"] == "positive" or t_st["forecast_outlook"] == "Positive"
            t_bearish = t_st["stance"] == "negative" or t_st["forecast_outlook"] == "Negative"
            if f_st["stance"] == "negative" and t_bullish:
                conflicts.append({
                    "conflict_id": "fund_vs_tech_bull",
                    "agents_involved": ["Fundamental Analysis Agent", "Technical Analysis Agent"],
                    "agent_a_finding": f_st["label"],
                    "agent_b_finding": t_st["label"],
                    "severity": "High",
                    "why_they_differ": (
                        "Technical indicators track recent price momentum and moving averages, which can rally even when "
                        "balance-sheet or profitability metrics show underlying financial weakness."
                    ),
                    "risk_and_uncertainty": (
                        "Price gains unsupported by earnings or cash-flow fundamentals face heightened reversal risk if sentiment cools."
                    ),
                })
            elif f_st["stance"] == "positive" and t_bearish:
                conflicts.append({
                    "conflict_id": "fund_vs_tech_bear",
                    "agents_involved": ["Fundamental Analysis Agent", "Technical Analysis Agent"],
                    "agent_a_finding": f_st["label"],
                    "agent_b_finding": t_st["label"],
                    "severity": "Moderate",
                    "why_they_differ": (
                        "Fundamental analysis reflects multi-period accounting strength, while Technical indicators capture "
                        "near-term market selling pressure or price consolidation below moving averages."
                    ),
                    "risk_and_uncertainty": (
                        "Even fundamentally healthy companies can experience sustained market drawdowns when price momentum is negative."
                    ),
                })

        # Pair 2: Fundamental vs News & Sentiment
        if f_st and n_st:
            if f_st["stance"] == "positive" and n_st["stance"] == "negative":
                conflicts.append({
                    "conflict_id": "fund_vs_news_neg",
                    "agents_involved": ["Fundamental Analysis Agent", "News & Sentiment Agent"],
                    "agent_a_finding": f_st["label"],
                    "agent_b_finding": n_st["label"],
                    "severity": "High",
                    "why_they_differ": (
                        "Fundamental statements reflect past reported financial strength, whereas News captures emerging "
                        "regulatory, legal, valuation, or operational risks not yet visible in historical statements."
                    ),
                    "risk_and_uncertainty": (
                        "Recent adverse events may impair future margins or cash flows beyond what historical financial ratios indicate."
                    ),
                })
            elif f_st["stance"] == "negative" and n_st["stance"] == "positive":
                conflicts.append({
                    "conflict_id": "fund_vs_news_pos",
                    "agents_involved": ["Fundamental Analysis Agent", "News & Sentiment Agent"],
                    "agent_a_finding": f_st["label"],
                    "agent_b_finding": n_st["label"],
                    "severity": "Moderate",
                    "why_they_differ": (
                        "Positive media tone often reacts to isolated product announcements or commentary, while "
                        "Fundamental analysis flags structural leverage, liquidity, or margin constraints."
                    ),
                    "risk_and_uncertainty": (
                        "Optimistic headlines can mask underlying balance-sheet fragility."
                    ),
                })

        # Pair 3: News & Sentiment vs Technical
        if n_st and t_st:
            if n_st["stance"] == "positive" and t_st["stance"] == "negative":
                conflicts.append({
                    "conflict_id": "news_vs_tech_bear",
                    "agents_involved": ["News & Sentiment Agent", "Technical Analysis Agent"],
                    "agent_a_finding": n_st["label"],
                    "agent_b_finding": t_st["label"],
                    "severity": "Moderate",
                    "why_they_differ": (
                        "News coverage is net positive, yet market price action remains in a technical downtrend below moving averages."
                    ),
                    "risk_and_uncertainty": (
                        "Market participants may be discounting valuation or macro headwinds despite favorable headlines."
                    ),
                })
            elif n_st["stance"] == "negative" and t_st["stance"] == "positive":
                conflicts.append({
                    "conflict_id": "news_vs_tech_bull",
                    "agents_involved": ["News & Sentiment Agent", "Technical Analysis Agent"],
                    "agent_a_finding": n_st["label"],
                    "agent_b_finding": t_st["label"],
                    "severity": "Moderate",
                    "why_they_differ": (
                        "Technical trend remains upward from prior price strength while recent news flow highlights emerging negative risks."
                    ),
                    "risk_and_uncertainty": (
                        "Negative news catalysts could trigger sudden pullbacks against the prevailing upward price trend."
                    ),
                })

        # Note non-conflicting analytical perspective differences cleanly (never flagged as conflicts)
        if t_st and t_st.get("rsi_condition") == "Overbought" and t_st["stance"] == "positive":
            non_conflict_notes.append(
                "Perspective Note: Technical trend is upward while RSI-14 signals Overbought (>70), reflecting stretched short-term momentum rather than a contradiction across agents."
            )
        if t_st and t_st["stance"] == "negative" and t_st["forecast_outlook"] == "Positive":
            non_conflict_notes.append(
                "Perspective Note: Technical indicators show a current Downward Trend while the recursive ML price model projects modest positive drift; model estimates carry uncertainty and do not override current trend pressure."
            )

        if len(stances) < 2:
            summary = "Cross-agent conflict comparison requires at least two completed analytical agents (Fundamental, Technical, or News)."
        elif not conflicts:
            summary = f"No direct contradictions detected across the {len(stances)} available analytical agents; any mixed or neutral tones reflect distinct time horizons."
        else:
            summary = f"Detected {len(conflicts)} cross-agent divergence(s) across {', '.join(s['agent'] for s in stances.values())}."

        return {
            "agents_compared": [s["agent"] for s in stances.values()],
            "agent_stances": stances,
            "conflict_count": len(conflicts),
            "conflicts": conflicts,
            "perspective_notes": non_conflict_notes,
            "summary": summary,
        }

    # ------------------------------------------------------------------
    # F. Missing or Outdated Information Detection
    # ------------------------------------------------------------------
    @staticmethod
    def assess_data_completeness_and_freshness(
        market_data_info: dict[str, Any],
        vol_info: dict[str, Any],
        mdd_info: dict[str, Any],
        fundamental_report: dict[str, Any] | None,
        fundamental_meta: dict[str, Any] | None,
        technical_report: dict[str, Any] | None,
        technical_meta: dict[str, Any] | None,
        news_report: dict[str, Any] | None,
        news_meta: dict[str, Any] | None,
        reference_now: datetime | None = None,
    ) -> dict[str, Any]:
        """Check availability, completeness, and timestamp freshness across Modules 2–5."""
        now_utc = reference_now or datetime.now(timezone.utc)
        missing_agents: list[dict[str, str]] = []
        outdated_items: list[dict[str, str]] = []
        incomplete_items: list[dict[str, str]] = []
        unevaluated_areas: list[str] = []
        available_agents: list[str] = []

        # 1. Market price history (Module 2 / 4)
        n_days = vol_info.get("trading_days_analyzed", 0)
        latest_price_dt = _parse_iso_dt(market_data_info.get("latest_trading_date"))
        if market_data_info.get("error") or n_days == 0:
            missing_agents.append({
                "source": "Historical Market Data (Module 2)",
                "reason": market_data_info.get("error") or "Historical price series unavailable.",
            })
            unevaluated_areas.extend(["Historical Volatility", "Maximum Drawdown"])
        else:
            if n_days < MIN_SESSIONS_FOR_OVERALL_RATING:
                incomplete_items.append({
                    "source": "Historical Market Data",
                    "reason": f"Only {n_days} trading session(s) available; at least {MIN_SESSIONS_FOR_OVERALL_RATING} sessions are needed for reliable volatility and drawdown risk scoring.",
                })
            elif n_days < 20:
                incomplete_items.append({
                    "source": "Historical Market Data",
                    "reason": f"Short sample of {n_days} trading days limits rolling 20-day volatility tracking.",
                })
            if latest_price_dt is not None:
                age_days = (now_utc - latest_price_dt).total_seconds() / 86400.0
                if age_days > MARKET_PRICE_STALE_DAYS:
                    outdated_items.append({
                        "source": "Historical Market Data",
                        "timestamp": latest_price_dt.strftime("%Y-%m-%d"),
                        "reason": f"Latest trading session ({latest_price_dt.strftime('%Y-%m-%d')}) is {int(age_days)} days old (> {MARKET_PRICE_STALE_DAYS}d).",
                    })
            if market_data_info.get("provider_note"):
                incomplete_items.append({
                    "source": "Exchange Coverage Note",
                    "reason": str(market_data_info["provider_note"]),
                })

        # 2. Fundamental Analysis Agent (Module 3)
        f_status = (fundamental_meta or {}).get("status", "not_requested")
        if not fundamental_report or fundamental_report.get("error"):
            missing_agents.append({
                "source": "Fundamental Analysis Agent (Module 3)",
                "status": f_status,
                "reason": (
                    (fundamental_meta or {}).get("error_message")
                    or (fundamental_report or {}).get("error")
                    or f"Fundamental analysis has not completed (status: {f_status})."
                ),
            })
            unevaluated_areas.append("Balance sheet, profitability, leverage, and operating cash flow risks")
        else:
            available_agents.append("Fundamental Analysis Agent")
            f_ts = _parse_iso_dt((fundamental_meta or {}).get("completed_at") or (fundamental_report.get("meta") or {}).get("generated_at"))
            if f_ts is not None:
                age_days = (now_utc - f_ts).total_seconds() / 86400.0
                if age_days > FUNDAMENTAL_REPORT_STALE_DAYS:
                    outdated_items.append({
                        "source": "Fundamental Analysis Report",
                        "timestamp": f_ts.strftime("%Y-%m-%d %H:%M UTC"),
                        "reason": f"Report was generated {int(age_days)} days ago (> {FUNDAMENTAL_REPORT_STALE_DAYS}d threshold).",
                    })
            latest_fy = (fundamental_report.get("meta") or {}).get("latest_financial_year")
            if isinstance(latest_fy, int) and latest_fy <= now_utc.year - 2:
                outdated_items.append({
                    "source": "Underlying Financial Statements",
                    "timestamp": f"FY {latest_fy}",
                    "reason": f"Latest financial statements analyzed end at FY {latest_fy}; more recent fiscal periods are not present in the dataset.",
                })
            ml_sec = fundamental_report.get("ml_financial_health_classification") or {}
            if ml_sec.get("status") != "success":
                incomplete_items.append({
                    "source": "Fundamental ML Health Classifier",
                    "reason": ml_sec.get("message") or "Financial health classification unavailable due to missing features.",
                })
            comp_audit = (fundamental_report.get("data_quality_audit") or {}).get("company_level") or {}
            if comp_audit.get("missing_values_count", 0) > 0:
                incomplete_items.append({
                    "source": "Fundamental Statement Completeness",
                    "reason": f"{comp_audit['missing_values_count']} missing financial metric cell(s) detected.",
                })

        # 3. Technical Analysis Agent (Module 4)
        t_status = (technical_meta or {}).get("status", "not_requested")
        if not technical_report or technical_report.get("error"):
            missing_agents.append({
                "source": "Technical Analysis Agent (Module 4)",
                "status": t_status,
                "reason": (
                    (technical_meta or {}).get("error_message")
                    or (technical_report or {}).get("error")
                    or f"Technical analysis has not completed (status: {t_status})."
                ),
            })
            unevaluated_areas.append("Multi-indicator technical momentum & ML forecast divergence")
        else:
            available_agents.append("Technical Analysis Agent")
            t_ts = _parse_iso_dt((technical_meta or {}).get("completed_at") or (technical_report.get("meta") or {}).get("retrieval_timestamp"))
            if t_ts is not None:
                age_days = (now_utc - t_ts).total_seconds() / 86400.0
                if age_days > TECHNICAL_REPORT_STALE_DAYS:
                    outdated_items.append({
                        "source": "Technical Analysis Report",
                        "timestamp": t_ts.strftime("%Y-%m-%d %H:%M UTC"),
                        "reason": f"Technical report is {int(age_days)} days old (> {TECHNICAL_REPORT_STALE_DAYS}d freshness limit for market indicators).",
                    })
            fc = technical_report.get("forecast") or {}
            if fc.get("status") != "ready":
                incomplete_items.append({
                    "source": "Technical ML Forecast",
                    "reason": fc.get("message") or "Technical forecast was unavailable for this historical window.",
                })

        # 4. News & Sentiment Analysis Agent (Module 5)
        n_status = (news_meta or {}).get("status", "not_requested")
        if not news_report or news_report.get("error"):
            missing_agents.append({
                "source": "News & Sentiment Agent (Module 5)",
                "status": n_status,
                "reason": (
                    (news_meta or {}).get("error_message")
                    or (news_report or {}).get("error")
                    or f"News & sentiment analysis has not completed (status: {n_status})."
                ),
            })
            unevaluated_areas.append("Recent regulatory, business, litigation, and media sentiment risks")
        else:
            available_agents.append("News & Sentiment Agent")
            n_ts = _parse_iso_dt((news_meta or {}).get("completed_at") or (news_report.get("meta") or {}).get("retrieved_at"))
            if n_ts is not None:
                age_days = (now_utc - n_ts).total_seconds() / 86400.0
                if age_days > NEWS_REPORT_STALE_DAYS:
                    outdated_items.append({
                        "source": "News & Sentiment Report",
                        "timestamp": n_ts.strftime("%Y-%m-%d %H:%M UTC"),
                        "reason": f"News analysis is {int(age_days)} days old (> {NEWS_REPORT_STALE_DAYS}d freshness limit for breaking news).",
                    })
            feed_sum = (news_report.get("meta") or {}).get("feed_availability_summary") or {}
            if feed_sum.get("is_partial_coverage"):
                incomplete_items.append({
                    "source": "News Feed Coverage",
                    "reason": f"Partial coverage: {', '.join(feed_sum.get('failed_or_unavailable_sources') or [])} returned errors or were unavailable.",
                })
            nov = news_report.get("sentiment_overview") or {}
            if nov.get("total_items_analyzed", 0) == 0:
                incomplete_items.append({
                    "source": "News Coverage Volume",
                    "reason": "Zero company-specific articles or filings fell within the selected lookback window.",
                })

        total_pillars = 4  # Market History + Fundamental + Technical + News
        present_pillars = (1 if (vol_info.get("status") == "ready" and n_days >= MIN_SESSIONS_FOR_OVERALL_RATING) else 0) + len(available_agents)
        completeness_pct = round((present_pillars / total_pillars) * 100.0, 1)

        if not missing_agents and not outdated_items and not incomplete_items:
            summary_note = "All market, fundamental, technical, and news sources are present and within freshness thresholds."
        else:
            parts = []
            if missing_agents:
                parts.append(f"{len(missing_agents)} unavailable source(s)")
            if outdated_items:
                parts.append(f"{len(outdated_items)} outdated signal(s)")
            if incomplete_items:
                parts.append(f"{len(incomplete_items)} incomplete coverage note(s)")
            summary_note = (
                f"Data completeness is {completeness_pct:.0f}% ({present_pillars}/{total_pillars} core pillars): "
                + ", ".join(parts)
                + ". Missing items are never treated as positive or negative risk evidence."
            )

        return {
            "completeness_score_percent": completeness_pct,
            "present_pillars": present_pillars,
            "total_pillars": total_pillars,
            "available_agents": available_agents,
            "missing_agents": missing_agents,
            "outdated_items": outdated_items,
            "incomplete_items": incomplete_items,
            "unevaluated_areas": unevaluated_areas,
            "freshness_policy": {
                "market_and_technical_days": TECHNICAL_REPORT_STALE_DAYS,
                "news_days": NEWS_REPORT_STALE_DAYS,
                "fundamental_days": FUNDAMENTAL_REPORT_STALE_DAYS,
            },
            "summary_note": summary_note,
        }

    # ------------------------------------------------------------------
    # G. Alternative Scenario Analysis
    # ------------------------------------------------------------------
    @staticmethod
    def generate_alternative_scenarios(
        company_name: str,
        vol_info: dict[str, Any],
        mdd_info: dict[str, Any],
        financial_risks: dict[str, Any],
        sector_risks: dict[str, Any],
        conflict_info: dict[str, Any],
        technical_report: dict[str, Any] | None,
        completeness_info: dict[str, Any],
    ) -> dict[str, Any]:
        """Construct evidence-grounded Positive, Negative, and Neutral scenarios without target prices or guarantees."""
        ann_vol = vol_info.get("annualized_volatility_percent")
        mdd = mdd_info.get("maximum_drawdown_percent")
        t_sig = (technical_report or {}).get("technical_signals") or {}
        t_trend = t_sig.get("overall_trend")

        pos_conditions: list[str] = []
        if financial_risks.get("status") == "ready":
            strengths = financial_risks.get("strengths_noted") or []
            if strengths:
                pos_conditions.append(f"Continued financial resilience: {strengths[0]}")
            if financial_risks.get("risks"):
                top_fr = financial_risks["risks"][0]
                pos_conditions.append(f"Improvement in currently flagged financial metric ({top_fr['metric_name']}: {top_fr['observed_value']}).")
        if ann_vol is not None:
            pos_conditions.append(
                f"Historical volatility ({ann_vol:.2f}% annualized) remains contained or moderates below {MODERATE_VOL_MAX_PCT:.0f}%, limiting large adverse price swings."
            )
        if t_trend:
            pos_conditions.append(
                "Sustained positive moving-average and momentum confirmation without overbought pullback"
                if t_trend == "Upward Trend"
                else f"Reversal of current {t_trend.lower()} technical momentum toward sustained upward alignment."
            )
        if sector_risks.get("status") == "ready":
            if sector_risks.get("risks"):
                pos_conditions.append(f"Constructive resolution or containment of flagged business/regulatory headlines ({sector_risks['risks'][0]['category']}).")
            else:
                pos_conditions.append("Continued absence of material adverse regulatory, litigation, or operational disruptions.")

        neg_conditions: list[str] = []
        if mdd is not None and ann_vol is not None:
            neg_conditions.append(
                f"Elevated volatility ({ann_vol:.2f}% annualized) expanding during market stress, re-exposing shares to drawdown magnitudes near or beyond historical {mdd:.2f}%."
            )
        if financial_risks.get("status") == "ready" and financial_risks.get("risks"):
            for fr in financial_risks["risks"][:2]:
                neg_conditions.append(f"Persistence or worsening of {fr['title']} ({fr['metric_name']}: {fr['observed_value']}).")
        elif financial_risks.get("status") == "ready":
            neg_conditions.append("Unexpected margin compression, revenue slowdown, or rising leverage eroding current fundamental cushions.")
        if sector_risks.get("status") == "ready" and sector_risks.get("risks"):
            top_sr = sector_risks["risks"][0]
            neg_conditions.append(f"Escalation of {top_sr['category']} ({top_sr['title']}).")
        if t_sig.get("rsi_condition") == "Overbought" or t_trend == "Downward Trend":
            neg_conditions.append(
                "Overbought RSI pullback risk accelerating" if t_sig.get("rsi_condition") == "Overbought" else "Continuation of existing downward technical momentum and breakdown below support."
            )

        neu_conditions: list[str] = []
        if conflict_info.get("conflict_count", 0) > 0:
            neu_conditions.append(
                f"Persistence of the {conflict_info['conflict_count']} observed cross-agent divergence(s), keeping market signals mixed as fundamental and technical narratives compete."
            )
        if completeness_info.get("missing_agents") or completeness_info.get("outdated_items"):
            neu_conditions.append(
                "Incomplete or outdated multi-agent coverage leaving key business, financial, or headline catalysts unconfirmed."
            )
        neu_conditions.append(
            f"Sideways price consolidation ({t_trend or 'Mixed Signals'}) while investors await fresh earnings, official exchange disclosures, or sector demand clarity."
        )

        return {
            "note": "Scenarios describe conditional risk pathways supported by existing agent outputs. They are neither target prices nor guaranteed outcomes.",
            "positive_scenario": {
                "title": "Positive Scenario (Risk Moderation Conditions)",
                "summary": f"Conditions under which {company_name}'s risk profile could stabilize or outlook strengthen:",
                "conditions": pos_conditions[:4],
            },
            "negative_scenario": {
                "title": "Negative Scenario (Downside Risk Escalation)",
                "summary": f"Conditions under which {company_name} could face heightened downside risk:",
                "conditions": neg_conditions[:4],
            },
            "neutral_scenario": {
                "title": "Neutral Scenario (Mixed / Uncertain Trajectory)",
                "summary": f"Conditions under which {company_name}'s risk-reward remains balanced or uncertain:",
                "conditions": neu_conditions[:4],
            },
        }

    # ------------------------------------------------------------------
    # H. Uncertainty and Limitations
    # ------------------------------------------------------------------
    @staticmethod
    def build_uncertainty_and_limitations(
        vol_info: dict[str, Any],
        mdd_info: dict[str, Any],
        completeness_info: dict[str, Any],
        conflict_info: dict[str, Any],
        fundamental_report: dict[str, Any] | None,
        news_report: dict[str, Any] | None,
    ) -> list[dict[str, str]]:
        """Explicitly document historical vs future distinctions and analytical boundaries."""
        items: list[dict[str, str]] = []

        if completeness_info.get("missing_agents") or completeness_info.get("incomplete_items") or completeness_info.get("outdated_items"):
            items.append({
                "area": "Missing, Incomplete, or Outdated Information",
                "detail": completeness_info["summary_note"],
            })
        else:
            items.append({
                "area": "Data Completeness & Freshness",
                "detail": "All 4 analytical pillars were present within freshness limits, though ongoing market developments after retrieval remain unobserved.",
            })

        if conflict_info.get("conflict_count", 0) > 0:
            items.append({
                "area": "Conflicting Agent Findings",
                "detail": f"{conflict_info['conflict_count']} cross-agent tension(s) identified; divergent analytical timeframes increase outcome uncertainty.",
            })
        else:
            items.append({
                "area": "Cross-Agent Agreement",
                "detail": "No direct contradictions appeared across available agents, which does not eliminate market-wide or event risk.",
            })

        ann_v = vol_info.get("annualized_volatility_percent")
        items.append({
            "area": "Historical Volatility Limitations",
            "detail": (
                f"Measured volatility ({ann_v:.2f}% annualized over {vol_info.get('return_observations', 0)} returns) "
                if ann_v is not None
                else "Historical volatility could not be measured reliably. "
            )
            + "Historical standard deviation is strictly backward-looking, treats upside and downside variance symmetrically, and cannot anticipate sudden earnings or macro volatility spikes.",
        })

        mdd_v = mdd_info.get("maximum_drawdown_percent")
        items.append({
            "area": "Maximum Drawdown Limitations",
            "detail": (
                f"Historical drawdown ({mdd_v:.2f}%) reflects only the worst peak-to-trough decline observed within the selected historical date window; "
                if mdd_v is not None
                else "Maximum drawdown is unavailable for the selected window; "
            )
            + "future drawdowns can exceed historical declines.",
        })

        items.append({
            "area": "Future Market Uncertainty",
            "detail": "Interest-rate shifts, geopolitical events, currency swings, and macroeconomic shocks can alter equity valuations abruptly regardless of past stability.",
        })

        news_lim = (
            (news_report.get("meta") or {}).get("analysis_methodology", {}).get("limitation")
            if news_report
            else "News feeds were unavailable for this evaluation."
        )
        fund_fy = (fundamental_report.get("meta") or {}).get("latest_financial_year") if fundamental_report else None
        fund_src = (fundamental_report.get("meta") or {}).get("dataset_source") if fundamental_report else "Unavailable"
        items.append({
            "area": "Financial & News Data Boundaries",
            "detail": f"Fundamental source: {fund_src}{f' (latest period {fund_fy})' if fund_fy else ''}. News limitation: {news_lim}",
        })

        return items

    # ------------------------------------------------------------------
    # 3. Transparent Overall Risk Assessment Scoring
    # ------------------------------------------------------------------
    @staticmethod
    def compute_overall_risk_assessment(
        vol_info: dict[str, Any],
        mdd_info: dict[str, Any],
        financial_risks: dict[str, Any],
        sector_risks: dict[str, Any],
        conflict_info: dict[str, Any],
        completeness_info: dict[str, Any],
        technical_report: dict[str, Any] | None,
    ) -> dict[str, Any]:
        """Assign Low Risk, Moderate Risk, High Risk, or Insufficient Data using explicit weighted pillars."""
        n_days = vol_info.get("trading_days_analyzed", 0)
        avail_agents = completeness_info.get("available_agents") or []

        # Insufficient Data checks: require adequate price history (>= 10 days) AND >= 2 analytical agents
        insufficient_reasons: list[str] = []
        if vol_info.get("status") != "ready" or mdd_info.get("status") != "ready" or n_days < MIN_SESSIONS_FOR_OVERALL_RATING:
            insufficient_reasons.append(
                f"Historical price depth ({n_days} trading days) is below the minimum {MIN_SESSIONS_FOR_OVERALL_RATING} sessions needed for volatility and drawdown risk scoring."
            )
        if len(avail_agents) < 2:
            missing_names = [m["source"] for m in (completeness_info.get("missing_agents") or [])]
            insufficient_reasons.append(
                f"Only {len(avail_agents)} of 3 analytical agents (Fundamental, Technical, News) completed. "
                f"Unavailable: {', '.join(missing_names) or 'Multiple agents'}."
            )

        components: list[dict[str, Any]] = []
        earned_pts = 0.0
        max_pts = 0.0

        # Pillar 1: Historical Volatility (25 pts)
        if vol_info.get("status") == "ready" and vol_info.get("annualized_volatility_percent") is not None:
            v = float(vol_info["annualized_volatility_percent"])
            if v < LOW_VOL_MAX_PCT:
                pts = 5.0
            elif v < MODERATE_VOL_MAX_PCT:
                pts = 15.0
            else:
                pts = 25.0
            earned_pts += pts
            max_pts += 25.0
            components.append({
                "pillar": "Historical Volatility",
                "status": "evaluated",
                "earned_points": pts,
                "max_points": 25.0,
                "rating": vol_info["risk_level"],
                "detail": f"{v:.2f}% annualized ({vol_info['classification']})",
            })
        else:
            components.append({
                "pillar": "Historical Volatility",
                "status": "unavailable",
                "earned_points": 0.0,
                "max_points": 25.0,
                "rating": "Unavailable",
                "detail": vol_info.get("explanation") or "Unavailable",
            })

        # Pillar 2: Maximum Drawdown (25 pts)
        if mdd_info.get("status") == "ready" and mdd_info.get("drawdown_magnitude_percent") is not None:
            mag = float(mdd_info["drawdown_magnitude_percent"])
            if mag < LOW_DRAWDOWN_MAX_PCT:
                pts = 5.0
            elif mag < MODERATE_DRAWDOWN_MAX_PCT:
                pts = 15.0
            else:
                pts = 25.0
            earned_pts += pts
            max_pts += 25.0
            components.append({
                "pillar": "Maximum Drawdown",
                "status": "evaluated",
                "earned_points": pts,
                "max_points": 25.0,
                "rating": mdd_info["risk_level"],
                "detail": f"{mdd_info['maximum_drawdown_percent']:.2f}% peak-to-trough decline",
            })
        else:
            components.append({
                "pillar": "Maximum Drawdown",
                "status": "unavailable",
                "earned_points": 0.0,
                "max_points": 25.0,
                "rating": "Unavailable",
                "detail": mdd_info.get("explanation") or "Unavailable",
            })

        # Pillar 3: Fundamental Financial Risk (25 pts)
        if financial_risks.get("status") == "ready":
            lvl = financial_risks["risk_level"]
            health = financial_risks.get("financial_health_status")
            base = 4.0 if health == "Healthy" else (20.0 if health == "High Risk" else 12.0)
            extra = sum(3.0 if r["severity"] == "High" else 1.5 for r in (financial_risks.get("risks") or []))
            pts = min(25.0, base + extra)
            earned_pts += pts
            max_pts += 25.0
            components.append({
                "pillar": "Financial Risk (Fundamental)",
                "status": "evaluated",
                "earned_points": round(pts, 1),
                "max_points": 25.0,
                "rating": lvl,
                "detail": financial_risks["summary"],
            })
        else:
            components.append({
                "pillar": "Financial Risk (Fundamental)",
                "status": "unavailable",
                "earned_points": 0.0,
                "max_points": 25.0,
                "rating": "Unavailable",
                "detail": "Fundamental Analysis Agent report not available.",
            })

        # Pillar 4: Sector & Business Risk (15 pts)
        if sector_risks.get("status") == "ready":
            ov_s = str(sector_risks.get("news_sentiment_overall") or "Neutral").lower()
            base = 2.0 if "positive" in ov_s else (11.0 if "negative" in ov_s else 6.0)
            extra = sum(2.0 if r["severity"] == "High" else 1.0 for r in (sector_risks.get("risks") or []))
            pts = min(15.0, base + extra)
            earned_pts += pts
            max_pts += 15.0
            components.append({
                "pillar": "Sector & Business Risk (News)",
                "status": "evaluated",
                "earned_points": round(pts, 1),
                "max_points": 15.0,
                "rating": sector_risks["risk_level"],
                "detail": sector_risks["summary"],
            })
        else:
            components.append({
                "pillar": "Sector & Business Risk (News)",
                "status": "unavailable",
                "earned_points": 0.0,
                "max_points": 15.0,
                "rating": "Unavailable",
                "detail": "News & Sentiment Agent report not available.",
            })

        # Pillar 5: Cross-Agent Conflict & Technical Warning Penalty (10 pts)
        has_tech = bool(technical_report and not technical_report.get("error"))
        if has_tech or conflict_info.get("conflict_count", 0) > 0:
            c_cnt = conflict_info.get("conflict_count", 0)
            t_sig = (technical_report or {}).get("technical_signals") or {}
            t_pen = 0.0
            if t_sig.get("overall_trend") == "Downward Trend":
                t_pen += 2.0
            if t_sig.get("rsi_condition") in {"Overbought", "Oversold"}:
                t_pen += 2.0
            pts = min(10.0, (c_cnt * 4.0) + t_pen)
            earned_pts += pts
            max_pts += 10.0
            components.append({
                "pillar": "Cross-Agent Alignment & Technical Conditions",
                "status": "evaluated",
                "earned_points": round(pts, 1),
                "max_points": 10.0,
                "rating": "Elevated" if pts >= 6.0 else ("Moderate" if pts >= 3.0 else "Low"),
                "detail": f"{c_cnt} cross-agent conflict(s); Technical trend: {t_sig.get('overall_trend', 'N/A')} (RSI: {t_sig.get('rsi_condition', 'N/A')}).",
            })
        else:
            components.append({
                "pillar": "Cross-Agent Alignment & Technical Conditions",
                "status": "unavailable",
                "earned_points": 0.0,
                "max_points": 10.0,
                "rating": "Unavailable",
                "detail": "Technical Analysis and cross-agent comparison incomplete.",
            })

        normalized_score = round((earned_pts / max_pts) * 100.0, 1) if max_pts > 0 else None

        if insufficient_reasons:
            category = "Insufficient Data"
            reasons = insufficient_reasons + [
                "Completed individual metrics (where shown) are displayed transparently without fabricating missing agent assessments."
            ]
        else:
            assert normalized_score is not None
            if normalized_score < 35.0:
                category = "Low Risk"
            elif normalized_score < 65.0:
                category = "Moderate Risk"
            else:
                category = "High Risk"

            reasons = [
                f"Composite normalized risk score is {normalized_score:.1f}/100 across {len([c for c in components if c['status'] == 'evaluated'])} evaluated pillars (rubric: <35 Low Risk, 35–64.9 Moderate Risk, >=65 High Risk)."
            ]
            for c in components:
                if c["status"] == "evaluated":
                    reasons.append(f"{c['pillar']} ({c['rating']}, {c['earned_points']}/{c['max_points']} pts): {c['detail']}")
            if completeness_info.get("missing_agents"):
                reasons.append(
                    f"Partial Coverage Note: {len(completeness_info['missing_agents'])} agent pillar(s) unavailable and excluded from denominator rather than assumed favorable or adverse."
                )

        return {
            "category": category,
            "normalized_risk_score": normalized_score,
            "data_completeness_percent": completeness_info["completeness_score_percent"],
            "scoring_rubric": "Normalized 0–100 across available pillars: Low Risk (< 35), Moderate Risk (35–64.9), High Risk (>= 65), or Insufficient Data (< 10 trading days or < 2 analytical agents).",
            "reasons": reasons,
            "components": components,
        }

    # ------------------------------------------------------------------
    # Master Pipeline
    # ------------------------------------------------------------------
    def analyze_stock(
        self,
        ticker: str,
        market: str = "NASDAQ",
        period: str = "1 Year",
        fundamental_report: dict[str, Any] | None = None,
        fundamental_meta: dict[str, Any] | None = None,
        technical_report: dict[str, Any] | None = None,
        technical_meta: dict[str, Any] | None = None,
        news_report: dict[str, Any] | None = None,
        news_meta: dict[str, Any] | None = None,
        price_payload: dict[str, Any] | None = None,
        research_task_id: str | None = None,
        reference_now: datetime | None = None,
    ) -> dict[str, Any]:
        """Run end-to-end Risk Analysis reusing Module 2–5 market data and persisted agent outputs."""
        clean_ticker = ticker.strip().upper()
        if not clean_ticker:
            raise ValueError("Ticker symbol cannot be empty.")

        req_period = period if period in SUPPORTED_PERIODS else "1 Year"
        market_upper = (market or "NASDAQ").strip().upper()
        now_utc = reference_now or datetime.now(timezone.utc)

        # 1. Retrieve market price history (Module 2/4) unless supplied directly by caller/test
        market_data_info: dict[str, Any] = {
            "provider_symbol": None,
            "currency": None,
            "exchange": market_upper,
            "latest_trading_date": None,
            "retrieval_timestamp": now_utc.isoformat(),
            "provider_note": None,
            "error": None,
        }
        frame: pd.DataFrame | None = None
        company_name = clean_ticker

        if price_payload is not None:
            frame = price_payload.get("frame")
            company_name = price_payload.get("company_name") or clean_ticker
            market_data_info.update({
                "provider_symbol": price_payload.get("provider_symbol"),
                "currency": price_payload.get("currency"),
                "exchange": price_payload.get("exchange") or market_upper,
                "latest_trading_date": price_payload.get("latest_trading_date"),
                "provider_note": price_payload.get("provider_note"),
                "error": price_payload.get("error"),
            })
        else:
            try:
                tech_svc = get_technical_service()
                raw = tech_svc.fetch_historical_data(ticker=clean_ticker, market=market_upper, period=req_period)
                raw_frame: pd.DataFrame = raw["frame"]
                company_name = raw.get("company_name") or clean_ticker
                latest_dt: pd.Timestamp = raw_frame["_dt"].iloc[-1]

                # Slice frame strictly to requested display window (1 Month .. Max)
                cfg = SUPPORTED_PERIODS[req_period]
                if cfg.get("all"):
                    start_dt = raw_frame["_dt"].iloc[0]
                elif "months" in cfg:
                    start_dt = latest_dt - pd.DateOffset(months=cfg["months"])
                else:
                    start_dt = latest_dt - pd.DateOffset(years=cfg["years"])
                sliced = raw_frame[raw_frame["_dt"] >= start_dt].copy()
                if len(sliced) < 2 and len(raw_frame) >= 2:
                    sliced = raw_frame.copy()
                frame = sliced.reset_index(drop=True)

                provider_note = None
                if market_upper == "BSE":
                    provider_note = (
                        f"Yahoo Finance provides limited daily historical depth on BSE ({raw['provider_symbol']}). "
                        f"Only genuine retrieved sessions ({len(frame)} in selected window) are analyzed."
                    )

                market_data_info.update({
                    "provider_symbol": raw.get("provider_symbol"),
                    "currency": raw.get("currency"),
                    "exchange": raw.get("exchange") or market_upper,
                    "latest_trading_date": str(frame["_date_str"].iloc[-1]) if not frame.empty else None,
                    "retrieval_timestamp": raw["retrieval_timestamp"].isoformat() if hasattr(raw.get("retrieval_timestamp"), "isoformat") else now_utc.isoformat(),
                    "provider_note": provider_note,
                })
            except Exception as exc:
                market_data_info["error"] = str(exc)

        # Fallback company name from any available agent report
        if company_name == clean_ticker:
            company_name = (
                (fundamental_report or {}).get("company_overview", {}).get("company_name")
                or (technical_report or {}).get("meta", {}).get("company_name")
                or (news_report or {}).get("meta", {}).get("company_name")
                or clean_ticker
            )

        currency = (
            market_data_info.get("currency")
            or (technical_report or {}).get("meta", {}).get("currency")
            or (fundamental_report or {}).get("meta", {}).get("reporting_currency")
        )

        # 2. Historical Volatility & Maximum Drawdown
        vol_info = self.calculate_historical_volatility(frame, currency=currency)
        mdd_info = self.calculate_maximum_drawdown(frame, currency=currency)

        # 3. Financial Risks (Module 3) & Sector/Business Risks (Module 5)
        financial_risks = self.extract_financial_risks(fundamental_report)
        sector_risks = self.extract_sector_and_business_risks(
            news_report=news_report,
            fundamental_report=fundamental_report,
            company_meta={"sector": (news_report or {}).get("meta", {}).get("sector")},
        )

        # 4. Cross-Agent Conflicting Findings
        conflict_info = self.detect_cross_agent_conflicts(
            fundamental_report=fundamental_report,
            technical_report=technical_report,
            news_report=news_report,
            financial_risks=financial_risks,
            sector_risks=sector_risks,
        )

        # 5. Missing or Outdated Information Detection
        completeness_info = self.assess_data_completeness_and_freshness(
            market_data_info=market_data_info,
            vol_info=vol_info,
            mdd_info=mdd_info,
            fundamental_report=fundamental_report,
            fundamental_meta=fundamental_meta,
            technical_report=technical_report,
            technical_meta=technical_meta,
            news_report=news_report,
            news_meta=news_meta,
            reference_now=now_utc,
        )

        # 6. Alternative Scenarios & Uncertainty/Limitations
        scenarios = self.generate_alternative_scenarios(
            company_name=company_name,
            vol_info=vol_info,
            mdd_info=mdd_info,
            financial_risks=financial_risks,
            sector_risks=sector_risks,
            conflict_info=conflict_info,
            technical_report=technical_report,
            completeness_info=completeness_info,
        )
        limitations = self.build_uncertainty_and_limitations(
            vol_info=vol_info,
            mdd_info=mdd_info,
            completeness_info=completeness_info,
            conflict_info=conflict_info,
            fundamental_report=fundamental_report,
            news_report=news_report,
        )

        # 7. Overall Risk Assessment
        overall_assessment = self.compute_overall_risk_assessment(
            vol_info=vol_info,
            mdd_info=mdd_info,
            financial_risks=financial_risks,
            sector_risks=sector_risks,
            conflict_info=conflict_info,
            completeness_info=completeness_info,
            technical_report=technical_report,
        )

        def _ts_str(val: Any) -> str | None:
            if val is None:
                return None
            if hasattr(val, "isoformat"):
                return val.isoformat()
            return str(val)

        return {
            "meta": {
                "agent": "Risk Analysis Agent (Module 6)",
                "ticker": clean_ticker,
                "company_name": company_name,
                "market": market_upper,
                "exchange": market_data_info.get("exchange") or market_upper,
                "provider_symbol": market_data_info.get("provider_symbol"),
                "currency": currency,
                "analysis_period": req_period,
                "latest_trading_date": market_data_info.get("latest_trading_date"),
                "research_task_id": research_task_id,
                "generated_at": now_utc.isoformat(),
                "source_timestamps": {
                    "market_data": _ts_str(market_data_info.get("retrieval_timestamp")),
                    "fundamental": _ts_str((fundamental_meta or {}).get("completed_at") or ((fundamental_report or {}).get("meta") or {}).get("generated_at")),
                    "technical": _ts_str((technical_meta or {}).get("completed_at") or ((technical_report or {}).get("meta") or {}).get("retrieval_timestamp")),
                    "news": _ts_str((news_meta or {}).get("completed_at") or ((news_report or {}).get("meta") or {}).get("retrieved_at")),
                },
            },
            "overall_risk_assessment": overall_assessment,
            "historical_volatility": vol_info,
            "maximum_drawdown": mdd_info,
            "financial_risks": financial_risks,
            "sector_and_business_risks": sector_risks,
            "conflicting_findings": conflict_info,
            "missing_or_outdated_info": completeness_info,
            "alternative_scenarios": scenarios,
            "uncertainty_and_limitations": limitations,
            "disclaimer": (
                "Risk analysis is computed from historical market prices and available Fundamental, Technical, and News agent outputs. "
                "Historical volatility, drawdown, and risk scores do not predict or guarantee future market performance and are not investment advice."
            ),
        }


_risk_service_instance: RiskAnalysisService | None = None


def get_risk_service() -> RiskAnalysisService:
    global _risk_service_instance
    if _risk_service_instance is None:
        _risk_service_instance = RiskAnalysisService()
    return _risk_service_instance
