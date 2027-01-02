"""The structured contract every agent returns."""
import hashlib
from typing import Literal

from pydantic import BaseModel, Field


class Source(BaseModel):
    id: str
    type: str
    title: str
    url: str
    published_at: str | None = None
    retrieved_at: str
    content_hash: str = ""


class Finding(BaseModel):
    claim: str
    kind: Literal["fact", "calculated", "interpretation"]
    source_ids: list[str] = Field(default_factory=list)


class AgentResult(BaseModel):
    agent: str
    status: Literal["completed", "partial", "unavailable", "failed"]
    signal: Literal["positive", "negative", "mixed"] | None = None
    data: dict = Field(default_factory=dict)
    findings: list[Finding] = Field(default_factory=list)
    sources: list[Source] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    error: str | None = None


class Request(BaseModel):
    ticker: str
    market: str = "NSE"
    period: str = "2y"
    query: str = ""
    peers: list[str] = Field(default_factory=list)


def make_source(sid, stype, title, url, retrieved_at, published_at=None) -> Source:
    digest = hashlib.sha256(f"{title}|{url}|{published_at}".encode()).hexdigest()
    return Source(id=sid, type=stype, title=title, url=url, retrieved_at=retrieved_at,
                  published_at=published_at, content_hash=digest)


def pct(x):
    return "n/a" if x is None else f"{x * 100:.1f}%"


def num(x):
    return "n/a" if x is None else f"{x:.2f}"
