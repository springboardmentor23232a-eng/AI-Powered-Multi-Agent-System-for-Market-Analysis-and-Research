"""Risk Analysis Agent (Module 6).

Two kinds of risk are combined:

1. Market risk, measured from prices (metrics.py): volatility, downside
   deviation, maximum drawdown, Value at Risk, expected shortfall, beta
   against the market index, Sharpe and Sortino ratios.
2. Risks the other agents reveal (crosscheck.py): high debt or losses in the
   fundamentals, negative or legal news, disagreement between the agents, and
   missing or outdated information.

It also prices three-month scenarios (bear / base / bull) and turns everything
into a 0-100 risk score whose parts are all shown, so the score can be checked.
The other agents can be passed in (as the Supervisor will do in Module 7);
if they are not, the Risk Agent runs them itself.
"""

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime

import pandas as pd

from app.agents.fundamental import FundamentalAnalysisAgent
from app.agents.news import NewsSentimentAgent
from app.agents.risk import crosscheck as cc
from app.agents.risk import metrics as rm
from app.agents.technical import TechnicalAnalysisAgent
from app.agents.technical.agent import WARMUP_DAYS
from app.models.enums import AgentStatus, AnalysisPeriod, Market
from app.schemas.agents import (
    BenchmarkInfo,
    DataIssue,
    DrawdownInfo,
    Finding,
    FundamentalAnalysis,
    NewsAnalysis,
    RiskAnalysis,
    RiskChart,
    RiskComponent,
    RiskFactor,
    RiskMetric,
    Scenario,
    TechnicalAnalysis,
)
from app.services.filings import FilingsSource
from app.services.market_data import MarketDataError, MarketDataService, SymbolNotFoundError
from app.services.market_data.symbols import MARKET_CURRENCY, PERIOD_DAYS

AGENT_NAME = "risk_analysis"
AGENT_VERSION = "1.0"

SCENARIO_DAYS = 63  # about three months of trading days
MIN_ROWS = 30

# Approximate 10-year government bond yields, used only for the Sharpe and Sortino ratios.
RISK_FREE_RATE = {Market.NSE: 0.065, Market.BSE: 0.065, Market.NYSE: 0.04, Market.NASDAQ: 0.04}

# Weights of the parts of the risk score (they add up to 1).
WEIGHTS = {"volatility": 0.27, "drawdown": 0.18, "beta": 0.13, "financial": 0.18, "news": 0.14, "disagreement": 0.10}
LEVELS = ((35, "low"), (60, "moderate"), (101, "high"))

LIMITATIONS = [
    "Risk measures are calculated from past prices. Past volatility and drawdowns do not guarantee future ones.",
    "Scenarios assume returns keep the average and volatility of the chosen period (a lognormal model); "
    "real markets have more extreme days than this model expects.",
    "The risk score is a transparent rule of thumb: every part and weight is shown. It is not a credit rating.",
    "Sector risks are general notes about the industry, not findings about this company.",
    "The risk-free rate used for Sharpe and Sortino is an approximate government bond yield (6.5% India, 4% US).",
    "This is research support, not investment advice.",
]


def _band(value: float | None, cuts: tuple[float, ...], scores: tuple[int, ...], missing: int = 50) -> int:
    """Map a value onto a score: below cuts[0] -> scores[0], ..., above the last cut -> scores[-1]."""
    if value is None:
        return missing
    for cut, score in zip(cuts, scores, strict=False):
        if value < cut:
            return score
    return scores[-1]


def _pct(value: float | None) -> str:
    return "n/a" if value is None else f"{value:.1%}"


