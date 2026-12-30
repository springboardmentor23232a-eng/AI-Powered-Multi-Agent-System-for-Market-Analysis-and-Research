"""Financial News and Sentiment Analysis Agent with LLM classification and deterministic fallback."""

import re
import time
from typing import Any, Literal
from pydantic import BaseModel, Field, field_validator

from app.agents import llm_client
from app.agents.llm_client import invoke_structured_llm
from app.schemas.agent import CorporateEventSummary, NewsAgentOutput, NewsItem

POSITIVE_KEYWORDS = {
    "beat", "beats", "surge", "surges", "growth", "profit", "record", "upgrade",
    "upgraded", "strong", "expansion", "partnership", "dividend", "buyback",
    "approval", "outperform", "bullish", "rally", "soars", "raised", "wins", "win",
}
NEGATIVE_KEYWORDS = {
    "miss", "misses", "drop", "drops", "fall", "falls", "decline", "lawsuit",
    "probe", "investigation", "downgrade", "downgraded", "loss", "cut", "cuts",
    "warning", "layoff", "layoffs", "recall", "bearish", "slump", "fine", "penalty",
    "antitrust", "ban", "tariff", "shorting", "shorts",
}

EARNINGS_KEYWORDS = (
    "earnings", "quarter", "q1", "q2", "q3", "q4", "fiscal", "guidance",
    "revenue", "eps", "profit", "results", "forecast", "10-q", "10-k",
)
ACQUISITION_KEYWORDS = (
    "acquisition", "acquire", "acquires", "acquired", "merger", "merge",
    "buyout", "takeover", "stake", "divestiture", "spin-off", "spinoff",
    "joint venture", "acquisition deal", "merger deal", "buyout deal",
)
REGULATORY_KEYWORDS = (
    "sec ", "fda", "ftc", "doj", "rbi", "sebi", "antitrust", "lawsuit",
    "appeal", "patent", "settlement", "fine", "penalty", "probe",
    "investigation", "regulatory", "compliance", "tariff", "ban", "court",
)
CAPITAL_KEYWORDS = (
    "dividend", "buyback", "repurchase", "stock split", "ipo", "debt offering",
    "bond", "capital raise",
)
FILING_KEYWORDS = (
    "8-k", "10-q", "10-k", "sec edgar", "filing", "board approves", "press release",
)
UNCERTAIN_PHRASES = (
    "rumor", "rumour", "reportedly", "sources say", "people familiar",
    "may ", "might ", "could ", "speculation", "unconfirmed", "hint", "expected to",
)


_PLACEHOLDER_EXPLANATIONS = frozenset(
    {
        "string",
        "str",
        "text",
        "n/a",
        "na",
        "none",
        "null",
        "tbd",
        "placeholder",
        "explanation",
        "sample",
        "summary",
        "...",
    }
)


def _validate_non_placeholder_text(value: str, min_length: int, field_label: str) -> str:
    """Reject placeholder strings or overly short explanations from LLM responses."""
    cleaned = str(value or "").strip()
    lower = cleaned.lower()
    if not cleaned or len(cleaned) < min_length:
        raise ValueError(
            f"{field_label} must contain a meaningful explanation of at least {min_length} characters."
        )
    if (
        lower in _PLACEHOLDER_EXPLANATIONS
        or (cleaned.startswith("<") and cleaned.endswith(">"))
        or "provide a concise, evidence-based statement" in lower
    ):
        raise ValueError(
            f"{field_label} returned placeholder text ('{cleaned[:40]}'); write an actual evidence-based summary."
        )
    return cleaned


class _CompactNewsItem(BaseModel):
    id: int
    sentiment: Literal["positive", "negative", "neutral"]
    category: Literal[
        "earnings",
        "acquisition_merger",
        "regulatory",
        "capital_allocation",
        "official_filing",
        "general",
    ] = "general"
    explanation: str = Field(..., min_length=5)

    @field_validator("explanation")
    @classmethod
    def _check_item_explanation(cls, value: str) -> str:
        return _validate_non_placeholder_text(value, 5, "classification explanation")


