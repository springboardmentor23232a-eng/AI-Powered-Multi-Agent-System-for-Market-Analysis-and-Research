"""Risk Analysis Agent.

Evaluates historical price/downside risk (volatility, max drawdown, significant
decline periods, downside deviation, 95% daily VaR), financial/balance-sheet
risks, sector & market/regulatory uncertainties, multi-agent disagreements,
data freshness/confidence, and hypothetical Bullish/Bearish/Neutral scenarios.
"""

from datetime import datetime, timezone
import math
from typing import Any, Dict, List, Optional

import numpy as np

from app.agents.fundamental_agent import run_fundamental_agent
from app.agents.news_sentiment_agent import run_news_sentiment_agent
from app.agents.technical_agent import run_technical_agent
from app.services.market_service import get_stock_history

RISK_DISCLAIMER = (
    "Disclaimer: Historical volatility, drawdown metrics, and alternative scenarios are "
    "analytical illustrations based on past data and assumptions—not guaranteed predictions "
    "or personalized financial advice."
)

SECTOR_RISK_MAP: Dict[str, List[str]] = {
    "Technology": [
        "Rapid product/AI cycle obsolescence and intense R&D competition.",
        "Enterprise IT spending sensitivity and valuation multiple compression when interest rates rise.",
    ],
    "Financial Services": [
        "Net interest margin sensitivity to central bank rate cycles and yield-curve shifts.",
        "Credit-cycle deterioration, non-performing asset risk, and strict capital/regulatory oversight.",
    ],
    "Energy": [
        "Commodity price volatility (crude oil, natural gas, refining spreads) driven by global supply/demand.",
        "Energy transition policies, carbon regulations, and geopolitical supply disruptions.",
    ],
    "Healthcare": [
        "Clinical trial outcomes, patent expirations, and drug-pricing or regulatory approval delays.",
        "Supply-chain compliance and reimbursement policy changes.",
    ],
    "Consumer Cyclical": [
        "Discretionary demand sensitivity to inflation, employment, and consumer credit conditions.",
        "Input-cost inflation and shifting retail/e-commerce competition.",
    ],
    "Consumer Defensive": [
        "Raw-material cost inflation and private-label competition pressuring gross margins.",
        "Volume elasticity in price-sensitive emerging and developed consumer segments.",
    ],
    "Industrials": [
        "Capital expenditure cyclicality tied to manufacturing PMIs and infrastructure spending.",
        "Supply-chain bottlenecks, freight costs, and labor/commodity inflation.",
    ],
    "Basic Materials": [
        "Cyclical metal/chemical pricing tied to global industrial output and construction demand.",
        "Environmental permitting, energy intensity, and trade-tariff exposure.",
    ],
    "Communication Services": [
        "Advertising budget cyclicality, subscriber churn, and heavy content/network capex.",
        "Platform antitrust scrutiny and evolving digital privacy regulations.",
    ],
}


