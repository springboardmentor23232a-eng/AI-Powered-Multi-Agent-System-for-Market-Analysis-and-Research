"""Feature 5: missing, outdated or limited information. Each item says what, how old / what is missing, and the effect."""

from datetime import date, datetime, timedelta

from app.risk.types import DataIssue

STALE_PRICE_BUSINESS_DAYS = 5  # the last price bar is older than this many weekdays
STALE_PRICE_HIGH_DAYS = 20
STALE_STATEMENT_MONTHS = 15  # the latest financial statement is older than this
STALE_STATEMENT_HIGH_MONTHS = 24
STALE_NEWS_DAYS = 30  # the newest news item is older than this
SHORT_HISTORY_DAYS = 365  # less than a year of prices
MIN_BARS_ONE_YEAR = 240  # about a year of trading days
DAYS_PER_MONTH = 30.44
# statement fields the risk checks rely on (label, YearMetrics attribute)
KEY_FIELDS = [("revenue", "revenue"), ("net income", "net_income"), ("shareholders' equity", "shareholders_equity"),
              ("total debt", "total_debt"), ("free cash flow", "free_cash_flow"), ("interest coverage", "interest_coverage"),
              ("current ratio", "current_ratio"), ("operating margin", "operating_margin")]
AGENT_LABELS = {"technical_analysis": "Technical Analysis Agent", "fundamental_analysis": "Fundamental Analysis Agent",
                "news_analysis": "News and Sentiment Agent"}


def business_days_between(start: date, end: date) -> int:
    """Weekdays after `start` up to and including `end` (0 when end <= start). Holidays are not known, so this is an upper bound."""
    n, d = 0, start
    while d < end:
        d += timedelta(days=1)
        if d.weekday() < 5:
            n += 1
    return n


def _issue(id_, what, detail, effect, severity, category) -> DataIssue:
    return DataIssue(id=id_, what=what, detail=detail, effect=effect, severity=severity, category=category)


