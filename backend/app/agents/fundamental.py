import math
import logging

from app.agents.base import AgentContext, ClaimBuilder, num, pct
from app.data.markets import get_market_sectors, get_market_universe
from app.schemas.agents import AgentResult, AgentStatus, FundamentalCriterion, FundamentalOutput, Signal
from app.services import market_data as md
from app.services.market_data import ProviderError

LABELS = {"revenue_growth": "revenue growth", "net_margin": "net margin", "operating_margin": "operating margin",
          "debt_to_equity": "debt to equity", "roe": "ROE", "pe": "P/E", "pb": "P/B"}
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
    ctx: AgentContext, sector: str, fiscal_year: int
) -> tuple[list[dict], int, int, int, int, int, int]:
    peers, unavailable, unclassified, missing_fiscal_year, duplicate_fiscal_year, malformed, failed = (
        [], 0, 0, 0, 0, 0, 0
    )
    target_sector = sector.strip().casefold()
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
                "net_income": _peer_number(current.get("net_income")),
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
    return peers, unavailable, unclassified, missing_fiscal_year, duplicate_fiscal_year, malformed, failed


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

        for field, label in (("revenue", "revenue"), ("net_income", "net income")):
            if cur.get(field) is not None:
                b.fact(f"FY{fy} {label} was {cur[field]:,.0f}", h, md.fact_line(fy, field, cur[field]),
                       url=fin.url, key=f"{field}_fact", source_document_id=fin.source.source_document_id)

        m["revenue_growth"] = b.calc(f"Revenue growth FY{py} to FY{fy}", "growth_rate",
                                     {"current": cur.get("revenue"), "previous": prev.get("revenue")}, "revenue_growth")
        m["net_margin"] = b.calc(f"Net margin FY{fy}", "margin",
                                 {"numerator": cur.get("net_income"), "revenue": cur.get("revenue")}, "net_margin")
        m["net_margin_prev"] = b.calc(f"Net margin FY{py}", "margin",
                                      {"numerator": prev.get("net_income"), "revenue": prev.get("revenue")}, "net_margin_prev")
        m["operating_margin"] = b.calc(f"Operating margin FY{fy}", "margin",
                                       {"numerator": cur.get("operating_income"), "revenue": cur.get("revenue")}, "operating_margin")
        m["debt_to_equity"] = b.calc(f"Debt to equity FY{fy}", "debt_to_equity",
                                     {"total_debt": cur.get("total_debt"), "total_equity": cur.get("total_equity")}, "debt_to_equity")
        m["roe"] = b.calc(f"Return on equity FY{fy}", "roe",
                          {"net_income": cur.get("net_income"), "equity_end": cur.get("total_equity"),
                           "equity_begin": prev.get("total_equity")}, "roe")

        sector = profile.get("sector")
        peer_comparisons, peer_claim_ids = {}, {}
        if isinstance(sector, str) and sector.strip():
            (peer_inputs, unavailable_peers, unclassified_peers, missing_peer_fy,
             duplicate_peer_fy, malformed_peer_records, failed_peers) = _peer_inputs(ctx, sector, fy)
            if unavailable_peers:
                limitations.append(
                    f"Peer comparison incomplete: {unavailable_peers} universe ticker(s) could not be retrieved")
            if unclassified_peers:
                limitations.append(
                    f"Peer comparison incomplete: sector unavailable for {unclassified_peers} universe ticker(s)")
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
            peer_metrics = ["net_margin", "roe"]
            if sector.strip().casefold() != "financial services":
                peer_metrics.append("debt_to_equity")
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
        bvps = b.calc(f"Book value per share FY{fy}", "book_value_per_share",
                      {"total_equity": cur.get("total_equity"), "shares": shares}, "bvps")
        m["pe"] = b.calc(f"P/E FY{fy}", "pe_ratio", {"price": price, "earnings_per_share": eps_v}, "pe")
        m["pb"] = b.calc(f"P/B FY{fy}", "pb_ratio", {"price": price, "book_value_ps": bvps}, "pb")

        for k, label in LABELS.items():
            if m.get(k) is None:
                limitations.append(f"{label} could not be computed from the available data")
        if ctx.as_of:
            limitations.append("Financial statements are not point-in-time; replay uses the latest filings available")
        if financial_services:
            limitations.append("leverage and operating margin are not comparable for banks and NBFCs")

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

        fmt = {k: (num(v) if k in ("debt_to_equity", "pe", "pb") else pct(v)) for k, v in m.items()
               if v is not None and k != "net_margin_prev"}
        facts = {LABELS[k]: v for k, v in fmt.items()}
        facts["fiscal year used"] = f"FY{fy}"
        signal = score_fundamentals(m, sector)
        criteria = evaluate_fundamental_criteria(m, sector)
        summary = ctx.llm.summarize(self.name, facts)
        b.interpret(summary, key="summary")
        out = FundamentalOutput(
            metrics={k: v for k, v in m.items()},
            trend={f: [y[f] for y in reversed(annual) if y.get(f) is not None] for f in ("revenue", "net_income")},
            signal=signal,
            summary=summary,
            criteria=[FundamentalCriterion(**c) for c in criteria],
        )
        return AgentResult(agent=self.name, status=AgentStatus.success,
                           data={**out.model_dump(mode="json"), "fiscal_year": fy, "claim_ids": b.index,
                                 "multi_year_cagr": multi_year_cagr,
                                 "sector": sector,
                                 "criteria": criteria,
                                 "company_overview_claim_ids": overview_claim_ids,
                                 "company_overview_unavailable": overview_unavailable,
                                 "peer_comparisons": peer_comparisons,
                                 "peer_claim_ids": peer_claim_ids}, claims=b.claims,
                           limitations=limitations)
