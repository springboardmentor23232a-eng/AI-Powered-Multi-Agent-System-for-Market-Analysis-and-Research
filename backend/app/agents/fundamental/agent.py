"""Fundamental Analysis Agent (Module 3).

Looks at a company's annual statements and answers four questions:
  1. Growth           - are revenue and profit growing?
  2. Profitability    - how much of each sale becomes profit, and what return
                        does the company earn on shareholders' money?
  3. Financial health - how much debt, can it pay short-term bills and interest?
  4. Valuation        - how expensive is the share price compared with
                        earnings and book value?

All numbers are calculated by the formulas in ratios.py from the statements
(nothing is invented), compared with general rule-of-thumb ranges and with a
peer group, and checked for missing or inconsistent data. The wording of the
summary is rule-based, so the same data always gives the same text.
"""

import logging
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime

from app.agents.fundamental import ratios
from app.agents.fundamental.peers import find_peer_group
from app.models.enums import AgentStatus, AnalysisPeriod, Market
from app.schemas.agents import (
    DataIssue,
    Finding,
    FundamentalAnalysis,
    Metric,
    PeerComparison,
    PeerRow,
    YearlyFigures,
)
from app.schemas.market import FinancialStatement
from app.services.market_data import MarketDataError, MarketDataService, SymbolNotFoundError
from app.services.market_data.symbols import MARKET_CURRENCY

logger = logging.getLogger(__name__)

AGENT_NAME = "fundamental_analysis"
AGENT_VERSION = "1.0"

FINANCIAL_SECTORS = {"Financial Services"}
STALE_AFTER_DAYS = 456  # about 15 months after the fiscal year end
OVERALL_THRESHOLD = 0.3  # net share of good (or weak) measures needed for "strong" (or "weak")

LIMITATIONS = [
    "Based on annual statements as reported to Yahoo Finance; results published after the last fiscal year are not included.",
    "The strong / moderate / weak ranges are general rules of thumb. Normal values differ a lot between industries, so the peer table is the better comparison.",
    "This is research support, not investment advice.",
]

CATEGORY_TITLES = {
    "growth": "Growth",
    "profitability": "Profitability",
    "financial_health": "Financial health",
    "valuation": "Valuation",
}


# ---------- small helpers ----------


def series(statement: FinancialStatement, key: str) -> dict[date, float | None]:
    for item in statement.items:
        if item.key == key:
            return dict(zip(statement.periods, item.values, strict=True))
    return {}


def grade(value, strong, weak, higher_is_better=True):
    """Return (assessment, signal) for a value compared with two thresholds."""
    if value is None:
        return None, "neutral"
    if higher_is_better:
        if value >= strong:
            return "strong", "positive"
        if value < weak:
            return "weak", "negative"
    else:
        if value <= strong:
            return "strong", "positive"
        if value > weak:
            return "weak", "negative"
    return "moderate", "neutral"


def valuation_grade(value, low, high):
    if value is None:
        return None, "neutral"
    if value < low:
        return "low", "positive"
    if value > high:
        return "high", "negative"
    return "fair", "neutral"


def pct(value: float | None) -> str:
    return "n/a" if value is None else f"{value * 100:.1f}%"


def times(value: float | None) -> str:
    return "n/a" if value is None else f"{value:.2f}x"


def short_number(value: float | None) -> str:
    if value is None:
        return "n/a"
    for limit, suffix in ((1e12, "T"), (1e9, "B"), (1e6, "M"), (1e3, "K")):
        if abs(value) >= limit:
            return f"{value / limit:.2f}{suffix}"
    return f"{value:.2f}"


