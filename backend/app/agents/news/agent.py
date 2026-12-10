"""News and Sentiment Analysis Agent (Module 5).

Steps for one stock:
  1. Collect recent stories from the market data provider's news feed and,
     for US-listed companies, official filings from SEC EDGAR.
  2. Keep only stories that actually name the company (providers tag many
     loosely related stories with a ticker) and that are inside the lookback window.
  3. Merge the same story told by several publishers.
  4. Score each story's sentiment (sentiment.py), find what it is about
     (events.py) and whether it is unconfirmed ("reportedly", "in talks").
  5. Combine: recency-weighted average sentiment, key events, a daily
     timeline, and conflicts where stories about the same topic disagree.

If nothing relevant is found the result says "unavailable". The agent never
fills a gap with made-up news.
"""

import re
from collections import defaultdict
from datetime import UTC, datetime, timedelta

from app.agents.news import events as ev
from app.agents.news.sentiment import score_text
from app.models.enums import AgentStatus, Market
from app.schemas.agents import (
    DataIssue,
    Finding,
    NewsAnalysis,
    NewsArticle,
    NewsConflict,
    NewsEvent,
    SentimentPoint,
)
from app.schemas.market import DataSource
from app.services.filings import FilingsSource, FilingsUnavailableError
from app.services.market_data import MarketDataError, MarketDataService, SymbolNotFoundError

AGENT_NAME = "news_sentiment"
AGENT_VERSION = "1.0"

LOOKBACK_DAYS = 30
FILINGS_LOOKBACK_DAYS = 90
HALF_LIFE_DAYS = 7  # a story loses half its weight in the average every 7 days
SUMMARY_ONLY_WEIGHT = 0.5  # company named only in the summary, not the headline
OVERALL_BAND = 0.15  # weighted average closer to 0 than this = neutral
CONFLICT_WINDOW_DAYS = 7
DUPLICATE_SIMILARITY = 0.75

METHOD = (
    "Rule-based finance sentiment: it looks at what moved and in which direction (profit rose = positive, "
    "loss narrowed = positive, costs rose = negative) plus a list of finance words (beat, upgrade / miss, "
    "downgrade, probe). Accuracy on the 2,264 sentences of the Financial PhraseBank that all annotators agreed "
    "on: 82.1% (always answering 'neutral' scores 61.4%; the general-purpose VADER tool scores 63.2%)."
)

LIMITATIONS = [
    "Sentiment is scored from the headline and summary only, not the full article text.",
    "The rule-based scorer is right about 4 times in 5 on labelled financial sentences; single labels can be wrong, "
    "so look at the reasons shown for each story.",
    "News comes from the Yahoo Finance feed, which carries a limited number of recent stories per stock.",
    "Official filings are read from SEC EDGAR for US-listed companies only. NSE and BSE announcements have no "
    "permitted free API, so Indian stocks are covered through news only.",
    "Sentiment describes how the news reads, not where the share price will go. This is not investment advice.",
]

_WORD = re.compile(r"[a-z0-9]+")


def _similar(a: str, b: str) -> float:
    wa, wb = set(_WORD.findall(a.lower())), set(_WORD.findall(b.lower()))
    if not wa or not wb:
        return 0.0
    return len(wa & wb) / len(wa | wb)


