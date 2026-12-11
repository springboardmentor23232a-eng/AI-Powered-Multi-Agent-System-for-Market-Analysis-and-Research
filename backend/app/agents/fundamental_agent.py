import datetime
import logging
import math
from typing import Dict, Any, List, Optional
import yfinance as yf
from app.agents.base_agent import BaseAgent
from app.services.market_data import resolve_symbol, search_stocks_live

logger = logging.getLogger(__name__)


def _safe_float(val: Any) -> Optional[float]:
    """Converts value to float if valid and finite, else returns None."""
    if val is None:
        return None
    try:
        f = float(val)
        if math.isnan(f) or math.isinf(f):
            return None
        return f
    except (TypeError, ValueError):
        return None


def _extract_statement_row(df, candidate_names: List[str]) -> Dict[str, Optional[float]]:
    """Extracts a row from a yfinance DataFrame matching any candidate row label."""
    if df is None or df.empty:
        return {}
    index_map = {str(idx).strip().lower(): idx for idx in df.index}
    matched_idx = None
    for name in candidate_names:
        if name.lower() in index_map:
            matched_idx = index_map[name.lower()]
            break
    if matched_idx is None:
        return {}
    row = df.loc[matched_idx]
    out: Dict[str, Optional[float]] = {}
    for col, val in row.items():
        col_key = col.strftime("%Y-%m-%d") if hasattr(col, "strftime") else str(col)[:10]
        out[col_key] = _safe_float(val)
    return out


