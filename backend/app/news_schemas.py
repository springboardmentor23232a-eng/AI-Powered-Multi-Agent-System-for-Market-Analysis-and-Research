"""Pydantic response models for Module 5 (News & Sentiment)."""
from typing import Dict, List, Optional

from pydantic import BaseModel


class Sentiment(BaseModel):
    label: str                       # positive | neutral | negative
    score: float                     # -1 .. +1
    confidence: Optional[float] = None
    confidence_kind: str             # model_probability | lexicon_strength | not_assessed
    engine: str
    basis: str                       # text | filing_type
    cues: List[str] = []
    mixed: bool = False


class EventInfo(BaseModel):
    category: str
    cues: List[str] = []
    basis: str


class NewsItem(BaseModel):
    id: str
    title: str
    summary: str = ""
    url: Optional[str] = None
    published_at_iso: Optional[str] = None
    source_name: str
    origin: str
    origin_label: str
    source_type: str                 # official | media
    form: Optional[str] = None
    direct: bool = True              # names the company (False = market-wide story)
    also_reported_by: List[str] = []
    sentiment: Sentiment
    event: EventInfo
    status: str                      # confirmed | reported | uncertain | emerging
    status_cues: List[str] = []
    official_match: Optional[bool] = None
    why_it_matters: str


class KeyEvent(BaseModel):
    id: str
    category: str
    title: str
    date: Optional[str] = None
    source_name: str
    source_type: str
    url: Optional[str] = None
    sentiment: str
    summary: str
    why_it_matters: str


class EventCount(BaseModel):
    category: str
    count: int
    positive: int
    neutral: int
    negative: int


class EventConflict(BaseModel):
    category: str
    positive_ids: List[str]
    negative_ids: List[str]
    note: str


class Conflicts(BaseModel):
    level: str
    message: str
    positive: int
    negative: int
    minority_share: float
    uncertain_count: int
    emerging_count: int
    unmatched_count: int
    event_conflicts: List[EventConflict]
    official_checked: bool


class Overall(BaseModel):
    label: str
    score: Optional[int] = None
    positive: int
    neutral: int
    negative: int
    total: int
    limited_data: bool


class Stats(BaseModel):
    total: int
    official: int
    media: int
    event_categories: int
    conflict_level: str


class SourceStatus(BaseModel):
    id: str
    name: str
    status: str                      # ok | failed | not_applicable | disabled
    count: int
    error: Optional[str] = None
    url: Optional[str] = None
    note: Optional[str] = None


class EngineInfo(BaseModel):
    name: str
    label: str
    note: str
    fallback_note: Optional[str] = None


class NewsReport(BaseModel):
    symbol: str
    market: str
    company: str
    window_days: int
    retrieved_at: str
    from_cache: bool
    snapshot_id: Optional[int] = None
    summary_text: str
    overall: Overall
    stats: Stats
    key_events: List[KeyEvent]
    event_counts: List[EventCount]
    conflicts: Conflicts
    items: List[NewsItem]
    sources: List[SourceStatus]
    engine: EngineInfo
    dropped: Dict[str, int]
    warnings: List[str]
    content_hash: Optional[str] = None
    disclaimer: str


class RecentNews(BaseModel):
    analysis_id: int
    symbol: str
    market: str
    company: Optional[str] = None
    overall_label: str
    score: Optional[int] = None
    total_items: int
    created_at: str
