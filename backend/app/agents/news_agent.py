"""News and Sentiment Analysis Agent (Module 5), built as a LangGraph state graph.

    fetch -> filter -> classify -> announcements -> conflicts -> summarise -> finalize
      |
      +-- (provider error) --> END

Event tagging, key figures, announcement analysis and conflict checks are rule-based
(app.news). Sentiment comes from a financial lexicon or, if notebook 04's model file
exists, a trained classifier. Every item keeps its link and publication date; if Yahoo
omits one it is flagged as a data gap, never made up. If Yahoo returns nothing, the
output has no items and a data gap; nothing is invented.
"""

import logging
from typing import Literal, TypedDict

from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel

from app.market_data.base import MarketDataProvider, NewsItem, ProviderError, SourceInfo, TickerNotFoundError
from app.market_data.markets import Market
from app.news.announcements import analyze_announcements, is_official_release
from app.news.conflicts import detect_conflicts
from app.news.events import find_uncertainty, tag_events
from app.news.figures import extract_figures
from app.news.relevance import filter_and_dedupe, short_company_name, split_by_prominence
from app.news.sentiment import SentimentModel, get_sentiment_model
from app.news.summary import link_for, overall_sentiment, summarize_events
from app.news.types import Announcement, AnalyzedNewsItem, EventSummary, ItemLink, NewsConflict, OverallSentiment

log = logging.getLogger(__name__)

AGENT_NAME = "news_analysis"
DISCLAIMER = "News sentiment is an automated reading of headlines, not investment advice."
DEFAULT_LIMIT = 20


class NewsAgentOutput(BaseModel):
    agent: str = AGENT_NAME
    ticker: str
    market: str
    status: Literal["available", "unavailable"]
    items: list[AnalyzedNewsItem]
    overall: OverallSentiment
    event_summaries: list[EventSummary]
    announcements: list[Announcement] = []
    subject: str = ""  # the company's short name (or the ticker), used in labels
    also_mentions: list[ItemLink] = []  # mention the stock only in passing; NOT counted anywhere above
    conflicts: list[NewsConflict]
    uncertain_items: list[ItemLink] = []
    uncertain_count: int = 0
    retrieved_count: int = 0  # items Yahoo returned, before filtering
    removed_count: int = 0  # items dropped as duplicates or not about this stock
    data_gaps: list[str]
    generated_by: str = "rule-based"
    sentiment_method: Literal["lexicon", "trained model"] = "lexicon"
    sentiment_model: str  # description of the method, for display
    sources: list[SourceInfo]
    disclaimer: str = DISCLAIMER


class NewsAgentError(Exception):
    def __init__(self, message: str, not_found: bool = False):
        super().__init__(message)
        self.not_found = not_found


class AgentState(TypedDict, total=False):
    ticker: str
    market: Market
    company_name: str | None
    limit: int
    raw: list[NewsItem]
    kept: list[NewsItem]
    mentions: list[NewsItem]
    removed: int
    items: list[AnalyzedNewsItem]
    conflicts: list[NewsConflict]
    announcements: list[Announcement]
    events: list[EventSummary]
    overall: OverallSentiment
    error: str | None
    not_found: bool
    output: NewsAgentOutput


