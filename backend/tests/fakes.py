"""Deterministic in-memory market data provider for tests (no network)."""

import math
import random
from datetime import date, datetime, timedelta, timezone

from app.market_data.base import (
    BenchmarkHistory,
    CompanyProfile,
    FinancialStatements,
    NewsItem,
    PriceBar,
    PriceHistory,
    SearchResult,
    SourceInfo,
    TickerNotFoundError,
    with_content_hash,
)
from app.market_data.markets import PERIOD_DAYS, AnalysisPeriod, Market, normalize_ticker

# Simple round numbers so expected ratios are easy to check by hand
COMPANIES = {
    ("ACME", Market.NASDAQ): {
        "name": "Acme Corp",
        "sector": "Technology",
        "price": 50.0,
        "shares": 1_000.0,
        "drift": 0.0007,
        "vol": 0.012,
        "years": {
            # period: revenue, gross_profit, op_income, net_income, equity, debt, assets, liabilities, cur_assets, cur_liab, interest, ocf, capex, eps
            "2022-12-31": (800.0, 400.0, 160.0, 80.0, 400.0, 200.0, 1000.0, 600.0, 300.0, 200.0, -10.0, 120.0, -30.0, 0.08),
            "2023-12-31": (900.0, 450.0, 180.0, 90.0, 450.0, 225.0, 1100.0, 650.0, 330.0, 220.0, -12.0, 130.0, -35.0, 0.09),
            "2024-12-31": (1000.0, 500.0, 200.0, 100.0, 500.0, 250.0, 1200.0, 700.0, 360.0, 240.0, -10.0, 150.0, -50.0, 0.10),
        },
    },
    ("PEER1", Market.NASDAQ): {
        "name": "Peer One",
        "sector": "Technology",
        "price": 40.0,
        "shares": 1_000.0,
        "years": {
            "2023-12-31": (500.0, 200.0, 60.0, 50.0, 400.0, 400.0, 900.0, 500.0, 200.0, 200.0, -10.0, 70.0, -20.0, 0.05),
            "2024-12-31": (550.0, 220.0, 66.0, 55.0, 440.0, 440.0, 950.0, 510.0, 210.0, 200.0, -10.0, 75.0, -20.0, 0.055),
        },
    },
    ("RELIANCE", Market.NSE): {
        "name": "Reliance Industries Limited",
        "sector": "Energy",
        "price": 1300.0,
        "shares": 1_000.0,
        "currency": "INR",
        "years": {
            "2024-03-31": (900_000.0, None, 90_000.0, 70_000.0, 800_000.0, 300_000.0, 1_700_000.0, 900_000.0, None, None, None, 150_000.0, -120_000.0, 70.0),
        },
    },
}

def _news(i, title, publisher, day, summary="", kind="news", tickers=("ACME",), url=None):
    url = url or f"https://example.com/news/{i}"
    published = datetime(2025, 6, day, 14, 0, tzinfo=timezone.utc)
    return with_content_hash(NewsItem(
        id=i, title=title, publisher=publisher, url=url, published_at=published, summary=summary or None,
        content_type=kind, related_tickers=list(tickers),
        source=SourceInfo(provider="Fake provider", source_type="press_release" if kind == "press_release" else "news",
                          title=title, url=url, published_at=published),
    ))


# Raw (unfiltered) Yahoo-style news for ACME: 14 items. 3 are dropped (duplicate x2, other stock), 1 mentions Acme
# only in passing, 10 are analysed (2 official press releases, 1 third-party release).
FAKE_NEWS = [
    _news("n1", "Acme beats estimates as quarterly profit jumps to $120 million", "Reuters", 26,
          "Acme Corp reported strong quarterly results, with revenue growth of 12%."),
    _news("n2", "Acme misses estimates as quarterly profit slumps to $95 million", "Bloomberg", 27,
          "Acme Corp posted weak quarterly results and revenue fell 4%."),
    _news("n3", "Acme to acquire Widget Labs for $500 million in cash deal", "CNBC", 24,
          "Acme Corp said the acquisition is expected to boost its cloud business. Terms were not disclosed."),
    _news("n4", "Acme reportedly in talks to buy chipmaker Silica for $2 billion, sources said", "MarketWire", 25),
    _news("n5", "Regulator opens probe into Acme over data privacy violations", "Financial Times", 20),
    _news("n6", "Acme Corp announces quarterly dividend of $0.25 per share", "Business Wire", 18,
          kind="press_release"),
    _news("n7", "Acme to acquire Widget Labs for $500 million in cash deal", "CNBC", 24,
          url="https://example.com/news/n3?utm_source=feed"),  # duplicate of n3
    _news("n8", "Oil prices steady ahead of OPEC meeting", "Reuters", 26, tickers=("XOM",)),  # about another stock
    _news("n9", "Acme names new chief financial officer", "Wall Street Journal", 10),
    _news("n10", "Acme raises full-year outlook on strong cloud demand", "Barron's", 15),
    _news("n12", "Acme Corp reports second quarter results", "Business Wire", 12,
          "Acme Corp today reported second quarter results, with EPS of $1.52 and revenue growth of 9%.",
          kind="press_release"),
    _news("n13", "Global Cloud Software Market Forecast to Reach $90 Billion by 2030, Profiling Acme and 20 Other Key Players",
          "GlobeNewswire", 20,
          "DUBLIN, June 20, 2025 (GLOBE NEWSWIRE) -- The \"Cloud Software Market\" report has been added to ResearchAndMarkets.com's offering.",
          kind="press_release"),  # a press-release feed item NOT issued by Acme
    _news("n14", "Five software stocks analysts like for 2026", "Seeking Alpha", 22,
          "Analysts favour Globex and Initech this year. Acme shares plunge on weak guidance, one note said.",
          tickers=("ACME", "GLBX")),  # Acme is named only in the second sentence
    _news("n11", "Acme to acquire Widget Labs for $500 million in cash deal", "CNBC", 24,
          url="https://example.com/other-path"),  # near-identical title, different URL
]

