from datetime import date, datetime, timezone
import math
import logging

from app.agents.base import AgentContext, ClaimBuilder, num, pct
from app.algorithms.common.dataset import extract_feature_record
from app.algorithms.fundamental.scoring import altman_z_score, weighted_health_score
from app.data.markets import get_market_sectors, get_market_universe
from app.schemas.agents import AgentResult, AgentStatus, FundamentalCriterion, FundamentalOutput, Signal
from app.services import market_data as md
from app.services.llm import safe_llm_summarize
from app.services.market_data import ProviderError

LABELS = {
    "revenue_growth": "revenue growth",
    "net_income_growth": "net income growth",
    "eps_growth": "EPS growth",
    "gross_margin": "gross margin",
    "net_margin": "net margin",
    "operating_margin": "operating margin",
    "debt_to_equity": "debt to equity",
    "net_debt": "net debt",
    "debt_to_assets": "debt to assets",
    "interest_coverage": "interest coverage",
    "current_ratio": "current ratio",
    "fcf_margin": "FCF margin",
    "cash_conversion": "cash conversion",
    "roe": "ROE",
    "roa": "ROA",
    "pe": "P/E",
    "pb": "P/B",
    "ps": "P/S",
}
OVERVIEW_FIELDS = (
    ("company_name", "longName", "Company name"),
    ("sector", "sector", "Sector"),
    ("industry", "industry", "Industry"),
    ("market_cap", "marketCap", "Market capitalisation"),
    ("currency", "currency", "Currency"),
)
logger = logging.getLogger(__name__)


def _eval_revenue_growth(m: dict, sector: str | None) -> tuple[int, str, float | None, str]:
    g = m.get("revenue_growth")
    if g is None:
        return 0, "n/a", None, "Revenue growth > 5% YoY"
    delta = 1 if g > 0.05 else -1 if g < 0 else 0
    status = "met" if delta == 1 else "not_met"
    return delta, status, g, "Revenue growth > 5% YoY"


def _eval_net_margin_improved(m: dict, sector: str | None) -> tuple[int, str, float | None, str]:
    nm, nmp = m.get("net_margin"), m.get("net_margin_prev")
    if nm is None or nmp is None:
        return 0, "n/a", None, "Net margin improved YoY"
    delta = 1 if nm > nmp else -1 if nm < nmp else 0
    status = "met" if delta == 1 else "not_met"
    return delta, status, nm, "Net margin improved YoY"


def _eval_net_margin_positive(m: dict, sector: str | None) -> tuple[int, str, float | None, str]:
    nm = m.get("net_margin")
    if nm is None:
        return 0, "n/a", None, "No net loss"
    if nm < 0:
        return -1, "not_met", nm, "No net loss"
    # Net margin never adds a point for being non-negative; it only subtracts 1 if negative.
    return 0, "met", nm, "No net loss"


def _eval_debt_to_equity(m: dict, sector: str | None) -> tuple[int, str, float | None, str]:
    financial_services = isinstance(sector, str) and sector.strip().casefold() == "financial services"
    if financial_services:
        return 0, "n/a", None, "Debt-to-equity (N/A for Financial Services)"
    de = m.get("debt_to_equity")
    if de is None:
        return 0, "n/a", None, "Debt-to-equity < 0.5x"
    delta = 1 if de < 0.5 else -1 if de > 1.5 else 0
    status = "met" if delta == 1 else "not_met"
    return delta, status, de, "Debt-to-equity < 0.5x"


def _eval_roe(m: dict, sector: str | None) -> tuple[int, str, float | None, str]:
    roe = m.get("roe")
    if roe is None:
        return 0, "n/a", None, "Return on equity (ROE > 15%)"
    delta = 1 if roe > 0.15 else -1 if roe < 0.08 else 0
    status = "met" if delta == 1 else "not_met"
    return delta, status, roe, "Return on equity (ROE > 15%)"


FUNDAMENTAL_RULES = [
    ("revenue_growth", _eval_revenue_growth),
    ("net_margin_improved", _eval_net_margin_improved),
    ("net_margin_positive", _eval_net_margin_positive),
    ("debt_to_equity", _eval_debt_to_equity),
    ("roe", _eval_roe),
]


def evaluate_fundamental_criteria(m: dict, sector: str | None = None) -> list[dict]:
    """Compute rule-based criteria evaluated during fundamental scoring.

    Status is strictly 'met' when its +1 condition holds, 'n/a' for missing data or
    Financial Services exclusions, and 'not_met' otherwise.
    Operating margin is excluded because it is not part of the score.
    """
    out = []
    for key, eval_fn in FUNDAMENTAL_RULES:
        _, status, value, label = eval_fn(m, sector)
        out.append({
            "key": key,
            "label": label,
            "status": status,
            "value": value,
        })
    return out


