"""Schemas shared by the news analysis functions and the News Agent output."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

SentimentLabel = Literal["positive", "negative", "neutral"]
OverallLabel = Literal["positive", "negative", "neutral", "mixed", "unavailable"]
EventType = Literal[
    "earnings", "acquisition", "regulatory", "dividend_buyback", "management_change", "deal_partnership", "guidance"
]


class Figure(BaseModel):
    text: str  # as written, e.g. "$500 million"
    value: float | None = None  # normalised (money in base units, percent as a number)


class KeyFigures(BaseModel):
    money: list[Figure] = []
    percentages: list[Figure] = []
    eps: list[Figure] = []
    periods: list[str] = []  # Q2, FY2026, "second quarter"

    def is_empty(self) -> bool:
        return not (self.money or self.percentages or self.eps or self.periods)

    def labels(self) -> list[str]:
        return [f.text for f in (*self.money, *self.percentages, *self.eps)] + self.periods


class MatchedTerm(BaseModel):
    term: str
    polarity: Literal[1, -1]  # polarity after negation
    negated: bool = False


class SentimentResult(BaseModel):
    label: SentimentLabel
    score: float = Field(ge=-1, le=1)
    matched_terms: list[MatchedTerm] = []
    explanation: str = ""


class AnalyzedNewsItem(BaseModel):
    id: str
    title: str
    publisher: str | None = None
    url: str | None = None
    published_at: datetime | None = None
    summary: str | None = None
    # "press_release" here means an OFFICIAL release issued by the company itself. A press-release feed item
    # that only mentions the company (market-research reports etc.) is "third_party_release".
    content_type: Literal["news", "press_release", "third_party_release"] = "news"
    related_tickers: list[str] = []
    sentiment: SentimentResult
    events: list[EventType] = []
    figures: KeyFigures = KeyFigures()
    uncertain: bool = False
    uncertain_phrases: list[str] = []


class ItemLink(BaseModel):
    """A pointer back to a retrieved item, so every claim can be traced to its source."""

    id: str
    title: str
    publisher: str | None = None
    url: str | None = None
    published_at: datetime | None = None


class EventSummary(BaseModel):
    event: EventType
    label: str
    item_count: int
    first_date: str | None = None
    latest_date: str | None = None  # ISO date of the newest dated item for this event
    date_range: str  # "24-25 Jun 2025" or "date not given"
    key_sentence: str  # first sentence of the newest item's summary, else its headline
    latest_headline: str
    latest_publisher: str | None = None
    positive: int = 0
    negative: int = 0
    neutral: int = 0
    summary: str  # built only from the retrieved items
    why_it_matters: str  # fixed text per event type, not a claim about this company
    item_ids: list[str]
    sources: list[ItemLink] = []


class Announcement(BaseModel):
    """Analysis of one official company announcement (a Yahoo press release)."""

    item: ItemLink
    event: EventType | None = None
    sentiment: SentimentResult
    figures: KeyFigures = KeyFigures()
    summary: str  # one sentence taken from the release (or its headline)
    why_it_matters: str
    uncertain: bool = False


class NewsConflict(BaseModel):
    kind: Literal["opposite_sentiment", "different_figures"]
    event: EventType
    item_ids: list[str]
    items: list[ItemLink] = []  # both items, with links and dates
    description: str


class OverallSentiment(BaseModel):
    label: OverallLabel
    score: float | None = None  # mean item score in [-1, 1]
    positive: int = 0
    negative: int = 0
    neutral: int = 0
    total: int = 0
    earliest_date: str | None = None
    latest_date: str | None = None
    date_range: str | None = None
    summary: str