FIELD_NAMES = (
    ("income", "Total Revenue"), ("income", "Gross Profit"), ("income", "Operating Income"), ("income", "Net Income"),
    ("balance", "Stockholders Equity"), ("balance", "Total Debt"), ("balance", "Total Assets"),
    ("balance", "Total Liabilities Net Minority Interest"), ("balance", "Current Assets"),
    ("balance", "Current Liabilities"), ("income", "Interest Expense"), ("cash", "Operating Cash Flow"),
    ("cash", "Capital Expenditure"), ("income", "Diluted EPS"),
)


class FakeProvider:
    name = "Fake provider"

    def __init__(self):
        self.calls: list[tuple] = []

    def _company(self, ticker: str, market: Market) -> dict:
        key = (normalize_ticker(ticker, market), market)
        if key not in COMPANIES:
            raise TickerNotFoundError(f"{ticker} not found on {market.value}")
        return COMPANIES[key]

    def search(self, query, market=None, limit=10):
        q = query.upper()
        return [
            SearchResult(ticker=t, market=m, name=c["name"], exchange=m.value, provider_symbol=t)
            for (t, m), c in COMPANIES.items()
            if (q in t or q in c["name"].upper()) and (market is None or m == market)
        ][:limit]

    _paths: dict = {}

    def _path(self, ticker: str, c: dict) -> list[tuple[date, float]]:
        """One seeded 5-year random walk per ticker that ends exactly at the profile price,
        so every period is a slice of the same history (as with a real provider)."""
        if ticker not in self._paths:
            rng = random.Random(sum(map(ord, ticker)))
            end = date(2025, 6, 30)
            days = [end - timedelta(days=i) for i in range(1826)][::-1]
            days = [d for d in days if d.weekday() < 5]
            drift, sd = c.get("drift", 0.0008), c.get("vol", 0.011)
            logp, path = 0.0, []
            for _ in days:
                logp += rng.gauss(drift, sd)
                path.append(logp)
            closes = [c["price"] * math.exp(v - path[-1]) for v in path]
            self._paths[ticker] = list(zip(days, closes))
        return self._paths[ticker]

    def get_price_history(self, ticker, market, period):
        self.calls.append(("history", ticker, market, period))
        c = self._company(ticker, market)
        path = self._path(normalize_ticker(ticker, market), c)
        cutoff = path[-1][0] - timedelta(days=PERIOD_DAYS[period] - 1)
        bars, prev = [], None
        for d, close in path:
            if d >= cutoff:
                o = prev if prev is not None else close
                bars.append(PriceBar(date=d.isoformat(), open=o, high=max(o, close) * 1.004, low=min(o, close) * 0.996,
                                     close=close, adj_close=close, volume=1000 + d.toordinal() % 500))
            prev = close
        return with_content_hash(PriceHistory(
            ticker=ticker, market=market, provider_symbol=ticker, period=period, currency=c.get("currency", "USD"), bars=bars,
            source=SourceInfo(provider=self.name, source_type="price_history", title=f"{ticker} prices", url=f"https://example.com/{ticker}/history"),
        ))

    def get_profile(self, ticker, market):
        self.calls.append(("profile", ticker, market))
        c = self._company(ticker, market)
        cur = c.get("currency", "USD")
        return with_content_hash(CompanyProfile(
            ticker=normalize_ticker(ticker, market), market=market, provider_symbol=ticker, name=c["name"], sector=c["sector"],
            currency=cur, financial_currency=c.get("financial_currency", cur), current_price=c["price"], shares_outstanding=c["shares"],
            market_cap=c["price"] * c["shares"],
            source=SourceInfo(provider=self.name, source_type="company_profile", title=f"{c['name']} profile", url=f"https://example.com/{ticker}"),
        ))

    def get_financials(self, ticker, market):
        self.calls.append(("financials", ticker, market))
        c = self._company(ticker, market)
        income, balance, cash = {}, {}, {}
        for period, values in c["years"].items():
            income[period], balance[period], cash[period] = {}, {}, {}
            for (stmt, name), v in zip(FIELD_NAMES, values):
                {"income": income, "balance": balance, "cash": cash}[stmt][period][name] = v
        return with_content_hash(FinancialStatements(
            ticker=normalize_ticker(ticker, market), market=market, provider_symbol=ticker,
            income_statement=income, balance_sheet=balance, cash_flow=cash,
            source=SourceInfo(provider=self.name, source_type="financial_statements", title=f"{ticker} financials", url=f"https://example.com/{ticker}/financials"),
        ))

    # exchange rates for cross-listed companies (1 base = rate quote); set fx_error to make every lookup fail
    fx_rates: dict = {("USD", "INR"): 85.0}
    fx_error: str | None = None

    def get_fx_rate(self, base, quote, on=None):
        from app.market_data.base import ProviderError
        from app.market_data.fx import FxRate

        self.calls.append(("fx", base, quote))
        if self.fx_error:
            raise ProviderError(self.fx_error)
        if (base, quote) not in self.fx_rates:
            raise ProviderError(f"no {base}/{quote} rate")
        day = (on or date(2025, 6, 30)).isoformat()
        symbol = f"{base}{quote}=X"
        return FxRate(base=base, quote=quote, rate=self.fx_rates[(base, quote)], date=day, symbol=symbol, provider=self.name,
                      source=SourceInfo(provider=self.name, source_type="fx_rate", data_as_of=day, content_hash=f"fx-{symbol}-{day}",
                                        title=f"Exchange rate {base}/{quote} ({symbol}), daily close {day}",
                                        url=f"https://example.com/fx/{symbol}"))

    def get_news(self, ticker, market, limit=20):
        self.calls.append(("news", ticker, market))
        self._company(ticker, market)  # unknown ticker -> TickerNotFoundError
        if normalize_ticker(ticker, market) != "ACME":
            return []  # other fake companies have no news: exercises the "no news" path
        return sorted(FAKE_NEWS, key=lambda n: n.published_at, reverse=True)[:limit]

    def get_index_history(self, symbol, name, period):
        """Deterministic index closes for the dashboard strip (seeded by the symbol)."""
        self.calls.append(("index", symbol, period))
        rng = random.Random(sum(map(ord, symbol)))
        end = date(2025, 6, 30)
        days = [d for d in ((end - timedelta(days=i)) for i in range(31)) if d.weekday() < 5][::-1]
        level, bars = 1000.0, []
        for d in days:
            level *= math.exp(rng.gauss(0.0005, 0.01))
            bars.append(PriceBar(date=d.isoformat(), open=level, high=level, low=level, close=level, adj_close=level, volume=None))
        return with_content_hash(BenchmarkHistory(
            market=Market.NSE, name=name, symbol=symbol, period=period, bars=bars,
            source=SourceInfo(provider=self.name, source_type="benchmark_history", title=f"{name} prices", url="https://example.com/index"),
        ))

    def get_benchmark_history(self, market, period):
        """Deterministic seeded index path (same dates as the fake stocks), so beta and correlation are repeatable."""
        self.calls.append(("benchmark", market, period))
        rng = random.Random(7)
        end = date(2025, 6, 30)
        days = [d for d in ((end - timedelta(days=i)) for i in range(1826)) if d.weekday() < 5][::-1]
        level, path = 100.0, []
        for d in days:
            level *= math.exp(rng.gauss(0.0004, 0.008))
            path.append((d, level))
        cutoff = end - timedelta(days=PERIOD_DAYS[period] - 1)
        bars = [PriceBar(date=d.isoformat(), open=v, high=v, low=v, close=v, adj_close=v, volume=None) for d, v in path if d >= cutoff]
        return with_content_hash(BenchmarkHistory(
            market=market, name="Fake index", symbol="^FAKE", period=period, bars=bars,
            source=SourceInfo(provider=self.name, source_type="benchmark_history", title="Fake index prices",
                              url="https://example.com/index"),
        ))