class _CompactNewsLLMOutput(BaseModel):
    classifications: list[_CompactNewsItem] = Field(default_factory=list)
    positive_catalysts: list[str] = Field(default_factory=list)
    negative_catalysts: list[str] = Field(default_factory=list)
    market_implications: str = ""
    explanation: str = Field(..., min_length=15)

    @field_validator("explanation")
    @classmethod
    def _check_summary_explanation(cls, value: str) -> str:
        return _validate_non_placeholder_text(value, 15, "explanation")


class _LLMNewsClassification(BaseModel):
    items: list[NewsItem] = Field(default_factory=list)
    corporate_events: list[CorporateEventSummary] = Field(default_factory=list)
    important_events: list[str] = Field(default_factory=list)
    positive_catalysts: list[str] = Field(default_factory=list)
    negative_catalysts: list[str] = Field(default_factory=list)
    market_implications: str = ""
    contradictory_news: list[str] = Field(default_factory=list)
    uncertain_information: list[str] = Field(default_factory=list)
    explanation: str = Field(..., min_length=15)

    @field_validator("explanation")
    @classmethod
    def _check_full_explanation(cls, value: str) -> str:
        return _validate_non_placeholder_text(value, 15, "explanation")


def _contains_keyword(text: str, keyword: str) -> bool:
    """Match keywords on word boundaries so substrings like 'bank'/'steps' never falsely match 'ban'/'eps'."""
    token = keyword.strip().lower()
    if not token:
        return False
    return re.search(rf"(?<![a-z0-9]){re.escape(token)}(?![a-z0-9])", text) is not None


def _matches_category_keywords(
    title: str,
    summary: str,
    is_official: bool,
    category: str,
) -> bool:
    """Return True if article title/summary contains keyword cues for the given category."""
    text = f" {title} {summary} ".lower()
    is_sec_form = any(_contains_keyword(text, k) for k in ("8-k", "10-q", "10-k", "sec edgar"))
    if category == "regulatory":
        return any(_contains_keyword(text, k) for k in REGULATORY_KEYWORDS) and not (
            is_sec_form
            and not any(
                _contains_keyword(text, k)
                for k in (
                    "antitrust", "lawsuit", "probe", "investigation", "fine",
                    "penalty", "settlement", "court", "ban", "tariff",
                )
            )
        )
    if category == "acquisition_merger":
        return any(_contains_keyword(text, k) for k in ACQUISITION_KEYWORDS)
    if category == "earnings":
        return any(_contains_keyword(text, k) for k in EARNINGS_KEYWORDS)
    if category == "capital_allocation":
        return any(_contains_keyword(text, k) for k in CAPITAL_KEYWORDS)
    if category == "official_filing":
        return is_official or any(_contains_keyword(text, k) for k in FILING_KEYWORDS)
    return False


def _detect_category(
    title: str, summary: str, is_official: bool
) -> Literal[
    "earnings",
    "acquisition_merger",
    "regulatory",
    "capital_allocation",
    "official_filing",
    "general",
]:
    for candidate in (
        "regulatory",
        "acquisition_merger",
        "earnings",
        "capital_allocation",
        "official_filing",
    ):
        if _matches_category_keywords(title, summary, is_official, candidate):
            return candidate
    return "general"


def _investor_relevance_for_category(category: str, sentiment: str) -> str:
    if category == "acquisition_merger":
        return (
            "M&A and strategic stake transactions can reshape revenue scale, competitive positioning, "
            "integration execution risk, and balance-sheet leverage or dilution."
        )
    if category == "earnings":
        return (
            "Earnings releases, profit margins, and management guidance directly affect valuation multiples "
            "and market expectations for near-term cash flow."
        )
    if category == "regulatory":
        return (
            "Regulatory actions, litigation, or policy shifts can create compliance costs, legal liabilities, "
            "licensing constraints, or remove legal overhangs."
        )
    if category == "capital_allocation":
        return (
            "Dividends, buybacks, IPOs, or capital raises signal management capital-return priorities and "
            "balance-sheet liquidity."
        )
    if category == "official_filing":
        return (
            "Official filings provide primary, audited or regulator-mandated disclosures on material corporate events."
        )
    if sentiment == "positive":
        return "Signals a potentially supportive catalyst for market sentiment."
    if sentiment == "negative":
        return "Flags a potential sentiment or operational headwind worth monitoring."
    return "Provides broader market context around the company."


