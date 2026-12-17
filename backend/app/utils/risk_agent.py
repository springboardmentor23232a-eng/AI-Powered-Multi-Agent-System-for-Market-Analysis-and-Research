import warnings
from datetime import datetime, timezone
import numpy as np
import pandas as pd
import yfinance as yf

from app.utils.fundamental_agent import analyze_fundamentals
from app.utils.technical_agent import analyze_technicals
from app.utils.news_agent import analyze_news_sentiment

warnings.filterwarnings("ignore")

SECTOR_RISK_CATALOG = {
    "Technology": [
        "Rapid AI/cloud disruption & legacy service pricing pressure",
        "Client IT budget cyclicality & US/EU macro slowdown exposure",
        "Cross-border currency volatility (USD/INR) & visa/regulatory shifts",
    ],
    "Financial Services": [
        "Central bank interest-rate & net interest margin compression risk",
        "Credit default cycles & non-performing asset (NPA) expansion",
        "Tightening capital adequacy & fintech regulatory compliance",
    ],
    "Consumer": [
        "Input commodity inflation & rural/urban discretionary demand shifts",
        "Intense competitive discounting & private-label margin pressure",
    ],
    "Healthcare": [
        "Regulatory approval delays (FDA/CDSCO) & patent cliff exposure",
        "R&D trial failure risk & pricing cap regulation",
    ],
    "Energy": [
        "Crude oil & natural gas spot price cyclicality",
        "Carbon transition policy & geopolitical supply disruptions",
    ],
}


def _safe_float(val, decimals=2):
    if val is None or (isinstance(val, float) and (np.isnan(val) or np.isinf(val))):
        return None
    try:
        return round(float(val), decimals)
    except Exception:
        return None