def check_data_quality(*, today: date, last_bar_date: str | None, n_bars: int, first_bar_date: str | None, provider_name: str = "",
                       technical=None, fundamental=None, news=None, failures: dict[str, str] | None = None,
                       benchmark_reason: str | None = None, financial_company: bool = False) -> list[DataIssue]:
    out: list[DataIssue] = []
    failures = failures or {}

    # --- price freshness and length
    if last_bar_date:
        age = business_days_between(date.fromisoformat(last_bar_date), today)
        if age > STALE_PRICE_BUSINESS_DAYS:
            out.append(_issue("stale_prices", "Price data is out of date",
                              f"The last price bar is {last_bar_date}, about {age} trading days before {today.isoformat()}",
                              "Volatility, drawdown and scenarios describe the market up to that date, not today",
                              "high" if age > STALE_PRICE_HIGH_DAYS else "medium", "freshness"))
    else:
        out.append(_issue("no_prices", "No price history", "No price bars were retrieved", "No volatility, drawdown or scenario analysis is possible", "high", "completeness"))
    if first_bar_date and last_bar_date:
        span = (date.fromisoformat(last_bar_date) - date.fromisoformat(first_bar_date)).days
        if n_bars < MIN_BARS_ONE_YEAR or span < SHORT_HISTORY_DAYS:
            out.append(_issue("short_history", "Short price history", f"Only {n_bars} trading days ({span} calendar days) of prices",
                              "1-year volatility, drawdown and scenario ranges rest on little data and are less reliable",
                              "high" if n_bars < 120 else "medium", "completeness"))

    # --- financial statements
    if fundamental is not None:
        m = fundamental.metrics
        if m.latest_period:
            months = (today - date.fromisoformat(m.latest_period)).days / DAYS_PER_MONTH
            if months > STALE_STATEMENT_MONTHS:
                out.append(_issue("old_statements", "Latest financial statement is old",
                                  f"The latest annual statement covers the year ending {m.latest_period}, about {months:.0f} months ago",
                                  "Financial risk checks describe the company as it was then; recent changes are not reflected",
                                  "high" if months > STALE_STATEMENT_HIGH_MONTHS else "medium", "freshness"))
        latest = m.latest
        if latest is not None:
            skip = {"free_cash_flow", "interest_coverage", "current_ratio"} if financial_company else set()
            missing = [label for label, attr in KEY_FIELDS if attr not in skip and getattr(latest, attr) is None]
            if missing:
                out.append(_issue("missing_fields", "Some financial statement fields are missing",
                                  f"Missing for FY{latest.period_end[:4]}: {', '.join(missing)}",
                                  "The checks that need these fields are marked 'not checked' rather than guessed",
                                  "medium" if len(missing) >= 3 else "low", "completeness"))
        sm = m.stability_model
        if sm is not None and sm.available and sm.imputed:
            out.append(_issue("imputed_inputs", "Stability model used filled-in values",
                              f"Missing inputs replaced by typical values from the training data: {', '.join(sm.imputed)}",
                              "The distress probability is less reliable because it partly rests on typical values, not this company's own",
                              "medium" if len(sm.imputed) >= 3 else "low", "completeness"))
        warnings = [i for i in m.issues if i.severity == "warning"]
        if warnings:
            out.append(_issue("fundamental_warnings", "Fundamental data warnings",
                              "; ".join(i.message for i in warnings[:3]) + (f" (+{len(warnings) - 3} more)" if len(warnings) > 3 else ""),
                              "Ratios built on the affected data should be read with care", "low", "completeness"))

    # --- news
    if news is not None:
        if news.status != "available" or not news.items:
            out.append(_issue("no_news", "No recent news", "Yahoo Finance returned no usable news for this stock",
                              "Sentiment and event findings are absent, so news-driven risks cannot be assessed", "medium", "completeness"))
        else:
            dated = [i.published_at for i in news.items if i.published_at]
            if dated:
                newest = max(dated)
                age = (today - newest.date()).days if isinstance(newest, datetime) else (today - newest).days
                if age > STALE_NEWS_DAYS:
                    out.append(_issue("old_news", "News is old", f"The newest item is from {newest.date().isoformat()}, {age} days before {today.isoformat()}",
                                      "Sentiment may not reflect current events", "medium", "freshness"))
            undated = sum(1 for i in news.items if not i.published_at)
            if undated:
                out.append(_issue("undated_news", "News items without a date", f"{undated} of {len(news.items)} items have no publication date",
                                  "They cannot be placed in time, so they are left out of date comparisons", "low", "completeness"))

    # --- agents that failed or were missing
    for key, label in AGENT_LABELS.items():
        if key in failures:
            out.append(_issue(f"agent_failed_{key}", f"{label} failed", failures[key],
                              "Its findings are missing, so cross-checks that depend on it were skipped", "high", "agent"))
        elif (key == "technical_analysis" and technical is None) or (key == "fundamental_analysis" and fundamental is None) \
                or (key == "news_analysis" and news is None):
            out.append(_issue(f"agent_missing_{key}", f"{label} result not available", "No output from this agent was provided",
                              "Its findings are missing, so cross-checks that depend on it were skipped", "high", "agent"))

    # --- source limits
    if "dataset" in provider_name.lower():
        out.append(_issue("dataset_provider", "Offline dataset in use",
                          "The NIFTY-50 dataset has prices only: no financial statements and no news, and its prices end in 2021",
                          "Financial, sector-peer and news checks are unavailable, and the price data is historical", "high", "source"))
    if benchmark_reason:
        out.append(_issue("no_benchmark", "No market index data", benchmark_reason,
                          "Beta and 'volatility vs the index' could not be calculated", "medium", "coverage"))
    rank = {"high": 0, "medium": 1, "low": 2}
    return sorted(out, key=lambda i: rank[i.severity])