def _classify_article_deterministic(article: dict[str, Any]) -> NewsItem:
    title = article["title"]
    summary = article.get("summary", "")
    source = article.get("source", "Unknown")
    is_official = bool(article.get("is_official_announcement", False))
    text = f"{title} {summary}".lower()
    words = set(text.replace(",", " ").replace(".", " ").split())
    pos_hits = len(words & POSITIVE_KEYWORDS)
    neg_hits = len(words & NEGATIVE_KEYWORDS)

    sentiment: Literal["positive", "negative", "neutral"] = "neutral"
    if pos_hits > neg_hits:
        sentiment = "positive"
        explanation = "Headline/summary contains positive financial or operational catalysts."
    elif neg_hits > pos_hits:
        sentiment = "negative"
        explanation = "Headline/summary contains negative risk, earnings, or regulatory cues."
    else:
        explanation = "Headline/summary appears informational or balanced without clear directional bias."

    # SEC filings carry an explicit category from the news-service layer; prefer that
    # over keyword detection to avoid mis-labelling Form 4/144 as "regulatory".
    explicit_category = article.get("news_category")
    if explicit_category and explicit_category in {
        "earnings", "acquisition_merger", "regulatory",
        "capital_allocation", "official_filing", "general",
    }:
        category = explicit_category
        # For insider / ownership filings, force neutral sentiment because they are
        # routine disclosures, not positive/negative corporate events.
        if explicit_category == "official_filing" and article.get("filing_type") in {
            "4", "4/A", "144", "13F", "SC 13G", "SC 13D", "DEF 14A",
        }:
            sentiment = "neutral"
            explanation = article.get("investor_explanation") or (
                f"Official SEC {article.get('filing_type', 'regulatory')} filing; "
                "routine disclosure, not a regulatory enforcement action."
            )
    else:
        category = _detect_category(title, summary, is_official)

    return NewsItem(
        title=title,
        source=source,
        published_at=article.get("published_at"),
        url=article.get("url"),
        sentiment=sentiment,
        category=category,
        is_official_announcement=is_official,
        explanation=explanation,
    )


def _build_corporate_events(
    articles: list[dict[str, Any]],
    classified: list[NewsItem],
) -> list[CorporateEventSummary]:
    events: list[CorporateEventSummary] = []
    seen: set[str] = set()
    for orig, item in zip(articles, classified):
        if item.category == "general" and not item.is_official_announcement:
            continue
        key = item.title.lower()
        if key in seen:
            continue
        seen.add(key)
        event_type: Literal[
            "earnings",
            "acquisition_merger",
            "regulatory",
            "capital_allocation",
            "official_filing",
            "other",
        ] = (
            item.category
            if item.category
            in {
                "earnings",
                "acquisition_merger",
                "regulatory",
                "capital_allocation",
                "official_filing",
            }
            else "other"
        )
        raw_summary = (orig.get("summary") or "").strip()
        summary_text = (
            raw_summary[:280]
            if raw_summary and raw_summary.lower() != item.title.lower()
            else f"{item.title} (reported by {item.source})."
        )
        events.append(
            CorporateEventSummary(
                event_type=event_type,
                title=item.title,
                source=item.source,
                published_at=item.published_at,
                url=item.url,
                summary=summary_text,
                investor_relevance=_investor_relevance_for_category(
                    item.category, item.sentiment
                ),
            )
        )
    return events[:8]


def _detect_uncertain_information(articles: list[dict[str, Any]]) -> list[str]:
    uncertain: list[str] = []
    missing_dates = sum(1 for a in articles if not a.get("published_at"))
    if missing_dates > 0:
        uncertain.append(
            f"{missing_dates} retrieved item(s) lacked an explicit publication timestamp."
        )

    missing_urls = sum(1 for a in articles if not a.get("url"))
    if missing_urls > 0:
        uncertain.append(
            f"{missing_urls} retrieved item(s) did not include a direct source URL."
        )

    speculative_titles: list[str] = []
    for art in articles:
        text = f" {art.get('title', '')} {art.get('summary', '')} ".lower()
        if any(phrase in text for phrase in UNCERTAIN_PHRASES):
            speculative_titles.append(art.get("title", ""))
    if speculative_titles:
        uncertain.append(
            f"Speculative or conditional language detected in {len(speculative_titles)} headline(s) "
            f"(e.g., '{speculative_titles[0][:90]}')."
        )
    return uncertain