def score_fundamentals(m: dict, sector: str | None = None) -> Signal:
    """Rule-based signal derived directly from the shared fundamental rule table.

    A score of +1 is awarded if and only if the criterion's condition holds ('met').
    A score of -1 is given for severe underperformance, and 0 for neutral or n/a.
    """
    score = sum(eval_fn(m, sector)[0] for _, eval_fn in FUNDAMENTAL_RULES)
    return Signal.bullish if score >= 2 else Signal.bearish if score <= -2 else Signal.neutral


def _peer_number(value) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        return None
    return float(value)


def _peer_inputs(
    ctx: AgentContext, sector: str, fiscal_year: int, target_currency: str | None = None
) -> tuple[list[dict], int, int, int, int, int, int, int]:
    peers, unavailable, unclassified, currency_mismatch, missing_fiscal_year, duplicate_fiscal_year, malformed, failed = (
        [], 0, 0, 0, 0, 0, 0, 0
    )
    target_sector = sector.strip().casefold()
    norm_target_currency = (
        target_currency.strip().casefold()
        if isinstance(target_currency, str) and target_currency.strip()
        else None
    )
    target_ticker = md.normalize_ticker(ctx.ticker)
    univ = get_market_universe(ctx.market_code)
    sectors = get_market_sectors(ctx.market_code)
    for ticker in univ:
        if ticker == target_ticker:
            continue
        if sectors.get(ticker, "").strip().casefold() != target_sector:
            continue
        try:
            candidate = md.get_financials(
                ctx.db, ctx.market, ticker, ctx.market_code, now=ctx.now)
            profile = candidate.data.get("profile")
            peer_sector = profile.get("sector") if isinstance(profile, dict) else None
            if not isinstance(peer_sector, str) or not peer_sector.strip():
                unclassified += 1
                continue
            if peer_sector.strip().casefold() != target_sector:
                unclassified += 1
                continue
            peer_currency = profile.get("currency") if isinstance(profile, dict) else None
            if (
                norm_target_currency is not None
                and isinstance(peer_currency, str)
                and peer_currency.strip()
                and peer_currency.strip().casefold() != norm_target_currency
            ):
                currency_mismatch += 1
                continue

            # Only same-sector peers are persisted as research sources.
            candidate = md.get_financials(
                ctx.db, ctx.market, ticker, ctx.market_code, task_id=ctx.task_id, now=ctx.now,
                source_type=f"peer_financials:{ticker}")
            annual = candidate.data.get("annual")
            if not isinstance(annual, list):
                raise ValueError("annual financial statements are not a list")
            valid_annual = []
            for year in annual:
                if not isinstance(year, dict) or not isinstance(year.get("year"), int) or isinstance(year.get("year"), bool):
                    malformed += 1
                    continue
                valid_annual.append(year)
            current_years = [year for year in valid_annual if year["year"] == fiscal_year]
            if not current_years:
                missing_fiscal_year += 1
                continue
            if len(current_years) > 1:
                duplicate_fiscal_year += 1
                continue
            current = current_years[0]
            previous_years = [year for year in valid_annual if year["year"] == fiscal_year - 1]
            previous = previous_years[0] if len(previous_years) == 1 else {}
            equity_begin = _peer_number(previous.get("total_equity"))
            roe_basis = "average_equity" if equity_begin is not None else "closing_equity_fallback"
            peers.append({
                "ticker": ticker,
                "fiscal_year": fiscal_year,
                "revenue": _peer_number(current.get("revenue")),
                "gross_profit": _peer_number(current.get("gross_profit")),
                "operating_income": _peer_number(current.get("operating_income")),
                "net_income": _peer_number(current.get("net_income")),
                "total_assets": _peer_number(current.get("total_assets")),
                "assets_begin": _peer_number(previous.get("total_assets")),
                "total_debt": _peer_number(current.get("total_debt")),
                "total_equity": _peer_number(current.get("total_equity")),
                "equity_begin": equity_begin,
                "equity_begin_fiscal_year": fiscal_year - 1 if equity_begin is not None else None,
                "roe_basis": roe_basis,
            })
        except ProviderError:
            unavailable += 1
        except Exception:
            logger.exception("Skipping malformed financial data for peer %s", ticker)
            failed += 1
    return peers, unavailable, unclassified, currency_mismatch, missing_fiscal_year, duplicate_fiscal_year, malformed, failed


