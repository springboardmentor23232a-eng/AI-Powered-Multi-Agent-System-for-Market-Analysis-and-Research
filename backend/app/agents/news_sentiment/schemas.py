"""
Module 5: News & Sentiment Schemas (Task 1: Financial News Retrieval)
"""

from typing import List, Optional
from pydantic import BaseModel, Field


class NewsArticleItem(BaseModel):
    ticker: str = Field(..., description="Stock ticker symbol")
    company_name: str = Field(..., description="Resolved company name")
    title: str = Field(..., description="Article headline/title")
    summary: Optional[str] = Field(None, description="Article description or summary when available")
    source: str = Field(..., description="News publisher/source")
    url: str = Field(..., description="Original article URL")
    published_at: Optional[str] = Field(None, description="Publication timestamp (ISO 8601 UTC)")
    retrieved_at: str = Field(..., description="Retrieval timestamp (ISO 8601 UTC)")


class FinancialNewsResponse(BaseModel):
    task_name: str = Field(
        default="Retrieve Recent Financial News from Permitted Sources",
        description="Official Module 5 Task 1 name",
    )
    ticker: str
    company_name: str
    days: int
    limit: int
    total_articles: int
    duplicates_removed: int = 0
    provider_used: str
    retrieved_at: str
    articles: List[NewsArticleItem] = Field(default_factory=list)
    message: Optional[str] = None


class NewsSentimentPlaceholder(BaseModel):
    ticker: str
    status: str = "planned"
    message: str = "News & Sentiment Agent Task 1 is active; Tasks 2-7 are scheduled."


class OfficialAnnouncementItem(BaseModel):
    ticker: str = Field(..., description="Stock ticker symbol")
    company_name: str = Field(..., description="Resolved company name")
    title: str = Field(..., description="Announcement title")
    category: str = Field(..., description="Classified announcement category")
    description: Optional[str] = Field(None, description="Announcement description or available content")
    publishing_organization: str = Field(..., description="Official exchange, regulator, or IR organization")
    published_at: Optional[str] = Field(None, description="Publication date/time (ISO 8601 UTC)")
    source_url: str = Field(..., description="Original official source URL")
    retrieved_at: str = Field(..., description="Retrieval timestamp (ISO 8601 UTC)")


class OfficialAnnouncementsResponse(BaseModel):
    task_name: str = Field(
        default="Analyze Official Company Announcements",
        description="Official Module 5 Task 2 name",
    )
    ticker: str
    company_name: str
    days: int
    limit: int
    total_announcements: int
    duplicates_removed: int = 0
    provider_used: str
    retrieved_at: str
    announcements: List[OfficialAnnouncementItem] = Field(default_factory=list)
    message: Optional[str] = None


class CorporateEventItem(BaseModel):
    event_title: str
    ticker: str
    company_name: str
    category: str
    summary: str
    key_facts: List[str] = Field(default_factory=list)
    event_date: Optional[str] = Field(None, description="Explicit event date if present in source; None if unavailable")
    publication_date: Optional[str] = Field(None, description="Source publication date/time")
    source_url: str
    source_type: str = Field(..., description="official_announcement | financial_news")
    evidence_status: str = Field(..., description="official_source_attributed | news_reported_unverified")


class CorporateEventsResponse(BaseModel):
    task_name: str = Field(
        default="Summarize Important Corporate Events",
        description="Official Module 5 Task 3 name",
    )
    ticker: str
    company_name: str
    days: int
    limit: int
    total_events: int
    duplicates_merged: int = 0
    retrieved_at: str
    events: List[CorporateEventItem] = Field(default_factory=list)
    message: Optional[str] = None


class FinancialDevelopmentItem(BaseModel):
    development_title: str
    ticker: str
    company_name: str
    category: str
    description: str
    key_facts: List[str] = Field(default_factory=list)
    event_date: Optional[str] = None
    publication_date: Optional[str] = None
    potential_financial_impact: str
    impact_direction: str = Field(..., description="Positive | Negative | Neutral | Unclear")
    importance_level: str = Field(..., description="High | Medium | Low")
    importance_rule: str
    source_url: str
    source_type: str
    classification_evidence: str


class FinancialDevelopmentsResponse(BaseModel):
    task_name: str = Field(
        default="Identify Important Financial Developments",
        description="Official Module 5 Task 4 name",
    )
    ticker: str
    company_name: str
    days: int
    limit: int
    total_developments: int
    duplicates_merged: int = 0
    retrieved_at: str
    developments: List[FinancialDevelopmentItem] = Field(default_factory=list)
    message: Optional[str] = None


class SentimentItem(BaseModel):
    item_id: str
    ticker: str
    company_name: str
    title: str
    source_type: str
    sentiment_label: str = Field(..., description="Positive | Negative | Neutral")
    sentiment_score: float = Field(..., ge=-1.0, le=1.0)
    confidence: float = Field(..., ge=0.0, le=1.0)
    is_low_confidence: bool = False
    explanation: str
    evidence: List[str] = Field(default_factory=list)
    source_url: str
    published_at: Optional[str] = None
    classified_at: str


class NewsSentimentClassificationResponse(BaseModel):
    task_name: str = Field(
        default="News Sentiment Classification",
        description="Official Module 5 Task 5 name",
    )
    ticker: str
    company_name: str
    days: int
    limit: int
    total_classified: int
    positive_count: int = 0
    negative_count: int = 0
    neutral_count: int = 0
    classified_at: str
    items: List[SentimentItem] = Field(default_factory=list)
    message: Optional[str] = None


class SourceComparisonItem(BaseModel):
    title: str
    source_organization: str
    source_type: str
    publication_date: Optional[str] = None
    source_url: str
    evidence_excerpt: str


class ConflictUncertaintyItem(BaseModel):
    record_id: str
    ticker: str
    company_name: str
    related_event: str
    category: str
    status: str = Field(..., description="Conflicting | Unverified | Insufficient evidence | Confirmed by official source | Reported by news source")
    claim_or_issue: str
    explanation: str
    confidence_level: str = Field(..., description="High | Medium | Low")
    source_comparisons: List[SourceComparisonItem] = Field(default_factory=list)


class ConflictsUncertaintyResponse(BaseModel):
    task_name: str = Field(
        default="Identify Conflicting Reports and Uncertain Information",
        description="Official Module 5 Task 7 name",
    )
    ticker: str
    company_name: str
    days: int
    limit: int
    total_findings: int
    conflicts_count: int = 0
    uncertainties_count: int = 0
    analyzed_at: str
    findings: List[ConflictUncertaintyItem] = Field(default_factory=list)
    message: Optional[str] = None