_SPECIFIC_EVENT_CATEGORIES = frozenset(
    {"acquisition_merger", "regulatory", "earnings", "capital_allocation"}
)


def _resolve_news_category(
    llm_category: Literal[
        "earnings",
        "acquisition_merger",
        "regulatory",
        "capital_allocation",
        "official_filing",
        "general",
    ],
    deterministic_category: Literal[
        "earnings",
        "acquisition_merger",
        "regulatory",
        "capital_allocation",
        "official_filing",
        "general",
    ],
    title: str = "",
    summary: str = "",
    is_official: bool = False,
) -> Literal[
    "earnings",
    "acquisition_merger",
    "regulatory",
    "capital_allocation",
    "official_filing",
    "general",
]:
    """Preserve explicit keyword-backed corporate events when LLM chooses a generic or unsupported label."""
    if deterministic_category in _SPECIFIC_EVENT_CATEGORIES:
        if llm_category in {"general", "official_filing"}:
            return deterministic_category
        if (
            llm_category != deterministic_category
            and not _matches_category_keywords(title, summary, is_official, llm_category)
        ):
            return deterministic_category
    return llm_category


def _validate_compact_news_ids(parsed: _CompactNewsLLMOutput, expected_count: int) -> None:
    _validate_non_placeholder_text(parsed.explanation, 15, "explanation")
    if expected_count > 0 and not parsed.classifications:
        raise ValueError("Expected at least one classified news item.")
    valid_ids = {c.id for c in parsed.classifications if 0 <= c.id < expected_count}
    if expected_count > 0 and not valid_ids:
        raise ValueError("Classified news ids did not match input articles.")
    for item in parsed.classifications:
        _validate_non_placeholder_text(item.explanation, 5, f"classification[{item.id}].explanation")


def _validate_news_llm_response(parsed: _LLMNewsClassification, expected_count: int) -> None:
    _validate_non_placeholder_text(parsed.explanation, 15, "explanation")
    if len(parsed.items) != expected_count:
        raise ValueError(
            f"Expected {expected_count} classified items matching input articles, received {len(parsed.items)}."
        )


_GENERIC_NAME_WORDS = frozenset(
    {
        "inc", "inc.", "corp", "corporation", "ltd", "limited", "plc", "company",
        "group", "holdings", "the", "and", "of", "for", "technologies", "technology",
        "financial", "services", "systems", "industries", "industrial", "solutions",
    }
)


def _company_reference_tokens(ticker: str, company_name: str | None) -> set[str]:
    """Build lowercase reference tokens identifying the analysed company."""
    tokens: set[str] = set()
    root = str(ticker or "").split(".")[0].strip().upper()
    if root:
        tokens.add(root.lower())
    full = str(ticker or "").strip().upper()
    if full:
        tokens.add(full.lower())
    for word in str(company_name or "").replace(",", " ").split():
        cleaned = word.strip(".,:;()").lower()
        if len(cleaned) > 3 and cleaned not in _GENERIC_NAME_WORDS:
            tokens.add(cleaned)
    return {t for t in tokens if len(t) >= 2}


