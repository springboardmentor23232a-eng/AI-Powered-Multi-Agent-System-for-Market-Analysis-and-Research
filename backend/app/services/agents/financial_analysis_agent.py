from typing import Any, Dict, List, Optional
from app.schemas.agent_outputs import FinancialAnalysisOutput
from app.schemas.market_data import StockMarketData


class FinancialAnalysisAgent:
    """
    Specialist Agent responsible for fundamental analysis:
    self-computed P/E, P/B, ROE from audited financial statements, multi-year
    revenue/earnings/cash-flow comparison, operating & gross margin quality,
    debt & solvency resilience, and sector peer benchmarking.
    """
    AGENT_NAME = "Financial & Valuation Analyst"

    @classmethod
    def analyze(cls, data: StockMarketData) -> FinancialAnalysisOutput:
        ticker = data.ticker
        funds = data.fundamentals
        price_info = data.price
        stmts = getattr(data, "financial_statements", None)
        peers = getattr(data, "peer_comparison", None) or []

        key_findings: List[str] = []
        warnings: List[str] = []
        health_score_points = 50.0
        available_metrics_count = 0
        confidence = 0.95

        curr_sym = "₹" if price_info.currency == "INR" else ("$" if price_info.currency == "USD" else f"{price_info.currency} ")
        current_price = price_info.current_price
        market_cap = price_info.market_cap

        # ---------------------------------------------------------------------
        # 1. Calculate P/E, P/B, and ROE directly from underlying statements/data
        # ---------------------------------------------------------------------
        eps = funds.eps
        net_income = funds.net_income
        equity = funds.stockholders_equity
        bvps = funds.book_value_per_share
        shares = funds.shares_outstanding

        # Compute P/E where price & positive EPS are available; otherwise validate vs provider
        pe_calculated: Optional[float] = None
        pe_source = "Unavailable"
        if current_price and eps and eps > 0:
            pe_calculated = round(current_price / eps, 2)
            pe_source = "Calculated (Price / EPS)"
        elif current_price and net_income and shares and shares > 0 and net_income > 0:
            computed_eps = net_income / shares
            if computed_eps > 0:
                pe_calculated = round(current_price / computed_eps, 2)
                pe_source = "Calculated (Price / Computed EPS)"

        pe = pe_calculated if pe_calculated is not None else funds.pe_ratio
        if pe_calculated is None and funds.pe_ratio is not None:
            pe_source = "Market Provider"

        # Compute P/B where price & BVPS or Market Cap & Equity are available
        pb_calculated: Optional[float] = None
        pb_source = "Unavailable"
        if current_price and bvps and bvps > 0:
            pb_calculated = round(current_price / bvps, 2)
            pb_source = "Calculated (Price / BVPS)"
        elif market_cap and equity and equity > 0:
            pb_calculated = round(market_cap / equity, 2)
            pb_source = "Calculated (Market Cap / Stockholders Equity)"
        elif current_price and equity and shares and shares > 0 and equity > 0:
            pb_calculated = round(current_price / (equity / shares), 2)
            pb_source = "Calculated (Price / Equity per Share)"

        pb = pb_calculated if pb_calculated is not None else funds.price_to_book
        if pb_calculated is None and funds.price_to_book is not None:
            pb_source = "Market Provider"

        # Compute ROE = Net Income / Stockholders Equity
        roe_calculated: Optional[float] = None
        roe_source = "Unavailable"
        if net_income is not None and equity and equity > 0:
            roe_calculated = round(net_income / equity, 4)
            roe_source = "Calculated (Net Income / Stockholders Equity)"
        elif funds.return_on_equity is not None:
            roe_source = "Market Provider"

        roe = roe_calculated if roe_calculated is not None else funds.return_on_equity

        # Valuation P/E evaluation
        fwd_pe = funds.forward_pe
        if pe is not None:
            available_metrics_count += 1
            if pe > 45:
                val_status = "OVERVALUED"
                key_findings.append(f"Trailing P/E of {pe:.1f}x ({pe_source}) indicates a premium valuation relative to market benchmarks.")
                health_score_points -= 5
            elif pe < 15:
                val_status = "UNDERVALUED"
                key_findings.append(f"Low trailing P/E of {pe:.1f}x ({pe_source}) suggests value territory.")
                health_score_points += 10
            else:
                val_status = "FAIRLY_VALUED"
                key_findings.append(f"Trailing P/E of {pe:.1f}x ({pe_source}) reflects reasonable valuation pricing.")
                health_score_points += 5
        else:
            val_status = "SPECULATIVE"
            warnings.append("Trailing P/E is unavailable or negative due to missing/negative earnings.")
            confidence -= 0.15

        if fwd_pe is not None and pe is not None:
            available_metrics_count += 1
            if fwd_pe < pe:
                key_findings.append(f"Forward P/E of {fwd_pe:.1f}x vs trailing {pe:.1f}x signals expected earnings expansion.")
                health_score_points += 5
            else:
                key_findings.append(f"Forward P/E of {fwd_pe:.1f}x suggests potential near-term earnings compression.")
                health_score_points -= 5

        if pb is not None:
            available_metrics_count += 1
            if pb > 10:
                key_findings.append(f"Price-to-Book ratio of {pb:.2f}x ({pb_source}) prices substantial intangible equity value.")
            elif pb < 2.0:
                key_findings.append(f"Conservative Price-to-Book ratio of {pb:.2f}x ({pb_source}) provides tangible asset support.")
                health_score_points += 3
            else:
                key_findings.append(f"Price-to-Book ratio stands at {pb:.2f}x ({pb_source}).")
        else:
            warnings.append("Price-to-Book ratio could not be computed due to missing stockholders' equity/BVPS data.")

        if roe is not None:
            available_metrics_count += 1
            roe_pct = roe * 100.0
            if roe_pct >= 20.0:
                key_findings.append(f"Strong Return on Equity (ROE) of {roe_pct:.1f}% ({roe_source}) reflects superior capital efficiency.")
                health_score_points += 8
            elif roe_pct >= 10.0:
                key_findings.append(f"Solid Return on Equity (ROE) of {roe_pct:.1f}% ({roe_source}).")
                health_score_points += 4
            elif roe_pct > 0:
                key_findings.append(f"Modest Return on Equity (ROE) of {roe_pct:.1f}% ({roe_source}).")
            else:
                key_findings.append(f"Negative Return on Equity ({roe_pct:.1f}%) signals value erosion on equity capital.")
                health_score_points -= 8
        else:
            warnings.append("Return on Equity (ROE) could not be computed due to unavailable Net Income or Equity.")
            confidence -= 0.05

        # ---------------------------------------------------------------------
        # 2. Profitability Margins (Net, Operating, Gross — from info or statements)
        # ---------------------------------------------------------------------
        inc_rows = stmts.income_statement if stmts else []
        latest_inc = inc_rows[0] if inc_rows else {}

        net_margin = funds.profit_margins
        if net_margin is None and latest_inc.get("net_income") is not None and latest_inc.get("total_revenue"):
            net_margin = round(latest_inc["net_income"] / latest_inc["total_revenue"], 4)

        op_margin = funds.operating_margins
        if op_margin is None and latest_inc.get("operating_income") is not None and latest_inc.get("total_revenue"):
            op_margin = round(latest_inc["operating_income"] / latest_inc["total_revenue"], 4)

        sec_str = str(getattr(data.profile, "sector", "") or "").lower()
        ind_str = str(getattr(data.profile, "industry", "") or "").lower()
        is_financial_institution = (
            "financial" in sec_str
            or any(tok in ind_str for tok in ("bank", "insurance", "credit", "capital markets"))
        )

        gross_margin = funds.gross_margins
        if gross_margin is None and latest_inc.get("gross_profit") is not None and latest_inc.get("total_revenue"):
            gross_margin = round(latest_inc["gross_profit"] / latest_inc["total_revenue"], 4)
        # Never report a false 0.0% gross margin for banks/financials or when COGS/Gross Profit is unseparated
        if gross_margin is not None and gross_margin == 0.0 and (is_financial_institution or latest_inc.get("gross_profit") is None):
            gross_margin = None

        if net_margin is not None:
            available_metrics_count += 1
            if net_margin > 0.20:
                profit_grade = "HIGH"
                health_score_points += 12
                key_findings.append(f"Strong net profit margin of {net_margin * 100:.1f}% indicates durable pricing power.")
            elif net_margin > 0.08:
                profit_grade = "MODERATE"
                health_score_points += 8
                key_findings.append(f"Healthy net margin of {net_margin * 100:.1f}%.")
            elif net_margin > 0:
                profit_grade = "LOW"
                health_score_points += 2
                key_findings.append(f"Slim net margin of {net_margin * 100:.1f}%, leaving limited buffer against cost inflation.")
            else:
                profit_grade = "NEGATIVE"
                health_score_points -= 12
                key_findings.append(f"Negative net profit margin ({net_margin * 100:.1f}%) highlights operational unprofitability.")
        else:
            profit_grade = "MODERATE"
            warnings.append("Profit margin data is not disclosed.")
            confidence -= 0.10

        if op_margin is not None or gross_margin is not None:
            margin_parts = []
            if gross_margin is not None:
                margin_parts.append(f"Gross Margin: {gross_margin * 100:.1f}%")
            if op_margin is not None:
                margin_parts.append(f"Operating Margin: {op_margin * 100:.1f}%")
            key_findings.append(f"Operational profitability profile — {', '.join(margin_parts)}.")

        # ---------------------------------------------------------------------
        # 3. Revenue, Earnings & Multi-Year Statement Comparison
        # ---------------------------------------------------------------------
        total_revenue = funds.total_revenue or latest_inc.get("total_revenue")
        ebitda = funds.ebitda or latest_inc.get("ebitda")
        inapplicable_metrics: List[str] = []
        if is_financial_institution:
            if gross_margin is None:
                inapplicable_metrics.append("gross_margins")
            if ebitda is None:
                inapplicable_metrics.append("ebitda")
            key_findings.append(
                f"Banking / Financial Institution sector ({data.profile.industry or data.profile.sector}): conventional Gross Margin and EBITDA are not applicable; evaluation prioritizes P/E, P/B, ROE, Net Margin, and Revenue."
            )
        rev_growth = funds.revenue_growth
        earnings_growth = funds.earnings_growth

        historical_comparison: List[Dict[str, Any]] = []
        yoy_revenue_change_pct: Optional[float] = None
        yoy_earnings_change_pct: Optional[float] = None

        if inc_rows:
            for r in inc_rows:
                historical_comparison.append({
                    "period": r.get("period"),
                    "total_revenue": r.get("total_revenue"),
                    "operating_income": r.get("operating_income"),
                    "net_income": r.get("net_income"),
                })

            if len(inc_rows) >= 2:
                rev_latest = inc_rows[0].get("total_revenue")
                rev_prev = inc_rows[1].get("total_revenue")
                if rev_latest is not None and rev_prev and rev_prev > 0:
                    yoy_revenue_change_pct = round(((rev_latest - rev_prev) / rev_prev) * 100, 2)

                ni_latest = inc_rows[0].get("net_income")
                ni_prev = inc_rows[1].get("net_income")
                if ni_latest is not None and ni_prev and abs(ni_prev) > 0:
                    yoy_earnings_change_pct = round(((ni_latest - ni_prev) / abs(ni_prev)) * 100, 2)

                if yoy_revenue_change_pct is not None:
                    rev_scale_str = f"{curr_sym}{total_revenue:,.0f}" if total_revenue else "N/A"
                    key_findings.append(
                        f"Multi-year income statement: Latest fiscal revenue {rev_scale_str} "
                        f"({yoy_revenue_change_pct:+.1f}% YoY vs {inc_rows[1].get('period')})."
                    )
                if yoy_earnings_change_pct is not None:
                    key_findings.append(
                        f"Bottom-line earnings trend: Net income changed {yoy_earnings_change_pct:+.1f}% YoY across audited periods."
                    )
        else:
            warnings.append("Multi-period audited financial statements were unavailable; analysis relied on trailing summary metrics.")
            confidence -= 0.05

        effective_rev_growth = rev_growth if rev_growth is not None else (yoy_revenue_change_pct / 100.0 if yoy_revenue_change_pct is not None else None)
        if effective_rev_growth is not None:
            available_metrics_count += 1
            growth_pct = effective_rev_growth * 100
            if growth_pct > 15:
                key_findings.append(f"Robust top-line revenue growth of {growth_pct:.1f}% year-over-year.")
                health_score_points += 8
            elif growth_pct > 0:
                key_findings.append(f"Modest revenue growth of {growth_pct:.1f}% year-over-year.")
                health_score_points += 4
            else:
                key_findings.append(f"Revenue contracted by {growth_pct:.1f}% year-over-year.")
                health_score_points -= 8
        else:
            warnings.append("Revenue growth data is not reported.")
            confidence -= 0.05

        if earnings_growth is not None:
            key_findings.append(f"Reported quarterly earnings growth rate: {earnings_growth * 100:+.1f}%.")

        # ---------------------------------------------------------------------
        # 4. Solvency, Net Debt, Current Ratio & Cash Flow Stability
        # ---------------------------------------------------------------------
        bal_rows = stmts.balance_sheet if stmts else []
        latest_bal = bal_rows[0] if bal_rows else {}

        total_cash = funds.total_cash if funds.total_cash is not None else latest_bal.get("total_cash")
        total_debt = funds.total_debt if funds.total_debt is not None else latest_bal.get("total_debt")

        debt_to_equity = funds.debt_to_equity
        if debt_to_equity is None and total_debt is not None and equity and equity > 0:
            debt_to_equity = round((total_debt / equity) * 100.0, 2)

        net_debt = (total_debt - total_cash) if (total_debt is not None and total_cash is not None) else None
        current_ratio: Optional[float] = None
        if latest_bal.get("current_assets") and latest_bal.get("current_liabilities"):
            if latest_bal["current_liabilities"] > 0:
                current_ratio = round(latest_bal["current_assets"] / latest_bal["current_liabilities"], 2)

        if debt_to_equity is not None:
            available_metrics_count += 1
            if debt_to_equity < 50:
                solvency_risk = "LOW"
                health_score_points += 8
                key_findings.append(f"Conservative balance sheet with Debt-to-Equity ratio of {debt_to_equity:.1f}%.")
            elif debt_to_equity < 150:
                solvency_risk = "MODERATE"
                health_score_points += 2
                key_findings.append(f"Manageable debt burden with Debt-to-Equity of {debt_to_equity:.1f}%.")
            else:
                solvency_risk = "HIGH"
                health_score_points -= 12
                key_findings.append(f"Elevated balance sheet leverage (Debt-to-Equity: {debt_to_equity:.1f}%).")
        else:
            solvency_risk = "INSUFFICIENT_DATA"
            warnings.append("Debt-to-Equity leverage metric is unavailable.")
            confidence -= 0.10

        if net_debt is not None:
            if net_debt < 0:
                key_findings.append(f"Net cash balance sheet position of {curr_sym}{abs(net_debt):,.0f} cushions downturns.")
            else:
                key_findings.append(f"Net debt obligation stands at {curr_sym}{net_debt:,.0f} (Current Ratio: {current_ratio if current_ratio is not None else 'N/A'}).")

        fcf = funds.free_cash_flow
        if fcf is not None:
            available_metrics_count += 1
            if fcf > 0:
                key_findings.append(f"Positive free cash flow generation of {curr_sym}{fcf:,.0f}, supporting capital returns and reinvestment.")
                health_score_points += 8
            else:
                key_findings.append(f"Negative free cash flow generation ({curr_sym}{fcf:,.0f}), requiring external financing or cash reserves.")
                health_score_points -= 8
        else:
            warnings.append("Free cash flow figures are unlisted.")
            confidence -= 0.05

        # ---------------------------------------------------------------------
        # 5. Automated Sector Peer Benchmarking (when real peer data exists)
        # ---------------------------------------------------------------------
        peer_summary: Optional[Dict[str, Any]] = None
        if peers:
            peer_pes = [p["pe_ratio"] for p in peers if p.get("pe_ratio") is not None and p["pe_ratio"] > 0]
            peer_pbs = [p["price_to_book"] for p in peers if p.get("price_to_book") is not None and p["price_to_book"] > 0]
            peer_roes = [p["roe"] for p in peers if p.get("roe") is not None]
            avg_peer_pe = round(sum(peer_pes) / len(peer_pes), 2) if peer_pes else None
            avg_peer_pb = round(sum(peer_pbs) / len(peer_pbs), 2) if peer_pbs else None
            avg_peer_roe = round(sum(peer_roes) / len(peer_roes), 4) if peer_roes else None
            peer_names = ", ".join(p["ticker"] for p in peers)

            if avg_peer_pe is not None and pe is not None:
                rel = "discount" if pe < avg_peer_pe else "premium"
                key_findings.append(
                    f"Sector peer comparison vs {peer_names}: {ticker} trades at {pe:.1f}x P/E vs peer average {avg_peer_pe:.1f}x ({rel})."
                )
            else:
                key_findings.append(f"Benchmarked against sector peers: {peer_names}.")

            peer_summary = {
                "peers": peers,
                "peer_avg_pe": avg_peer_pe,
                "peer_avg_pb": avg_peer_pb,
                "peer_avg_roe": avg_peer_roe,
            }

        # Compute Final Health Score
        final_health_score = round(max(5.0, min(95.0, health_score_points)), 1)
        if available_metrics_count < 2:
            val_status = "INSUFFICIENT_DATA"
            final_health_score = None
            confidence = 0.20

        narrative = (
            f"Financial analysis for {ticker} indicates a {val_status.replace('_', ' ').lower()} profile "
            f"with a {profit_grade.lower()} profitability rating and {solvency_risk.lower()} solvency risk."
        )
        if roe is not None:
            narrative += f" Computed Return on Equity is {roe * 100:.1f}%."
        if yoy_revenue_change_pct is not None:
            narrative += f" Audited statements reflect {yoy_revenue_change_pct:+.1f}% YoY revenue movement."

        supporting_data = {
            "pe_ratio": pe,
            "pe_calculated": pe_calculated,
            "pe_source": pe_source,
            "forward_pe": fwd_pe,
            "price_to_book": pb,
            "pb_calculated": pb_calculated,
            "pb_source": pb_source,
            "return_on_equity": roe,
            "roe_calculated": roe_calculated,
            "roe_source": roe_source,
            "eps": eps,
            "book_value_per_share": bvps,
            "profit_margins": net_margin,
            "operating_margins": op_margin,
            "gross_margins": gross_margin,
            "total_revenue": total_revenue,
            "ebitda": ebitda,
            "revenue_growth": rev_growth,
            "earnings_growth": earnings_growth,
            "yoy_revenue_change_pct": yoy_revenue_change_pct,
            "yoy_earnings_change_pct": yoy_earnings_change_pct,
            "debt_to_equity": debt_to_equity,
            "net_debt": net_debt,
            "current_ratio": current_ratio,
            "total_cash": total_cash,
            "total_debt": total_debt,
            "free_cash_flow": fcf,
            "dividend_yield": funds.dividend_yield,
            "is_financial_institution": is_financial_institution,
            "inapplicable_metrics": inapplicable_metrics,
            "historical_comparison": historical_comparison,
            "financial_statements": stmts.model_dump() if stmts else {},
            "peer_comparison": peer_summary or {"peers": []},
        }

        return FinancialAnalysisOutput(
            agent_name=cls.AGENT_NAME,
            valuation_status=val_status,
            financial_health_score=final_health_score,
            profitability_grade=profit_grade,
            solvency_risk=solvency_risk,
            analysis=narrative,
            key_findings=key_findings,
            supporting_data=supporting_data,
            warnings_and_limitations=warnings,
            confidence_level=round(max(0.1, min(1.0, confidence)), 2),
        )