def analyze_risk(
    ticker: str,
    f_res: dict = None,
    t_res: dict = None,
    n_res: dict = None,
) -> dict:
    """
    Module 6: Risk Analysis Agent.
    Evaluates historical volatility, maximum drawdown & maximum profit/loss,
    financial & sector risks, cross-agent conflicting findings, missing/outdated (>1 month)
    data audit, 3-scenario alternative projections (High / Mixed / Low), and limitations.
    """
    cleaned_ticker = (ticker or "").strip().upper()
    if not cleaned_ticker:
        raise ValueError("Ticker symbol is required.")

    stock = yf.Ticker(cleaned_ticker)
    hist = stock.history(period="1y", interval="1d")
    if hist is None or hist.empty or len(hist) < 25:
        raise ValueError(f"Insufficient 1-year price history to compute risk metrics for '{cleaned_ticker}'.")

    hist = hist.dropna(subset=["Close"]).copy()
    hist.index = pd.to_datetime(hist.index)
    hist = hist.sort_index()

    info = {}
    fast_info = {}
    try:
        info = stock.info or {}
    except Exception:
        pass
    try:
        fast_info = stock.fast_info or {}
    except Exception:
        pass

    currency = (fast_info.get("currency") or info.get("currency") or ("INR" if cleaned_ticker.endswith((".NS", ".BO")) else "USD")).upper()
    currency_symbol = "₹" if currency == "INR" else "$"
    company_name = info.get("shortName") or info.get("longName") or cleaned_ticker
    sector = info.get("sector") or "General Equity"
    industry = info.get("industry") or "Diversified Markets"
    beta = _safe_float(info.get("beta"))

    close = hist["Close"]
    curr_price = float(close.iloc[-1])

    # 1. Historical Volatility Analysis
    daily_ret = close.pct_change() * 100.0
    log_ret = np.log(close / close.shift(1))
    vol_20d_series = log_ret.rolling(20, min_periods=10).std() * np.sqrt(252) * 100.0
    vol_60d_series = log_ret.rolling(60, min_periods=20).std() * np.sqrt(252) * 100.0

    vol_20d = _safe_float(vol_20d_series.iloc[-1]) or 0.0
    vol_60d = _safe_float(vol_60d_series.iloc[-1]) or vol_20d
    vol_1y = _safe_float(log_ret.std() * np.sqrt(252) * 100.0) or vol_20d

    if vol_20d >= 35.0:
        vol_regime = "High Volatility"
    elif vol_20d >= 20.0:
        vol_regime = "Moderate Volatility"
    else:
        vol_regime = "Low Volatility"

    # 2. Maximum Drawdown + Maximum Profit & Loss Calculations
    rolling_peak = close.cummax()
    drawdown_pct_series = ((close - rolling_peak) / rolling_peak) * 100.0
    max_dd_idx = drawdown_pct_series.idxmin()
    max_drawdown_pct = _safe_float(drawdown_pct_series.loc[max_dd_idx]) or 0.0
    trough_price = _safe_float(close.loc[max_dd_idx])
    peak_before_trough_series = close.loc[:max_dd_idx]
    peak_idx = peak_before_trough_series.idxmax()
    peak_price = _safe_float(close.loc[peak_idx])

    # Maximum Profit (Best trough-to-peak run-up over 1Y)
    rolling_trough = close.cummin()
    runup_pct_series = ((close - rolling_trough) / rolling_trough) * 100.0
    max_prof_idx = runup_pct_series.idxmax()
    max_profit_pct = _safe_float(runup_pct_series.loc[max_prof_idx]) or 0.0
    prof_high_price = _safe_float(close.loc[max_prof_idx])
    trough_before_prof_series = close.loc[:max_prof_idx]
    prof_low_idx = trough_before_prof_series.idxmin()
    prof_low_price = _safe_float(close.loc[prof_low_idx])

    # Max Single-Day Profit & Max Single-Day Loss
    max_daily_gain_pct = _safe_float(daily_ret.max()) or 0.0
    max_daily_loss_pct = _safe_float(daily_ret.min()) or 0.0

    # Cumulative Return series from start of 1Y window
    base_price = float(close.iloc[0])
    cum_ret_series = ((close - base_price) / base_price) * 100.0

    drawdown_chart_series = []
    for dt in hist.index:
        drawdown_chart_series.append({
            "date": dt.strftime("%Y-%m-%d"),
            "close": _safe_float(close.loc[dt]),
            "drawdown_pct": _safe_float(drawdown_pct_series.loc[dt]) or 0.0,
            "cumulative_return_pct": _safe_float(cum_ret_series.loc[dt]) or 0.0,
            "volatility_20d": _safe_float(vol_20d_series.loc[dt]),
        })

    # Gather sibling agent results if not provided
    if f_res is None:
        try:
            f_res = analyze_fundamentals(cleaned_ticker)
        except Exception:
            f_res = {}
    if t_res is None:
        try:
            t_res = analyze_technicals(cleaned_ticker, period="1y")
        except Exception:
            t_res = {}
    if n_res is None:
        try:
            n_res = analyze_news_sentiment(cleaned_ticker)
        except Exception:
            n_res = {}

    # 3. Identification of Financial & Sector-Related Risks
    financial_risks = []
    debt_eq = f_res.get("debt_stability", {}).get("debt_to_equity")
    curr_ratio = f_res.get("debt_stability", {}).get("current_ratio")
    net_margin = f_res.get("profitability", {}).get("net_profit_margin")
    yoy_rev = f_res.get("revenue_earnings", {}).get("yoy_growth_rate")
    pe_ratio = f_res.get("valuation_ratios", {}).get("pe_ratio")

    if debt_eq is not None and debt_eq > 1.0:
        financial_risks.append({"title": "Elevated Debt Leverage", "severity": "High", "detail": f"Debt-to-Equity ratio is {debt_eq} (> 1.0), increasing interest burden risk."})
    else:
        financial_risks.append({"title": "Manageable Debt Profile", "severity": "Low", "detail": f"Debt-to-Equity ratio is {debt_eq if debt_eq is not None else 'N/A'} (within safe leverage bounds)."})

    if curr_ratio is not None and curr_ratio < 1.2:
        financial_risks.append({"title": "Tight Short-Term Liquidity", "severity": "Moderate", "detail": f"Current Ratio is {curr_ratio}x (< 1.2x), leaving a thinner cash buffer."})
    else:
        financial_risks.append({"title": "Healthy Liquidity Buffer", "severity": "Low", "detail": f"Current Ratio is {curr_ratio if curr_ratio is not None else 'N/A'}x, supporting short-term obligations."})

    if yoy_rev is not None and yoy_rev < 0:
        financial_risks.append({"title": "Revenue Contraction Risk", "severity": "High", "detail": f"YoY Revenue Growth is negative ({yoy_rev}%)."})
    if net_margin is not None and net_margin < 8.0:
        financial_risks.append({"title": "Thin Profit Margin", "severity": "Moderate", "detail": f"Net Profit Margin is {net_margin}%, vulnerable to cost inflation."})
    if pe_ratio is not None and pe_ratio > 40.0:
        financial_risks.append({"title": "High Valuation Multiple", "severity": "Moderate", "detail": f"P/E Ratio of {pe_ratio}x prices in aggressive growth expectations."})
    if beta is not None and beta > 1.3:
        financial_risks.append({"title": "High Market Sensitivity (Beta)", "severity": "Moderate", "detail": f"Stock Beta of {beta} (> 1.3) amplifies broader market swings."})

    matched_sector_key = next((k for k in SECTOR_RISK_CATALOG if k.lower() in sector.lower()), "Technology")
    sector_risks = [
        {"sector": sector, "industry": industry, "risk": r}
        for r in SECTOR_RISK_CATALOG.get(matched_sector_key, SECTOR_RISK_CATALOG["Technology"])
    ]

    # 4. Detection of Conflicting Findings Across Agents
    f_verdict = (f_res.get("verdict") or "HEALTHY").upper()
    t_verdict = t_res.get("trend_verdict") or "Mixed Signals"
    n_verdict = n_res.get("overall_sentiment") or "Neutral"

    conflicts = []
    f_weak = ("WEAK" in f_verdict) or (yoy_rev is not None and yoy_rev < 0) or (net_margin is not None and net_margin < 5.0)
    f_strong = ("HEALTHY" in f_verdict or "STRONG" in f_verdict) and not f_weak
    t_up = t_verdict == "Upward Trend"
    t_down = t_verdict == "Downward Trend"
    n_pos = n_verdict == "Positive"
    n_neg = n_verdict == "Negative"

    if t_up and f_weak:
        conflicts.append({
            "pair": "Technical vs. Fundamental",
            "severity": "High",
            "detail": f"Technical Analysis shows an Upward Trend, but Fundamental Analysis flags weak/declining metrics (Verdict: {f_verdict}, YoY Growth: {yoy_rev}%)."
        })
    if t_down and f_strong:
        conflicts.append({
            "pair": "Technical vs. Fundamental",
            "severity": "Moderate",
            "detail": f"Technical indicators show a Downward Trend despite healthy Fundamental financials ({f_verdict})."
        })
    if n_pos and t_down:
        conflicts.append({
            "pair": "News Sentiment vs. Technical",
            "severity": "Moderate",
            "detail": f"News & Sentiment is Positive ({n_res.get('sentiment_score', 50)}/100), yet Technical price trend remains Downward."
        })
    if n_neg and t_up:
        conflicts.append({
            "pair": "News Sentiment vs. Technical",
            "severity": "High",
            "detail": f"News & Sentiment is Negative while Technical indicators remain in an Upward Trend."
        })
    if n_res.get("conflict_audit", {}).get("has_conflicts"):
        conflicts.append({
            "pair": "Internal News Disagreement",
            "severity": n_res.get("conflict_audit", {}).get("conflict_level", "Moderate"),
            "detail": n_res.get("conflict_audit", {}).get("notice", "Conflicting positive and negative news articles detected.")
        })
    if t_verdict == "Mixed Signals":
        conflicts.append({
            "pair": "Mixed Technical Indicators",
            "severity": "Low",
            "detail": "Moving averages and momentum oscillators (RSI/MACD) show mixed signals without a unanimous directional trend."
        })

    conflict_severity = "High" if any(c["severity"] == "High" for c in conflicts) else ("Moderate" if conflicts else "Low")

    # 5. Identification of Missing or Outdated Information (> 1 Month = Outdated)
    now_utc = datetime.now(timezone.utc)
    outdated_items = []
    missing_items = []
    fresh_items = []

    latest_bar_dt = hist.index[-1].to_pydatetime()
    if latest_bar_dt.tzinfo is None:
        latest_bar_dt = latest_bar_dt.replace(tzinfo=timezone.utc)
    price_age_days = (now_utc - latest_bar_dt).days
    if price_age_days > 30:
        outdated_items.append(f"Historical price feed is {price_age_days} days old (> 1 month threshold).")
    else:
        fresh_items.append(f"Historical OHLCV price feed is fresh ({price_age_days} day(s) old, as of {latest_bar_dt.strftime('%Y-%m-%d')}).")

    # Check News freshness (> 30 days = outdated)
    old_news_count = 0
    for art in n_res.get("articles", []):
        pub_s = art.get("published_at", "")
        try:
            pub_dt = datetime.strptime(pub_s.replace(" UTC", ""), "%Y-%m-%d %H:%M").replace(tzinfo=timezone.utc)
            if (now_utc - pub_dt).days > 30:
                old_news_count += 1
        except Exception:
            pass
    if old_news_count > 0:
        outdated_items.append(f"{old_news_count} news article(s) are older than 1 month (> 30 days) and may reflect stale sentiment.")
    else:
        fresh_items.append("All retrieved news articles are within the 1-month freshness window (<= 30 days).")

    # Check Fundamental missing audit / fiscal age
    f_notice = f_res.get("missing_data_audit", {}).get("notice", "")
    if f_notice:
        missing_items.append(f_notice)
    if pe_ratio is None:
        missing_items.append("Trailing P/E Ratio unavailable from official filings.")

    data_freshness_audit = {
        "outdated_threshold_days": 30,
        "outdated_count": len(outdated_items),
        "missing_count": len(missing_items),
        "outdated_items": outdated_items,
        "missing_items": missing_items,
        "fresh_items": fresh_items,
    }

    # 6. Analysis of Alternative Scenarios (High, Mixed, Low — 1W vs 1M matching Technical Agent)
    is_high_vol = vol_20d >= 25.0
    horizon_days = 5 if is_high_vol else 21
    horizon_label = "1 Week" if is_high_vol else "1 Month"
    duration_reason = (
        f"Alternative scenarios projected for 1 Week (5 trading days) because 20-day annualized volatility is "
        f"{vol_20d:.2f}% (High Volatility >= 25%)."
        if is_high_vol
        else f"Alternative scenarios projected for 1 Month (21 trading days) because 20-day annualized volatility is "
        f"{vol_20d:.2f}% (Stable < 25%)."
    )

    sigma_daily = (vol_20d / 100.0) / np.sqrt(252.0) if vol_20d > 0 else 0.012
    ret_20d = _safe_float(close.pct_change(20).iloc[-1] * 100.0) or 0.0
    base_drift = max(-0.004, min(0.004, (ret_20d / 100.0) / 20.0)) * 0.4

    high_drift = abs(base_drift) + 0.55 * sigma_daily
    mixed_drift = base_drift * 0.35
    low_drift = -(abs(base_drift) + 0.65 * sigma_daily)

    future_dates = pd.bdate_range(start=hist.index[-1] + pd.Timedelta(days=1), periods=horizon_days)
    past_bars = 15 if is_high_vol else 21
    past_slice = close.tail(past_bars)
    past_series = [{"date": dt.strftime("%Y-%m-%d"), "close": _safe_float(val)} for dt, val in past_slice.items()]

    def _build_scenario_path(drift, phase_offset=0.0):
        # Generate deterministic daily market fluctuations scaled by sigma_daily
        # with zero-mean oscillation so paths show realistic ups & downs while
        # preserving the overall High / Mixed / Low directional target.
        n_steps = len(future_dates)
        seed_val = sum(ord(ch) for ch in ticker)
        raw_waves = [
            0.65 * np.sin(0.95 * (i + 1) + seed_val * 0.13 + phase_offset)
            + 0.35 * np.cos(1.65 * (i + 1) - seed_val * 0.07 + phase_offset * 1.4)
            for i in range(n_steps)
        ]
        mean_wave = float(np.mean(raw_waves)) if raw_waves else 0.0
        zero_mean_waves = [w - mean_wave for w in raw_waves]

        pts = []
        p = curr_price
        for step, f_dt in enumerate(future_dates, start=1):
            damping = 1.0 / (1.0 + 0.03 * (step - 1))
            daily_osc = 0.55 * sigma_daily * zero_mean_waves[step - 1]
            p = p * (1.0 + drift * damping + daily_osc)
            pts.append({"date": f_dt.strftime("%Y-%m-%d"), "close": _safe_float(p)})
        return pts

    high_series = _build_scenario_path(high_drift, phase_offset=0.4)
    mixed_series = _build_scenario_path(mixed_drift, phase_offset=1.7)
    low_series = _build_scenario_path(low_drift, phase_offset=3.1)

    def _end_summary(series):
        end_p = series[-1]["close"] if series else curr_price
        chg = round(((end_p - curr_price) / curr_price) * 100.0, 2) if curr_price else 0.0
        return {"end_price": end_p, "change_pct": chg}

    alternative_scenarios = {
        "horizon_label": horizon_label,
        "horizon_days": horizon_days,
        "volatility_20d_pct": vol_20d,
        "volatility_category": "High Volatility" if is_high_vol else "Stable Volatility",
        "duration_reason": duration_reason,
        "divider_date": hist.index[-1].strftime("%Y-%m-%d"),
        "current_price": _safe_float(curr_price),
        "past_series": past_series,
        "high_series": high_series,
        "mixed_series": mixed_series,
        "low_series": low_series,
        "summary": {
            "high": _end_summary(high_series),
            "mixed": _end_summary(mixed_series),
            "low": _end_summary(low_series),
        },
    }

    # Overall Risk Rating
    risk_score = 0
    if vol_20d >= 35:
        risk_score += 2
    elif vol_20d >= 20:
        risk_score += 1
    if abs(max_drawdown_pct) >= 25:
        risk_score += 2
    elif abs(max_drawdown_pct) >= 12:
        risk_score += 1
    if conflict_severity == "High":
        risk_score += 2
    elif conflict_severity == "Moderate":
        risk_score += 1

    overall_risk_level = "Elevated Risk" if risk_score >= 4 else ("Moderate Risk" if risk_score >= 2 else "Low Risk")

    return {
        "ticker": cleaned_ticker,
        "company_name": company_name,
        "sector": sector,
        "industry": industry,
        "currency": currency,
        "currency_symbol": currency_symbol,
        "as_of_date": hist.index[-1].strftime("%Y-%m-%d"),
        "overall_risk_level": overall_risk_level,
        "volatility_analysis": {
            "volatility_20d_pct": vol_20d,
            "volatility_60d_pct": vol_60d,
            "volatility_1y_pct": vol_1y,
            "regime": vol_regime,
            "beta": beta,
        },
        "drawdown_and_profit": {
            "max_drawdown_pct": max_drawdown_pct,
            "drawdown_peak_price": peak_price,
            "drawdown_peak_date": peak_idx.strftime("%Y-%m-%d"),
            "drawdown_trough_price": trough_price,
            "drawdown_trough_date": max_dd_idx.strftime("%Y-%m-%d"),
            "max_profit_pct": max_profit_pct,
            "profit_low_price": prof_low_price,
            "profit_low_date": prof_low_idx.strftime("%Y-%m-%d"),
            "profit_high_price": prof_high_price,
            "profit_high_date": max_prof_idx.strftime("%Y-%m-%d"),
            "max_daily_gain_pct": max_daily_gain_pct,
            "max_daily_loss_pct": max_daily_loss_pct,
        },
        "drawdown_chart_series": drawdown_chart_series,
        "financial_risks": financial_risks,
        "sector_risks": sector_risks,
        "cross_agent_conflicts": {
            "has_conflicts": len(conflicts) > 0,
            "severity": conflict_severity,
            "agent_verdicts": {
                "fundamental": f_verdict,
                "technical": t_verdict,
                "news_sentiment": n_verdict,
            },
            "conflicts": conflicts,
        },
        "data_freshness_audit": data_freshness_audit,
        "alternative_scenarios": alternative_scenarios,
        "disclaimer": (
            "Subject to market change: volatility, maximum drawdown, and alternative scenarios are based on "
            "historical market behavior and should not be treated as guaranteed predictions."
        ),
    }