def _compute_historical_risk_metrics(points: List[Any]) -> Dict[str, Any]:
    """Compute drawdown, significant decline episodes, downside deviation, and 95% daily VaR."""
    if len(points) < 2:
        return {
            "annualized_volatility_pct": None,
            "downside_deviation_pct": None,
            "var_95_daily_pct": None,
            "max_drawdown_pct": None,
            "max_drawdown_peak_date": None,
            "max_drawdown_trough_date": None,
            "significant_decline_periods": [],
            "trading_bars_analyzed": len(points),
        }

    closes = np.array([float(pt.close) for pt in points], dtype=float)
    dates = [str(pt.date) for pt in points]
    returns = np.diff(closes) / closes[:-1]
    returns = returns[np.isfinite(returns)]

    ann_vol_pct = (
        round(float(np.std(returns, ddof=1) * math.sqrt(252) * 100), 2)
        if len(returns) > 1
        else None
    )
    neg_returns = returns[returns < 0]
    downside_dev_pct = (
        round(float(np.sqrt(np.mean(neg_returns ** 2)) * math.sqrt(252) * 100), 2)
        if len(neg_returns) > 1
        else 0.0
    )
    var_95_pct = (
        round(float(abs(np.percentile(returns, 5)) * 100), 2)
        if len(returns) >= 10
        else None
    )

    # Track peak-to-trough drawdown episodes
    peak_price = closes[0]
    peak_idx = 0
    max_dd = 0.0
    max_peak_date = dates[0]
    max_trough_date = dates[0]

    episodes: List[Dict[str, Any]] = []
    in_dd = False
    ep_peak_date = dates[0]
    ep_trough_date = dates[0]
    ep_max_dd = 0.0

    for idx, price in enumerate(closes):
        if price >= peak_price:
            if in_dd and ep_max_dd >= 8.0:
                episodes.append(
                    {
                        "start_date": ep_peak_date,
                        "trough_date": ep_trough_date,
                        "recovery_date": dates[idx],
                        "decline_pct": round(ep_max_dd, 2),
                    }
                )
            peak_price = price
            peak_idx = idx
            in_dd = False
            ep_max_dd = 0.0
        else:
            dd = ((peak_price - price) / peak_price) * 100.0 if peak_price > 0 else 0.0
            if not in_dd:
                in_dd = True
                ep_peak_date = dates[peak_idx]
                ep_trough_date = dates[idx]
                ep_max_dd = dd
            elif dd > ep_max_dd:
                ep_max_dd = dd
                ep_trough_date = dates[idx]

            if dd > max_dd:
                max_dd = dd
                max_peak_date = dates[peak_idx]
                max_trough_date = dates[idx]

    if in_dd and ep_max_dd >= 8.0:
        episodes.append(
            {
                "start_date": ep_peak_date,
                "trough_date": ep_trough_date,
                "recovery_date": "Not yet recovered",
                "decline_pct": round(ep_max_dd, 2),
            }
        )

    episodes.sort(key=lambda e: e["decline_pct"], reverse=True)

    return {
        "annualized_volatility_pct": ann_vol_pct,
        "downside_deviation_pct": downside_dev_pct,
        "var_95_daily_pct": var_95_pct,
        "max_drawdown_pct": round(max_dd, 2),
        "max_drawdown_peak_date": max_peak_date,
        "max_drawdown_trough_date": max_trough_date,
        "significant_decline_periods": episodes[:4],
        "trading_bars_analyzed": len(points),
    }


def _build_scenarios(
    symbol: str,
    period: str,
    fund_rating: str,
    tech_trend: str,
    overall_sent: str,
    ann_vol: Optional[float],
    max_dd: Optional[float],
    sector: Optional[str],
) -> List[Dict[str, Any]]:
    """Build transparent hypothetical Bullish, Bearish, and Neutral scenarios."""
    sector_label = sector or "core operating sector"
    vol_text = f"{ann_vol}% annualized volatility" if ann_vol is not None else "historical volatility"
    dd_text = f"-{max_dd}% max drawdown" if max_dd is not None else "historical drawdowns"

    return [
        {
            "scenario": "Bullish",
            "outlook": "Constructive Upside Case (Hypothetical)",
            "summary": (
                f"If {symbol} sustains or improves its {fund_rating.lower()} fundamental profile while "
                f"sentiment shifts supportive, momentum could strengthen over the medium term."
            ),
            "key_drivers": [
                f"Consistent revenue/margin execution within {sector_label}.",
                "Technical breakout above key moving averages backed by positive volume.",
                "Supportive earnings guidance or positive corporate announcements.",
            ],
            "assumptions": [
                "Macroeconomic and sector demand remain stable or expand.",
                f"No major negative regulatory or balance-sheet shocks emerge (current sentiment: {overall_sent}).",
            ],
            "uncertainties": [
                f"Historical {vol_text} means pullbacks can still occur even in uptrends.",
                "Valuation expansion depends on broader market liquidity and interest rates.",
            ],
        },
        {
            "scenario": "Bearish",
            "outlook": "Downside Risk Case (Hypothetical)",
            "summary": (
                f"If revenue growth slows, margin pressure intensifies, or negative headlines weigh on "
                f"investor confidence, {symbol} could experience renewed drawdown pressure."
            ),
            "key_drivers": [
                "Earnings miss, downward guidance revision, or margin compression.",
                f"Continuation or onset of bearish technical momentum (current trend: {tech_trend}).",
                "Heightened sector, regulatory, or macroeconomic headwinds.",
            ],
            "assumptions": [
                "Company-specific execution challenges or adverse macro shocks materialize.",
                f"Historical downside behavior ({dd_text} over {period}) serves as a stress reference.",
            ],
            "uncertainties": [
                "Actual downside severity can exceed historical drawdowns during market-wide selloffs.",
                "Policy responses or cost-cutting could cushion earnings faster than expected.",
            ],
        },
        {
            "scenario": "Neutral",
            "outlook": "Range-Bound / Mixed Case (Hypothetical)",
            "summary": (
                f"{symbol} consolidates in a sideways range as investors weigh mixed signals between "
                f"fundamentals ({fund_rating}), technicals ({tech_trend}), and news ({overall_sent})."
            ),
            "key_drivers": [
                "In-line quarterly results without major positive or negative surprises.",
                "Alternating positive and negative headlines keeping sentiment balanced.",
            ],
            "assumptions": [
                "Existing financial trajectory and valuation multiples remain broadly unchanged.",
                "Absence of major M&A, regulatory, or macro catalysts.",
            ],
            "uncertainties": [
                "Sideways regimes often resolve abruptly around quarterly earnings releases.",
                "Cross-agent disagreements may persist until fresh financial data arrives.",
            ],
        },
    ]


