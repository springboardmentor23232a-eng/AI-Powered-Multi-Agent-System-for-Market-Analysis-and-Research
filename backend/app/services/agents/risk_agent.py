from datetime import datetime, timezone
from typing import Any, Dict, List

import numpy as np

from app.services.agents.base import BaseResearchAgent


class RiskAnalysisAgent(BaseResearchAgent):
    """
    Module 6 Agent: Evaluates volatility, maximum drawdown, Value-at-Risk (95%),
    financial & sector risks, cross-agent conflicting findings, missing/outdated
    information, alternative scenarios, and analytical limitations.
    """

    @property
    def agent_name(self) -> str:
        return "risk_analysis_agent"

    async def analyze(
        self,
        ticker: str,
        market: str,
        period: str,
        market_data: Dict[str, Any],
        fundamental_result: Dict[str, Any] | None = None,
        technical_result: Dict[str, Any] | None = None,
        news_result: Dict[str, Any] | None = None,
        fundamental: Dict[str, Any] | None = None,
        technical: Dict[str, Any] | None = None,
        news: Dict[str, Any] | None = None,
    ) -> Dict[str, Any]:
        analyzed_at = datetime.now(timezone.utc).isoformat()
        profile = market_data.get("profile") or {}
        df_period = market_data.get("ohlcv_df_period")

        fund = fundamental_result if fundamental_result is not None else (fundamental or {})
        tech = technical_result if technical_result is not None else (technical or {})
        news_data = news_result if news_result is not None else (news or {})

        # Quantitative risk metrics from OHLCV
        vol = tech.get("volatility") or {}
        annual_vol = vol.get("annualized_volatility_pct")
        max_dd = vol.get("max_drawdown_pct")

        var_95_daily = None
        sharpe_proxy = None
        if df_period is not None and len(df_period) > 5:
            rets = df_period["Close"].astype(float).pct_change().dropna()
            if not rets.empty:
                var_95_daily = round(float(np.percentile(rets, 5)) * 100.0, 2)
                std_d = float(rets.std(ddof=1))
                if std_d > 0:
                    sharpe_proxy = round((float(rets.mean()) / std_d) * np.sqrt(252.0), 2)
                if annual_vol is None:
                    annual_vol = round(std_d * np.sqrt(252.0) * 100.0, 2)
                if max_dd is None:
                    closes = df_period["Close"].astype(float)
                    roll_max = closes.cummax()
                    dd = (closes - roll_max) / roll_max * 100.0
                    max_dd = round(float(dd.min()), 2)

        # Identify financial, market, news, and sector risks
        risk_factors: List[Dict[str, str]] = []
        stab = fund.get("debt_and_stability") or {}
        prof = fund.get("profitability") or {}
        ratios = fund.get("financial_ratios") or {}
        dte = stab.get("debt_to_equity")
        cur_ratio = stab.get("current_ratio")
        fcf = stab.get("free_cash_flow")
        pe_val = (ratios.get("pe_ratio") or {}).get("value")

        if annual_vol is not None and annual_vol > 35.0:
            risk_factors.append({
                "category": "Market Volatility",
                "severity": "High",
                "detail": f"Annualized historical volatility is elevated at {annual_vol}% (>35% threshold).",
            })
        elif annual_vol is not None and annual_vol > 20.0:
            risk_factors.append({
                "category": "Market Volatility",
                "severity": "Moderate",
                "detail": f"Annualized historical volatility stands at {annual_vol}% (moderate regime).",
            })

        if max_dd is not None and abs(max_dd) >= 20.0:
            risk_factors.append({
                "category": "Drawdown Risk",
                "severity": "High",
                "detail": f"Observed a peak-to-trough maximum drawdown of {max_dd}% within the {period} horizon.",
            })

        if dte is not None and dte > 1.5:
            risk_factors.append({
                "category": "Leverage Risk",
                "severity": "High",
                "detail": f"Debt-to-Equity ratio is {dte}x (>1.5x), indicating elevated financial leverage.",
            })

        if cur_ratio is not None and cur_ratio < 1.0:
            risk_factors.append({
                "category": "Liquidity Risk",
                "severity": "High",
                "detail": f"Current Ratio is {cur_ratio}x (<1.0x), signaling tight short-term liquidity.",
            })

        if fcf is not None and fcf < 0:
            risk_factors.append({
                "category": "Cash Flow Risk",
                "severity": "Moderate",
                "detail": "Negative Free Cash Flow observed in the latest fiscal period.",
            })

        if pe_val is not None and pe_val > 45.0:
            risk_factors.append({
                "category": "Valuation Risk",
                "severity": "Moderate",
                "detail": f"P/E multiple of {pe_val}x embeds high growth expectations and multiple-compression risk.",
            })

        if news_data.get("overall_sentiment") == "Negative":
            risk_factors.append({
                "category": "Headline & Sentiment Risk",
                "severity": "Moderate",
                "detail": "Recent news flow skews Negative, increasing short-term event and headline volatility.",
            })

        sector = profile.get("sector") or "Equity"
        industry = profile.get("industry") or "General"
        risk_factors.append({
            "category": "Sector & Macro Exposure",
            "severity": "Low",
            "detail": (
                f"Subject to {sector} ({industry}) sector cyclicality, interest-rate shifts, "
                f"and {market} market-wide liquidity conditions."
            ),
        })

        # Detect conflicting findings across agents
        conflicts: List[Dict[str, str]] = []
        tech_signal = (tech.get("trend_summary") or {}).get("overall_signal")
        rev_growth = (fund.get("revenue_and_earnings") or {}).get("revenue_yoy_growth_pct")
        net_margin = prof.get("net_margin_pct")
        rsi_val = (tech.get("latest_indicators") or {}).get("rsi_14")
        news_sent = news_data.get("overall_sentiment")

        if tech_signal == "Upward Trend" and (
            (rev_growth is not None and rev_growth < 0) or (net_margin is not None and net_margin < 0)
        ):
            conflicts.append({
                "title": "Bullish Technicals vs. Weakening Fundamentals",
                "severity": "High",
                "description": (
                    "Technical indicators reflect an Upward Trend while Fundamental metrics show "
                    "contracting revenue or negative net margin."
                ),
            })

        if tech_signal == "Downward Trend" and rev_growth is not None and rev_growth > 10.0:
            conflicts.append({
                "title": "Bearish Price Action vs. Strong Revenue Growth",
                "severity": "Moderate",
                "description": f"Price action shows a Downward Trend despite strong YoY revenue growth ({rev_growth:+.2f}%).",
            })

        if rsi_val is not None and rsi_val >= 70.0 and news_sent == "Positive":
            conflicts.append({
                "title": "Overbought Momentum vs. Positive News Sentiment",
                "severity": "Moderate",
                "description": f"News sentiment is Positive, but RSI-14 ({rsi_val}) signals short-term overbought conditions.",
            })

        if tech_signal == "Upward Trend" and news_sent == "Negative":
            conflicts.append({
                "title": "Upward Price Trend vs. Negative News Flow",
                "severity": "Moderate",
                "description": "Technical trend remains upward despite predominantly Negative recent news headlines.",
            })

        if (news_data.get("sentiment_breakdown") or {}).get("conflicting_signals") or news_data.get("conflicting_reports"):
            conflicts.append({
                "title": "Conflicting News Headlines",
                "severity": "Low",
                "description": "Recent news coverage contains mixed Positive and Negative headlines requiring caution.",
            })

        # Overall Risk Score / Rating
        high_count = sum(1 for r in risk_factors if r["severity"] == "High")
        mod_count = sum(1 for r in risk_factors if r["severity"] == "Moderate")
        if high_count >= 2:
            overall_risk = "High"
        elif high_count == 1 or mod_count >= 2:
            overall_risk = "Moderate"
        else:
            overall_risk = "Low"

        scenarios = [
            {
                "scenario": "Bull Case",
                "assumption": "Sustained earnings growth, stable margins, and supportive technical momentum.",
                "implication": "Valuation multiples hold or expand alongside positive free cash flow.",
            },
            {
                "scenario": "Base Case",
                "assumption": "Performance tracks historical volatility and current sector growth cadence.",
                "implication": (
                    f"Range-bound consolidation around moving averages "
                    f"(annualized vol ~{annual_vol if annual_vol is not None else 'N/A'}%)."
                ),
            },
            {
                "scenario": "Bear Case",
                "assumption": "Margin compression, macro headwinds, or technical breakdown below key SMAs.",
                "implication": f"Elevated drawdown exposure (historical max drawdown {max_dd if max_dd is not None else 'N/A'}%).",
            },
        ]

        # Identification of missing or outdated information & limitations
        missing_or_outdated: List[str] = []
        missing_or_outdated.extend(list(fund.get("data_gaps") or []))
        missing_or_outdated.extend(list(tech.get("data_limitations") or []))
        if not fund or fund.get("status") == "UNAVAILABLE":
            missing_or_outdated.append("Fundamental analysis output was unavailable; financial & balance-sheet risks are incomplete.")
        if not tech or tech.get("status") == "UNAVAILABLE":
            missing_or_outdated.append("Technical analysis output was unavailable; indicator-based trend signals could not be cross-checked.")
        if news_data.get("status") == "UNAVAILABLE" or not news_data:
            missing_or_outdated.append("Recent news feed was unavailable; news-driven event risks could not be assessed.")
        if df_period is None or len(df_period) < 30:
            missing_or_outdated.append("Limited historical OHLCV depth (<30 sessions) reduces statistical confidence in VaR and drawdown.")

        # Deduplicate while preserving order
        seen_lim = set()
        limitations: List[str] = []
        for item in missing_or_outdated:
            if item not in seen_lim:
                seen_lim.add(item)
                limitations.append(item)

        explanation = (
            f"Overall Risk Rating for {ticker} ({market}, {period}): {overall_risk}. "
            f"Annualized volatility is {annual_vol if annual_vol is not None else 'N/A'}%, "
            f"max drawdown is {max_dd if max_dd is not None else 'N/A'}%, "
            f"and 95% daily Value-at-Risk is {var_95_daily if var_95_daily is not None else 'N/A'}%. "
            f"Identified {len(risk_factors)} risk factor(s), {len(conflicts)} cross-agent conflict(s), "
            f"and {len(limitations)} data limitation(s)."
        )

        return {
            "agent_name": self.agent_name,
            "analyzed_at": analyzed_at,
            "ticker": ticker,
            "market": market,
            "period": period,
            "overall_risk_rating": overall_risk,
            "overall_risk_level": overall_risk,
            "risk_metrics": {
                "annualized_volatility_pct": annual_vol,
                "max_drawdown_pct": max_dd,
                "daily_var_95_pct": var_95_daily,
                "annualized_sharpe_proxy": sharpe_proxy,
                "beta": profile.get("beta"),
            },
            "risk_factors": risk_factors,
            "conflicting_findings": conflicts,
            "alternative_scenarios": scenarios,
            "missing_or_outdated_info": limitations,
            "limitations": limitations,
            "uncertainty_and_limitations": limitations,
            "explanation": explanation,
        }