class RiskAnalysisAgent:
    def __init__(self, market_data: MarketDataService, filings: FilingsSource | None = None):
        self.market_data = market_data
        self.filings = filings

    def run(
        self,
        ticker: str,
        market: Market,
        period: AnalysisPeriod = AnalysisPeriod.ONE_YEAR,
        fundamental: FundamentalAnalysis | None = None,
        technical: TechnicalAnalysis | None = None,
        news: NewsAnalysis | None = None,
        run_missing: bool = True,
    ) -> RiskAnalysis:
        """`run_missing=False` is for the Supervisor (Module 7): it has already tried every
        agent, so a missing result is reported as a gap instead of being tried again here."""
        generated_at = datetime.now(UTC)
        if run_missing:
            fundamental, technical, news = self._other_agents(ticker, market, period, fundamental, technical, news)

        try:
            # The same download and the same window as the Technical Agent, so both
            # agents report the same price and return for the period.
            frame, _quality, price_source = self.market_data.get_history_frame(ticker, market, period, extra_days=WARMUP_DAYS)
        except SymbolNotFoundError as exc:
            return self._unavailable(ticker, market, period, generated_at, str(exc), fundamental, technical, news)
        close = frame["close"].astype(float)
        close = close[close.index >= close.index[-1] - pd.Timedelta(days=PERIOD_DAYS[period])]
        if len(close) < MIN_ROWS:
            return self._unavailable(ticker, market, period, generated_at,
                                     f"only {len(close)} trading day(s) of prices are available, at least {MIN_ROWS} are needed",
                                     fundamental, technical, news)

        issues: list[DataIssue] = []
        sources = [price_source]
        returns = rm.daily_returns(close)
        risk_free = RISK_FREE_RATE[market]
        price = float(close.iloc[-1])

        # Market risk
        volatility = rm.annualised_volatility(returns)
        downside = rm.downside_deviation(returns)
        dd = rm.max_drawdown(close)
        var_hist = rm.historical_var(returns)
        var_param = rm.parametric_var(returns)
        shortfall = rm.expected_shortfall(returns)
        sharpe = rm.sharpe_ratio(returns, risk_free)
        sortino = rm.sortino_ratio(returns, risk_free)
        period_return = float(close.iloc[-1] / close.iloc[0] - 1)

        benchmark = None
        try:
            index_frame, symbol, name, index_source = self.market_data.get_benchmark_frame(market, period)
            index_close = index_frame["close"].astype(float)
            beta, correlation, days = rm.beta_and_correlation(returns, rm.daily_returns(index_close))
            # Both returns run from the first to the last day the two series share.
            shared = close.index.intersection(index_close.index)
            stock_return, index_return = (
                float(s.loc[shared[-1]] / s.loc[shared[0]] - 1) if len(shared) > 1 else None for s in (close, index_close))
            benchmark = BenchmarkInfo(symbol=symbol, name=name, beta=beta, correlation=correlation, days_compared=days,
                                      stock_return=stock_return, benchmark_return=index_return)
            sources.append(index_source)
        except MarketDataError:
            issues.append(DataIssue(code="benchmark_unavailable", severity="warning",
                                    message="The market index could not be loaded, so beta and correlation are missing."))

        metrics = self._metrics(volatility, downside, dd, var_hist, var_param, shortfall, sharpe, sortino,
                                benchmark, period_return, risk_free)
        scenarios = self._scenarios(price, close, returns, dd)

        # Risks the other agents reveal
        sector = fundamental.sector if fundamental is not None else None
        factors = self._market_factors(volatility, dd, benchmark)
        factors += cc.financial_risks(fundamental, sector)
        factors += cc.news_risks(news)
        factors += cc.missing_information(fundamental, technical, news)
        conflicts = cc.find_conflicts(fundamental, technical, news)
        agents = cc.stance_of(fundamental, technical, news)

        components = self._components(volatility, dd, benchmark, factors, fundamental, news, conflicts)
        score = round(sum(c.score * c.weight for c in components))
        level = next(label for limit, label in LEVELS if score < limit)

        chart = RiskChart(
            dates=[d.date() for d in close.index],
            close=[round(v, 4) for v in close],
            drawdown=[round(float(v), 5) for v in rm.drawdown_series(close)],
            daily_returns=[round(float(v), 5) for v in returns],
        )
        findings = self._findings(metrics, dd, benchmark, conflicts, factors)
        summary = self._summary(ticker, period, score, level, volatility, dd, var_hist, benchmark, conflicts, factors, scenarios)

        return RiskAnalysis(
            agent=AGENT_NAME, version=AGENT_VERSION, ticker=ticker, market=market, status=AgentStatus.SUCCESS,
            generated_at=generated_at, period=period, as_of=close.index[-1].date(), currency=MARKET_CURRENCY[market],
            price=price, risk_score=score, risk_level=level, components=components, metrics=metrics,
            drawdown=DrawdownInfo(**dd.__dict__), benchmark=benchmark, scenarios=scenarios, risk_factors=factors,
            conflicts=conflicts, agents=agents, chart=chart, summary=summary, findings=findings,
            data_issues=issues, limitations=LIMITATIONS, sources=sources,
        )

    # ---------- pieces ----------

    def _other_agents(self, ticker, market, period, fundamental, technical, news):
        """Run the agents that were not passed in, in parallel."""
        jobs = {}
        with ThreadPoolExecutor(max_workers=3) as pool:
            if fundamental is None:
                jobs["fundamental"] = pool.submit(FundamentalAnalysisAgent(self.market_data).run, ticker, market)
            if technical is None:
                jobs["technical"] = pool.submit(TechnicalAnalysisAgent(self.market_data).run, ticker, market, period)
            if news is None:
                jobs["news"] = pool.submit(NewsSentimentAgent(self.market_data, self.filings).run, ticker, market)
            results = {}
            for key, job in jobs.items():
                try:
                    results[key] = job.result()
                except MarketDataError:
                    results[key] = None  # provider outage: the risk agent reports the gap
        return (results.get("fundamental", fundamental), results.get("technical", technical),
                results.get("news", news))

    def _unavailable(self, ticker, market, period, generated_at, reason, fundamental, technical, news) -> RiskAnalysis:
        return RiskAnalysis(
            agent=AGENT_NAME, version=AGENT_VERSION, ticker=ticker, market=market, status=AgentStatus.UNAVAILABLE,
            generated_at=generated_at, period=period, as_of=None, currency=MARKET_CURRENCY[market], price=None,
            risk_score=None, risk_level="insufficient_data", components=[], metrics=[], drawdown=None,
            benchmark=None, scenarios=[], risk_factors=cc.missing_information(fundamental, technical, news),
            conflicts=[], agents=cc.stance_of(fundamental, technical, news),
            chart=RiskChart(dates=[], close=[], drawdown=[], daily_returns=[]),
            summary=f"Risk analysis is unavailable: {reason}.", findings=[],
            data_issues=[DataIssue(code="not_enough_prices", severity="error", message=reason)],
            limitations=LIMITATIONS, sources=[],
        )

    @staticmethod
    def _metrics(volatility, downside, dd, var_hist, var_param, shortfall, sharpe, sortino, benchmark,
                 period_return, risk_free) -> list[RiskMetric]:
        rows = [
            RiskMetric(key="volatility", label="Volatility (annualised)", value=volatility, unit="percent",
                       formula="std(daily returns) x sqrt(252)",
                       explanation="How much the price typically swings in a year."),
            RiskMetric(key="downside_deviation", label="Downside deviation", value=downside, unit="percent",
                       formula="sqrt(mean(min(return, 0)^2)) x sqrt(252)",
                       explanation="Like volatility, but only the falls count."),
            RiskMetric(key="max_drawdown", label="Maximum drawdown", value=dd.max_drawdown, unit="percent",
                       formula="largest fall from a previous peak: min(price / running max - 1)",
                       explanation="The worst loss someone buying at the peak would have seen."),
            RiskMetric(key="current_drawdown", label="Current drawdown", value=dd.current_drawdown, unit="percent",
                       formula="1 - today's price / highest price in the period",
                       explanation="How far the price is below its high today."),
            RiskMetric(key="var_95", label="Value at Risk, 1 day, 95%", value=var_hist, unit="percent",
                       formula="-(5th percentile of daily returns)",
                       explanation="On 19 days out of 20 the daily loss was smaller than this."),
            RiskMetric(key="var_95_normal", label="VaR 95% (normal model)", value=var_param, unit="percent",
                       formula="-(mean - 1.645 x std of daily returns)",
                       explanation="The same, assuming bell-curve returns. If it is much lower than the historical VaR, losses come in fat tails."),
            RiskMetric(key="expected_shortfall", label="Expected shortfall, 95%", value=shortfall, unit="percent",
                       formula="-(average return on days worse than the VaR)",
                       explanation="How bad the worst 1 in 20 days were on average."),
            RiskMetric(key="sharpe", label="Sharpe ratio", value=sharpe, unit="ratio",
                       formula=f"(mean daily return - {risk_free:.1%}/252) / std x sqrt(252)",
                       explanation="Return earned per unit of risk taken. Above 1 is good, below 0 means the risk-free rate did better."),
            RiskMetric(key="sortino", label="Sortino ratio", value=sortino, unit="ratio",
                       formula=f"(annual return - {risk_free:.1%}) / downside deviation",
                       explanation="Like Sharpe, but only falls count as risk."),
            RiskMetric(key="period_return", label="Return over the period", value=period_return, unit="percent",
                       formula="last close / first close - 1", explanation="Price change over the chosen period."),
        ]
        if benchmark is not None:
            rows += [
                RiskMetric(key="beta", label=f"Beta vs {benchmark.name}", value=benchmark.beta, unit="ratio",
                           formula="cov(stock, index) / var(index), daily returns",
                           explanation="1.0 moves with the market; 1.5 moves 50% more; 0.5 half as much."),
                RiskMetric(key="correlation", label=f"Correlation with {benchmark.name}", value=benchmark.correlation,
                           unit="ratio", formula="corr(stock daily returns, index daily returns)",
                           explanation="How closely the stock follows the market day to day (-1 to 1)."),
            ]
        return rows

    @staticmethod
    def _scenarios(price, close, returns, dd) -> list[Scenario]:
        scenarios = []
        model = rm.scenario_prices(price, returns, SCENARIO_DAYS)
        if model:
            for name, label, text in (
                ("bear", "Bear case (5th percentile)", "1 chance in 20 of ending lower, if the period's average and volatility continue."),
                ("base", "Base case (median)", "The middle outcome if the period's average return continues."),
                ("bull", "Bull case (95th percentile)", "1 chance in 20 of ending higher, under the same assumption."),
            ):
                scenarios.append(Scenario(name=name, label=label, horizon_days=SCENARIO_DAYS, price=round(model[name], 2),
                                          change=model[name] / price - 1, explanation=text))
        extremes = rm.rolling_window_extremes(close, SCENARIO_DAYS)
        if extremes:
            worst, best = extremes
            scenarios.append(Scenario(name="worst_past", label="Worst 3 months in the period", horizon_days=SCENARIO_DAYS,
                                      price=round(price * (1 + worst), 2), change=worst,
                                      explanation="What the worst three-month stretch of the period would mean from today's price."))
            scenarios.append(Scenario(name="best_past", label="Best 3 months in the period", horizon_days=SCENARIO_DAYS,
                                      price=round(price * (1 + best), 2), change=best,
                                      explanation="The same for the best three-month stretch."))
        if dd.max_drawdown > 0:
            scenarios.append(Scenario(name="repeat_max_drawdown", label="Repeat of the maximum drawdown",
                                      horizon_days=dd.days_peak_to_trough or 0,
                                      price=round(price * (1 - dd.max_drawdown), 2), change=-dd.max_drawdown,
                                      explanation="A stress test: the period's deepest fall happening again from today."))
        return scenarios

    @staticmethod
    def _market_factors(volatility, dd, benchmark) -> list[RiskFactor]:
        factors = []
        if volatility is not None and volatility > 0.35:
            factors.append(RiskFactor(category="market", severity="high" if volatility > 0.5 else "medium",
                                      title="High volatility", detail=f"The price swings about {volatility:.0%} a year.",
                                      source_agent=AGENT_NAME))
        if dd.max_drawdown > 0.3:
            factors.append(RiskFactor(category="market", severity="high" if dd.max_drawdown > 0.5 else "medium",
                                      title="Deep drawdown",
                                      detail=f"The price fell {dd.max_drawdown:.0%} from its peak on {dd.peak_date} to {dd.trough_date}.",
                                      source_agent=AGENT_NAME))
        if dd.current_drawdown > 0.2:
            factors.append(RiskFactor(category="market", severity="medium", title="Well below its high",
                                      detail=f"Today's price is {dd.current_drawdown:.0%} below the period high.",
                                      source_agent=AGENT_NAME))
        if benchmark is not None and benchmark.beta is not None and benchmark.beta > 1.3:
            factors.append(RiskFactor(category="market", severity="medium", title="Amplifies market moves",
                                      detail=f"Beta {benchmark.beta:.2f}: a 10% market fall has meant about a {benchmark.beta * 10:.0f}% fall in this stock.",
                                      source_agent=AGENT_NAME))
        return factors

    @staticmethod
    def _components(volatility, dd, benchmark, factors, fundamental, news, conflicts) -> list[RiskComponent]:
        financial = [f for f in factors if f.category == "financial"]
        points = sum(2 if f.severity == "high" else 1 for f in financial)
        if fundamental is None or fundamental.status != AgentStatus.SUCCESS:
            fin_score, fin_text = 50, "Fundamental analysis unavailable: counted as medium risk."
        else:
            fin_score = _band(points, (1, 2, 4), (15, 40, 65, 85))
            fin_text = f"{len(financial)} financial red flag(s) (high = 2 points, medium = 1): {points} point(s)."

        if news is None or news.status != AgentStatus.SUCCESS:
            news_score, news_text = 50, "No usable news: counted as medium risk."
        else:
            news_score = {"negative": 75, "neutral": 40, "positive": 25}.get(news.overall_sentiment, 50)
            news_text = f"News tone is {news.overall_sentiment} (positive 25, neutral 40, negative 75 points)"
            if any(f.category == "news" and f.severity == "high" for f in factors):
                news_score = min(news_score + 15, 95)
                news_text += "; a negative legal or regulatory story adds 15"
            news_text += "."

        beta = None if benchmark is None else benchmark.beta
        return [
            RiskComponent(key="volatility", label="Volatility", shown_value=_pct(volatility),
                          score=_band(volatility, (0.20, 0.35, 0.50), (20, 45, 70, 90)), weight=WEIGHTS["volatility"],
                          explanation="Below 20% a year = 20 points, 20-35% = 45, 35-50% = 70, above 50% = 90."),
            RiskComponent(key="drawdown", label="Maximum drawdown", shown_value=_pct(dd.max_drawdown),
                          score=_band(dd.max_drawdown, (0.15, 0.30, 0.50), (20, 45, 70, 90)), weight=WEIGHTS["drawdown"],
                          explanation="Below 15% = 20 points, 15-30% = 45, 30-50% = 70, above 50% = 90."),
            RiskComponent(key="beta", label="Market sensitivity (beta)", shown_value="n/a" if beta is None else f"{beta:.2f}",
                          score=_band(beta, (0.8, 1.2, 1.6), (25, 45, 70, 90)), weight=WEIGHTS["beta"],
                          explanation="Below 0.8 = 25 points, 0.8-1.2 = 45, 1.2-1.6 = 70, above 1.6 = 90; missing = 50."),
            RiskComponent(key="financial", label="Financial risk", shown_value=f"{len(financial)} flag(s)",
                          score=fin_score, weight=WEIGHTS["financial"], explanation=fin_text),
            RiskComponent(key="news", label="News risk",
                          shown_value=news.overall_sentiment if news is not None else "n/a",
                          score=news_score, weight=WEIGHTS["news"], explanation=news_text),
            RiskComponent(key="disagreement", label="Disagreement between agents", shown_value=f"{len(conflicts)} conflict(s)",
                          score=_band(len(conflicts), (1, 2), (10, 50, 80)), weight=WEIGHTS["disagreement"],
                          explanation="No conflicts = 10 points, one = 50, two or more = 80. Disagreement means more uncertainty."),
        ]

    @staticmethod
    def _findings(metrics, dd, benchmark, conflicts, factors) -> list[Finding]:
        by_key = {m.key: m for m in metrics}
        findings = []
        for key in ("volatility", "max_drawdown", "var_95", "expected_shortfall"):
            m = by_key[key]
            if m.value is not None:
                findings.append(Finding(category="Market risk", kind="calculated", signal="neutral",
                                        text=f"{m.label}: {m.value:.1%} ({m.formula})."))
        if benchmark is not None and benchmark.beta is not None:
            findings.append(Finding(category="Market risk", kind="calculated", signal="neutral",
                                    text=f"Beta {benchmark.beta:.2f} and correlation {benchmark.correlation:.2f} against {benchmark.name} over {benchmark.days_compared} days."))
        if dd.recovery_date is None and dd.max_drawdown > 0:
            findings.append(Finding(category="Market risk", kind="fact", signal="negative",
                                    text=f"The price has not yet recovered to its {dd.peak_date} peak."))
        for conflict in conflicts:
            findings.append(Finding(category="Conflict", kind="interpretation", signal="negative", text=conflict.description))
        for factor in factors:
            if factor.severity == "high":
                findings.append(Finding(category=factor.category.capitalize(), kind="interpretation", signal="negative",
                                        text=f"{factor.title}: {factor.detail}"))
        return findings

    @staticmethod
    def _summary(ticker, period, score, level, volatility, dd, var_hist, benchmark, conflicts, factors, scenarios) -> str:
        parts = [f"Risk score {score}/100 ({level}) for {ticker} over {period.value}."]
        market = f"The price swings about {_pct(volatility)} a year and fell at most {_pct(dd.max_drawdown)} from a peak"
        if var_hist is not None:
            market += f"; on 1 day in 20 it lost more than {_pct(var_hist)}"
        parts.append(market + ".")
        if benchmark is not None and benchmark.beta is not None:
            parts.append(f"Beta against {benchmark.name} is {benchmark.beta:.2f}.")
        high = [f.title.lower() for f in factors if f.severity == "high"]
        if high:
            parts.append("High-severity risks: " + ", ".join(high) + ".")
        if conflicts:
            parts.append(f"{len(conflicts)} disagreement(s) between the analyses increase uncertainty.")
        bear = next((s for s in scenarios if s.name == "bear"), None)
        bull = next((s for s in scenarios if s.name == "bull"), None)
        if bear and bull:
            parts.append(f"In three months the price would end between {bear.change:+.0%} and {bull.change:+.0%} "
                         "in 9 cases out of 10 if the period's behaviour continued.")
        parts.append("Past risk is not a guarantee of future risk.")
        return " ".join(parts)