class NewsAnalysisAgent:
    def __init__(self, provider: MarketDataProvider, sentiment: SentimentModel | None = None):
        self.provider = provider
        self.sentiment = sentiment or get_sentiment_model()
        self.graph = self._build_graph()

    def _build_graph(self):
        g = StateGraph(AgentState)
        for name, fn in (("fetch", self._fetch), ("filter", self._filter), ("classify", self._classify),
                         ("announcements", self._announcements), ("conflicts", self._conflicts), ("summarise", self._summarise), ("finalize", self._finalize)):
            g.add_node(name, fn)
        g.add_edge(START, "fetch")
        g.add_conditional_edges("fetch", lambda s: "stop" if s.get("error") else "go", {"stop": END, "go": "filter"})
        for a, b in (("filter", "classify"), ("classify", "announcements"), ("announcements", "conflicts"), ("conflicts", "summarise"),
                     ("summarise", "finalize"), ("finalize", END)):
            g.add_edge(a, b)
        return g.compile()

    def _fetch(self, state: AgentState) -> dict:
        ticker, market = state["ticker"], state["market"]
        company = state.get("company_name")
        if not company:  # naming the stock is how relevance works, so look the name up (the profile is cached)
            try:
                company = self.provider.get_profile(ticker, market).name
            except ProviderError:
                company = None
        try:
            return {"raw": self.provider.get_news(ticker, market, state["limit"]), "company_name": company}
        except ProviderError as exc:
            return {"error": f"Could not retrieve news for {ticker} ({market.value}): {exc}",
                    "not_found": isinstance(exc, TickerNotFoundError)}

    def _filter(self, state: AgentState) -> dict:
        ticker, company = state["ticker"], state.get("company_name")
        kept, removed = filter_and_dedupe(state["raw"], ticker, company)
        # Only items whose headline or opening sentence names the stock are analysed and counted
        about, passing = split_by_prominence(kept, ticker, company)
        return {"kept": about, "mentions": passing, "removed": len(removed)}

    def _classify(self, state: AgentState) -> dict:
        items = []
        for n in state["kept"]:
            uncertain = find_uncertainty(n.title, n.summary)
            content_type = n.content_type
            if content_type == "press_release" and not is_official_release(n, state["ticker"], state.get("company_name")):
                content_type = "third_party_release"  # a release that merely mentions the company
            items.append(
                AnalyzedNewsItem(
                    id=n.id, title=n.title, publisher=n.publisher, url=n.url, published_at=n.published_at,
                    summary=n.summary, content_type=content_type, related_tickers=n.related_tickers,
                    sentiment=self.sentiment.predict(f"{n.title}. {n.summary or ''}"),
                    # a third-party release is not an event at the company, so it is not event-tagged
                    events=[] if content_type == "third_party_release" else tag_events(n.title),
                    figures=extract_figures(f"{n.title}. {n.summary or ''}"),
                    uncertain=bool(uncertain), uncertain_phrases=uncertain,
                )
            )
        return {"items": items}

    def _announcements(self, state: AgentState) -> dict:
        return {"announcements": analyze_announcements(state["items"])}

    def _conflicts(self, state: AgentState) -> dict:
        return {"conflicts": detect_conflicts(state["items"], state["ticker"], state.get("company_name"))}

    def _summarise(self, state: AgentState) -> dict:
        return {"events": summarize_events(state["items"]), "overall": overall_sentiment(state["items"])}

    def _finalize(self, state: AgentState) -> dict:
        items, ticker = state["items"], state["ticker"]
        gaps: list[str] = []
        if not items:
            gaps.append(f"No recent news found on Yahoo Finance for {ticker}")
        elif len(items) < 3:
            gaps.append(f"Only {len(items)} recent news item(s) found, so the sentiment reading is thin")
        passing = state["mentions"]
        subject = short_company_name(state.get("company_name")) or ticker
        if passing:
            gaps.append(f"{len(passing)} item(s) only mention {subject} in passing (not in the headline or opening "
                        "sentence) and are not counted in the sentiment, events or conflicts")
        if state["removed"]:
            gaps.append(f"{state['removed']} item(s) removed as duplicates or not specifically about {ticker}")
        no_link = sum(not i.url for i in items)
        no_date = sum(not i.published_at for i in items)
        if no_link:
            gaps.append(f"{no_link} item(s) came without a source link from Yahoo Finance")
        if no_date:
            gaps.append(f"{no_date} item(s) came without a publication date from Yahoo Finance and are left out of date comparisons")
        uncertain_items = [link_for(i) for i in items if i.uncertain]
        uncertain = len(uncertain_items)
        if uncertain:
            gaps.append(f"{uncertain} item(s) use unconfirmed language (e.g. reportedly, sources said)")
        if state["conflicts"]:
            gaps.append(f"{len(state['conflicts'])} possible conflict(s) between reports")
        by_id = {n.id: n for n in state["kept"]}
        sources = []
        for i in items:
            src = by_id[i.id].source
            sources.append(src.model_copy(update={"source_type": "third_party_release"})
                           if i.content_type == "third_party_release" else src)
        return {
            "output": NewsAgentOutput(
                ticker=ticker, market=state["market"].value,
                status="available" if items else "unavailable",
                items=items, overall=state["overall"], event_summaries=state["events"],
                announcements=state["announcements"], conflicts=state["conflicts"],
                uncertain_items=uncertain_items, uncertain_count=uncertain,
                retrieved_count=len(state["raw"]), removed_count=state["removed"],
                data_gaps=gaps, sentiment_method=self.sentiment.method, sentiment_model=self.sentiment.description,
                sources=sources, subject=subject,
                also_mentions=[ItemLink(id=n.id, title=n.title, publisher=n.publisher, url=n.url,
                                        published_at=n.published_at) for n in passing],
            )
        }

    def run(self, ticker: str, market: Market, company_name: str | None = None, limit: int = DEFAULT_LIMIT) -> NewsAgentOutput:
        final = self.graph.invoke({"ticker": ticker, "market": market, "company_name": company_name, "limit": limit})
        if final.get("error"):
            raise NewsAgentError(final["error"], not_found=bool(final.get("not_found")))
        return final["output"]
