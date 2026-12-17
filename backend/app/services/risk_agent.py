from concurrent.futures import ThreadPoolExecutor
import math
import time
from typing import Any
import numpy as np
import pandas as pd

from app.services.fundamental_agent import (
    _RESULT_CACHE as _FUND_CACHE,
    _find_metric,
    _load_csv_company,
    _pct_change,
)
from app.services.market_data import _get_profile_and_financials
from app.services.market_data import (
    PERIOD_MAP,
    _resolve_symbol_with_fallback,
    utc_iso_now,
    validate_and_clean_ohlcv,
)
from app.services.sentiment_agent import _SENTIMENT_CACHE, run_sentiment_analysis

_RISK_CACHE: dict[str, tuple[float, dict[str, Any]]] = {}
_CACHE_TTL_SEC = 600

SECTOR_RISK_MAP = {
    "technology": "Exposure to global enterprise IT spending cycles, currency exchange fluctuations, and rapid AI/cloud disruption.",
    "financial": "Sensitivity to interest rate cycles, net interest margin compression, credit defaults, and regulatory capital rules.",
    "energy": "Exposure to crude oil/commodity price swings, refining margin volatility, and capital-intensive energy transition.",
    "consumer": "Sensitivity to inflation, discretionary demand slowdowns, and raw-material input cost pressures.",
    "healthcare": "Exposure to patent expirations, regulatory approvals (FDA/CDSCO), and pricing/reimbursement pressures.",
    "communication": "High spectrum/infrastructure capex requirements, intense tariff competition, and regulatory oversight.",
    "industrials": "Cyclicality tied to macroeconomic growth, supply-chain bottlenecks, and project execution delays.",
}


def _safe_float(val: Any, digits: int = 2) -> float | None:
    if val is None:
        return None
    try:
        f = float(val)
        if math.isnan(f) or math.isinf(f):
            return None
        return round(f, digits)
    except Exception:
        return None


def _get_sector_risk_note(sector_or_cat: str) -> str:
    low = (sector_or_cat or "").lower()
    for key, note in SECTOR_RISK_MAP.items():
        if key in low:
            return note
    return "Subject to macroeconomic cycles, competitive margin pressure, and sector-specific regulatory changes."


