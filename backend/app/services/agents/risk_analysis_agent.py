from datetime import datetime, timezone
import math
from typing import Any, Dict, List, Optional
from app.schemas.agent_outputs import (
    FinancialAnalysisOutput,
    MarketResearchOutput,
    RiskAnalysisOutput,
    SentimentAnalysisOutput,
    TechnicalAnalysisOutput,
)
from app.schemas.market_data import StockMarketData

SECTOR_RISK_PROFILES: Dict[str, List[str]] = {
    "technology": [
        "Rapid technological obsolescence and intense AI/cloud capex cycles.",
        "Valuation multiple compression sensitivity to rising real interest rates.",
    ],
    "energy": [
        "Direct earnings cyclicality tied to global crude oil, gas, and refining spreads.",
        "Energy transition policy, carbon regulation, and geopolitical supply disruptions.",
    ],
    "financial services": [
        "Net interest margin compression and credit-cycle non-performing asset deterioration.",
        "Capital adequacy, central bank liquidity policy, and regulatory compliance shifts.",
    ],
    "consumer cyclical": [
        "Discretionary consumer demand sensitivity during inflationary or recessionary slowdowns.",
        "Input cost volatility, promotional pricing pressure, and supply-chain bottlenecks.",
    ],
    "automotive": [
        "Capital-intensive EV transition outlays and raw material/battery cost volatility.",
        "Cyclical auto financing demand sensitivity and emissions/safety compliance risk.",
    ],
    "consumer defensive": [
        "Raw agricultural/packaging commodity inflation compressing gross margins.",
        "Private-label competition and volume elasticity from rural/urban spending shifts.",
    ],
    "healthcare": [
        "Regulatory approval uncertainty, patent cliff exposure, and pricing controls.",
        "R&D clinical trial failure risk and product liability exposure.",
    ],
}