class FundamentalAnalysisAgent(BaseAgent):
    """
    Module 3: Fundamental Analysis Agent
    - Revenue and earnings analysis (Income Statement + YoY growth)
    - Profitability analysis (Gross, Operating, Net Margins, ROE, ROA)
    - Debt and financial stability analysis (Debt/Equity, Current/Quick Ratios, Cash vs Debt)
    - Financial ratios (P/E, P/B, ROE) computed/verified when data is available (zero fake defaults)
    - Historical multi-year financial performance comparison
    - Dynamic peer comparison where comparable data is available
    - Identification of missing or inconsistent financial information
    """

    def __init__(self):
        super().__init__(name="Fundamental Analysis Agent")

    def _get_dynamic_peers(
        self,
        industry: str,
        sector: str,
        current_ticker: str,
        market: str,
    ) -> List[Dict[str, Any]]:
        """
        Dynamically discovers comparable peers via live Yahoo Finance search
        matching the same industry/sector and exchange market (zero static peer lists).
        """
        clean_curr = current_ticker.strip().upper().replace(".NS", "").replace(".BO", "")
        market_upper = market.strip().upper()

        candidates: List[Dict[str, str]] = []
        queries = [q for q in [industry, sector] if q and q not in ("Diversified", "Equities", "N/A")]
        for q in queries:
            try:
                found = search_stocks_live(q, market=market_upper, limit=8)
                for item in found:
                    t_clean = item["ticker"].upper()
                    if t_clean != clean_curr and not any(c["ticker"] == t_clean for c in candidates):
                        candidates.append(item)
                if len(candidates) >= 5:
                    break
            except Exception as e:
                logger.warning(f"Dynamic peer search notice for '{q}': {e}")

        peers_data: List[Dict[str, Any]] = []
        for cand in candidates:
            if len(peers_data) >= 3:
                break
            p_sym = cand["resolved_symbol"]
            try:
                p_tick = yf.Ticker(p_sym)
                p_fast = p_tick.fast_info
                p_info = p_tick.info or {}

                pe = _safe_float(p_info.get("trailingPE"))
                pb = _safe_float(p_info.get("priceToBook"))
                roe_raw = _safe_float(p_info.get("returnOnEquity"))
                mcap = _safe_float(getattr(p_fast, "market_cap", None)) or _safe_float(p_info.get("marketCap"))
                comp_name = p_info.get("shortName") or p_info.get("longName") or cand.get("company_name") or cand["ticker"]

                peers_data.append({
                    "ticker": cand["ticker"],
                    "company_name": comp_name,
                    "pe_ratio": round(pe, 2) if pe is not None else None,
                    "pb_ratio": round(pb, 2) if pb is not None else None,
                    "market_cap": round(mcap, 2) if mcap is not None else None,
                    "roe": round(roe_raw * 100, 2) if roe_raw is not None else None,
                })
            except Exception as e:
                logger.warning(f"Failed to fetch live peer metrics for {p_sym}: {e}")

        return peers_data

    def analyze(self, ticker: str, market: str = "NSE", period: str = "1y", **kwargs) -> Dict[str, Any]:
        resolved = resolve_symbol(ticker, market)
        now_str = datetime.datetime.now(datetime.timezone.utc).isoformat()

        try:
            yf_ticker = yf.Ticker(resolved)
            fast = yf_ticker.fast_info
            info: Dict[str, Any] = {}
            try:
                info = yf_ticker.info or {}
            except Exception:
                info = {}

            # Fetch multi-year statements safely
            income_df = None
            balance_df = None
            cashflow_df = None
            try:
                income_df = yf_ticker.financials
            except Exception:
                pass
            try:
                balance_df = yf_ticker.balance_sheet
            except Exception:
                pass
            try:
                cashflow_df = yf_ticker.cashflow
            except Exception:
                pass

            company_name = info.get("shortName") or info.get("longName") or ticker.upper()
            website = info.get("website")
            description = info.get("longBusinessSummary") or f"{company_name} is publicly traded on {market.upper()}."
            sector = info.get("sector") or "N/A"
            industry = info.get("industry") or "N/A"
            currency = getattr(fast, "currency", None) or ("INR" if market.upper() in ["NSE", "BSE"] else "USD")

            current_price = _safe_float(getattr(fast, "last_price", None)) or _safe_float(info.get("currentPrice"))
            market_cap = _safe_float(getattr(fast, "market_cap", None)) or _safe_float(info.get("marketCap"))

            # 1. Historical Multi-Year Statements Extraction
            rev_series = _extract_statement_row(income_df, ["Total Revenue", "Operating Revenue", "Revenue"])
            gp_series = _extract_statement_row(income_df, ["Gross Profit"])
            opinc_series = _extract_statement_row(income_df, ["Operating Income", "EBIT"])
            ni_series = _extract_statement_row(income_df, ["Net Income", "Net Income Common Stockholders"])
            ebitda_series = _extract_statement_row(income_df, ["EBITDA", "Normalized EBITDA"])

            equity_series = _extract_statement_row(balance_df, ["Stockholders Equity", "Total Stockholder Equity", "Common Stock Equity"])
            debt_series = _extract_statement_row(balance_df, ["Total Debt"])
            cash_series = _extract_statement_row(balance_df, ["Cash And Cash Equivalents", "Cash Cash Equivalents And Short Term Investments"])
            fcf_series = _extract_statement_row(cashflow_df, ["Free Cash Flow"])
            ocf_series = _extract_statement_row(cashflow_df, ["Operating Cash Flow"])

            # Sort fiscal dates ascending for YoY growth computation
            all_dates = sorted(set(list(rev_series.keys()) + list(ni_series.keys())))
            historical_performance: List[Dict[str, Any]] = []
            prev_rev = None
            prev_ni = None
            for d in all_dates:
                rev = rev_series.get(d)
                ni = ni_series.get(d)
                op_inc = opinc_series.get(d)
                fcf = fcf_series.get(d)
                rev_yoy = round(((rev - prev_rev) / abs(prev_rev)) * 100, 2) if (rev is not None and prev_rev not in (None, 0)) else None
                ni_yoy = round(((ni - prev_ni) / abs(prev_ni)) * 100, 2) if (ni is not None and prev_ni not in (None, 0)) else None
                op_margin_yr = round((op_inc / rev) * 100, 2) if (op_inc is not None and rev not in (None, 0)) else None

                historical_performance.append({
                    "fiscal_date": d,
                    "total_revenue": rev,
                    "operating_income": op_inc,
                    "net_income": ni,
                    "free_cash_flow": fcf,
                    "revenue_yoy_percent": rev_yoy,
                    "net_income_yoy_percent": ni_yoy,
                    "operating_margin_percent": op_margin_yr,
                })
                if rev is not None:
                    prev_rev = rev
                if ni is not None:
                    prev_ni = ni

            latest_date = all_dates[-1] if all_dates else None
            latest_rev = _safe_float(info.get("totalRevenue")) or (rev_series.get(latest_date) if latest_date else None)
            latest_ni = _safe_float(info.get("netIncomeToCommon")) or (ni_series.get(latest_date) if latest_date else None)
            latest_ebitda = _safe_float(info.get("ebitda")) or (ebitda_series.get(latest_date) if latest_date else None)
            latest_gp = _safe_float(info.get("grossProfits")) or (gp_series.get(latest_date) if latest_date else None)
            latest_opinc = opinc_series.get(latest_date) if latest_date else None
            latest_equity = equity_series.get(latest_date) if latest_date else None
            latest_ocf = _safe_float(info.get("operatingCashflow")) or (ocf_series.get(latest_date) if latest_date else None)
            latest_fcf = _safe_float(info.get("freeCashflow")) or (fcf_series.get(latest_date) if latest_date else None)

            # 2. Valuation Ratios (with mathematical verification fallback from EPS / Book Value, zero fake constants)
            trailing_eps = _safe_float(info.get("trailingEps"))
            book_value_ps = _safe_float(info.get("bookValue"))

            pe_trailing = _safe_float(info.get("trailingPE"))
            if pe_trailing is None and current_price is not None and trailing_eps is not None and trailing_eps > 0:
                pe_trailing = current_price / trailing_eps

            pe_forward = _safe_float(info.get("forwardPE"))
            pb_ratio = _safe_float(info.get("priceToBook"))
            if pb_ratio is None and current_price is not None and book_value_ps is not None and book_value_ps > 0:
                pb_ratio = current_price / book_value_ps

            peg_ratio = _safe_float(info.get("pegRatio"))
            enterprise_value = _safe_float(info.get("enterpriseValue"))
            ev_to_ebitda = _safe_float(info.get("enterpriseToEbitda"))
            if ev_to_ebitda is None and enterprise_value is not None and latest_ebitda is not None and latest_ebitda > 0:
                ev_to_ebitda = enterprise_value / latest_ebitda

            valuation_ratios = {
                "pe_ratio": round(pe_trailing, 2) if pe_trailing is not None else None,
                "forward_pe": round(pe_forward, 2) if pe_forward is not None else None,
                "pb_ratio": round(pb_ratio, 2) if pb_ratio is not None else None,
                "peg_ratio": round(peg_ratio, 2) if peg_ratio is not None else None,
                "trailing_eps": round(trailing_eps, 2) if trailing_eps is not None else None,
                "market_cap": round(market_cap, 2) if market_cap is not None else None,
                "enterprise_value": round(enterprise_value, 2) if enterprise_value is not None else None,
                "ev_to_ebitda": round(ev_to_ebitda, 2) if ev_to_ebitda is not None else None,
            }

            revenue_and_earnings = {
                "total_revenue": round(latest_rev, 2) if latest_rev is not None else None,
                "gross_profit": round(latest_gp, 2) if latest_gp is not None else None,
                "operating_income": round(latest_opinc, 2) if latest_opinc is not None else None,
                "net_income": round(latest_ni, 2) if latest_ni is not None else None,
                "ebitda": round(latest_ebitda, 2) if latest_ebitda is not None else None,
                "operating_cash_flow": round(latest_ocf, 2) if latest_ocf is not None else None,
                "free_cash_flow": round(latest_fcf, 2) if latest_fcf is not None else None,
            }

            # 3. Profitability Metrics (computed from Income/Balance Sheet if info lacks them)
            gross_margin = _safe_float(info.get("grossMargins"))
            gross_margin_pct = round(gross_margin * 100, 2) if gross_margin is not None else (
                round((latest_gp / latest_rev) * 100, 2) if (latest_gp is not None and latest_rev not in (None, 0)) else None
            )

            operating_margin = _safe_float(info.get("operatingMargins"))
            operating_margin_pct = round(operating_margin * 100, 2) if operating_margin is not None else (
                round((latest_opinc / latest_rev) * 100, 2) if (latest_opinc is not None and latest_rev not in (None, 0)) else None
            )

            profit_margin = _safe_float(info.get("profitMargins"))
            profit_margin_pct = round(profit_margin * 100, 2) if profit_margin is not None else (
                round((latest_ni / latest_rev) * 100, 2) if (latest_ni is not None and latest_rev not in (None, 0)) else None
            )

            roe = _safe_float(info.get("returnOnEquity"))
            roe_pct = round(roe * 100, 2) if roe is not None else (
                round((latest_ni / latest_equity) * 100, 2) if (latest_ni is not None and latest_equity not in (None, 0)) else None
            )

            roa = _safe_float(info.get("returnOnAssets"))
            roa_pct = round(roa * 100, 2) if roa is not None else None

            profitability_metrics = {
                "gross_margin": gross_margin_pct,
                "operating_margin": operating_margin_pct,
                "profit_margin": profit_margin_pct,
                "roe": roe_pct,
                "roa": roa_pct,
            }

            # 4. Balance Sheet & Debt Stability
            total_cash = _safe_float(info.get("totalCash")) or (cash_series.get(latest_date) if latest_date else None)
            total_debt = _safe_float(info.get("totalDebt")) or (debt_series.get(latest_date) if latest_date else None)
            debt_to_equity = _safe_float(info.get("debtToEquity"))
            if debt_to_equity is None and total_debt is not None and latest_equity is not None and latest_equity > 0:
                debt_to_equity = (total_debt / latest_equity) * 100.0

            current_ratio = _safe_float(info.get("currentRatio"))
            quick_ratio = _safe_float(info.get("quickRatio"))

            if debt_to_equity is None:
                leverage_category = "Unavailable"
            elif debt_to_equity < 50:
                leverage_category = "Conservative"
            elif debt_to_equity > 120:
                leverage_category = "Leveraged"
            else:
                leverage_category = "Moderate"

            balance_sheet_stability = {
                "debt_to_equity": round(debt_to_equity, 2) if debt_to_equity is not None else None,
                "current_ratio": round(current_ratio, 2) if current_ratio is not None else None,
                "quick_ratio": round(quick_ratio, 2) if quick_ratio is not None else None,
                "total_cash": round(total_cash, 2) if total_cash is not None else None,
                "total_debt": round(total_debt, 2) if total_debt is not None else None,
                "leverage_category": leverage_category,
            }

            # 5. Growth Performance (from info or computed from historical statements)
            rev_growth = _safe_float(info.get("revenueGrowth"))
            earn_growth = _safe_float(info.get("earningsGrowth"))
            latest_hist_rev_yoy = historical_performance[-1]["revenue_yoy_percent"] if historical_performance else None
            latest_hist_ni_yoy = historical_performance[-1]["net_income_yoy_percent"] if historical_performance else None

            growth_performance = {
                "revenue_growth_yoy": round(rev_growth * 100, 2) if rev_growth is not None else latest_hist_rev_yoy,
                "earnings_growth_yoy": round(earn_growth * 100, 2) if earn_growth is not None else latest_hist_ni_yoy,
            }

            # 6. Dynamic Peers Benchmark
            peers = self._get_dynamic_peers(industry, sector, ticker, market)

            # 7. Missing & Inconsistent Data Quality Audit
            data_quality_issues: List[str] = []
            if pe_trailing is None:
                if trailing_eps is not None and trailing_eps <= 0:
                    data_quality_issues.append("Trailing P/E unavailable (negative or zero EPS).")
                else:
                    data_quality_issues.append("Missing Trailing P/E ratio from market feed.")
            if pb_ratio is None:
                data_quality_issues.append("Missing Price-to-Book (P/B) ratio.")
            if roe_pct is None:
                data_quality_issues.append("Missing Return on Equity (ROE).")
            if debt_to_equity is None:
                data_quality_issues.append("Missing Debt-to-Equity ratio.")
            if latest_rev is None or latest_ni is None:
                data_quality_issues.append("Incomplete Income Statement (Revenue or Net Income missing).")
            if len(historical_performance) < 2:
                data_quality_issues.append("Insufficient multi-year historical statements (<2 fiscal years) for YoY comparison.")
            if latest_equity is not None and latest_equity < 0:
                data_quality_issues.append("Negative Stockholders Equity detected on Balance Sheet.")

            data_quality = (
                "Complete & Verified"
                if not data_quality_issues
                else f"Partial ({len(data_quality_issues)} issue(s) flagged)"
            )

            # 8. Verdict Based Strictly on Verified Real Metrics (Zero Fake Defaults)
            if pe_trailing is None and roe_pct is None and debt_to_equity is None:
                verdict = "Insufficient Fundamental Data"
                sentiment = "Core valuation and profitability ratios are currently unavailable from the exchange feed."
            elif pe_trailing is not None and pe_trailing < 22 and (roe_pct is not None and roe_pct >= 15) and (debt_to_equity is None or debt_to_equity < 100):
                verdict = "Attractive / High Quality Value"
                sentiment = "Healthy return on equity with reasonable valuation multiple and controlled leverage."
            elif pe_trailing is not None and pe_trailing > 45:
                verdict = "Premium Valuation / Growth Priced In"
                sentiment = "Trading at an elevated trailing P/E multiple; requires sustained earnings outperformance."
            elif debt_to_equity is not None and debt_to_equity > 150:
                verdict = "Leveraged / Caution Advised"
                sentiment = "High debt-to-equity ratio increases sensitivity to interest rates and capital cycles."
            else:
                verdict = "Fair Value / Stable Fundamentals"
                sentiment = "Available valuation, profitability, and solvency metrics align with stable fundamentals."

            pe_str = f"{valuation_ratios['pe_ratio']}x" if valuation_ratios["pe_ratio"] is not None else "N/A"
            pb_str = f"{valuation_ratios['pb_ratio']}x" if valuation_ratios["pb_ratio"] is not None else "N/A"
            opm_str = f"{profitability_metrics['operating_margin']}%" if profitability_metrics["operating_margin"] is not None else "N/A"
            roe_str = f"{profitability_metrics['roe']}%" if profitability_metrics["roe"] is not None else "N/A"

            summary = (
                f"{company_name} ({sector} // {industry}). "
                f"Trailing P/E is {pe_str} and P/B is {pb_str}. "
                f"Operating margin is {opm_str} with ROE of {roe_str}. "
                f"Balance sheet leverage is classified as {leverage_category}. "
                f"Verdict: {verdict}. {sentiment}"
            )

            return {
                "ticker": ticker.upper(),
                "company_name": company_name,
                "website": website,
                "description": description,
                "market": market.upper(),
                "sector": sector,
                "industry": industry,
                "currency": currency,
                "data_source": "Yahoo Finance (yfinance)",
                "valuation_ratios": valuation_ratios,
                "revenue_and_earnings": revenue_and_earnings,
                "profitability_metrics": profitability_metrics,
                "balance_sheet_stability": balance_sheet_stability,
                "growth_performance": growth_performance,
                "historical_performance": historical_performance,
                "peers": peers,
                "verdict": verdict,
                "summary": summary,
                "data_quality": data_quality,
                "data_quality_issues": data_quality_issues,
                "timestamp": now_str,
            }

        except Exception as e:
            logger.error(f"FundamentalAgent analysis failed for {ticker}: {e}")
            return {
                "ticker": ticker.upper(),
                "company_name": ticker.upper(),
                "market": market.upper(),
                "sector": "N/A",
                "industry": "N/A",
                "currency": "INR" if market.upper() in ["NSE", "BSE"] else "USD",
                "data_source": "Yahoo Finance (yfinance)",
                "valuation_ratios": {},
                "revenue_and_earnings": {},
                "profitability_metrics": {},
                "balance_sheet_stability": {},
                "growth_performance": {},
                "historical_performance": [],
                "peers": [],
                "verdict": "Data Retrieval Limited",
                "summary": f"Could not complete full fundamental audit: {str(e)}",
                "data_quality": f"Error: {str(e)}",
                "data_quality_issues": [str(e)],
                "timestamp": now_str,
            }