def _check_fundamental_consistency(annual: list[dict], ref_date: date) -> list[str]:
    """M3-7 consistency checks across annual financial statements."""
    issues: list[str] = []
    years = [y.get("year") for y in annual if isinstance(y.get("year"), int)]
    if len(years) != len(set(years)):
        issues.append("Duplicate fiscal year records detected in annual statements")
    unique_years = sorted(set(years), reverse=True)
    for idx in range(len(unique_years) - 1):
        if unique_years[idx] - unique_years[idx + 1] > 1:
            issues.append(f"Missing fiscal year between FY{unique_years[idx + 1]} and FY{unique_years[idx]}")
    if unique_years:
        latest_fy_end = date(unique_years[0], 12, 31)
        if (ref_date - latest_fy_end).days > 548:  # > 18 months
            issues.append(f"Latest fiscal year FY{unique_years[0]} is more than 18 months old")
    for y in annual:
        fy = y.get("year")
        rev = _peer_number(y.get("revenue"))
        ni = _peer_number(y.get("net_income"))
        assets = _peer_number(y.get("total_assets"))
        liab = _peer_number(y.get("total_liabilities"))
        eq = _peer_number(y.get("total_equity"))
        debt = _peer_number(y.get("total_debt"))
        if rev is not None and rev < 0:
            issues.append(f"FY{fy} reports negative revenue ({rev:,.0f})")
        if rev is not None and rev > 0 and ni is not None and abs(ni / rev) > 1.0:
            issues.append(f"FY{fy} net margin exceeds +/-100% ({ni / rev:.1%})")
        if assets is not None and assets > 0 and liab is not None and eq is not None:
            diff_ratio = abs(assets - (liab + eq)) / assets
            if diff_ratio > 0.02:
                issues.append(f"FY{fy} balance sheet identity differs by {diff_ratio:.1%} (>2%)")
        if assets is not None and debt is not None and debt > assets:
            issues.append(f"FY{fy} total debt exceeds total assets")
    return issues


def _margin_direction(cur_val: float | None, prev_val: float | None) -> str | None:
    if cur_val is None or prev_val is None:
        return None
    if abs(cur_val - prev_val) < 1e-6:
        return "unchanged"
    return "improved" if cur_val > prev_val else "declined"