def _article_references_company(
    title: str,
    summary: str,
    tokens: set[str],
    is_official: bool,
    ticker: str | None = None,
) -> bool:
    """Return True when an article genuinely relates to the analysed company.

    Rules, applied in order:
    1. Official announcements (SEC filings fetched per-CIK for this ticker) are relevant.
    2. Without company-identity tokens relevance cannot be judged; accept.
    3. A ticker-style token for another company in the headline marks the item as
       foreign coverage regardless of any incidental mention of our company.
    4. The company token must appear in the headline itself (summary-only mentions
       are too weak), and comparative/negated framings ("like Apple", "no Apple
       exposure", "cheaper than Apple") do not count as company-specific coverage.
    """
    if is_official:
        return True
    if not tokens:
        return True

    title_text = str(title or "")
    summary_text = str(summary or "")
    haystack = f"{title_text} {summary_text}".lower()
    title_lower = title_text.lower()

    # Foreign-ticker guard: an exchange-style symbol that is not our subject
    # appearing in the headline signals cross-company coverage.
    from app.agents.fundamental_agent import _extract_ticker_tokens

    subject_root = (str(ticker or "").split(".")[0] or "").strip().upper()
    if not subject_root and tokens:
        subject_root = min(tokens, key=len).upper()
    foreign = _extract_ticker_tokens(title_text, subject=subject_root, allowed=set())
    if foreign:
        return False

    for token in tokens:
        if token not in title_lower:
            continue
        negation_patterns = (
            f"no {token}",
            f"not {token}",
            f"without {token}",
            f"like {token}",
            f"than {token}",
            f"versus {token}",
            f"vs. {token}",
            f"vs {token}",
            f"{token} vs.",
            f"{token} vs ",
            f"{token} versus",
            f"compared to {token}",
            f"mentions {token} as",
            f"{token} as a precedent",
            f"{token} did",
        )
        if any(pattern in haystack for pattern in negation_patterns):
            return False
        return True
    return False


