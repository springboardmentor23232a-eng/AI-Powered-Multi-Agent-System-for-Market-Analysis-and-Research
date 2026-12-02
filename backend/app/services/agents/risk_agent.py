from datetime import datetime, timezone
from typing import Any, Dict, List

import numpy as np

from app.services.agents.base import BaseResearchAgent


class RiskAnalysisAgent(BaseResearchAgent):
    """
    Module 6 Agent: Evaluates volatility, maximum drawdown, Value-at-Risk (95%),
    financial & sector risks, cross-agent conflicting findings, alternative
    scenarios, and analytical limitations.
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
    ) -> Dict[str, Any]:
        analyzed_at = datetime.now(timezone.utc).isoformat()
        profile = market_data.get("profile") or {}
        df_period = market_data.get("ohlcv_df_period")

        fund = fundamental_result or {}
        tech = technical_result or {}
        news = news_result or {}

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

        # Identify financial, market, and sector risks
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

        sector = profile.get("sector") or "Equity"
        risk_factors.append({
            "category": "Sector & Macro Exposure",
            "severity": "Low",
            "detail": f"Subject to {sector} sector cyclicality, interest-rate shifts, and {market} market-wide liquidity conditions.",
        })

        # Detect conflicting findings across agents
        conflicts: List[str] = []
        tech_signal = (tech.get("trend_summary") or {}).get("overall_signal")
        rev_growth = (fund.get("revenue_and_earnings") or {}).get("revenue_yoy_growth_pct")
        net_margin = prof.get("net_margin_pct")
        rsi_val = (tech.get("latest_indicators") or {}).get("rsi_14")
        news_sent = news.get("overall_sentiment")

        if tech_signal == "Upward Trend" and ((rev_growth is not None and rev_growth < 0) or (net_margin is not None and net_margin < 0)):
            conflicts.append(
                "Technical indicators reflect an Upward Trend while Fundamental metrics show contracting revenue or negative net margin."
            )
        if tech_signal == "Downward Trend" and rev_growth is not None and rev_growth > 10.0:
            conflicts.append(
                f"Price action shows a Downward Trend despite strong YoY revenue growth ({rev_growth:+.2f}%)."
            )
        if rsi_val is not None and rsi_val >= 70.0 and news_sent == "Positive":
            conflicts.append(
                f"News sentiment is Positive, but RSI-14 ({rsi_val}) signals short-term overbought conditions."
            )
        if (news.get("sentiment_breakdown") or {}).get("conflicting_signals"):
            conflicts.append("Recent news coverage contains mixed Positive and Negative headlines.")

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
                "implication": "Range-bound consolidation around moving averages with periodic earnings-driven swings.",
            },
            {
                "scenario": "Bear Case",
                "assumption": "Margin compression, macro headwinds, or technical breakdown below key SMAs.",
                "implication": f"Elevated drawdown exposure (historical max drawdown {max_dd if max_dd is not None else 'N/A'}%).",
            },
        ]

        limitations = list(fund.get("data_gaps") or []) + list(tech.get("data_limitations") or [])
        if news.get("status") == "UNAVAILABLE":
            limitations.append("Recent news feed was unavailable; news-driven event risks could not be assessed.")

        explanation = (
            f"Overall Risk Rating for {ticker} ({market}, {period}): {overall_risk}. "
            f"Annualized volatility is {annual_vol if annual_vol is not None else 'N/A'}%, "
            f"max drawdown is {max_dd if max_dd is not None else 'N/A'}%, "
            f"and 95% daily Value-at-Risk is {var_95_daily if var_95_daily is not None else 'N/A'}%. "
            f"Identified {len(risk_factors)} risk factor(s) and {len(conflicts)} cross-agent conflict(s)."
        )

        return {
            "agent_name": self.agent_name,
            "analyzed_at": analyzed_at,
            "ticker": ticker,
            "market": market,
            "period": period,
            "overall_risk_rating": overall_risk,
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
            "limitations": limitations,
            "explanation": explanation,
        }