class FundamentalAgent:
    name = "fundamental"

    def run(self, ctx: AgentContext) -> AgentResult:
        fin = md.get_financials(ctx.db, ctx.market, ctx.ticker, ctx.market_code, task_id=ctx.task_id, now=ctx.now)
        limitations = [i.message for i in fin.issues]
        annual = sorted(fin.data.get("annual") or [], key=lambda y: -y["year"])
        profile = fin.data.get("profile") or {}
        sector = profile.get("sector") if isinstance(profile.get("sector"), str) else None
        financial_services = isinstance(sector, str) and sector.strip().casefold() == "financial services"
        b, m = ClaimBuilder(self.name), {}
        overview_claim_ids = {}
        overview_unavailable = []
        for key, provider_field, label in OVERVIEW_FIELDS:
            value = profile.get(provider_field)
            if isinstance(value, float) and not math.isfinite(value):
                value = None
            if value is None or (isinstance(value, str) and not value.strip()):
                overview_unavailable.append(key)
                limitations.append(f"{label} unavailable: not provided by the company profile")
                continue
            quote = md.profile_line(provider_field, value)
            overview_claim_ids[key] = b.fact(
                f"{label}: {value}", fin.source.content_hash, quote, url=fin.url, key=f"overview_{key}",
                supportable=False, source_document_id=fin.source.source_document_id)
        if not annual:
            return AgentResult(agent=self.name, status=AgentStatus.unavailable,
                               data={"company_overview_claim_ids": overview_claim_ids,
                                     "company_overview_unavailable": overview_unavailable, "sector": sector,
                                     "peer_comparisons": {}, "peer_claim_ids": {}},
                               claims=b.claims,
                               limitations=limitations + ["No annual financial statements available"])
        complete_annual = [
            year for year in annual
            if _peer_number(year.get("revenue")) is not None
            and _peer_number(year.get("net_income")) is not None
        ]
        if not complete_annual:
            return AgentResult(agent=self.name, status=AgentStatus.unavailable,
                               data={"company_overview_claim_ids": overview_claim_ids,
                                     "company_overview_unavailable": overview_unavailable, "sector": sector,
                                     "fiscal_year": None, "peer_comparisons": {}, "peer_claim_ids": {}},
                               claims=b.claims,
                               limitations=limitations + [
                                   "No annual financial statement with both revenue and net income available"])
        cur = complete_annual[0]
        fy, py = cur["year"], cur["year"] - 1
        prev = next((year for year in annual if year.get("year") == py), {})
        skipped_newer = [
            year for year in annual
            if year["year"] > fy
            and (_peer_number(year.get("revenue")) is None
                 or _peer_number(year.get("net_income")) is None)
        ]
        for year in skipped_newer:
            missing = [
                label for field, label in (("revenue", "revenue"), ("net_income", "net income"))
                if _peer_number(year.get(field)) is None
            ]
            limitations.append(
                f"Skipped incomplete FY{year['year']} statement (missing {', '.join(missing)}); using FY{fy}")
        h = fin.source.content_hash

        for field, label in (
            ("revenue", "revenue"),
            ("net_income", "net income"),
            ("operating_cash_flow", "operating cash flow"),
            ("free_cash_flow", "free cash flow"),
        ):
            if cur.get(field) is not None:
                b.fact(f"FY{fy} {label} was {cur[field]:,.0f}", h, md.fact_line(fy, field, cur[field]),
                       url=fin.url, key=f"{field}_fact", source_document_id=fin.source.source_document_id)

        m["revenue_growth"] = b.calc(f"Revenue growth FY{py} to FY{fy}", "growth_rate",
                                     {"current": cur.get("revenue"), "previous": prev.get("revenue")}, "revenue_growth")
        m["net_income_growth"] = b.calc(f"Net income growth FY{py} to FY{fy}", "growth_rate",
                                        {"current": cur.get("net_income"), "previous": prev.get("net_income")}, "net_income_growth")
        m["net_margin"] = b.calc(f"Net margin FY{fy}", "margin",
                                 {"numerator": cur.get("net_income"), "revenue": cur.get("revenue")}, "net_margin")
        m["net_margin_prev"] = b.calc(f"Net margin FY{py}", "margin",
                                      {"numerator": prev.get("net_income"), "revenue": prev.get("revenue")}, "net_margin_prev")
        m["gross_margin"] = None if financial_services else b.calc(
            f"Gross margin FY{fy}", "margin",
            {"numerator": cur.get("gross_profit"), "revenue": cur.get("revenue")}, "gross_margin")
        gross_margin_prev = None if financial_services else b.calc(
            f"Gross margin FY{py}", "margin",
            {"numerator": prev.get("gross_profit"), "revenue": prev.get("revenue")}, "gross_margin_prev")
        m["operating_margin"] = b.calc(f"Operating margin FY{fy}", "margin",
                                       {"numerator": cur.get("operating_income"), "revenue": cur.get("revenue")}, "operating_margin")
        op_margin_prev = b.calc(f"Operating margin FY{py}", "margin",
                                {"numerator": prev.get("operating_income"), "revenue": prev.get("revenue")}, "operating_margin_prev")
        m["debt_to_equity"] = b.calc(f"Debt to equity FY{fy}", "debt_to_equity",
                                     {"total_debt": cur.get("total_debt"), "total_equity": cur.get("total_equity")}, "debt_to_equity")
        if not financial_services:
            m["interest_coverage"] = b.calc(f"Interest coverage FY{fy}", "interest_coverage",
                                            {"ebit": cur.get("ebit"), "interest_expense": cur.get("interest_expense")}, "interest_coverage")
            m["current_ratio"] = b.calc(f"Current ratio FY{fy}", "current_ratio",
                                        {"current_assets": cur.get("current_assets"), "current_liabilities": cur.get("current_liabilities")}, "current_ratio")
        else:
            m["interest_coverage"] = None
            m["current_ratio"] = None

        m["net_debt"] = b.calc(f"Net debt FY{fy}", "net_debt",
                               {"total_debt": cur.get("total_debt"), "cash": cur.get("cash")}, "net_debt")
        m["debt_to_assets"] = b.calc(f"Debt to assets FY{fy}", "debt_to_assets",
                                     {"total_debt": cur.get("total_debt"), "total_assets": cur.get("total_assets")}, "debt_to_assets")
        m["fcf_margin"] = b.calc(f"FCF margin FY{fy}", "margin",
                                 {"numerator": cur.get("free_cash_flow"), "revenue": cur.get("revenue")}, "fcf_margin")
        m["free_cash_flow"] = _peer_number(cur.get("free_cash_flow"))
        m["cash_conversion"] = b.calc(f"Cash conversion FY{fy}", "cash_conversion",
                                      {"operating_cash_flow": cur.get("operating_cash_flow"), "net_income": cur.get("net_income")}, "cash_conversion")
        m["roe"] = b.calc(f"Return on equity FY{fy}", "roe",
                          {"net_income": cur.get("net_income"), "equity_end": cur.get("total_equity"),
                           "equity_begin": prev.get("total_equity")}, "roe")
        m["roa"] = b.calc(f"Return on assets FY{fy}", "roa",
                          {"net_income": cur.get("net_income"), "assets_end": cur.get("total_assets"),
                           "assets_begin": prev.get("total_assets")}, "roa")

        margin_directions = {
            "net_margin": _margin_direction(m.get("net_margin"), m.get("net_margin_prev")),
            "gross_margin": _margin_direction(m.get("gross_margin"), gross_margin_prev),
            "operating_margin": _margin_direction(m.get("operating_margin"), op_margin_prev),
        }

        sector = profile.get("sector")
        peer_comparisons, peer_claim_ids, peer_ranks, peer_sample_sizes = {}, {}, {}, {}
        if isinstance(sector, str) and sector.strip():
            (peer_inputs, unavailable_peers, unclassified_peers, currency_mismatch_peers, missing_peer_fy,
             duplicate_peer_fy, malformed_peer_records, failed_peers) = _peer_inputs(
                ctx, sector, fy, target_currency=profile.get("currency"))
            if unavailable_peers:
                limitations.append(
                    f"Peer comparison incomplete: {unavailable_peers} universe ticker(s) could not be retrieved")
            if unclassified_peers:
                limitations.append(
                    f"Peer comparison incomplete: sector unavailable for {unclassified_peers} universe ticker(s)")
            if currency_mismatch_peers:
                limitations.append(
                    f"Peer comparison incomplete: excluded {currency_mismatch_peers} peer(s) with incompatible reporting currency")
            if missing_peer_fy:
                limitations.append(
                    f"Peer comparison incomplete: {missing_peer_fy} same-sector peer(s) lack FY{fy} financial data")
            if duplicate_peer_fy:
                limitations.append(
                    f"Peer comparison incomplete: excluded {duplicate_peer_fy} same-sector peer(s) with duplicate FY{fy} records")
            if malformed_peer_records:
                limitations.append(
                    f"Peer comparison incomplete: ignored {malformed_peer_records} malformed annual record(s)")
            if failed_peers:
                limitations.append(
                    f"Peer comparison incomplete: skipped {failed_peers} peer(s) with malformed financial data")
            peer_metrics = ["net_margin", "roe", "roa", "debt_to_assets"]
            if sector.strip().casefold() != "financial services":
                peer_metrics.extend(["gross_margin", "operating_margin", "debt_to_equity"])
            for metric in peer_metrics:
                label = LABELS[metric]
                if m.get(metric) is None:
                    limitations.append(
                        f"{label} peer comparison unavailable for FY{fy}: company value could not be computed")
                    continue
                peer_median_value = b.calc(
                    f"{label} FY{fy} vs peer median FY{fy}", "peer_median",
                    {"metric": metric, "fiscal_year": fy, "peers": peer_inputs}, f"peer_{metric}")
                if peer_median_value is None:
                    limitations.append(
                        f"Fewer than 2 comparable peers with valid FY{fy} {label}")
                else:
                    peer_claim_ids[metric] = b.index[f"peer_{metric}"]
                    peer_comparisons[metric] = peer_median_value
                    rank_val = b.calc(
                        f"{label} FY{fy} peer rank", "peer_rank",
                        {"metric": metric, "target_value": m.get(metric), "fiscal_year": fy, "peers": peer_inputs},
                        f"peer_rank_{metric}",
                    )
                    if isinstance(rank_val, dict):
                        peer_ranks[metric] = rank_val
                        peer_sample_sizes[metric] = max(0, int(rank_val["total"]) - 1)
                    if metric == "roe":
                        fallback_count = sum(
                            peer["roe_basis"] == "closing_equity_fallback"
                            and peer.get("net_income") is not None
                            and peer.get("total_equity") is not None
                            and math.isfinite(peer["net_income"])
                            and math.isfinite(peer["total_equity"])
                            and peer["total_equity"] > 0
                            for peer in peer_inputs
                        )
                        if fallback_count:
                            limitations.append(
                                f"FY{fy} ROE peer median uses closing-equity fallback for "
                                f"{fallback_count} peer(s) without unambiguous preceding-year equity")
        else:
            limitations.append("Peer comparison unavailable: company sector was not provided")

        price = None
        try:
            prices = md.get_prices(ctx.db, ctx.market, ctx.ticker, ctx.market_code, ctx.period, ctx.as_of,
                                   task_id=ctx.task_id, now=ctx.now)
            if prices.validation.is_usable and prices.rows:
                last = prices.rows[-1]
                price = last["close"]
                b.fact(f"Latest close was {price:,.2f} on {last['date']}", prices.source.content_hash,
                       md.last_close_line(last["date"], price), url=prices.url, key="price_fact",
                       source_document_id=prices.source.source_document_id)
        except ProviderError:
            pass
        if price is None:
            limitations.append("Price unavailable, so valuation ratios (P/E, P/B) were not computed")
        shares = (fin.data.get("profile") or {}).get("sharesOutstanding")
        eps_v = b.calc(f"EPS FY{fy}", "eps", {"net_income": cur.get("net_income"), "shares": shares}, "eps")
        prev_eps_v = b.calc(f"EPS FY{py}", "eps", {"net_income": prev.get("net_income"), "shares": shares}, "eps_prev")
        m["eps_growth"] = b.calc(f"EPS growth FY{py} to FY{fy}", "growth_rate",
                                 {"current": cur.get("diluted_eps") if cur.get("diluted_eps") is not None else eps_v,
                                  "previous": prev.get("diluted_eps") if prev.get("diluted_eps") is not None else prev_eps_v},
                                 "eps_growth")
        bvps = b.calc(f"Book value per share FY{fy}", "book_value_per_share",
                      {"total_equity": cur.get("total_equity"), "shares": shares}, "bvps")
        m["pe"] = b.calc(f"P/E FY{fy}", "pe_ratio", {"price": price, "earnings_per_share": eps_v}, "pe")
        m["pb"] = b.calc(f"P/B FY{fy}", "pb_ratio", {"price": price, "book_value_ps": bvps}, "pb")
        m["ps"] = b.calc(f"P/S FY{fy}", "ps_ratio", {"price": price, "revenue": cur.get("revenue"), "shares": shares}, "ps")

        for k in ("revenue_growth", "net_margin", "operating_margin", "debt_to_equity", "roe", "pe", "pb"):
            if m.get(k) is None:
                limitations.append(f"{LABELS[k]} could not be computed from the available data")
        if ctx.as_of:
            limitations.append("Financial statements are not point-in-time; replay uses the latest filings available")
        if financial_services:
            limitations.append("leverage and operating margin are not comparable for banks and NBFCs")

        ref_date = (ctx.now.date() if ctx.now else date.today())
        data_quality_issues = _check_fundamental_consistency(annual, ref_date)
        limitations.extend(data_quality_issues)

        # M3-5: up to 5 fiscal years side by side + best/worst net margin year
        asc_annual = sorted(complete_annual, key=lambda y: y["year"])[-5:]
        historical_rows = []
        nm_by_year: list[tuple[int, float]] = []
        for idx, y in enumerate(asc_annual):
            prev_y = asc_annual[idx - 1] if idx > 0 and asc_annual[idx - 1]["year"] == y["year"] - 1 else None
            rev_y = _peer_number(y.get("revenue"))
            ni_y = _peer_number(y.get("net_income"))
            nm_y = (ni_y / rev_y) if rev_y and rev_y > 0 and ni_y is not None else None
            if nm_y is not None:
                nm_by_year.append((y["year"], nm_y))
            prev_rev = _peer_number(prev_y.get("revenue")) if prev_y else None
            prev_ni = _peer_number(prev_y.get("net_income")) if prev_y else None
            historical_rows.append({
                "year": y["year"],
                "revenue": rev_y,
                "net_income": ni_y,
                "revenue_yoy": ((rev_y - prev_rev) / prev_rev) if rev_y is not None and prev_rev and prev_rev > 0 else None,
                "net_income_yoy": ((ni_y - prev_ni) / prev_ni) if ni_y is not None and prev_ni and prev_ni > 0 else None,
                "net_margin": nm_y,
            })
        best_nm_year = max(nm_by_year, key=lambda x: x[1])[0] if nm_by_year else None
        worst_nm_year = min(nm_by_year, key=lambda x: x[1])[0] if nm_by_year else None

        multi_year_cagr = {}
        for field, label in (("revenue", "Revenue"), ("net_income", "Net income")):
            observations = sorted(
                (year["year"], value)
                for year in annual
                if (value := _peer_number(year.get(field))) is not None
            )
            result = {"value": None, "start_year": None, "end_year": None}
            if len(observations) < 3:
                limitations.append(f"{label} CAGR unavailable: fewer than 3 fiscal years with data")
            else:
                start_year, begin = observations[0]
                end_year, end = observations[-1]
                result.update(start_year=start_year, end_year=end_year)
                result["value"] = b.calc(
                    f"{label} CAGR FY{start_year} to FY{end_year}", "cagr",
                    {"begin": begin, "end": end, "years": end_year - start_year},
                    f"{field}_cagr",
                )
                if result["value"] is None:
                    limitations.append(
                        f"{label} CAGR unavailable for FY{start_year} to FY{end_year}: "
                        "calculation inputs are not valid positive values")
            multi_year_cagr[field] = result

        fmt = {k: (num(v) if k in ("debt_to_equity", "debt_to_assets", "interest_coverage", "current_ratio", "cash_conversion", "pe", "pb", "ps") else num(v) if k == "net_debt" else pct(v))
               for k, v in m.items()
               if v is not None and k != "net_margin_prev"}
        facts = {LABELS[k]: v for k, v in fmt.items() if k in LABELS}
        facts["fiscal year used"] = f"FY{fy}"
        signal = score_fundamentals(m, sector)
        criteria = evaluate_fundamental_criteria(m, sector)
        summary, has_llm_summary = safe_llm_summarize(ctx.llm, self.name, facts, limitations)
        if has_llm_summary:
            b.interpret(summary, key="summary")

        # M3-8: four-part labelled INTERPRETATION claims (avoid "unavailable" in claim text; gaps are in limitations)
        growth_parts = [f"revenue growth {pct(m['revenue_growth'])}" if m.get("revenue_growth") is not None else "revenue growth N/A"]
        if m.get("net_income_growth") is not None:
            growth_parts.append(f"net income growth {pct(m['net_income_growth'])}")
        growth_text = f"Growth (FY{fy}): {', '.join(growth_parts)}."

        prof_parts = [f"net margin {pct(m['net_margin'])}" if m.get("net_margin") is not None else "net margin N/A"]
        if m.get("roe") is not None:
            prof_parts.append(f"ROE {pct(m['roe'])}")
        if m.get("roa") is not None:
            prof_parts.append(f"ROA {pct(m['roa'])}")
        prof_text = f"Profitability (FY{fy}): {', '.join(prof_parts)}."

        lev_parts = [
            "debt-to-equity N/A for Financial Services"
            if financial_services
            else (f"debt-to-equity {num(m['debt_to_equity'])}" if m.get("debt_to_equity") is not None else "debt-to-equity N/A")
        ]
        if m.get("debt_to_assets") is not None:
            lev_parts.append(f"debt-to-assets {num(m['debt_to_assets'])}")
        if m.get("cash_conversion") is not None:
            lev_parts.append(f"cash conversion {num(m['cash_conversion'])}")
        lev_text = f"Leverage and stability (FY{fy}): {', '.join(lev_parts)}."

        val_basis = "Last completed fiscal-year earnings, book value, and revenue against last completed session close (not TTM)"
        val_parts = [
            f"P/E {num(m['pe'])}" if m.get("pe") is not None else "P/E N/A",
            f"P/B {num(m['pb'])}" if m.get("pb") is not None else "P/B N/A",
        ]
        if m.get("ps") is not None:
            val_parts.append(f"P/S {num(m['ps'])}")
        val_text = f"Valuation (FY{fy}): {', '.join(val_parts)} ({val_basis})."
        sections_summary = {
            "Growth": growth_text,
            "Profitability": prof_text,
            "Leverage and stability": lev_text,
            "Valuation": val_text,
        }
        b.interpret(growth_text, key="summary_growth", supports=[b.index[k] for k in ("revenue_growth", "net_income_growth") if k in b.index])
        b.interpret(prof_text, key="summary_profitability", supports=[b.index[k] for k in ("net_margin", "roe", "roa") if k in b.index])
        b.interpret(lev_text, key="summary_leverage", supports=[b.index[k] for k in ("debt_to_equity", "debt_to_assets", "cash_conversion") if k in b.index])
        b.interpret(val_text, key="summary_valuation", supports=[b.index[k] for k in ("pe", "pb", "ps") if k in b.index])

        # Stage 2: Financial Health Intelligence (deterministic, evidence-linked)
        health_signals: list[dict] = []
        if cur.get("net_income") is not None and cur["net_income"] > 0:
            if m.get("cash_conversion") is not None and m["cash_conversion"] < 0.70 and "cash_conversion" in b.index:
                msg = f"FY{fy} operating cash conversion is {m['cash_conversion']:.2f}x (< 0.70x), indicating accounting profit outpaced operating cash flow."
                cid = b.interpret(msg, supports=[b.index["cash_conversion"]], key="health_cash_flow_divergence")
                health_signals.append({
                    "category": "cash_flow_divergence",
                    "severity": "warning",
                    "reporting_period": f"FY{fy}",
                    "description": msg,
                    "supporting_claim_ids": [b.index["cash_conversion"]],
                    "claim_id": cid,
                })
            elif cur.get("operating_cash_flow") is not None and cur["operating_cash_flow"] < 0 and "net_margin" in b.index:
                msg = f"FY{fy} reported positive net income alongside negative operating cash flow."
                cid = b.interpret(msg, supports=[b.index["net_margin"]], key="health_negative_ocf")
                health_signals.append({
                    "category": "cash_flow_divergence",
                    "severity": "high",
                    "reporting_period": f"FY{fy}",
                    "description": msg,
                    "supporting_claim_ids": [b.index["net_margin"]],
                    "claim_id": cid,
                })

        if m.get("net_margin") is not None and m.get("net_margin_prev") is not None and "net_margin" in b.index:
            nm_delta = m["net_margin"] - m["net_margin_prev"]
            if nm_delta <= -0.02:
                msg = f"Net margin contracted by {abs(nm_delta) * 100:.1f} percentage points from FY{py} to FY{fy}."
                cid = b.interpret(msg, supports=[b.index["net_margin"]], key="health_margin_deterioration")
                health_signals.append({
                    "category": "margin_deterioration",
                    "severity": "warning",
                    "reporting_period": f"FY{py}-FY{fy}",
                    "description": msg,
                    "supporting_claim_ids": [b.index["net_margin"]],
                    "claim_id": cid,
                })

        if not financial_services:
            if m.get("current_ratio") is not None and m["current_ratio"] < 1.0 and "current_ratio" in b.index:
                msg = f"FY{fy} current ratio is {m['current_ratio']:.2f} (< 1.0x), indicating tight short-term liquidity."
                cid = b.interpret(msg, supports=[b.index["current_ratio"]], key="health_liquidity_pressure")
                health_signals.append({
                    "category": "liquidity_pressure",
                    "severity": "warning",
                    "reporting_period": f"FY{fy}",
                    "description": msg,
                    "supporting_claim_ids": [b.index["current_ratio"]],
                    "claim_id": cid,
                })
            prev_de = (
                prev["total_debt"] / prev["total_equity"]
                if prev.get("total_debt") is not None and prev.get("total_equity") not in (None, 0) and prev["total_equity"] > 0
                else None
            )
            if (
                m.get("debt_to_equity") is not None
                and prev_de is not None
                and m["debt_to_equity"] > prev_de
                and m.get("interest_coverage") is not None
                and m["interest_coverage"] < 3.0
                and "debt_to_equity" in b.index
                and "interest_coverage" in b.index
            ):
                msg = f"FY{fy} debt-to-equity rose to {m['debt_to_equity']:.2f} while interest coverage is {m['interest_coverage']:.2f}x (< 3.0x)."
                sup = [b.index["debt_to_equity"], b.index["interest_coverage"]]
                cid = b.interpret(msg, supports=sup, key="health_debt_coverage_warning")
                health_signals.append({
                    "category": "debt_liquidity_warning",
                    "severity": "high",
                    "reporting_period": f"FY{fy}",
                    "description": msg,
                    "supporting_claim_ids": sup,
                    "claim_id": cid,
                })

        if (
            m.get("revenue_growth") is not None
            and m["revenue_growth"] > 0
            and m.get("net_income_growth") is not None
            and m["net_income_growth"] < -0.10
            and "revenue_growth" in b.index
            and "net_income_growth" in b.index
        ):
            msg = f"Revenue grew {m['revenue_growth'] * 100:.1f}% in FY{fy} while net income declined {abs(m['net_income_growth']) * 100:.1f}%."
            sup = [b.index["revenue_growth"], b.index["net_income_growth"]]
            cid = b.interpret(msg, supports=sup, key="health_earnings_quality")
            health_signals.append({
                "category": "earnings_quality_divergence",
                "severity": "warning",
                "reporting_period": f"FY{py}-FY{fy}",
                "description": msg,
                "supporting_claim_ids": sup,
                "claim_id": cid,
            })

        from app.algorithms.live_ml import fundamental_cohort_anomaly

        feature_rec = extract_feature_record(
            ticker=ctx.ticker,
            market=ctx.market_code,
            profile=profile,
            annual=annual,
            provenance={"source_hash": fin.source.content_hash},
        )
        weighted_eval = weighted_health_score(m, sector)
        altman_eval = altman_z_score(feature_rec.raw_inputs if feature_rec else {}, sector)
        anomaly_eval = fundamental_cohort_anomaly(ctx.db, ctx.ticker, m, sector)
        model_insights = {
            "authoritative_baseline": "deterministic_ratios_and_rule_criteria",
            "weighted_health_score": weighted_eval,
            "altman_z_score": altman_eval,
            "distress_ml": {
                "status": "blocked",
                "reason": (
                    "91.01% ROC-AUC on UCI Polish Bankruptcy (2000-2013); kept experimental and "
                    "not applied to live NSE/BSE/US equities."
                ),
            },
            "anomaly_detection": anomaly_eval,
            "feature_availability": feature_rec.feature_availability() if feature_rec else 0.0,
        }

        out = FundamentalOutput(
            metrics={k: v for k, v in m.items()},
            trend={f: [y[f] for y in reversed(annual) if y.get(f) is not None] for f in ("revenue", "net_income")},
            signal=signal,
            summary=summary,
            criteria=[FundamentalCriterion(**c) for c in criteria],
            sections_summary=sections_summary,
            valuation_basis=val_basis,
            data_quality_issues=data_quality_issues,
            health_signals=health_signals,
            model_insights=model_insights,
        )
        return AgentResult(agent=self.name, status=AgentStatus.success,
                           data={**out.model_dump(mode="json"), "fiscal_year": fy, "claim_ids": b.index,
                                 "multi_year_cagr": multi_year_cagr,
                                 "historical_rows": historical_rows,
                                 "best_net_margin_year": best_nm_year,
                                 "worst_net_margin_year": worst_nm_year,
                                 "margin_directions": margin_directions,
                                 "sector": sector,
                                 "criteria": criteria,
                                 "company_overview_claim_ids": overview_claim_ids,
                                 "company_overview_unavailable": overview_unavailable,
                                 "peer_comparisons": peer_comparisons,
                                 "peer_claim_ids": peer_claim_ids,
                                 "peer_ranks": peer_ranks,
                                 "peer_sample_sizes": peer_sample_sizes}, claims=b.claims,
                           limitations=limitations)