class FundamentalAnalysisAgent:
    def __init__(self, market_data: MarketDataService):
        self.market_data = market_data

    # ---------- public entry point ----------

    def run(self, ticker: str, market: Market) -> FundamentalAnalysis:
        generated_at = datetime.now(UTC)
        issues: list[DataIssue] = []
        sources = []

        try:
            financials = self.market_data.get_financials(ticker, market)
        except SymbolNotFoundError as exc:
            return self._unavailable(ticker, market, generated_at, str(exc))
        sources.append(financials.source)

        profile_info: dict = {}
        company_name = sector = None
        try:
            profile = self.market_data.get_profile(ticker, market)
            company_name, sector = profile.name, profile.sector
            profile_info, _ = self.market_data.get_info(ticker, market)
            sources.append(profile.source)
        except MarketDataError:
            issues.append(DataIssue(code="profile_unavailable", severity="info",
                                    message="Company profile could not be loaded; sector-specific notes are skipped."))

        price = price_date = None
        try:
            prices, _report, price_source = self.market_data.get_history_frame(ticker, market, AnalysisPeriod.ONE_MONTH)
            price, price_date = float(prices["close"].iloc[-1]), prices.index[-1].date()
            sources.append(price_source)
        except MarketDataError:
            issues.append(DataIssue(code="price_unavailable", severity="warning",
                                    message="The latest share price could not be loaded, so valuation ratios are skipped."))

        if financials.missing_items:
            issues.append(DataIssue(code="missing_items", severity="info",
                                    message="Not reported by the provider: " + ", ".join(financials.missing_items) + "."))

        is_financial = sector in FINANCIAL_SECTORS
        price_currency = MARKET_CURRENCY[market]
        statement_currency = financials.currency or price_currency
        same_currency = True
        valuation_price = price
        if statement_currency != price_currency and price is not None:
            # e.g. Infosys reports in USD but trades in INR on NSE. Convert the share
            # price into the reporting currency so P/E and P/B compare like with like.
            try:
                rate, fx_source = self.market_data.get_fx_rate(statement_currency, price_currency)
                valuation_price = price / rate
                sources.append(fx_source)
                issues.append(DataIssue(
                    code="currency_converted", severity="info",
                    message=f"Statements are in {statement_currency} but the share trades in {price_currency}. "
                            f"For valuation the price was converted at 1 {statement_currency} = {rate:.4f} {price_currency}.",
                ))
            except MarketDataError:
                same_currency = False
                issues.append(DataIssue(
                    code="currency_mismatch", severity="warning",
                    message=f"Statements are in {statement_currency} but the share trades in {price_currency}, and no "
                            "exchange rate was available. Valuation ratios are not calculated to avoid mixing currencies.",
                ))

        inc, bal, cf = financials.income_statement, financials.balance_sheet, financials.cash_flow
        periods = sorted(set(inc.periods) | set(bal.periods), reverse=True)
        data = {
            key: series(statement, key)
            for statement, keys in (
                (inc, ["total_revenue", "gross_profit", "operating_income", "net_income", "interest_expense",
                       "diluted_eps", "diluted_shares"]),
                (bal, ["total_assets", "total_liabilities", "stockholders_equity", "total_debt",
                       "current_assets", "current_liabilities", "shares_outstanding"]),
                (cf, ["operating_cash_flow", "free_cash_flow"]),
            )
            for key in keys
        }

        def value(key, index=0):
            if index >= len(periods):
                return None
            return data[key].get(periods[index])

        history = self._history(periods, value)
        issues += self._consistency_checks(periods, value)

        metrics = self._metrics(periods, value, profile_info, valuation_price, same_currency, is_financial, issues)
        peers = self._peers(ticker, market, profile_info)
        findings = self._findings(metrics, peers)
        overall = self._overall(metrics)
        summary = self._summary(company_name or ticker, metrics, overall, issues, periods)

        return FundamentalAnalysis(
            agent=AGENT_NAME,
            version=AGENT_VERSION,
            ticker=ticker,
            market=market,
            status=AgentStatus.SUCCESS,
            generated_at=generated_at,
            company_name=company_name,
            sector=sector,
            currency=financials.currency,
            price=price,
            price_date=price_date,
            overall=overall,
            summary=summary,
            metrics=metrics,
            history=history,
            peers=peers,
            findings=findings,
            data_issues=issues,
            limitations=LIMITATIONS,
            sources=sources,
        )

    # ---------- pieces ----------

    def _unavailable(self, ticker, market, generated_at, reason) -> FundamentalAnalysis:
        """No statements at all: say so clearly instead of returning made-up numbers."""
        return FundamentalAnalysis(
            agent=AGENT_NAME, version=AGENT_VERSION, ticker=ticker, market=market,
            status=AgentStatus.UNAVAILABLE, generated_at=generated_at,
            company_name=None, sector=None, currency=None, price=None, price_date=None,
            overall="insufficient_data",
            summary=f"Fundamental analysis is unavailable: {reason}.",
            metrics=[], history=[],
            peers=PeerComparison(group=None, rows=[], ranks={}, note="No data."),
            findings=[],
            data_issues=[DataIssue(code="no_statements", severity="error", message=reason)],
            limitations=LIMITATIONS, sources=[],
        )

    def _history(self, periods, value) -> list[YearlyFigures]:
        rows = []
        for i, period_end in enumerate(periods):
            revenue, net_income = value("total_revenue", i), value("net_income", i)
            rows.append(YearlyFigures(
                fiscal_year=period_end.year,
                period_end=period_end,
                revenue=revenue,
                net_income=net_income,
                operating_income=value("operating_income", i),
                revenue_growth=ratios.growth(revenue, value("total_revenue", i + 1)),
                net_margin=ratios.margin(net_income, revenue),
                operating_margin=ratios.margin(value("operating_income", i), revenue),
                return_on_equity=ratios.return_on_equity(
                    net_income, value("stockholders_equity", i), value("stockholders_equity", i + 1)),
                debt_to_equity=ratios.debt_to_equity(value("total_debt", i), value("stockholders_equity", i)),
            ))
        return rows

    def _consistency_checks(self, periods, value) -> list[DataIssue]:
        issues = []
        if not periods:
            return [DataIssue(code="no_periods", severity="error", message="No fiscal years were reported.")]
        if len(periods) < 2:
            issues.append(DataIssue(code="single_year", severity="warning",
                                    message="Only one fiscal year is available, so growth cannot be calculated."))

        age = (date.today() - periods[0]).days
        if age > STALE_AFTER_DAYS:
            issues.append(DataIssue(code="outdated_statements", severity="warning",
                                    message=f"The latest annual statement ends on {periods[0]}, more than 15 months ago."))

        gaps = []
        for i, period_end in enumerate(periods):
            fy = period_end.year
            assets, liabilities, equity = value("total_assets", i), value("total_liabilities", i), value("stockholders_equity", i)
            if None not in (assets, liabilities, equity) and assets > 0:
                gap = abs(assets - liabilities - equity) / assets
                if gap > 0.02:
                    gaps.append(f"FY{fy} {gap:.1%}")
            revenue, net_income = value("total_revenue", i), value("net_income", i)
            if revenue is not None and net_income is not None and revenue > 0 and net_income > revenue:
                issues.append(DataIssue(code="net_income_above_revenue", severity="warning",
                                        message=f"FY{fy}: net income is larger than revenue, which points to a one-off gain or a data error."))
            if equity is not None and equity <= 0:
                issues.append(DataIssue(code="negative_equity", severity="warning",
                                        message=f"FY{fy}: shareholders' equity is zero or negative, so ROE and P/B are not meaningful."))
            change = ratios.growth(revenue, value("total_revenue", i + 1))
            if change is not None and (change > 1 or change < -0.5):
                issues.append(DataIssue(code="unusual_revenue_change", severity="info",
                                        message=f"FY{fy}: revenue changed by {change:.0%}, which may come from an acquisition, a sale or restated figures."))
        if gaps:
            issues.append(DataIssue(
                code="balance_sheet_gap", severity="info",
                message="Assets differ from liabilities + equity (" + ", ".join(gaps) + "). "
                        "This is usually minority interest, which the provider reports separately.",
            ))
        return issues

    def _metrics(self, periods, value, info, price, same_currency, is_financial, issues) -> list[Metric]:
        metrics: list[Metric] = []
        if not periods:
            return metrics
        fy = periods[0].year
        years_back = len(periods) - 1

        def add(key, label, category, val, unit, formula, inputs, assessed=(None, "neutral"), provider=None, note=None):
            assessment, signal = assessed
            metrics.append(Metric(key=key, label=label, category=category, value=val, unit=unit, formula=formula,
                                  inputs=inputs, fiscal_year=fy, assessment=assessment, signal=signal,
                                  provider_value=provider, note=note))

        revenue, prev_revenue = value("total_revenue"), value("total_revenue", 1)
        net_income, prev_net_income = value("net_income"), value("net_income", 1)
        equity, prev_equity = value("stockholders_equity"), value("stockholders_equity", 1)
        assets, prev_assets = value("total_assets"), value("total_assets", 1)

        # Growth
        g = ratios.growth(revenue, prev_revenue)
        add("revenue_growth", "Revenue growth (YoY)", "growth", g, "percent", "revenue / previous revenue - 1",
            {"revenue": revenue, "previous_revenue": prev_revenue}, grade(g, 0.10, 0.0), info.get("revenueGrowth"),
            note="Provider value is the latest quarter vs the same quarter last year." if info.get("revenueGrowth") is not None else None)
        if years_back >= 2:
            c = ratios.cagr(revenue, value("total_revenue", years_back), years_back)
            add("revenue_cagr", f"Revenue CAGR ({years_back} years)", "growth", c, "percent",
                f"(revenue / revenue {years_back} years ago)^(1/{years_back}) - 1",
                {"revenue": revenue, "earliest_revenue": value("total_revenue", years_back)}, grade(c, 0.10, 0.0))
        ng = ratios.growth(net_income, prev_net_income)
        add("net_income_growth", "Net income growth (YoY)", "growth", ng, "percent", "net income / previous net income - 1",
            {"net_income": net_income, "previous_net_income": prev_net_income}, grade(ng, 0.10, 0.0),
            note="Not meaningful when last year's net income was zero or a loss." if ng is None and prev_net_income is not None else None)

        # Profitability
        if not is_financial:
            gm = ratios.margin(value("gross_profit"), revenue)
            add("gross_margin", "Gross margin", "profitability", gm, "percent", "gross profit / revenue",
                {"gross_profit": value("gross_profit"), "revenue": revenue}, grade(gm, 0.40, 0.20))
            om = ratios.margin(value("operating_income"), revenue)
            add("operating_margin", "Operating margin", "profitability", om, "percent", "operating income / revenue",
                {"operating_income": value("operating_income"), "revenue": revenue}, grade(om, 0.20, 0.10))
        nm = ratios.margin(net_income, revenue)
        add("net_margin", "Net profit margin", "profitability", nm, "percent", "net income / revenue",
            {"net_income": net_income, "revenue": revenue}, grade(nm, 0.15, 0.05), info.get("profitMargins"))
        roe = ratios.return_on_equity(net_income, equity, prev_equity)
        add("roe", "Return on equity (ROE)", "profitability", roe, "percent", "net income / average shareholders' equity",
            {"net_income": net_income, "equity": equity, "previous_equity": prev_equity}, grade(roe, 0.15, 0.08),
            info.get("returnOnEquity"), note="Provider value uses the last four quarters.")
        roa = ratios.return_on_assets(net_income, assets, prev_assets)
        add("roa", "Return on assets (ROA)", "profitability", roa, "percent", "net income / average total assets",
            {"net_income": net_income, "assets": assets, "previous_assets": prev_assets},
            grade(roa, 0.01, 0.005) if is_financial else grade(roa, 0.07, 0.03),
            note="Banks work with thin ROA (about 1% is good); a bank-specific range is used." if is_financial else None)

        # Financial health
        de = ratios.debt_to_equity(value("total_debt"), equity)
        provider_de = info.get("debtToEquity")
        add("debt_to_equity", "Debt to equity", "financial_health", de, "times", "total debt / shareholders' equity",
            {"total_debt": value("total_debt"), "equity": equity},
            (None, "neutral") if is_financial else grade(de, 0.5, 1.5, higher_is_better=False),
            None if provider_de is None else provider_de / 100,
            note="Not assessed for banks: borrowing is their raw material." if is_financial else None)
        if not is_financial:
            cr = ratios.current_ratio(value("current_assets"), value("current_liabilities"))
            add("current_ratio", "Current ratio", "financial_health", cr, "times", "current assets / current liabilities",
                {"current_assets": value("current_assets"), "current_liabilities": value("current_liabilities")},
                grade(cr, 1.5, 1.0), info.get("currentRatio"))
            ic = ratios.interest_coverage(value("operating_income"), value("interest_expense"))
            add("interest_coverage", "Interest coverage", "financial_health", ic, "times", "operating income / interest expense",
                {"operating_income": value("operating_income"), "interest_expense": value("interest_expense")},
                grade(ic, 5, 2))
        fcf = value("free_cash_flow")
        fcf_margin = ratios.margin(fcf, revenue)
        add("fcf_margin", "Free cash flow margin", "financial_health", fcf_margin, "percent",
            "free cash flow / revenue", {"free_cash_flow": fcf, "revenue": revenue},
            (None, "neutral") if is_financial else grade(fcf_margin, 0.10, 0.0))

        # Valuation
        if price is not None and same_currency:
            shares = value("shares_outstanding") or value("diluted_shares") or info.get("sharesOutstanding")
            eps = value("diluted_eps")
            eps_note = "Uses diluted EPS from the last annual report. The provider's trailing P/E uses the last four quarters."
            if eps is None:
                eps = ratios.earnings_per_share(net_income, shares)
                eps_note = "EPS not reported, calculated as net income / shares outstanding. " + eps_note
            pe = ratios.price_to_earnings(price, eps)
            add("pe", "Price / earnings (P/E)", "valuation", pe, "times", "share price / earnings per share",
                {"price": price, "eps": eps}, valuation_grade(pe, 15, 30), info.get("trailingPE"),
                note=eps_note if pe is not None else "Not meaningful: earnings per share is zero or negative.")
            pb = ratios.price_to_book(price, equity, shares)
            add("pb", "Price / book (P/B)", "valuation", pb, "times", "share price / (equity / shares outstanding)",
                {"price": price, "equity": equity, "shares": shares}, valuation_grade(pb, 1.5, 5), info.get("priceToBook"))
            market_cap = None if shares is None else price * shares
            ps = ratios.price_to_sales(market_cap, revenue)
            add("ps", "Price / sales (P/S)", "valuation", ps, "times", "market cap / revenue",
                {"market_cap": market_cap, "revenue": revenue}, valuation_grade(ps, 1, 8))
        return metrics

    def _peers(self, ticker: str, market: Market, target_info: dict) -> PeerComparison:
        found = find_peer_group(ticker, market)
        if found is None:
            return PeerComparison(group=None, rows=[], ranks={},
                                  note="No peer group is defined for this stock yet, so no peer comparison is shown.")
        group, members = found

        def load(member):
            member_ticker, member_market = member
            if member_ticker == ticker:
                return member_ticker, target_info or None, True
            try:
                info, _ = self.market_data.get_info(member_ticker, member_market)
                return member_ticker, info, False
            except MarketDataError:
                logger.info("Peer %s skipped: no data", member_ticker)
                return member_ticker, None, False

        with ThreadPoolExecutor(max_workers=5) as pool:
            loaded = list(pool.map(load, members))

        rows = []
        for member_ticker, info, is_target in loaded:
            if not info:
                continue
            de = info.get("debtToEquity")
            rows.append(PeerRow(
                ticker=member_ticker,
                name=info.get("shortName") or info.get("longName") or member_ticker,
                is_target=is_target,
                pe=info.get("trailingPE"),
                pb=info.get("priceToBook"),
                roe=info.get("returnOnEquity"),
                net_margin=info.get("profitMargins"),
                debt_to_equity=None if de is None else de / 100,
                revenue_growth=info.get("revenueGrowth"),
            ))

        ranks = {}
        target = next((r for r in rows if r.is_target), None)
        if target:
            for field, higher_is_better in (("roe", True), ("net_margin", True), ("revenue_growth", True),
                                            ("pe", False), ("pb", False), ("debt_to_equity", False)):
                values = [getattr(r, field) for r in rows if getattr(r, field) is not None
                          and not (field in ("pe", "pb") and getattr(r, field) <= 0)]
                mine = getattr(target, field)
                if mine is None or len(values) < 2 or mine not in values:
                    continue
                ordered = sorted(values, reverse=higher_is_better)
                ranks[field] = f"{ordered.index(mine) + 1} of {len(ordered)}"

        return PeerComparison(
            group=group, rows=rows, ranks=ranks,
            note="Peer figures are the provider's trailing (last four quarters) values, so every company is measured "
                 "the same way. Rank 1 = best (highest ROE, margin and growth; lowest P/E, P/B and debt).",
        )

    def _findings(self, metrics: list[Metric], peers: PeerComparison) -> list[Finding]:
        findings = []
        for m in metrics:
            if m.value is None:
                continue
            shown = pct(m.value) if m.unit == "percent" else times(m.value)
            text = f"{m.label} was {shown} in FY{m.fiscal_year} ({m.formula})."
            if m.assessment:
                text += f" Assessed as {m.assessment}."
            findings.append(Finding(category=CATEGORY_TITLES[m.category], text=text, kind="calculated", signal=m.signal))

        for category, title in CATEGORY_TITLES.items():
            signals = [m.signal for m in metrics if m.category == category and m.assessment]
            if not signals:
                continue
            positive, negative = signals.count("positive"), signals.count("negative")
            if positive > negative:
                text, signal = f"{title} looks favourable: {positive} of {len(signals)} measures are in the good range.", "positive"
            elif negative > positive:
                text, signal = f"{title} is a concern: {negative} of {len(signals)} measures are in the weak range.", "negative"
            else:
                text, signal = f"{title} is mixed or average.", "neutral"
            findings.append(Finding(category=title, text=text, kind="interpretation", signal=signal))

        if peers.ranks:
            ranked = ", ".join(f"{k.replace('_', ' ')} {v}" for k, v in peers.ranks.items())
            findings.append(Finding(category="Peers", text=f"Against {peers.group}: {ranked}.", kind="calculated"))
        return findings

    def _overall(self, metrics: list[Metric]) -> str:
        assessed = [m for m in metrics if m.assessment and m.category != "valuation"]
        if len(assessed) < 4:
            return "insufficient_data"
        # +1 for every measure in the good range, -1 for every weak one, divided by the
        # number of measures. Mostly "moderate" results therefore count as mixed.
        score = sum(1 if m.signal == "positive" else -1 if m.signal == "negative" else 0 for m in assessed)
        share = score / len(assessed)
        if share >= OVERALL_THRESHOLD:
            return "strong"
        if share <= -OVERALL_THRESHOLD:
            return "weak"
        return "mixed"

    def _summary(self, name, metrics, overall, issues, periods) -> str:
        by_key = {m.key: m for m in metrics}

        def get(key):
            return by_key[key].value if key in by_key else None

        if not periods:
            return f"No annual statements were available for {name}."
        fy = periods[0].year
        parts = []
        growth_text = f"Revenue changed by {pct(get('revenue_growth'))} in FY{fy}"
        if get("revenue_cagr") is not None:
            growth_text += f" ({pct(get('revenue_cagr'))} a year over {len(periods) - 1} years)"
        growth_text += f", and net income by {pct(get('net_income_growth'))}."
        parts.append(growth_text)
        parts.append(f"The company kept {pct(get('net_margin'))} of revenue as net profit and earned "
                     f"{pct(get('roe'))} on shareholders' equity.")
        if "current_ratio" in by_key:
            health = [f"Debt is {times(get('debt_to_equity'))} equity"]
            if get("current_ratio") is not None:
                health.append(f"the current ratio is {times(get('current_ratio'))}")
            if get("interest_coverage") is not None:
                health.append(f"operating profit covers interest {times(get('interest_coverage'))}")
            parts.append(", ".join(health) + ".")
        else:
            parts.append(f"Debt is {times(get('debt_to_equity'))} equity (normal for a bank, so it is not graded).")
        if get("pe") is not None:
            parts.append(f"At the latest price the shares trade at {times(get('pe'))} annual earnings and "
                         f"{times(get('pb'))} book value.")
        elif "pe" in by_key:
            parts.append("P/E is not meaningful because earnings per share is zero or negative.")
        label = {"strong": "strong", "weak": "weak", "mixed": "mixed",
                 "insufficient_data": "hard to judge because too much data is missing"}[overall]
        parts.append(f"Overall the fundamentals look {label}.")
        warnings = [i for i in issues if i.severity in ("warning", "error")]
        if warnings:
            parts.append(f"{len(warnings)} data warning(s) should be read before relying on these numbers.")
        return " ".join(parts)