def run_news_analysis(
    ticker: str,
    news_bundle: dict[str, Any],
    preflight_status: dict[str, Any] | None = None,
) -> NewsAgentOutput:
    """Analyze retrieved verifiable news articles and announcements without fabrication."""
    t0 = time.perf_counter()
    articles: list[dict[str, Any]] = news_bundle.get("articles", [])
    raw_announcements: list[dict[str, Any]] = news_bundle.get("announcements", [])
    retrieved_at: str = news_bundle.get("retrieved_at", "")
    limitations: list[str] = list(news_bundle.get("limitations", []))

    if news_bundle.get("retrieval_failed") and not articles and not raw_announcements:
        err_note = news_bundle.get("error") or "News provider retrieval failed after retries."
        if err_note not in limitations:
            limitations.append(err_note)
        return NewsAgentOutput(
            agent_name="News Analysis",
            status="unavailable",
            execution_mode="DETERMINISTIC_FALLBACK",
            llm_model=None,
            duration_ms=round((time.perf_counter() - t0) * 1000.0, 2),
            retry_count=0,
            schema_validation_status="NOT_RUN",
            fallback_reason=err_note,
            overall_sentiment="neutral",
            sentiment_score=0.0,
            limitations=limitations,
            uncertain_information=[
                f"News retrieval for {ticker} failed after configured retries; news sentiment is marked unavailable rather than fabricated."
            ],
            explanation=(
                f"News & sentiment analysis for {ticker} is unavailable because permitted news sources "
                f"could not be retrieved ({err_note}). No headlines were fabricated."
            ),
            generation_mode="deterministic_fallback",
        )

    # Company-relevance gate: unrelated cross-company coverage must never be
    # presented as this ticker's news, corporate events, or sentiment signal.
    relevance_tokens = _company_reference_tokens(
        ticker, news_bundle.get("company_name") or news_bundle.get("query_company_name")
    )

    def _is_relevant(article: dict[str, Any]) -> bool:
        return _article_references_company(
            title=str(article.get("title", "")),
            summary=str(article.get("summary") or ""),
            tokens=relevance_tokens,
            is_official=bool(article.get("is_official_announcement", False)),
            ticker=ticker,
        )

    relevant_articles = [art for art in articles if _is_relevant(art)]
    relevant_announcements = [ann for ann in raw_announcements if _is_relevant(ann)]
    dropped_count = (len(articles) - len(relevant_articles)) + (
        len(raw_announcements) - len(relevant_announcements)
    )
    if dropped_count:
        relevance_note = (
            f"{dropped_count} retrieved headline(s) primarily referenced other companies "
            "and were excluded from company-specific sentiment and corporate-event analysis."
        )
        if relevance_note not in limitations:
            limitations.append(relevance_note)
    articles = relevant_articles
    raw_announcements = relevant_announcements

    classified: list[NewsItem] = [_classify_article_deterministic(art) for art in articles]
    announcements: list[NewsItem] = [
        _classify_article_deterministic({**ann, "is_official_announcement": True})
        for ann in raw_announcements
    ]
    seen_ann = {a.title.lower() for a in announcements}
    for item in classified:
        if item.is_official_announcement and item.title.lower() not in seen_ann:
            seen_ann.add(item.title.lower())
            announcements.append(item)

    corporate_events = _build_corporate_events(articles, classified)
    seen_evt = {e.title.lower() for e in corporate_events}
    for ann_raw, ann_item in zip(raw_announcements, announcements):
        if ann_item.title.lower() not in seen_evt:
            seen_evt.add(ann_item.title.lower())
            corporate_events.extend(_build_corporate_events([ann_raw], [ann_item]))

    important_events = [f"{evt.title} ({evt.source})" for evt in corporate_events[:8]]
    uncertain_information = _detect_uncertain_information(articles + raw_announcements)
    if dropped_count:
        uncertain_information.append(
            f"Relevance filter excluded {dropped_count} headline(s) that did not reference "
            f"{ticker} or its company name; excluded items are not counted as company news."
        )

    execution_mode: Literal["REAL_LLM", "DETERMINISTIC_FALLBACK", "FAILED"] = "DETERMINISTIC_FALLBACK"
    generation_mode = "deterministic_fallback"
    llm_model: str | None = None
    retry_count = 0
    # Default NOT_RUN: the status is only upgraded to VALIDATED/VALIDATION_FAILED
    # when a structured LLM response was actually received and checked.
    validation_status: Literal["VALIDATED", "VALIDATION_FAILED", "NOT_RUN"] = "NOT_RUN"
    fallback_reason: str | None = None
    explanation = ""
    contradictory_news: list[str] = []
    positive_catalysts: list[str] = []
    negative_catalysts: list[str] = []
    market_implications = ""

    if articles or raw_announcements:
        # Use the compact schema (id-based classification only) for:
        # - Local Ollama: limited generation capacity
        # - Groq: tool_use_failed on large nested JSON (openai/gpt-oss-120b limitation)
        # The full _LLMNewsClassification schema is only used for general OpenAI-compat endpoints.
        cfg = llm_client.get_settings()
        use_compact_news = cfg.is_local_ollama or cfg.is_groq
        if use_compact_news:
            target_articles = articles[:6]
            compact_articles = [
                {
                    "id": idx,
                    "title": str(art.get("title", ""))[:120],
                    "source": str(art.get("source", ""))[:40],
                    "summary": str(art.get("summary") or "")[:140],
                }
                for idx, art in enumerate(target_articles)
            ]
            compact_announcements = [
                str(ann.get("title", ""))[:120] for ann in raw_announcements[:4]
            ]
            llm_res = invoke_structured_llm(
                _CompactNewsLLMOutput,
                (
                    "You are a Financial News Analyst. For each listed article id, pick ONE sentiment "
                    "(positive, negative, or neutral), ONE category (prioritize acquisition_merger for M&A/deals, "
                    "regulatory for lawsuits/probes/antitrust, earnings for results/guidance, capital_allocation "
                    "for buybacks/dividends, official_filing for routine filings, else general), and a concise factual "
                    "item explanation (>= 10 characters). List up to 3 positive_catalysts and 3 negative_catalysts, plus "
                    "a meaningful overall explanation of at least 20 characters (never output 'string', 'N/A', or placeholders). "
                    "Never invent articles."
                ),
                {
                    "ticker": ticker,
                    "articles": compact_articles,
                    "official_announcements": compact_announcements,
                },
                validator_fn=(
                    (lambda p: _validate_compact_news_ids(p, len(target_articles)))
                    if target_articles
                    else None
                ),
                preflight_status=preflight_status,
            )
        else:
            llm_res = invoke_structured_llm(
                _LLMNewsClassification,
                (
                    "You are a Financial News and Corporate Announcements Analyst. "
                    "Classify sentiment (positive/negative/neutral) and corporate event categories "
                    "(earnings, acquisition_merger, regulatory, capital_allocation, official_filing, general) "
                    "ONLY for the provided items. Distinguish facts from speculation, extract positive_catalysts "
                    "and negative_catalysts, summarize corporate_events with investor_relevance, explain market_implications, "
                    "and flag contradictory_news. Preserve exact title, source, published_at, and url verbatim. Never invent articles."
                ),
                {
                    "ticker": ticker,
                    "articles": articles,
                    "official_announcements": raw_announcements,
                },
                validator_fn=lambda p: _validate_news_llm_response(p, len(articles)),
                preflight_status=preflight_status,
            )
        llm_model = llm_res.model_name
        retry_count = llm_res.retries_used
        validation_status = llm_res.validation_status

        if llm_res.mode == "REAL_LLM" and isinstance(llm_res.data, _CompactNewsLLMOutput):
            compact_parsed = llm_res.data
            execution_mode = "REAL_LLM"
            generation_mode = "llm"
            by_id = {c.id: c for c in compact_parsed.classifications}
            merged_compact: list[NewsItem] = []
            for idx, (orig, det_item) in enumerate(zip(articles, classified)):
                c = by_id.get(idx)
                if c is not None:
                    merged_compact.append(
                        NewsItem(
                            title=orig["title"],
                            source=orig.get("source", "Unknown"),
                            published_at=orig.get("published_at"),
                            url=orig.get("url"),
                            sentiment=c.sentiment,
                            category=_resolve_news_category(
                                c.category,
                                det_item.category,
                                title=orig.get("title", ""),
                                summary=orig.get("summary", ""),
                                is_official=bool(orig.get("is_official_announcement", False)),
                            ),
                            is_official_announcement=bool(
                                orig.get("is_official_announcement", False)
                            ),
                            explanation=c.explanation or det_item.explanation,
                        )
                    )
                else:
                    merged_compact.append(det_item)
            classified = merged_compact
            corporate_events = _build_corporate_events(articles, classified)
            seen_compact_evt = {e.title.lower() for e in corporate_events}
            for ann_raw, ann_item in zip(raw_announcements, announcements):
                if ann_item.title.lower() not in seen_compact_evt:
                    seen_compact_evt.add(ann_item.title.lower())
                    corporate_events.extend(_build_corporate_events([ann_raw], [ann_item]))
            important_events = [f"{evt.title} ({evt.source})" for evt in corporate_events[:8]]
            positive_catalysts = compact_parsed.positive_catalysts[:5]
            negative_catalysts = compact_parsed.negative_catalysts[:5]
            market_implications = compact_parsed.market_implications
            explanation = compact_parsed.explanation
        elif llm_res.mode == "REAL_LLM" and isinstance(llm_res.data, _LLMNewsClassification):
            parsed = llm_res.data
            execution_mode = "REAL_LLM"
            generation_mode = "llm"
            merged_items: list[NewsItem] = []
            for orig, det_item, llm_item in zip(articles, classified, parsed.items):
                merged_items.append(
                    NewsItem(
                        title=orig["title"],
                        source=orig.get("source", "Unknown"),
                        published_at=orig.get("published_at"),
                        url=orig.get("url"),
                        sentiment=llm_item.sentiment,
                        category=_resolve_news_category(
                            llm_item.category,
                            det_item.category,
                            title=orig.get("title", ""),
                            summary=orig.get("summary", ""),
                            is_official=bool(orig.get("is_official_announcement", False)),
                        ),
                        is_official_announcement=bool(
                            orig.get("is_official_announcement", False)
                        ),
                        explanation=llm_item.explanation or "Analyzed from retrieved article text.",
                    )
                )
            classified = merged_items
            if parsed.corporate_events:
                corporate_events = parsed.corporate_events[:8]
            if parsed.important_events:
                important_events = parsed.important_events
            positive_catalysts = parsed.positive_catalysts
            negative_catalysts = parsed.negative_catalysts
            market_implications = parsed.market_implications
            contradictory_news = parsed.contradictory_news
            if parsed.uncertain_information:
                uncertain_information = list(
                    dict.fromkeys(uncertain_information + parsed.uncertain_information)
                )
            explanation = parsed.explanation
        else:
            fallback_reason = llm_res.error_detail
    else:
        fallback_reason = "No retrieved news articles or filings to pass to LLM."

    pos_items = list({item.title: item for item in classified if item.sentiment == "positive"}.values())
    neg_items = list({item.title: item for item in classified if item.sentiment == "negative"}.values())
    neu_items = list({item.title: item for item in classified if item.sentiment == "neutral"}.values())

    if not positive_catalysts:
        positive_catalysts = [item.title for item in pos_items[:5]]
    if not negative_catalysts:
        negative_catalysts = [item.title for item in neg_items[:5]]

    if pos_items and neg_items and not contradictory_news:
        contradictory_news.append(
            f"Conflicting sentiment detected across recent coverage: "
            f"{len(pos_items)} positive vs {len(neg_items)} negative article(s)."
        )

    for cat_key, cat_label in (
        ("earnings", "earnings"),
        ("regulatory", "regulatory/legal"),
        ("acquisition_merger", "acquisition/M&A"),
    ):
        cat_pos = any(i.category == cat_key and i.sentiment == "positive" for i in classified)
        cat_neg = any(i.category == cat_key and i.sentiment == "negative" for i in classified)
        if cat_pos and cat_neg:
            msg = f"Conflicting {cat_label} signals found across positive and negative headlines."
            if msg not in contradictory_news:
                contradictory_news.append(msg)

    event_breakdown = {
        "earnings": sum(1 for i in classified if i.category == "earnings"),
        "acquisition_merger": sum(1 for i in classified if i.category == "acquisition_merger"),
        "regulatory": sum(1 for i in classified if i.category == "regulatory"),
        "capital_allocation": sum(1 for i in classified if i.category == "capital_allocation"),
        "official_announcements": len(announcements),
    }

    total = len(classified)
    if total == 0 and not announcements:
        sentiment_score = 0.0
        overall_sentiment: Literal["positive", "negative", "neutral", "mixed"] = "neutral"
        if not explanation:
            explanation = (
                f"No verifiable news articles or official announcements were available for {ticker} at retrieval time."
            )
    else:
        denom = max(total, 1)
        sentiment_score = round(((len(pos_items) - len(neg_items)) / denom) * 100.0, 2)
        if pos_items and neg_items and abs(len(pos_items) - len(neg_items)) <= 1:
            overall_sentiment = "mixed"
        elif sentiment_score > 15:
            overall_sentiment = "positive"
        elif sentiment_score < -15:
            overall_sentiment = "negative"
        else:
            overall_sentiment = "neutral"
        if not explanation:
            explanation = (
                f"Reviewed {total} verifiable news item(s) and {len(announcements)} official announcement(s) for {ticker}: "
                f"{len(pos_items)} positive, {len(neg_items)} negative, {len(neu_items)} neutral. "
                f"Detected {event_breakdown['earnings']} earnings, {event_breakdown['acquisition_merger']} acquisition/M&A, "
                f"and {event_breakdown['regulatory']} regulatory development(s)."
            )
    if not market_implications:
        market_implications = (
            f"Overall media tone is {overall_sentiment} (score {sentiment_score}); "
            f"{len(corporate_events)} corporate event(s) and {len(announcements)} official filing(s) provide context."
        )

    sources = [
        {
            "source_type": "announcement" if item.is_official_announcement else "news",
            "title": item.title,
            "source_url": item.url,
            "published_at": item.published_at,
            "retrieved_at": retrieved_at,
        }
        for item in (classified + [a for a in announcements if a.title not in {c.title for c in classified}])
    ]

    total_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    return NewsAgentOutput(
        agent_name="News Analysis",
        status="completed",
        execution_mode=execution_mode,
        llm_model=llm_model,
        duration_ms=total_ms,
        retry_count=retry_count,
        schema_validation_status=validation_status,
        fallback_reason=fallback_reason,
        overall_sentiment=overall_sentiment,
        sentiment_score=sentiment_score,
        positive_news=pos_items,
        negative_news=neg_items,
        neutral_news=neu_items,
        company_announcements=announcements[:8],
        corporate_events=corporate_events[:8],
        important_events=important_events[:8],
        positive_catalysts=positive_catalysts,
        negative_catalysts=negative_catalysts,
        market_implications=market_implications,
        event_breakdown=event_breakdown,
        contradictory_news=contradictory_news,
        uncertain_information=uncertain_information,
        sources=sources,
        limitations=limitations,
        explanation=explanation,
        generation_mode=generation_mode,
    )