def run_risk_agent(input_data: Dict[str, Any]) -> Dict[str, Any]:
    """Execute the Risk Analysis Agent with explicit Input -> Processing -> Output JSON."""
    symbol = input_data["ticker"].strip().upper()
    period = input_data.get("period", "1y")

    processing_steps: List[str] = []

    def _safe_run(fn, arg, fallback_output):
        try:
            return fn(arg)
        except Exception as exc:
            return {
                "output": {**fallback_output, "error": str(exc)},
                "sources": [],
            }

    fund_res = input_data.get("fundamental_result") or _safe_run(
        run_fundamental_agent,
        {"ticker": symbol},
        {"missing_fields": ["unavailable"], "assessment": {"health_rating": "Moderate"}},
    )
    tech_res = input_data.get("technical_result") or _safe_run(
        run_technical_agent,
        {"ticker": symbol, "period": period, "interval": "1d"},
        {"trend": "Sideways / Neutral", "indicators": {}, "volatility": {}},
    )
    news_res = input_data.get("news_result") or _safe_run(
        run_news_sentiment_agent,
        {"ticker": symbol, "max_articles": 10},
        {"overall_sentiment": "Neutral", "missing_news_warning": True, "articles": []},
    )

    fund_out = fund_res["output"]
    tech_out = tech_res["output"]
    news_out = news_res["output"]
    processing_steps.append(
        "Collected Fundamental, Technical, and News & Sentiment outputs for cross-agent risk evaluation."
    )

    # Step 1: Historical Risk Analysis
    history = get_stock_history(ticker=symbol, period=period, interval="1d")
    points = history.data if history else []
    hist_metrics = _compute_historical_risk_metrics(points)
    ann_vol = (tech_out.get("volatility") or {}).get("annualized_volatility_pct") or hist_metrics["annualized_volatility_pct"]
    max_drawdown_pct = hist_metrics["max_drawdown_pct"]
    processing_steps.append(
        f"Computed historical risk over {hist_metrics['trading_bars_analyzed']} trading bars: "
        f"volatility={ann_vol}%, max_drawdown=-{max_drawdown_pct}%, "
        f"downside_dev={hist_metrics['downside_deviation_pct']}%, VaR95={hist_metrics['var_95_daily_pct']}%."
    )

    identified_risks: List[Dict[str, str]] = []
    risk_score = 15  # Baseline equity market exposure

    def add_risk(category: str, severity: str, title: str, detail: str, weight: int):
        nonlocal risk_score
        identified_risks.append(
            {
                "category": category,
                "severity": severity,
                "title": title,
                "detail": detail,
            }
        )
        risk_score += weight

    # Step 2: Evaluate Volatility, Downside & Drawdown Risks
    if ann_vol is not None:
        if ann_vol >= 35:
            add_risk(
                "Market / Volatility",
                "High",
                "High Price Volatility",
                f"Annualized volatility is {ann_vol}%, indicating wide historical price swings.",
                20,
            )
        elif ann_vol >= 22:
            add_risk(
                "Market / Volatility",
                "Medium",
                "Moderate Price Volatility",
                f"Annualized volatility is {ann_vol}%.",
                10,
            )

    if max_drawdown_pct is not None:
        if max_drawdown_pct >= 25:
            add_risk(
                "Market / Volatility",
                "High",
                "Deep Historical Drawdown",
                f"Stock experienced a -{max_drawdown_pct}% peak-to-trough decline ({hist_metrics['max_drawdown_peak_date']} to {hist_metrics['max_drawdown_trough_date']}).",
                20,
            )
        elif max_drawdown_pct >= 15:
            add_risk(
                "Market / Volatility",
                "Medium",
                "Notable Historical Drawdown",
                f"Peak-to-trough drawdown reached -{max_drawdown_pct}% during {period}.",
                10,
            )

    rsi = (tech_out.get("indicators") or {}).get("rsi_14")
    if rsi is not None:
        if rsi >= 70:
            add_risk(
                "Technical",
                "Medium",
                "Overbought RSI Territory",
                f"RSI (14) is {rsi} (>= 70), raising near-term pullback risk.",
                8,
            )
        elif rsi <= 30:
            add_risk(
                "Technical",
                "Medium",
                "Oversold Momentum Pressure",
                f"RSI (14) is {rsi} (<= 30), indicating sustained downward pressure.",
                8,
            )

    # Step 3: Financial Risk Analysis
    debt = fund_out.get("debt_stability") or {}
    val = fund_out.get("valuation_ratios") or {}
    prof = fund_out.get("profitability") or {}
    rev = fund_out.get("revenue_earnings") or {}
    hist_comp = fund_out.get("historical_comparison") or []

    financial_risk_observations: List[Dict[str, str]] = []

    if rev.get("revenue_growth_pct") is not None and rev["revenue_growth_pct"] < 0:
        detail = f"Recent revenue growth is negative ({rev['revenue_growth_pct']}%)."
        financial_risk_observations.append({"area": "Revenue Trend", "status": "Warning", "detail": detail})
        add_risk("Fundamental", "Medium", "Contracting Revenue", detail, 10)
    elif len(hist_comp) >= 2:
        latest_yoy = hist_comp[-1].get("revenue_yoy_pct")
        if latest_yoy is not None and latest_yoy < 0:
            detail = f"Latest annual fiscal revenue declined YoY by {latest_yoy}%."
            financial_risk_observations.append({"area": "Annual Revenue", "status": "Warning", "detail": detail})
            add_risk("Fundamental", "Medium", "Annual Revenue Contraction", detail, 8)
        elif latest_yoy is not None:
            financial_risk_observations.append(
                {"area": "Annual Revenue", "status": "Healthy", "detail": f"Latest annual revenue grew {latest_yoy}% YoY."}
            )

    if prof.get("profit_margin_pct") is not None:
        pm = prof["profit_margin_pct"]
        if pm < 0:
            detail = f"Net profit margin is negative ({pm}%)."
            financial_risk_observations.append({"area": "Profitability", "status": "High Risk", "detail": detail})
            add_risk("Fundamental", "High", "Negative Profit Margin", detail, 18)
        elif pm < 5:
            detail = f"Thin net profit margin ({pm}%) leaves little buffer against cost inflation."
            financial_risk_observations.append({"area": "Profitability", "status": "Caution", "detail": detail})
        else:
            financial_risk_observations.append(
                {"area": "Profitability", "status": "Healthy", "detail": f"Net profit margin stands at {pm}%."}
            )

    if debt.get("debt_to_equity") is not None:
        dte = debt["debt_to_equity"]
        if dte > 150:
            detail = f"Debt-to-Equity ratio is elevated at {dte} (> 150)."
            financial_risk_observations.append({"area": "Leverage", "status": "High Risk", "detail": detail})
            add_risk("Fundamental", "High", "Elevated Leverage", detail, 15)
        elif dte > 80:
            financial_risk_observations.append(
                {"area": "Leverage", "status": "Moderate", "detail": f"Debt-to-Equity ratio is {dte} (moderate debt load)."}
            )
        else:
            financial_risk_observations.append(
                {"area": "Leverage", "status": "Healthy", "detail": f"Manageable Debt-to-Equity ratio ({dte})."}
            )

    if debt.get("current_ratio") is not None:
        cr = debt["current_ratio"]
        if cr < 1.0:
            detail = f"Current ratio is {cr} (< 1.0), indicating tight short-term liquidity."
            financial_risk_observations.append({"area": "Liquidity", "status": "Warning", "detail": detail})
            add_risk("Fundamental", "Medium", "Tight Short-Term Liquidity", detail, 10)
        else:
            financial_risk_observations.append(
                {"area": "Liquidity", "status": "Healthy", "detail": f"Current ratio is {cr} (>= 1.0)."}
            )

    if val.get("pe_ratio") is not None and val["pe_ratio"] > 45:
        detail = f"Trailing P/E is {val['pe_ratio']}, leaving reduced valuation margin of safety."
        financial_risk_observations.append({"area": "Valuation", "status": "Caution", "detail": detail})
        add_risk("Valuation", "Medium", "Expensive Valuation Multiple", detail, 10)

    # Step 4: Sector, Market & Regulatory Risk Analysis
    sector = fund_out.get("sector")
    sector_risks = list(
        SECTOR_RISK_MAP.get(
            sector or "",
            [
                "Industry competitive dynamics, margin pressure, and demand cyclicality.",
                "Execution risk on capital allocation and operating cost management.",
            ],
        )
    )
    is_india = symbol.endswith(".NS") or symbol.endswith(".BO")
    market_risks = (
        [
            "Indian equity market sensitivity to RBI monetary policy, domestic inflation, and FII/DII flows.",
            "INR/USD exchange rate fluctuations affecting imported inputs or export-oriented revenues.",
        ]
        if is_india
        else [
            "US equity market sensitivity to Federal Reserve interest-rate policy, Treasury yields, and GDP trends.",
            "Broad market correlation risk during risk-off episodes and FX translation for global revenues.",
        ]
    )

    regulatory_news = [
        a for a in (news_out.get("articles") or []) if a.get("event_category") == "Regulatory"
    ]
    if regulatory_news:
        market_risks.append(
            f"Active regulatory headlines detected ({len(regulatory_news)} item(s), e.g. '{regulatory_news[0].get('title', '')[:75]}')."
        )
        add_risk(
            "Regulatory / News",
            "Medium",
            "Active Regulatory News Flow",
            f"News agent flagged {len(regulatory_news)} regulatory/legal item(s) requiring monitoring.",
            8,
        )

    # Step 5: News & Data Quality / Freshness Checks
    overall_sent = news_out.get("overall_sentiment", "Neutral")
    if overall_sent == "Negative":
        add_risk(
            "Sentiment",
            "High",
            "Negative News Sentiment",
            f"Recent news sentiment is Negative (avg score {news_out.get('average_sentiment_score')}).",
            14,
        )
    elif news_out.get("missing_news_warning"):
        add_risk(
            "Data Quality",
            "Low",
            "Limited Recent News Coverage",
            "No recent articles were returned for sentiment scoring.",
            4,
        )

    missing_or_outdated_data: List[str] = []
    missing_fund = fund_out.get("missing_fields") or []
    if missing_fund:
        missing_or_outdated_data.append(
            f"{len(missing_fund)} fundamental metric(s) unavailable from Yahoo Finance ({', '.join(missing_fund[:4])}{'...' if len(missing_fund) > 4 else ''})."
        )
        if len(missing_fund) >= 5:
            add_risk(
                "Data Quality",
                "Low",
                "Incomplete Fundamental Metrics",
                f"{len(missing_fund)} fundamental fields were unavailable.",
                4,
            )

    if hist_metrics["trading_bars_analyzed"] < 30:
        missing_or_outdated_data.append(
            f"Limited historical price window ({hist_metrics['trading_bars_analyzed']} trading bars)."
        )
    if news_out.get("missing_news_warning"):
        missing_or_outdated_data.append("No recent news coverage found for sentiment validation.")
    for warn in news_out.get("uncertainty_warnings") or []:
        if "older than 14 days" in warn or "lack a verified URL" in warn:
            missing_or_outdated_data.append(warn)
    for sub_name, sub_out in (("Fundamental", fund_out), ("Technical", tech_out), ("News", news_out)):
        if sub_out.get("error"):
            missing_or_outdated_data.append(f"{sub_name} agent partial failure: {sub_out['error']}")

    # Step 6: Multi-Agent Disagreement & Cross-Validation
    conflicting_evidence: List[Dict[str, str]] = []
    fund_rating = (fund_out.get("assessment") or {}).get("health_rating", "Moderate")
    tech_trend = tech_out.get("trend", "Sideways / Neutral")

    if tech_trend == "Bullish" and fund_rating == "Weak":
        conflicting_evidence.append(
            {
                "agents": "Technical vs Fundamental",
                "conflict": "Bullish price trend despite Weak fundamentals",
                "detail": "Price momentum is upward, while profitability/balance-sheet metrics are weak.",
            }
        )
    elif tech_trend == "Bearish" and fund_rating == "Strong":
        conflicting_evidence.append(
            {
                "agents": "Technical vs Fundamental",
                "conflict": "Bearish price trend despite Strong fundamentals",
                "detail": "Core financial health appears strong, yet price action remains below key moving averages.",
            }
        )

    if tech_trend == "Bullish" and overall_sent == "Negative":
        conflicting_evidence.append(
            {
                "agents": "Technical vs News Sentiment",
                "conflict": "Bullish technicals vs Negative news flow",
                "detail": "Charts show upward momentum even though recent headlines lean negative.",
            }
        )
    elif tech_trend == "Bearish" and overall_sent == "Positive":
        conflicting_evidence.append(
            {
                "agents": "Technical vs News Sentiment",
                "conflict": "Bearish technicals vs Positive news flow",
                "detail": "Headlines are positive, but price momentum remains weak.",
            }
        )

    if fund_rating == "Strong" and overall_sent == "Negative":
        conflicting_evidence.append(
            {
                "agents": "Fundamental vs News Sentiment",
                "conflict": "Strong financial performance vs Negative news sentiment",
                "detail": "Financial ratios are strong, while short-term news flow raises caution.",
            }
        )
    elif fund_rating == "Weak" and overall_sent == "Positive":
        conflicting_evidence.append(
            {
                "agents": "Fundamental vs News Sentiment",
                "conflict": "Weak financial performance vs Positive news sentiment",
                "detail": "Recent headlines sound optimistic despite weak underlying financial ratios.",
            }
        )

    if tech_trend == "Bullish" and rsi is not None and rsi >= 70:
        conflicting_evidence.append(
            {
                "agents": "Technical Trend vs RSI",
                "conflict": "Bullish trend entering Overbought territory",
                "detail": f"Trend is Bullish, but RSI ({rsi}) signals elevated pullback risk.",
            }
        )

    for nc in (news_out.get("conflicting_reports") or [])[:2]:
        conflicting_evidence.append(
            {
                "agents": "News Source Disagreement",
                "conflict": f"Conflicting news on {nc.get('topic', 'Coverage')}",
                "detail": nc.get("detail", "Different publishers hold opposing sentiment."),
            }
        )

    if conflicting_evidence:
        risk_score += min(len(conflicting_evidence) * 4, 15)

    risk_score = min(risk_score, 100)
    if risk_score >= 65:
        risk_level = "High"
    elif risk_score >= 35:
        risk_level = "Moderate"
    else:
        risk_level = "Low"

    # Step 7: Data Reliability & Confidence Assessment
    reliability_score = 95
    reliability_score -= min(len(missing_fund) * 3, 25)
    if hist_metrics["trading_bars_analyzed"] < 30:
        reliability_score -= 20
    if news_out.get("missing_news_warning"):
        reliability_score -= 10
    if len(conflicting_evidence) >= 2:
        reliability_score -= 10
    if any("partial failure" in m for m in missing_or_outdated_data):
        reliability_score -= 20
    reliability_score = max(25, reliability_score)

    if reliability_score >= 75:
        confidence_level = "High"
        freshness_status = "Current"
    elif reliability_score >= 55:
        confidence_level = "Medium"
        freshness_status = "Partially Complete / Mixed"
    else:
        confidence_level = "Low"
        freshness_status = "Incomplete or Stale"

    data_reliability = {
        "confidence_level": confidence_level,
        "reliability_score": reliability_score,
        "freshness_status": freshness_status,
        "notes": missing_or_outdated_data or ["All primary price, fundamental, and news feeds loaded cleanly."],
    }

    # Step 8: Alternative Scenarios & Documented Methodology
    scenarios = _build_scenarios(
        symbol=symbol,
        period=period,
        fund_rating=fund_rating,
        tech_trend=tech_trend,
        overall_sent=overall_sent,
        ann_vol=ann_vol,
        max_dd=max_drawdown_pct,
        sector=sector,
    )

    calculation_methodology = {
        "annualized_volatility": "Sample standard deviation of daily simple returns multiplied by sqrt(252) * 100.",
        "downside_deviation": "Root-mean-square of negative daily returns multiplied by sqrt(252) * 100.",
        "historical_var_95": "Absolute 5th percentile of historical daily simple returns over the selected period.",
        "max_drawdown": "Maximum percentage peak-to-trough decline from any prior closing high within the period.",
    }

    processing_steps.append(
        f"Evaluated {len(identified_risks)} risk factor(s), {len(conflicting_evidence)} disagreement(s), "
        f"and 3 hypothetical scenarios; risk_level='{risk_level}' ({risk_score}/100), confidence='{confidence_level}'."
    )

    seen_urls = set()
    sources = []
    for src in (fund_res.get("sources", []) + tech_res.get("sources", []) + news_res.get("sources", [])):
        url = src.get("url")
        if url and url not in seen_urls:
            seen_urls.add(url)
            sources.append(src)

    output_payload = {
        "ticker": symbol,
        "period": period,
        "sector": sector,
        "risk_level": risk_level,
        "risk_score": risk_score,
        "metrics": {
            "annualized_volatility_pct": ann_vol,
            "downside_deviation_pct": hist_metrics["downside_deviation_pct"],
            "var_95_daily_pct": hist_metrics["var_95_daily_pct"],
            "max_drawdown_pct": max_drawdown_pct,
            "max_drawdown_peak_date": hist_metrics["max_drawdown_peak_date"],
            "max_drawdown_trough_date": hist_metrics["max_drawdown_trough_date"],
            "trading_bars_analyzed": hist_metrics["trading_bars_analyzed"],
            "fundamental_health": fund_rating,
            "technical_trend": tech_trend,
            "news_sentiment": overall_sent,
        },
        "significant_decline_periods": hist_metrics["significant_decline_periods"],
        "financial_risk_observations": financial_risk_observations,
        "sector_risks": sector_risks,
        "market_risks": market_risks,
        "identified_risks": identified_risks,
        "conflicting_evidence": conflicting_evidence,
        "missing_or_outdated_data": missing_or_outdated_data,
        "scenarios": scenarios,
        "data_reliability": data_reliability,
        "calculation_methodology": calculation_methodology,
        "disclaimer": RISK_DISCLAIMER,
    }

    return {
        "agent_name": "risk_agent",
        "input": {"ticker": symbol, "period": period},
        "processing_steps": processing_steps,
        "output": output_payload,
        "sources": sources[:10],
        "timestamp": datetime.now(timezone.utc),
    }