class NewsSentimentAgent:
    def __init__(self, market_data: MarketDataService, filings: FilingsSource | None = None):
        self.market_data = market_data
        self.filings = filings

    def run(self, ticker: str, market: Market) -> NewsAnalysis:
        now = datetime.now(UTC)
        issues: list[DataIssue] = []
        sources: list[DataSource] = []

        company_name = None
        try:
            company_name = self.market_data.get_profile(ticker, market).name
        except SymbolNotFoundError:
            pass
        except MarketDataError:
            issues.append(DataIssue(code="profile_unavailable", severity="info",
                                    message="Company name could not be loaded; stories are matched on the ticker only."))
        aliases = ev.company_aliases(ticker, company_name)

        # 1. News feed
        raw_items = []
        try:
            raw_items, news_source = self.market_data.get_news(ticker, market)
            sources.append(news_source)
        except MarketDataError:
            issues.append(DataIssue(code="news_unavailable", severity="warning",
                                    message="The news feed could not be reached, so news coverage is missing."))

        # 2. Official filings (US only)
        filings = []
        if market in (Market.NYSE, Market.NASDAQ) and self.filings is not None:
            try:
                filings = self.filings.recent_filings(ticker, FILINGS_LOOKBACK_DAYS)
                sources.append(DataSource(provider=self.filings.name, url=f"https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK={ticker}",
                                          retrieved_at=datetime.now(UTC),
                                          note=f"Filings of the last {FILINGS_LOOKBACK_DAYS} days"))
            except FilingsUnavailableError:
                issues.append(DataIssue(code="filings_unavailable", severity="warning",
                                        message="SEC EDGAR could not be reached, so official filings are missing."))
        elif market in (Market.NSE, Market.BSE):
            issues.append(DataIssue(code="no_official_source", severity="info",
                                    message="Official NSE/BSE announcements have no permitted free API; this analysis uses news coverage only."))

        # 3. Relevance, age and duplicates
        cutoff = now - timedelta(days=LOOKBACK_DAYS)
        articles: list[NewsArticle] = []
        excluded = 0
        for item in raw_items:
            if item.published_at < cutoff:
                excluded += 1
                continue
            if ev.mentions(item.title, aliases):
                relevance = "headline"
            elif ev.mentions(item.summary, aliases):
                relevance = "summary"
            else:
                excluded += 1
                continue
            duplicate = next((a for a in articles if _similar(a.title, item.title) >= DUPLICATE_SIMILARITY), None)
            if duplicate:
                if item.publisher not in duplicate.also_reported_by and item.publisher != duplicate.publisher:
                    duplicate.also_reported_by.append(item.publisher)
                continue
            text = f"{item.title}. {item.summary}"
            sentiment = score_text(text)
            articles.append(NewsArticle(
                title=item.title, summary=item.summary, publisher=item.publisher, url=item.url,
                published_at=item.published_at, kind="news", relevance=relevance,
                sentiment=sentiment.label, sentiment_score=sentiment.score, sentiment_reasons=sentiment.reasons,
                events=ev.classify_events(text), uncertain=bool(ev.uncertainty_terms(text)),
                uncertainty_terms=ev.uncertainty_terms(text),
            ))

        for filing in filings:
            articles.append(NewsArticle(
                title=filing.title, summary=f"{filing.form} filed with the SEC on {filing.filed_on}.",
                publisher="SEC EDGAR", url=filing.url,
                published_at=datetime(filing.filed_on.year, filing.filed_on.month, filing.filed_on.day, tzinfo=UTC),
                kind="official", relevance="official",
                # A filing is a statement of fact; its tone is not scored.
                sentiment="neutral", sentiment_score=0.0, sentiment_reasons=[],
                events=list(filing.categories), uncertain=False, uncertainty_terms=[],
            ))
        articles.sort(key=lambda a: a.published_at, reverse=True)

        news_articles = [a for a in articles if a.kind == "news"]
        if not articles:
            return self._unavailable(ticker, market, now, len(raw_items), excluded, issues, sources)

        # 4. Combine
        average = self._weighted_average(news_articles, now)
        counts = {label: sum(a.sentiment == label for a in news_articles) for label in ("positive", "neutral", "negative")}
        if average is None:
            overall = "insufficient_data"
        elif counts["positive"] + counts["negative"] == 0:
            overall = "neutral"  # a lean from mildly worded neutral stories is not a signal
        else:
            overall = "positive" if average > OVERALL_BAND else "negative" if average < -OVERALL_BAND else "neutral"
        key_events = self._events(articles)
        conflicts = self._conflicts(news_articles)
        timeline = self._timeline(news_articles)

        if news_articles and len(news_articles) < 3:
            issues.append(DataIssue(code="few_articles", severity="warning",
                                    message=f"Only {len(news_articles)} relevant news stor{'y' if len(news_articles) == 1 else 'ies'} in the last {LOOKBACK_DAYS} days; the overall sentiment rests on very little."))
        if news_articles and (now - news_articles[0].published_at).days > 14:
            issues.append(DataIssue(code="stale_news", severity="info",
                                    message=f"The newest relevant story is {(now - news_articles[0].published_at).days} days old."))
        uncertain = [a for a in news_articles if a.uncertain]
        if uncertain:
            issues.append(DataIssue(code="unconfirmed_reports", severity="info",
                                    message=f"{len(uncertain)} stor{'y is' if len(uncertain) == 1 else 'ies are'} worded as unconfirmed (e.g. \"{uncertain[0].uncertainty_terms[0]}\")."))

        findings = self._findings(news_articles, counts, average, key_events, conflicts)
        summary = self._summary(company_name or ticker, news_articles, filings, overall, average, counts, key_events, conflicts)

        return NewsAnalysis(
            agent=AGENT_NAME, version=AGENT_VERSION, ticker=ticker, market=market, status=AgentStatus.SUCCESS,
            generated_at=now, summary=summary, findings=findings, data_issues=issues, limitations=LIMITATIONS,
            sources=sources, lookback_days=LOOKBACK_DAYS, overall_sentiment=overall,
            average_score=None if average is None else round(average, 3), counts=counts,
            articles_found=len(raw_items), articles_used=len(news_articles), articles_excluded=excluded,
            official_filings=len(filings), articles=articles, events=key_events, conflicts=conflicts,
            timeline=timeline, method=METHOD,
        )

    # ---------- pieces ----------

    def _unavailable(self, ticker, market, now, found, excluded, issues, sources) -> NewsAnalysis:
        reason = (f"no news about {ticker} was found in the last {LOOKBACK_DAYS} days"
                  if found == 0 else
                  f"{found} stories were tagged with {ticker}, but none in the last {LOOKBACK_DAYS} days names the company")
        return NewsAnalysis(
            agent=AGENT_NAME, version=AGENT_VERSION, ticker=ticker, market=market, status=AgentStatus.UNAVAILABLE,
            generated_at=now, summary=f"News analysis is unavailable: {reason}. Nothing is invented to fill the gap.",
            findings=[], data_issues=issues + [DataIssue(code="no_relevant_news", severity="warning", message=reason)],
            limitations=LIMITATIONS, sources=sources, lookback_days=LOOKBACK_DAYS,
            overall_sentiment="insufficient_data", average_score=None,
            counts={"positive": 0, "neutral": 0, "negative": 0}, articles_found=found, articles_used=0,
            articles_excluded=excluded, official_filings=0, articles=[], events=[], conflicts=[], timeline=[],
            method=METHOD,
        )

    @staticmethod
    def _weight(article: NewsArticle, now: datetime) -> float:
        age_days = max((now - article.published_at).total_seconds() / 86400, 0)
        weight = 0.5 ** (age_days / HALF_LIFE_DAYS)
        return weight * (SUMMARY_ONLY_WEIGHT if article.relevance == "summary" else 1.0)

    def _weighted_average(self, articles: list[NewsArticle], now: datetime) -> float | None:
        if not articles:
            return None
        weights = [self._weight(a, now) for a in articles]
        return sum(w * a.sentiment_score for w, a in zip(weights, articles, strict=True)) / sum(weights)

    @staticmethod
    def _events(articles: list[NewsArticle]) -> list[NewsEvent]:
        """One entry per story that has an event category (the main one), newest first."""
        events = []
        for a in articles:
            if not a.events:
                continue
            category = a.events[0]
            events.append(NewsEvent(
                category=category, label=ev.EVENT_LABELS.get(category, category), date=a.published_at.date(),
                title=a.title, url=a.url, kind=a.kind, sentiment=a.sentiment, uncertain=a.uncertain,
            ))
        return events

    @staticmethod
    def _conflicts(articles: list[NewsArticle]) -> list[NewsConflict]:
        """Positive and negative stories about the same topic within a week of each other."""
        conflicts = []
        by_topic = defaultdict(list)
        for a in articles:
            for category in a.events[:2]:
                by_topic[category].append(a)
        for category, group in by_topic.items():
            positives = [a for a in group if a.sentiment == "positive"]
            negatives = [a for a in group if a.sentiment == "negative"]
            for p in positives:
                n = next((n for n in negatives
                          if abs((p.published_at - n.published_at).days) <= CONFLICT_WINDOW_DAYS), None)
                if n:
                    conflicts.append(NewsConflict(
                        topic=ev.EVENT_LABELS.get(category, category),
                        description=f"Stories about {ev.EVENT_LABELS.get(category, category).lower()} disagree: "
                                    f"one reads positive, another negative within {CONFLICT_WINDOW_DAYS} days.",
                        positive_title=p.title, positive_url=p.url, negative_title=n.title, negative_url=n.url,
                    ))
                    break
        return conflicts

    @staticmethod
    def _timeline(articles: list[NewsArticle]) -> list[SentimentPoint]:
        by_day = defaultdict(list)
        for a in articles:
            by_day[a.published_at.date()].append(a.sentiment_score)
        return [SentimentPoint(date=day, average_score=round(sum(s) / len(s), 3), articles=len(s))
                for day, s in sorted(by_day.items())]

    @staticmethod
    def _findings(articles, counts, average, key_events, conflicts) -> list[Finding]:
        findings = []
        if articles:
            findings.append(Finding(category="Coverage", kind="calculated", signal="neutral",
                                    text=f"{len(articles)} relevant stories: {counts['positive']} positive, "
                                         f"{counts['neutral']} neutral, {counts['negative']} negative."))
        if average is not None:
            findings.append(Finding(category="Sentiment", kind="calculated",
                                    signal="positive" if average > OVERALL_BAND else "negative" if average < -OVERALL_BAND else "neutral",
                                    text=f"Recency-weighted average sentiment is {average:+.2f} on a -1 to +1 scale "
                                         f"(newer stories count more; weight halves every {HALF_LIFE_DAYS} days)."))
        for e in key_events[:6]:
            findings.append(Finding(
                category=e.label, kind="fact" if e.kind == "official" else "interpretation",
                signal="positive" if e.sentiment == "positive" else "negative" if e.sentiment == "negative" else "neutral",
                text=f"{e.date}: {e.title}" + (" (unconfirmed)" if e.uncertain else ""),
            ))
        for c in conflicts:
            findings.append(Finding(category="Conflict", kind="interpretation", signal="neutral", text=c.description))
        return findings

    @staticmethod
    def _summary(name, articles, filings, overall, average, counts, key_events, conflicts) -> str:
        parts = []
        if articles:
            tone = {"positive": "positive", "negative": "negative", "neutral": "neutral",
                    "insufficient_data": "unclear"}[overall]
            parts.append(f"{len(articles)} news stories about {name} from the last {LOOKBACK_DAYS} days read {tone} "
                         f"overall (score {average:+.2f}; {counts['positive']} positive, {counts['negative']} negative).")
        else:
            parts.append(f"No relevant news stories about {name} in the last {LOOKBACK_DAYS} days.")
        if filings:
            parts.append(f"{len(filings)} official SEC filing(s) in the last {FILINGS_LOOKBACK_DAYS} days.")
        categories = list(dict.fromkeys(e.label for e in key_events))
        if categories:
            parts.append("Main topics: " + ", ".join(categories[:4]).lower() + ".")
        if conflicts:
            parts.append(f"{len(conflicts)} topic(s) have conflicting coverage.")
        parts.append("Sentiment describes the tone of the news, not a price forecast.")
        return " ".join(parts)