class RiskAnalysisAgent:
    """
    Specialist Agent acting as the Chief Risk Officer / Adversary.
    Ingests raw market data AND upstream outputs from Market Research, Financial,
    Technical, and Sentiment agents to compute realized volatility & max drawdown,
    assess financial & sector risks, detect inter-agent conflicts, audit stale/missing data,
    and model Base / Bearish / Severe-Stress scenarios.
    """
    AGENT_NAME = "Risk & Downside Analyst"

    @staticmethod
    def _compute_realized_volatility_and_drawdown(data: StockMarketData) -> tuple[Optional[float], Optional[float]]:
        tech = data.technicals
        ann_vol = getattr(tech, "annualized_volatility_pct", None)
        max_dd = getattr(tech, "max_drawdown_pct", None)

        if ann_vol is not None and max_dd is not None:
            return ann_vol, max_dd

        history = list(getattr(tech, "recent_history", None) or [])
        closes = [
            float(b["close"])
            for b in history
            if isinstance(b, dict) and isinstance(b.get("close"), (int, float)) and b["close"] > 0
        ]
        if len(closes) < 2:
            return ann_vol, max_dd

        if ann_vol is None and len(closes) >= 3:
            rets = [(closes[i] - closes[i - 1]) / closes[i - 1] for i in range(1, len(closes))]
            mean_r = sum(rets) / len(rets)
            var = sum((r - mean_r) ** 2 for r in rets) / (len(rets) - 1)
            ann_vol = round(math.sqrt(var) * math.sqrt(252) * 100.0, 2)

        if max_dd is None:
            peak = closes[0]
            worst_dd = 0.0
            for c in closes:
                if c > peak:
                    peak = c
                dd = (peak - c) / peak
                if dd > worst_dd:
                    worst_dd = dd
            max_dd = round(worst_dd * 100.0, 2)

        return ann_vol, max_dd

    @classmethod
    def analyze(
        cls,
        data: StockMarketData,
        market_output: Optional[MarketResearchOutput] = None,
        financial_output: Optional[FinancialAnalysisOutput] = None,
        technical_output: Optional[TechnicalAnalysisOutput] = None,
        sentiment_output: Optional[SentimentAnalysisOutput] = None,
    ) -> RiskAnalysisOutput:
        ticker = data.ticker
        funds = data.fundamentals
        price = data.price
        profile = data.profile
        tech = data.technicals
        curr_sym = "₹" if price.currency == "INR" else ("$" if price.currency == "USD" else f"{price.currency} ")

        key_findings: List[str] = []
        risk_factors: List[str] = []
        sector_risks: List[str] = []
        conflicting_findings: List[str] = []
        data_limitations: List[str] = []
        warnings: List[str] = []
        risk_points = 2.0
        confidence = 0.92

        # ---------------------------------------------------------------------
        # 1. Quantitative Volatility & Maximum Drawdown
        # ---------------------------------------------------------------------
        ann_vol, max_dd = cls._compute_realized_volatility_and_drawdown(data)
        if ann_vol is not None:
            if ann_vol >= 40.0:
                risk_points += 1.5
                factor = f"High Realized Volatility: Annualized price volatility of {ann_vol:.1f}% indicates wide return dispersion."
                risk_factors.append(factor)
                key_findings.append(factor)
            elif ann_vol >= 25.0:
                risk_points += 0.5
                key_findings.append(f"Moderate realized annualized volatility of {ann_vol:.1f}%.")
            else:
                key_findings.append(f"Contained realized annualized volatility of {ann_vol:.1f}%.")
        else:
            data_limitations.append("Historical volatility could not be calculated (insufficient closing price history).")
            confidence -= 0.05

        if max_dd is not None:
            if max_dd >= 25.0:
                risk_points += 1.5
                factor = f"Severe Historical Drawdown: Stock experienced a peak-to-trough decline of {max_dd:.1f}% during the analyzed window."
                risk_factors.append(factor)
                key_findings.append(factor)
            elif max_dd >= 15.0:
                risk_points += 0.5
                key_findings.append(f"Observed historical maximum drawdown of {max_dd:.1f}%.")
            else:
                key_findings.append(f"Resilient price floor with a maximum historical drawdown of {max_dd:.1f}%.")
        else:
            data_limitations.append("Maximum drawdown is uncalculated due to limited historical price series.")

        # ---------------------------------------------------------------------
        # 2. Financial Risks (from FinancialAnalysisOutput + Fundamentals)
        # ---------------------------------------------------------------------
        pe = (
            financial_output.supporting_data.get("pe_ratio")
            if financial_output and financial_output.supporting_data.get("pe_ratio") is not None
            else funds.pe_ratio
        )
        val_status = financial_output.valuation_status if financial_output else None
        if pe is not None:
            if pe > 50 or val_status == "OVERVALUED":
                risk_points += 2.0
                factor = f"Valuation Stretch: P/E ratio of {pe:.1f}x leaves minimal margin of safety against earnings disappointments."
                risk_factors.append(factor)
                key_findings.append(factor)
            elif pe > 30:
                risk_points += 0.8
                factor = f"Premium Valuation: P/E ratio of {pe:.1f}x prices in sustained high growth expectations."
                risk_factors.append(factor)
        else:
            risk_points += 1.8
            factor = "Earnings Uncertainty / Unprofitability: Trailing P/E is unavailable or negative."
            risk_factors.append(factor)
            key_findings.append(factor)

        debt_to_equity = (
            financial_output.supporting_data.get("debt_to_equity")
            if financial_output and financial_output.supporting_data.get("debt_to_equity") is not None
            else funds.debt_to_equity
        )
        solvency_risk = financial_output.solvency_risk if financial_output else None
        if debt_to_equity is not None:
            if debt_to_equity > 150 or solvency_risk == "HIGH":
                risk_points += 2.2
                factor = f"High Debt Leverage: Debt-to-Equity of {debt_to_equity:.1f}% heightens refinancing and interest-rate sensitivity."
                risk_factors.append(factor)
                key_findings.append(factor)
            elif debt_to_equity > 80:
                risk_points += 0.8
                factor = f"Moderate Leverage: Debt-to-Equity of {debt_to_equity:.1f}% warrants debt service monitoring."
                risk_factors.append(factor)
        else:
            msg = "Debt-to-Equity leverage ratio was missing; balance sheet solvency risk is partially unquantified."
            warnings.append(msg)
            data_limitations.append(msg)
            confidence -= 0.08

        fcf = funds.free_cash_flow
        if fcf is not None and fcf < 0:
            risk_points += 1.8
            factor = f"Cash Burn Risk: Negative free cash flow ({curr_sym}{fcf:,.0f}) may require external capital raises."
            risk_factors.append(factor)
            key_findings.append(factor)

        rev_growth = funds.revenue_growth
        if rev_growth is not None and rev_growth < 0:
            risk_points += 1.2
            factor = f"Top-Line Contraction: Revenue declined by {rev_growth * 100:.1f}% year-over-year."
            risk_factors.append(factor)
            key_findings.append(factor)

        # Beta Volatility
        beta = profile.beta
        if beta is not None:
            if beta > 1.4:
                risk_points += 1.2
                factor = f"Elevated Systematic Beta: Beta of {beta:.2f} amplifies equity market drawdowns."
                risk_factors.append(factor)
                key_findings.append(factor)
        else:
            msg = "Systematic Beta coefficient is unlisted by provider."
            warnings.append(msg)
            data_limitations.append(msg)
            confidence -= 0.04

        # ---------------------------------------------------------------------
        # 3. Sector-Related Risk Assessment (via MarketResearchOutput / Profile)
        # ---------------------------------------------------------------------
        sector = (market_output.sector if market_output else None) or profile.sector
        industry = (market_output.industry if market_output else None) or profile.industry
        if sector:
            matched_sector_risks = SECTOR_RISK_PROFILES.get(sector.strip().lower())
            if matched_sector_risks:
                sector_risks.extend(matched_sector_risks)
            else:
                sector_risks.append(
                    f"Sector Exposure ({sector}): Competitive positioning in {industry or sector} faces macro demand and regulatory cycles."
                )
            key_findings.append(f"Sector Risk ({sector}): {sector_risks[0]}")
        else:
            msg = "Sector and industry metadata unavailable; sector-specific cyclical risks cannot be mapped precisely."
            sector_risks.append(msg)
            data_limitations.append(msg)

        # ---------------------------------------------------------------------
        # 4. Cross-Agent Conflict Detection (evaluating Market, Fin, Tech, Sent)
        # ---------------------------------------------------------------------
        trend = technical_output.trend_direction if technical_output else tech.trend_signal
        momentum = technical_output.momentum_state if technical_output else None
        if trend == "BEARISH":
            risk_points += 0.8
            factor = "Technical Breakdown Risk: Price trend remains below moving average benchmarks."
            risk_factors.append(factor)
            key_findings.append(factor)

        if financial_output and technical_output:
            if financial_output.valuation_status == "UNDERVALUED" and technical_output.trend_direction == "BEARISH":
                conflicting_findings.append(
                    "Fundamental vs Technical Conflict: Fundamentals look undervalued while price remains in a bearish downtrend (potential value trap)."
                )
            elif financial_output.valuation_status == "OVERVALUED" and technical_output.trend_direction == "BULLISH":
                conflicting_findings.append(
                    "Fundamental vs Technical Conflict: Price trades in a bullish trend despite stretched overvalued multiples (crowded momentum risk)."
                )

        if sentiment_output:
            sent_label = sentiment_output.sentiment_label
            if sentiment_output.conflicting_news_detected:
                conflicting_findings.append(
                    "Sentiment Conflict: Financial news feed contains competing positive and negative headlines."
                )
            if "BULLISH" in sent_label and trend == "BEARISH":
                conflicting_findings.append(
                    f"Sentiment vs Technical Conflict: Media tone is {sent_label.replace('_', ' ').lower()} while chart trend is bearish."
                )
            elif "BEARISH" in sent_label and financial_output and financial_output.valuation_status == "UNDERVALUED":
                conflicting_findings.append(
                    f"Sentiment vs Valuation Conflict: Headlines lean {sent_label.replace('_', ' ').lower()} despite undervalued fundamental multiples."
                )

        if market_output and ann_vol is not None and profile.beta is not None:
            if profile.beta < 0.8 and ann_vol > 32.0:
                conflicting_findings.append(
                    f"Risk Profile Conflict: Low reported Beta ({profile.beta:.2f}) diverges from elevated realized volatility ({ann_vol:.1f}%)."
                )

        if conflicting_findings:
            risk_points += min(1.0, 0.4 * len(conflicting_findings))
            key_findings.extend(conflicting_findings)

        # ---------------------------------------------------------------------
        # 5. Missing & Outdated Data Audit (Freshness + Upstream Agent Caveats)
        # ---------------------------------------------------------------------
        if data.fetched_at:
            try:
                fetched_dt = datetime.fromisoformat(str(data.fetched_at).replace("Z", "+00:00"))
                age_hours = (datetime.now(timezone.utc) - fetched_dt).total_seconds() / 3600.0
                if age_hours > 24.0:
                    msg = f"Potentially outdated market snapshot (retrieved {age_hours:.1f} hours ago)."
                    data_limitations.append(msg)
                    warnings.append(msg)
            except Exception:
                data_limitations.append("Unable to parse market data retrieval timestamp for freshness check.")
        else:
            data_limitations.append("Market data timestamp (fetched_at) is missing.")

        history = list(getattr(tech, "recent_history", None) or [])
        if history:
            last_bar_date = history[-1].get("date")
            if last_bar_date:
                try:
                    last_dt = datetime.strptime(str(last_bar_date)[:10], "%Y-%m-%d").replace(tzinfo=timezone.utc)
                    days_stale = (datetime.now(timezone.utc) - last_dt).days
                    if days_stale > 7:
                        msg = f"Historical price series may be outdated (latest trading bar: {last_bar_date}, {days_stale} days old)."
                        data_limitations.append(msg)
                        warnings.append(msg)
                except Exception:
                    pass

        dq = getattr(data, "data_quality", None)
        if dq:
            for warn in getattr(dq, "validation_warnings", []):
                data_limitations.append(f"Data Validation: {warn}")
            missing = getattr(dq, "missing_fields", [])
            if missing:
                data_limitations.append(f"Missing market metrics: {', '.join(missing)}.")

        for upstream_name, upstream_obj in (
            ("Market Research", market_output),
            ("Financial Analysis", financial_output),
            ("Technical Analysis", technical_output),
            ("Sentiment Analysis", sentiment_output),
        ):
            if upstream_obj is not None:
                if upstream_obj.confidence_level == 0.0:
                    msg = f"{upstream_name} agent failed or produced incomplete output (confidence 0.0)."
                    data_limitations.append(msg)
                    warnings.append(msg)
                    confidence -= 0.12

        # Final Risk Score & Tier
        final_risk_score = round(max(1.0, min(9.5, risk_points)), 1)
        if final_risk_score >= 7.5:
            risk_level = "CRITICAL"
        elif final_risk_score >= 5.5:
            risk_level = "HIGH"
        elif final_risk_score >= 3.5:
            risk_level = "MODERATE"
        else:
            risk_level = "LOW"

        # ---------------------------------------------------------------------
        # 6. Base, Bearish, and Severe-Stress Scenario Analysis
        # ---------------------------------------------------------------------
        current_price = price.current_price or 0.0
        support = tech.support_level or (round(current_price * 0.85, 2) if current_price > 0 else 0.0)
        vol_sigma = ann_vol if ann_vol is not None else 25.0

        # Base case: current trend drift calibrated cleanly without fabricating targets when price is 0
        base_upside_pct = round(min(15.0, max(-5.0, (vol_sigma * 0.25) if trend != "BEARISH" else -2.0)), 1)
        bear_drop_pct = round(((current_price - support) / current_price * 100), 1) if current_price > 0 and support < current_price else round(min(30.0, max(12.0, vol_sigma * 0.65)), 1)
        severe_drop_pct = round(min(60.0, max(bear_drop_pct + 10.0, max_dd or 0.0, vol_sigma * 1.15)), 1)

        base_price = round(current_price * (1 + base_upside_pct / 100.0), 2) if current_price > 0 else None
        bear_price = round(current_price * (1 - bear_drop_pct / 100.0), 2) if current_price > 0 else None
        severe_price = round(current_price * (1 - severe_drop_pct / 100.0), 2) if current_price > 0 else None

        primary_threat = risk_factors[0] if risk_factors else "macroeconomic demand slowdown"
        bear_case = (
            f"In a bearish downside scenario driven by {primary_threat.lower()}, {ticker} could experience "
            f"valuation compression towards its 6-month support channel near {curr_sym}{support:.2f} (~{bear_drop_pct}% downside). "
            f"Under a severe-stress tail shock ({severe_drop_pct:.1f}% drawdown to {curr_sym}{(severe_price or 0.0):.2f}), "
            f"leverage constraints and sector multiple contraction would dominate returns."
        )

        scenarios: Dict[str, Any] = {
            "base_case": {
                "label": "Base Case",
                "expected_return_pct": base_upside_pct,
                "projected_price": base_price,
                "currency": price.currency,
                "drivers": "Steady earnings delivery within historical volatility bounds and sector trends.",
            },
            "bear_case": {
                "label": "Bearish Case",
                "expected_return_pct": -bear_drop_pct,
                "projected_price": bear_price,
                "currency": price.currency,
                "drivers": primary_threat,
            },
            "severe_stress_case": {
                "label": "Severe Stress Case",
                "expected_return_pct": -severe_drop_pct,
                "projected_price": severe_price,
                "currency": price.currency,
                "drivers": f"Tail macro shock / sector downturn reflecting {vol_sigma:.1f}% annualized volatility and historical drawdown stress.",
            },
        }

        narrative = (
            f"Risk analysis classifies {ticker} as a {risk_level} risk investment (Risk Score: {final_risk_score}/10). "
            f"Evaluated financial leverage, {sector or 'broad market'} sector exposures, "
            f"and {len(conflicting_findings)} cross-agent conflict(s) across upstream specialists."
        )

        supporting_data = {
            "currency": price.currency,
            "risk_score": final_risk_score,
            "risk_level": risk_level,
            "factors_count": len(risk_factors),
            "historical_volatility_pct": ann_vol,
            "max_drawdown_pct": max_dd,
            "debt_to_equity": debt_to_equity,
            "beta": beta,
            "pe_ratio": pe,
            "sector": sector,
            "sector_risks": sector_risks,
            "conflicting_findings": conflicting_findings,
            "data_limitations": data_limitations,
            "scenarios": scenarios,
            "estimated_downside_support": support,
        }

        return RiskAnalysisOutput(
            agent_name=cls.AGENT_NAME,
            risk_level=risk_level,
            risk_score=final_risk_score,
            primary_risk_factors=risk_factors,
            bear_case_scenario=bear_case,
            historical_volatility_pct=ann_vol,
            max_drawdown_pct=max_dd,
            sector_risks=sector_risks,
            conflicting_findings=conflicting_findings,
            data_limitations=data_limitations,
            scenarios=scenarios,
            analysis=narrative,
            key_findings=key_findings,
            supporting_data=supporting_data,
            warnings_and_limitations=warnings,
            confidence_level=round(max(0.1, min(1.0, confidence)), 2),
        )