def run_risk_analysis(
    ticker: str,
    market: str = "NSE",
    analysis_period: str = "1Y",
) -> dict[str, Any]:
    """Risk Analysis Agent: Volatility, Max Drawdown, Financial/Sector Risks, Cross-Agent Conflicts, Data Gaps, Alternative Scenarios, and Uncertainty/Limitations."""
    clean_ticker = ticker.strip().upper()
    mkt = (market or "NSE").upper()
    period_key = (analysis_period or "1Y").upper()
    cache_key = f"{clean_ticker}:{mkt}:{period_key}"

    now = time.time()
    if cache_key in _RISK_CACHE:
        ts, cached = _RISK_CACHE[cache_key]
        if now - ts < _CACHE_TTL_SEC:
            return cached

    yf_period = PERIOD_MAP.get(period_key, "1y")
    yf_symbol, raw_hist, meta = _resolve_symbol_with_fallback(clean_ticker, mkt, yf_period)
    if raw_hist is None or raw_hist.empty:
        raise ValueError(f"No historical price data found for {yf_symbol} ({yf_period}) to compute risk metrics.")

    df, data_quality = validate_and_clean_ohlcv(raw_hist)
    if df.empty or len(df) < 5:
        raise ValueError(f"Insufficient OHLCV history for {yf_symbol} to evaluate risk.")

    company_name = meta.get("longName") or meta.get("shortName") or yf_symbol
    currency = meta.get("currency") or ("INR" if yf_symbol.endswith((".NS", ".BO")) else "USD")

    # Compute Technical signals directly from already-fetched OHLCV df (instant, zero duplicate network call)
    close_s = df["Close"].astype(float)
    sma20_v = float(close_s.rolling(20, min_periods=1).mean().iloc[-1])
    sma50_v = float(close_s.rolling(50, min_periods=1).mean().iloc[-1])
    ema12_v = float(close_s.ewm(span=12, adjust=False).mean().iloc[-1])
    ema26_v = float(close_s.ewm(span=26, adjust=False).mean().iloc[-1])
    macd_s = close_s.ewm(span=12, adjust=False).mean() - close_s.ewm(span=26, adjust=False).mean()
    macd_v = float(macd_s.iloc[-1])
    macd_sig_v = float(macd_s.ewm(span=9, adjust=False).mean().iloc[-1])
    delta_s = close_s.diff()
    g_s = float(delta_s.clip(lower=0.0).ewm(alpha=1.0 / 14.0, min_periods=1, adjust=False).mean().iloc[-1])
    l_s = float((-delta_s.clip(upper=0.0)).ewm(alpha=1.0 / 14.0, min_periods=1, adjust=False).mean().iloc[-1])
    rsi_fast = round(100.0 - (100.0 / (1.0 + (g_s / l_s))) if l_s > 0 else 50.0, 2)
    last_c = float(close_s.iloc[-1])
    bull_pts = (1 if (last_c > sma20_v > sma50_v) else 0) + (1 if ema12_v > ema26_v else 0) + (1 if macd_v > macd_sig_v else 0) + (1 if rsi_fast > 55 else 0)
    bear_pts = (1 if (last_c < sma20_v < sma50_v) else 0) + (1 if ema12_v < ema26_v else 0) + (1 if macd_v < macd_sig_v else 0) + (1 if rsi_fast < 45 else 0)
    fast_trend = "Upward Trend" if (bull_pts >= 3 and bear_pts == 0) else ("Downward Trend" if (bear_pts >= 3 and bull_pts == 0) else "Mixed Signals")
    tech_res: dict[str, Any] = {
        "overall_trend": fast_trend,
        "momentum_indicators": {"rsi_14": rsi_fast},
    }

    # Fast Fundamental snapshot (reuses cache or lightweight single-stock lookup; never spawns TensorFlow in a thread)
    fund_res: dict[str, Any] = {}
    f_cache_key = f"{clean_ticker}:{mkt}"
    if f_cache_key in _FUND_CACHE:
        fund_res = _FUND_CACHE[f_cache_key][1]
    else:
        try:
            csv_df, _, csv_issues = _load_csv_company(clean_ticker)
            if csv_df is not None and not csv_df.empty:
                latest_r = csv_df.iloc[-1]
                prev_r = csv_df.iloc[-2] if len(csv_df) > 1 else None
                rev_l = float(latest_r["Revenue"])
                rev_p = float(prev_r["Revenue"]) if prev_r is not None else None
                ni_l = float(latest_r["Net Income"])
                ni_p = float(prev_r["Net Income"]) if prev_r is not None else None
                de_r = round(float(latest_r["Debt/Equity Ratio"]), 2)
                cr_r = round(float(latest_r["Current Ratio"]), 2)
                stab = "Strong" if (cr_r >= 1.2 and 0 <= de_r <= 1.5) else ("Moderate" if (cr_r >= 0.9 and 0 <= de_r <= 2.5) else "Elevated Leverage")
                fund_res = {
                    "condition_rating": stab,
                    "revenue_and_earnings": {
                        "revenue_yoy_growth_pct": _pct_change(rev_l, rev_p),
                        "net_income_yoy_growth_pct": _pct_change(ni_l, ni_p),
                    },
                    "profitability": {"net_profit_margin_pct": round(float(latest_r["Net Profit Margin"]), 2)},
                    "debt_and_stability": {"debt_to_equity_ratio": de_r, "current_ratio": cr_r, "stability_rating": stab},
                    "valuation_ratios": {"pe_ratio": None},
                    "data_quality_issues": csv_issues,
                    "data_source": "Financial Statements.csv",
                    "retrieved_at": str(int(latest_r["Year"])),
                }
            else:
                p_info, p_stmts = _get_profile_and_financials(yf_symbol)
                inc = p_stmts.get("income_statement") or []
                bal = p_stmts.get("balance_sheet") or []
                rev_l, rev_p, _ = _find_metric(inc, ["Total Revenue", "TotalRevenue", "Operating Revenue", "Revenue"])
                ni_l, ni_p, _ = _find_metric(inc, ["Net Income", "NetIncome", "Net Income Common Stockholders"])
                eq_l, _, _ = _find_metric(bal, ["Stockholders Equity", "StockholdersEquity", "Total Equity", "Common Stock Equity"])
                debt_l, _, _ = _find_metric(bal, ["Total Debt", "TotalDebt", "Long Term Debt"])
                ca_l, _, _ = _find_metric(bal, ["Current Assets", "CurrentAssets"])
                cl_l, _, _ = _find_metric(bal, ["Current Liabilities", "CurrentLiabilities"])
                de_r = round(debt_l / eq_l, 2) if (debt_l is not None and eq_l and eq_l > 0) else (
                    round(float(p_info["debtToEquity"]) / 100.0, 2) if p_info.get("debtToEquity") is not None else None
                )
                cr_r = round(ca_l / cl_l, 2) if (ca_l is not None and cl_l and cl_l > 0) else (
                    round(float(p_info["currentRatio"]), 2) if p_info.get("currentRatio") is not None else None
                )
                stab = "Strong" if (cr_r is not None and de_r is not None and cr_r >= 1.2 and de_r <= 1.5) else (
                    "Moderate" if (cr_r is not None and de_r is not None and cr_r >= 0.9 and de_r <= 2.5) else (
                        "Elevated Leverage" if (cr_r is not None and de_r is not None) else "Moderate"
                    )
                )
                pe_r = round(float(p_info["trailingPE"]), 2) if p_info.get("trailingPE") else None
                fund_res = {
                    "condition_rating": stab,
                    "revenue_and_earnings": {
                        "revenue_yoy_growth_pct": _pct_change(rev_l, rev_p),
                        "net_income_yoy_growth_pct": _pct_change(ni_l, ni_p),
                    },
                    "profitability": {"net_profit_margin_pct": round((ni_l / rev_l) * 100.0, 2) if (ni_l is not None and rev_l) else None},
                    "debt_and_stability": {"debt_to_equity_ratio": de_r, "current_ratio": cr_r, "stability_rating": stab},
                    "valuation_ratios": {"pe_ratio": pe_r},
                    "data_quality_issues": [],
                    "data_source": "Yahoo Finance",
                }
        except Exception:
            fund_res = {}

    # Fast Sentiment snapshot (reuses cache or runs directly on main thread)
    sent_res: dict[str, Any] = {}
    if f_cache_key in _SENTIMENT_CACHE:
        sent_res = _SENTIMENT_CACHE[f_cache_key][1]
    else:
        try:
            sent_res = run_sentiment_analysis(clean_ticker, mkt)
        except Exception:
            sent_res = {}

    if fund_res.get("company_name") and "(" not in str(fund_res.get("company_name")):
        company_name = fund_res["company_name"]

    # 1. Historical Volatility Analysis
    close = df["Close"].astype(float)
    returns = close.pct_change().dropna()
    daily_vol = _safe_float(returns.std() * 100.0, 2) or 0.0
    annual_vol = _safe_float(returns.std() * np.sqrt(252) * 100.0, 2) or 0.0
    downside_rets = returns[returns < 0]
    downside_vol = _safe_float(downside_rets.std() * np.sqrt(252) * 100.0, 2) if not downside_rets.empty else 0.0
    var_95 = _safe_float(np.percentile(returns, 5) * 100.0, 2) if not returns.empty else 0.0

    if annual_vol >= 35:
        vol_regime = "High Volatility"
    elif annual_vol >= 20:
        vol_regime = "Moderate Volatility"
    else:
        vol_regime = "Low Volatility"

    # 2. Maximum Drawdown Calculation
    cum_max = close.cummax()
    drawdown_series = ((close - cum_max) / cum_max) * 100.0
    max_dd_pct = _safe_float(drawdown_series.min(), 2) or 0.0
    current_dd_pct = _safe_float(drawdown_series.iloc[-1], 2) or 0.0

    trough_idx = drawdown_series.idxmin()
    trough_date = trough_idx.strftime("%Y-%m-%d") if hasattr(trough_idx, "strftime") else str(trough_idx)[:10]
    trough_price = _safe_float(close.loc[trough_idx], 2)

    pre_trough = close.loc[:trough_idx]
    peak_idx = pre_trough.idxmax() if not pre_trough.empty else trough_idx
    peak_date = peak_idx.strftime("%Y-%m-%d") if hasattr(peak_idx, "strftime") else str(peak_idx)[:10]
    peak_price = _safe_float(close.loc[peak_idx], 2)

    # 3. Identification of Financial and Sector-Related Risks
    financial_sector_risks: list[dict[str, str]] = []
    rev_yoy = (fund_res.get("revenue_and_earnings") or {}).get("revenue_yoy_growth_pct")
    ni_yoy = (fund_res.get("revenue_and_earnings") or {}).get("net_income_yoy_growth_pct")
    net_margin = (fund_res.get("profitability") or {}).get("net_profit_margin_pct")
    de_ratio = (fund_res.get("debt_and_stability") or {}).get("debt_to_equity_ratio")
    curr_ratio = (fund_res.get("debt_and_stability") or {}).get("current_ratio")
    stability_rating = (fund_res.get("debt_and_stability") or {}).get("stability_rating")
    pe_ratio = (fund_res.get("valuation_ratios") or {}).get("pe_ratio")

    if ni_yoy is not None and ni_yoy < 0:
        financial_sector_risks.append({
            "category": "Earnings Contraction Risk",
            "severity": "High" if ni_yoy < -15 else "Moderate",
            "detail": f"Net income declined {ni_yoy:.2f}% YoY, indicating profitability pressure.",
        })
    if rev_yoy is not None and rev_yoy < 0:
        financial_sector_risks.append({
            "category": "Revenue Slowdown Risk",
            "severity": "Moderate",
            "detail": f"Revenue contracted {rev_yoy:.2f}% YoY in the latest reported period.",
        })
    if de_ratio is not None and de_ratio > 1.5:
        financial_sector_risks.append({
            "category": "Financial Leverage Risk",
            "severity": "High" if de_ratio > 2.5 else "Moderate",
            "detail": f"Debt-to-Equity ratio is elevated at {de_ratio:.2f} ({stability_rating or 'Elevated Leverage'}).",
        })
    if curr_ratio is not None and curr_ratio < 1.0:
        financial_sector_risks.append({
            "category": "Short-Term Liquidity Risk",
            "severity": "High",
            "detail": f"Current Ratio is {curr_ratio:.2f} (< 1.0), suggesting tight short-term working-capital coverage.",
        })
    if pe_ratio is not None and pe_ratio > 40:
        financial_sector_risks.append({
            "category": "Valuation Multiple Risk",
            "severity": "Moderate",
            "detail": f"Price-to-Earnings (P/E) is elevated at {pe_ratio:.2f}, leaving less margin of safety if growth slows.",
        })
    if annual_vol >= 30 or abs(max_dd_pct) >= 25:
        financial_sector_risks.append({
            "category": "Market & Drawdown Volatility Risk",
            "severity": "High" if abs(max_dd_pct) >= 30 else "Moderate",
            "detail": f"Annualized volatility is {annual_vol:.2f}% with a maximum historical drawdown of {max_dd_pct:.2f}%.",
        })

    # Sector-specific risk
    sector_label = meta.get("sector") or (fund_res.get("peer_comparison") or [{}])[0].get("category") or mkt
    financial_sector_risks.append({
        "category": f"Sector Risk ({sector_label})",
        "severity": "Moderate",
        "detail": _get_sector_risk_note(str(sector_label)),
    })

    # 4. Detection of Conflicting Findings Across Agents
    conflicts: list[dict[str, str]] = []
    tech_trend = tech_res.get("overall_trend") or "Unknown"
    fund_cond = fund_res.get("condition_rating") or "Unknown"
    sent_tone = sent_res.get("overall_sentiment") or "Unknown"
    rsi_val = (tech_res.get("momentum_indicators") or {}).get("rsi_14")

    if tech_trend == "Upward Trend" and (
        (ni_yoy is not None and ni_yoy < 0)
        or (rev_yoy is not None and rev_yoy < 0)
        or stability_rating == "Elevated Leverage"
    ):
        conflicts.append({
            "agents": "Technical vs. Fundamental Agent",
            "severity": "High",
            "detail": (
                f"Technical indicators show an Upward Trend, but Fundamental analysis flags "
                f"{f'declining net income ({ni_yoy:.2f}% YoY)' if (ni_yoy is not None and ni_yoy < 0) else f'declining revenue ({rev_yoy:.2f}% YoY)' if (rev_yoy is not None and rev_yoy < 0) else 'elevated balance-sheet leverage'}."
            ),
        })

    if tech_trend == "Downward Trend" and fund_cond == "Strong":
        conflicts.append({
            "agents": "Technical vs. Fundamental Agent",
            "severity": "Moderate",
            "detail": "Fundamental condition is rated Strong, yet Technical price action currently reflects a Downward Trend.",
        })

    if tech_trend == "Upward Trend" and sent_tone == "Negative":
        conflicts.append({
            "agents": "Technical vs. News & Sentiment Agent",
            "severity": "Moderate",
            "detail": "Technical price momentum is Upward, while recent financial news sentiment leans Negative.",
        })
    elif tech_trend == "Downward Trend" and sent_tone == "Positive":
        conflicts.append({
            "agents": "Technical vs. News & Sentiment Agent",
            "severity": "Moderate",
            "detail": "Recent news sentiment is Positive, but Technical indicators still reflect a Downward Trend.",
        })

    if (sent_res.get("conflicting_and_uncertain") or {}).get("has_conflict"):
        conflicts.append({
            "agents": "News & Sentiment Internal Coverage",
            "severity": "Moderate",
            "detail": sent_res["conflicting_and_uncertain"].get("conflict_summary", "Conflicting positive and negative headlines detected."),
        })

    if rsi_val is not None and rsi_val >= 70 and tech_trend == "Upward Trend":
        conflicts.append({
            "agents": "Momentum vs. Mean-Reversion Risk",
            "severity": "Moderate",
            "detail": f"Trend is Upward, but RSI-14 is {rsi_val:.2f} (Overbought >= 70), raising short-term pullback risk.",
        })

    if not conflicts:
        conflicts.append({
            "agents": "Cross-Agent Alignment",
            "severity": "Low",
            "detail": f"No major contradictions detected across Fundamental ({fund_cond}), Technical ({tech_trend}), and Sentiment ({sent_tone}) agents.",
        })

    # 5. Identification of Missing or Outdated Information
    missing_outdated: list[str] = []
    for issue in fund_res.get("data_quality_issues") or []:
        if "No missing" not in issue and "retrieved cleanly" not in issue:
            missing_outdated.append(f"[Fundamental] {issue}")

    if fund_res.get("data_source") == "Financial Statements.csv":
        missing_outdated.append(
            f"[Fundamental] Using historical CSV snapshot ending in {fund_res.get('retrieved_at', '2023')}; live quarterly filings may be more recent."
        )

    if data_quality.get("missing_values_filled", 0) > 0 or data_quality.get("inconsistent_rows_repaired", 0) > 0:
        missing_outdated.append(
            f"[Market OHLCV] Repaired {data_quality.get('missing_values_filled', 0)} missing values and {data_quality.get('inconsistent_rows_repaired', 0)} inconsistent OHLCV rows."
        )

    uncertain_news = (sent_res.get("conflicting_and_uncertain") or {}).get("uncertain_reports") or []
    if uncertain_news:
        missing_outdated.append(
            f"[News & Sentiment] {len(uncertain_news)} recent article(s) contain unconfirmed or speculative phrasing."
        )
    if not (sent_res.get("recent_news") or []):
        missing_outdated.append("[News & Sentiment] Limited or no recent headlines retrieved for this ticker.")

    if not missing_outdated:
        missing_outdated.append("No critical missing or outdated records flagged across retrieved datasets.")

    # 6. Analysis of Alternative Scenarios
    latest_price = _safe_float(close.iloc[-1], 2) or 0.0
    scenarios = [
        {
            "scenario": "Bull / Favorable Case",
            "condition": "Earnings growth accelerates, positive news catalysts hold, and price stays above SMA-20/SMA-50.",
            "risk_impact": f"Volatility compresses toward historical lower band; upside participation if resistance breaks with controlled drawdown (< {round(abs(max_dd_pct) * 0.5, 1)}%).",
        },
        {
            "scenario": "Base / Neutral Case",
            "condition": "Mixed technical/fundamental signals persist with range-bound trading near recent support/resistance.",
            "risk_impact": f"Price fluctuations broadly align with annualized volatility of ~{annual_vol:.2f}% and moderate pullbacks.",
        },
        {
            "scenario": "Bear / Stress Case",
            "condition": "Earnings contraction, macro/sector headwinds, or negative regulatory/news shocks materialize.",
            "risk_impact": f"Historical stress benchmark suggests drawdowns can reach {max_dd_pct:.2f}% or worse, with daily 95% VaR near {var_95:.2f}%.",
        },
    ]

    # 7. Explanation of Uncertainty and Limitations
    limitations = [
        "Historical volatility and maximum drawdown measure past price fluctuations and do not guarantee future downside bounds.",
        "Cross-agent discrepancies (e.g., positive technical trend vs. declining profitability) highlight mixed evidence rather than a deterministic buy/sell signal.",
        "Missing balance-sheet items on third-party feeds or historical CSV cutoffs can limit ratio precision (such as P/B, ROE, or Debt-to-Equity).",
        "News sentiment reflects headline tone from permitted public feeds and may lag real-time corporate filings or intraday developments.",
    ]

    # Overall Risk Level
    high_risk_count = sum(1 for r in financial_sector_risks if r["severity"] == "High") + sum(1 for c in conflicts if c["severity"] == "High")
    if annual_vol >= 35 or abs(max_dd_pct) >= 30 or high_risk_count >= 2:
        overall_risk = "High Risk"
    elif annual_vol >= 20 or abs(max_dd_pct) >= 15 or high_risk_count == 1:
        overall_risk = "Moderate Risk"
    else:
        overall_risk = "Low to Moderate Risk"

    dd_tail = drawdown_series.tail(180)
    dd_dates = [idx.strftime("%Y-%m-%d") if hasattr(idx, "strftime") else str(idx)[:10] for idx in dd_tail.index]
    dd_vals = [_safe_float(v, 2) for v in dd_tail.tolist()]

    # Historical rolling volatility (left half) + Predicted High / Medium / Low volatility (right half)
    roll_vol = (returns.rolling(20, min_periods=5).std() * np.sqrt(252) * 100.0).dropna().tail(30)
    vol_hist_dates = [idx.strftime("%Y-%m-%d") if hasattr(idx, "strftime") else str(idx)[:10] for idx in roll_vol.index]
    vol_hist_vals = [_safe_float(v, 2) for v in roll_vol.tolist()]
    n_pred = max(15, len(vol_hist_dates))
    last_vol_dt = pd.Timestamp(roll_vol.index[-1]).tz_localize(None) if not roll_vol.empty else pd.Timestamp.utcnow().tz_localize(None)
    last_vol_val = float(vol_hist_vals[-1]) if vol_hist_vals else annual_vol
    pred_vol_high = round(max(annual_vol * 1.25, downside_vol or annual_vol), 2)
    pred_vol_med = round(annual_vol, 2)
    pred_vol_low = round(annual_vol * 0.75, 2)
    future_vol_idx = pd.bdate_range(start=last_vol_dt + pd.Timedelta(days=1), periods=n_pred)
    vol_pred_dates = ([vol_hist_dates[-1]] if vol_hist_dates else [last_vol_dt.strftime("%Y-%m-%d")]) + [
        d.strftime("%Y-%m-%d") for d in future_vol_idx
    ]
    vol_pred_high = [last_vol_val] + [
        round(last_vol_val + (pred_vol_high - last_vol_val) * (i / float(n_pred)), 2) for i in range(1, n_pred + 1)
    ]
    vol_pred_med = [last_vol_val] + [
        round(last_vol_val + (pred_vol_med - last_vol_val) * (i / float(n_pred)), 2) for i in range(1, n_pred + 1)
    ]
    vol_pred_low = [last_vol_val] + [
        round(last_vol_val + (pred_vol_low - last_vol_val) * (i / float(n_pred)), 2) for i in range(1, n_pred + 1)
    ]

    summary_text = (
        f"Risk Analysis for {company_name} ({yf_symbol}) indicates an overall {overall_risk} profile over the {period_key} window. "
        f"Annualized historical volatility is {annual_vol:.2f}% ({vol_regime}) with a maximum drawdown of {max_dd_pct:.2f}% "
        f"(peak {peak_price} {currency} on {peak_date} to trough {trough_price} {currency} on {trough_date}). "
        f"Identified {len(financial_sector_risks)} financial/sector risk factor(s), {len(conflicts)} cross-agent alignment/conflict check(s), "
        f"and {len(missing_outdated)} data completeness/recency note(s)."
    )

    result = {
        "agent": "Risk Analysis Agent",
        "ticker": clean_ticker,
        "yf_symbol": yf_symbol,
        "company_name": company_name,
        "currency": currency,
        "analysis_period": period_key,
        "overall_risk_rating": overall_risk,
        "volatility_analysis": {
            "daily_volatility_pct": daily_vol,
            "annualized_volatility_pct": annual_vol,
            "downside_volatility_pct": downside_vol,
            "daily_var_95_pct": var_95,
            "volatility_regime": vol_regime,
            "predicted_high_volatility_pct": pred_vol_high,
            "predicted_medium_volatility_pct": pred_vol_med,
            "predicted_low_volatility_pct": pred_vol_low,
            "volatility_chart": {
                "hist_dates": vol_hist_dates,
                "hist_vol": vol_hist_vals,
                "split_date": vol_hist_dates[-1] if vol_hist_dates else "",
                "pred_dates": vol_pred_dates,
                "pred_high": vol_pred_high,
                "pred_medium": vol_pred_med,
                "pred_low": vol_pred_low,
            },
        },
        "drawdown_analysis": {
            "max_drawdown_pct": max_dd_pct,
            "current_drawdown_pct": current_dd_pct,
            "peak_date": peak_date,
            "peak_price": peak_price,
            "trough_date": trough_date,
            "trough_price": trough_price,
            "latest_price": latest_price,
        },
        "drawdown_chart": {
            "dates": dd_dates,
            "drawdown_pct": dd_vals,
        },
        "financial_and_sector_risks": financial_sector_risks,
        "conflicting_findings": conflicts,
        "missing_or_outdated_info": missing_outdated,
        "alternative_scenarios": scenarios,
        "uncertainty_and_limitations": limitations,
        "summary_text": summary_text,
        "data_source": "Combined Fundamental, Technical, News Sentiment & OHLCV Risk Engine",
        "retrieved_at": utc_iso_now(),
    }
    _RISK_CACHE[cache_key] = (time.time(), result)
    return result