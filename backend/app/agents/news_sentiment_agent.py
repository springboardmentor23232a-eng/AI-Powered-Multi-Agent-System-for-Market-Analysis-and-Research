"""News & Sentiment Analysis Agent.

Retrieves financial news and official company announcements/filings from
permitted sources (Yahoo Finance, optional NewsAPI, Google News RSS), classifies
corporate events, performs transparent financial sentiment scoring, removes
syndicated duplicates, flags outdated/unverified/conflicting reports, and
explains potential investor impact with verifiable source links and timestamps.
"""

from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
import html
import re
import time
from typing import Any, Dict, List, Optional, Tuple
import xml.etree.ElementTree as ET

import requests
import yfinance as yf

from app.config import get_settings

# Brief TTL cache to prevent duplicate Yahoo Finance / RSS rate-limit hits
_NEWS_CACHE: Dict[Tuple[str, int], Tuple[float, Dict[str, Any]]] = {}
_CACHE_TTL_SECONDS = 120

POSITIVE_WORDS = {
    "beat", "beats", "beating", "growth", "grows", "surge", "surges", "surged",
    "rally", "rallies", "gain", "gains", "profit", "profits", "profitable",
    "upgrade", "upgraded", "outperform", "buy", "strong", "record", "bullish",
    "expand", "expansion", "dividend", "partnership", "awarded", "win", "wins",
    "robust", "rise", "rises", "rising", "boost", "boosted", "soar", "soars",
    "breakthrough", "innovation", "exceeds", "exceeded", "positive", "optimistic",
    "approved", "approval", "contract", "acquires", "acquisition",
}

NEGATIVE_WORDS = {
    "miss", "misses", "missed", "drop", "drops", "dropped", "fall", "falls",
    "fell", "decline", "declines", "loss", "losses", "downgrade", "downgraded",
    "underperform", "sell", "weak", "bearish", "lawsuit", "probe", "fraud",
    "investigation", "penalty", "fine", "cut", "cuts", "layoff", "layoffs",
    "debt", "default", "warning", "warns", "risk", "risks", "slump", "plunge",
    "plunges", "concern", "concerns", "delay", "delayed", "negative", "crash",
    "antitrust", "resigns", "resignation", "recall", "tariffs", "tariff",
}

UNCERTAIN_PHRASES = (
    "rumor", "rumour", "reportedly", "sources say", "people familiar",
    "unconfirmed", "allegedly", "speculation", "speculate", "could", "might",
    "may consider", "exploring options",
)

EVENT_RULES: List[Tuple[str, Tuple[str, ...], str]] = [
    (
        "Earnings",
        ("earnings", "quarter", "q1", "q2", "q3", "q4", "annual results", "fiscal", "eps", "revenue", "guidance", "10-k", "10-q", "profit"),
        "Quarterly or annual earnings results and forward guidance directly shape valuation multiples and cash-flow expectations.",
    ),
    (
        "M&A",
        ("merger", "acquisition", "acquire", "acquires", "acquired", "buyout", "takeover", "stake", "divest", "spin-off", "spinoff"),
        "Mergers, acquisitions, or divestitures can alter revenue scale, balance-sheet leverage, and integration execution risk.",
    ),
    (
        "Regulatory",
        ("sec", "sebi", "rbi", "fda", "ftc", "doj", "antitrust", "regulator", "regulatory", "compliance", "lawsuit", "investigation", "probe", "fine", "penalty", "tariff", "approval"),
        "Regulatory actions, legal proceedings, or policy changes can create compliance costs, operational restrictions, or new market approvals.",
    ),
    (
        "Management",
        ("ceo", "cfo", "cto", "chief", "executive", "director", "board", "appoint", "appointed", "resign", "resignation", "steps down", "leadership", "8-k"),
        "Leadership transitions and governance changes can shift strategic direction, capital allocation, and execution continuity.",
    ),
    (
        "Expansion",
        ("expand", "expansion", "facility", "plant", "factory", "data center", "launch", "rollout", "capex", "capacity", "new market"),
        "Capacity or geographic expansion signals capital deployment toward future growth, alongside execution and payback risks.",
    ),
    (
        "Partnership & Investment",
        ("partner", "partnership", "joint venture", "collaboration", "alliance", "investment", "invests", "contract", "deal", "agreement", "mou"),
        "Strategic partnerships, investments, or major contracts can strengthen distribution, recurring revenue, or technology capabilities.",
    ),
]


def _clean_text(raw: Optional[str]) -> str:
    """Strip HTML tags and normalize whitespace safely."""
    if not raw:
        return ""
    unescaped = html.unescape(str(raw))
    no_tags = re.sub(r"<[^>]+>", " ", unescaped)
    return re.sub(r"\s+", " ", no_tags).strip()


def _normalize_title_key(title: str) -> str:
    """Normalize headline for syndicated duplicate detection (strips trailing ' - Publisher')."""
    base = re.sub(r"\s+[-|–—]\s+[^-|–—]{2,45}$", "", title.strip())
    alnum = re.sub(r"[^a-z0-9\s]", "", base.lower())
    return re.sub(r"\s+", " ", alnum).strip()


def _parse_published_datetime(raw_value: Any) -> Optional[datetime]:
    """Parse ISO or RFC-2822 timestamps into UTC-aware datetime if possible."""
    if not raw_value:
        return None
    if isinstance(raw_value, (int, float)):
        try:
            return datetime.fromtimestamp(raw_value, tz=timezone.utc)
        except Exception:
            return None
    text = str(raw_value).strip()
    if not text:
        return None
    try:
        dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except Exception:
        pass
    try:
        dt = parsedate_to_datetime(text)
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except Exception:
        return None


def _score_text_sentiment(text: str) -> Dict[str, Any]:
    """Score financial headline/summary text into [-1.0, +1.0] and label."""
    tokens = re.findall(r"[a-zA-Z]+", text.lower())
    pos_hits = [w for w in tokens if w in POSITIVE_WORDS]
    neg_hits = [w for w in tokens if w in NEGATIVE_WORDS]

    total_hits = len(pos_hits) + len(neg_hits)
    score = 0.0 if total_hits == 0 else round((len(pos_hits) - len(neg_hits)) / total_hits, 3)

    if score >= 0.15:
        label = "Positive"
    elif score <= -0.15:
        label = "Negative"
    else:
        label = "Neutral"

    return {
        "score": score,
        "label": label,
        "positive_keywords": sorted(set(pos_hits)),
        "negative_keywords": sorted(set(neg_hits)),
    }


def _classify_event_and_impact(
    title: str,
    summary: str,
    sentiment_label: str,
    is_official: bool,
) -> Dict[str, str]:
    """Classify corporate event type, importance level, and investor impact explanation."""
    haystack = f" {title} {summary} ".lower()
    matched_category = "General News"
    base_impact = "General market commentary may influence short-term investor sentiment depending on broader sector context."

    for category, keywords, explanation in EVENT_RULES:
        if any(re.search(rf"\b{re.escape(kw)}\b", haystack) for kw in keywords):
            matched_category = category
            base_impact = explanation
            break

    if is_official or matched_category in ("Earnings", "M&A", "Regulatory", "Management"):
        importance = "High"
    elif matched_category in ("Expansion", "Partnership & Investment") or sentiment_label != "Neutral":
        importance = "Medium"
    else:
        importance = "Low"

    tone_note = {
        "Positive": "Tone appears constructive relative to near-term business expectations.",
        "Negative": "Tone signals potential downside, cost, or execution headwinds to monitor.",
        "Neutral": "Tone is informational or mixed; fundamental follow-through remains key.",
    }.get(sentiment_label, "")

    return {
        "event_category": matched_category,
        "importance": importance,
        "potential_impact": f"{base_impact} {tone_note}".strip(),
    }


def _assess_reliability(
    article: Dict[str, Any],
    now: datetime,
) -> Dict[str, Any]:
    """Evaluate freshness, verification status, confidence level, and warnings."""
    warnings: List[str] = []
    parsed_dt = _parse_published_datetime(article.get("published_at"))
    age_days: Optional[int] = None
    is_outdated = False

    if parsed_dt is None:
        warnings.append("Missing or unparseable publication timestamp.")
        freshness_status = "Unknown Date"
    else:
        age_days = max(0, (now - parsed_dt.astimezone(timezone.utc)).days)
        if age_days > 14:
            is_outdated = True
            freshness_status = f"Outdated ({age_days}d old)"
            warnings.append(f"Article is {age_days} days old and may reflect stale information.")
        else:
            freshness_status = "Recent"

    combined_lower = f"{article.get('title', '')} {article.get('summary', '')}".lower()
    is_speculative = any(phrase in combined_lower for phrase in UNCERTAIN_PHRASES)
    if is_speculative:
        warnings.append("Contains speculative or unconfirmed reporting language.")

    has_url = bool(article.get("url"))
    if not has_url:
        warnings.append("Original article URL was not provided by the feed.")

    is_official = bool(article.get("is_official"))
    is_uncertain_or_unverified = is_speculative or not has_url or parsed_dt is None

    if is_official and has_url and not is_outdated:
        confidence_level = "High"
    elif has_url and not is_speculative and not is_outdated and parsed_dt is not None:
        confidence_level = "High" if article.get("summary") else "Medium"
    elif is_outdated or is_speculative or not has_url:
        confidence_level = "Low" if (is_outdated and not has_url) or is_speculative else "Medium"
    else:
        confidence_level = "Medium"

    return {
        "age_days": age_days,
        "freshness_status": freshness_status,
        "is_outdated": is_outdated,
        "is_uncertain_or_unverified": is_uncertain_or_unverified,
        "confidence_level": confidence_level,
        "warnings": warnings,
    }


def _normalize_yf_news_item(item: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Normalize both legacy flat and newer nested yfinance news payloads."""
    content = item.get("content") if isinstance(item.get("content"), dict) else None

    if content:
        title = _clean_text(content.get("title"))
        summary = _clean_text(content.get("summary") or content.get("description"))
        provider = _clean_text((content.get("provider") or {}).get("displayName")) or "Yahoo Finance"
        canonical = content.get("canonicalUrl") or content.get("clickThroughUrl") or {}
        url = canonical.get("url") or ""
        published_at = str(content.get("pubDate") or "")
    else:
        title = _clean_text(item.get("title"))
        summary = _clean_text(item.get("summary"))
        provider = _clean_text(item.get("publisher")) or "Yahoo Finance"
        url = item.get("link") or ""
        ts = item.get("providerPublishTime")
        published_at = (
            datetime.fromtimestamp(ts, tz=timezone.utc).isoformat()
            if isinstance(ts, (int, float))
            else ""
        )

    if not title:
        return None

    return {
        "title": title,
        "summary": summary,
        "publisher": provider,
        "url": url,
        "published_at": published_at,
        "origin": "yfinance",
        "is_official": False,
    }


def _extract_official_announcements(ticker_obj: yf.Ticker, symbol: str) -> Dict[str, Any]:
    """Extract official SEC filings (US) and scheduled earnings/dividend events from yfinance."""
    announcements: List[Dict[str, Any]] = []
    filing_articles: List[Dict[str, Any]] = []

    if not symbol.endswith((".NS", ".BO")):
        try:
            filings = getattr(ticker_obj, "sec_filings", None) or []
            for f in filings[:5]:
                f_type = str(f.get("type") or "Filing").strip()
                f_title = _clean_text(f.get("title")) or f"SEC Form {f_type}"
                f_date = str(f.get("date") or "")
                f_url = f.get("edgarUrl") or (f.get("exhibits") or {}).get(f_type) or ""
                announcements.append(
                    {
                        "type": f"SEC {f_type}",
                        "title": f_title,
                        "date": f_date,
                        "source": "SEC EDGAR via Yahoo Finance",
                        "url": f_url,
                    }
                )
                if f_type in ("8-K", "10-K", "10-Q"):
                    filing_articles.append(
                        {
                            "title": f"Official SEC {f_type} Filing: {f_title} ({symbol})",
                            "summary": f"Official regulatory filing ({f_type}) submitted on {f_date}: {f_title}.",
                            "publisher": "SEC EDGAR",
                            "url": f_url,
                            "published_at": f"{f_date}T00:00:00+00:00" if f_date else "",
                            "origin": "sec_filing",
                            "is_official": True,
                        }
                    )
        except Exception:
            pass

    try:
        cal = getattr(ticker_obj, "calendar", None)
        if isinstance(cal, dict) and cal:
            earnings_dates = cal.get("Earnings Date") or []
            if earnings_dates:
                next_earn = str(earnings_dates[0])
                eps_avg = cal.get("Earnings Average")
                rev_avg = cal.get("Revenue Average")
                detail_parts = [f"Next/recent earnings date: {next_earn}"]
                if eps_avg is not None:
                    detail_parts.append(f"consensus EPS avg: {round(float(eps_avg), 2)}")
                if rev_avg is not None:
                    detail_parts.append(f"consensus revenue avg: {round(float(rev_avg) / 1e9, 2)}B")
                announcements.append(
                    {
                        "type": "Earnings Calendar",
                        "title": " • ".join(detail_parts),
                        "date": next_earn,
                        "source": "Yahoo Finance Corporate Calendar",
                        "url": f"https://finance.yahoo.com/quote/{symbol}",
                    }
                )
            div_date = cal.get("Dividend Date") or cal.get("Ex-Dividend Date")
            if div_date:
                announcements.append(
                    {
                        "type": "Dividend Schedule",
                        "title": f"Dividend / Ex-Dividend Date: {div_date}",
                        "date": str(div_date),
                        "source": "Yahoo Finance Corporate Calendar",
                        "url": f"https://finance.yahoo.com/quote/{symbol}",
                    }
                )
    except Exception:
        pass

    return {"announcements": announcements, "filing_articles": filing_articles}


def _fetch_google_news_rss(query: str, max_articles: int, origin_label: str = "google_news_rss") -> List[Dict[str, Any]]:
    """Fetch financial news or official exchange announcement RSS items safely."""
    rss_url = (
        f"https://news.google.com/rss/search?q={requests.utils.quote(query)}"
        "&hl=en-US&gl=US&ceid=US:en"
    )
    articles: List[Dict[str, Any]] = []
    try:
        resp = requests.get(
            rss_url,
            headers={"User-Agent": "Mozilla/5.0"},
            timeout=6,
        )
        resp.raise_for_status()
        root = ET.fromstring(resp.text)
        for item in root.findall(".//item")[:max_articles]:
            title = _clean_text(item.findtext("title"))
            link = (item.findtext("link") or "").strip()
            pub_date = (item.findtext("pubDate") or "").strip()
            desc = _clean_text(item.findtext("description"))
            source_el = item.find("source")
            publisher = _clean_text(source_el.text) if source_el is not None and source_el.text else "Google News"
            if title:
                articles.append(
                    {
                        "title": title,
                        "summary": desc if desc and desc.lower() != title.lower() else "",
                        "publisher": publisher,
                        "url": link,
                        "published_at": pub_date,
                        "origin": origin_label,
                        "is_official": False,
                    }
                )
    except Exception:
        pass
    return articles


def _fetch_newsapi_articles(query: str, api_key: str, max_articles: int) -> List[Dict[str, Any]]:
    """Optional NewsAPI enrichment when NEWS_API_KEY is configured in .env."""
    if not api_key:
        return []
    articles: List[Dict[str, Any]] = []
    try:
        resp = requests.get(
            "https://newsapi.org/v2/everything",
            params={
                "q": query,
                "language": "en",
                "sortBy": "publishedAt",
                "pageSize": max_articles,
                "apiKey": api_key,
            },
            timeout=6,
        )
        if resp.status_code == 200:
            for item in resp.json().get("articles", []):
                title = _clean_text(item.get("title"))
                if not title:
                    continue
                articles.append(
                    {
                        "title": title,
                        "summary": _clean_text(item.get("description")),
                        "publisher": _clean_text((item.get("source") or {}).get("name")) or "NewsAPI",
                        "url": item.get("url") or "",
                        "published_at": item.get("publishedAt") or "",
                        "origin": "newsapi",
                        "is_official": False,
                    }
                )
    except Exception:
        pass
    return articles


def _detect_conflicting_reports(articles: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Detect opposing sentiment across distinct publishers overall or within the same event category."""
    conflicts: List[Dict[str, Any]] = []
    by_category: Dict[str, List[Dict[str, Any]]] = {}
    for art in articles:
        by_category.setdefault(art["event_category"], []).append(art)

    for category, items in by_category.items():
        pos_items = [a for a in items if a["sentiment_label"] == "Positive"]
        neg_items = [a for a in items if a["sentiment_label"] == "Negative"]
        if pos_items and neg_items:
            pos_pub = pos_items[0]["publisher"]
            neg_pub = neg_items[0]["publisher"]
            if pos_pub != neg_pub or len(items) >= 2:
                conflicts.append(
                    {
                        "topic": category,
                        "positive_source": f"{pos_pub}: {pos_items[0]['title'][:70]}",
                        "negative_source": f"{neg_pub}: {neg_items[0]['title'][:70]}",
                        "detail": (
                            f"Divergent sentiment within {category} coverage: {pos_pub} leans Positive "
                            f"while {neg_pub} leans Negative."
                        ),
                    }
                )

    if not conflicts:
        all_pos = [a for a in articles if a["sentiment_label"] == "Positive"]
        all_neg = [a for a in articles if a["sentiment_label"] == "Negative"]
        if all_pos and all_neg:
            conflicts.append(
                {
                    "topic": "Overall Coverage",
                    "positive_source": f"{all_pos[0]['publisher']}: {all_pos[0]['title'][:70]}",
                    "negative_source": f"{all_neg[0]['publisher']}: {all_neg[0]['title'][:70]}",
                    "detail": (
                        f"Mixed market narrative: {len(all_pos)} Positive vs {len(all_neg)} Negative "
                        "articles across recent sources."
                    ),
                }
            )

    return conflicts


def run_news_sentiment_agent(input_data: Dict[str, Any]) -> Dict[str, Any]:
    """Execute the News & Sentiment Agent with explicit Input -> Processing -> Output JSON."""
    symbol = input_data["ticker"].strip().upper()
    max_articles = int(input_data.get("max_articles", 10))
    cache_key = (symbol, max_articles)
    cached = _NEWS_CACHE.get(cache_key)
    if cached and (time.time() - cached[0]) < _CACHE_TTL_SECONDS:
        return cached[1]

    settings = get_settings()
    now = datetime.now(timezone.utc)
    processing_steps: List[str] = []
    ticker_obj = yf.Ticker(symbol)

    company_name = symbol
    try:
        info = ticker_obj.info or {}
        company_name = info.get("shortName") or info.get("longName") or symbol
    except Exception:
        pass

    # Step 1: Collect official filings/calendar announcements & Yahoo Finance news
    raw_items: List[Dict[str, Any]] = []
    official_data = _extract_official_announcements(ticker_obj, symbol)
    official_announcements = official_data["announcements"]
    raw_items.extend(official_data["filing_articles"])
    if official_announcements:
        processing_steps.append(
            f"Retrieved {len(official_announcements)} official filing/calendar announcement(s) for {symbol}."
        )

    yf_count = 0
    try:
        for raw in getattr(ticker_obj, "news", []) or []:
            normalized = _normalize_yf_news_item(raw)
            if normalized:
                raw_items.append(normalized)
                yf_count += 1
    except Exception:
        pass
    processing_steps.append(f"Fetched {yf_count} news item(s) from Yahoo Finance for {symbol}.")

    # Step 2: Optional NewsAPI enrichment if NEWS_API_KEY exists in .env
    if settings.NEWS_API_KEY:
        newsapi_items = _fetch_newsapi_articles(company_name, settings.NEWS_API_KEY, max_articles)
        raw_items.extend(newsapi_items)
        processing_steps.append(f"Added {len(newsapi_items)} article(s) via NewsAPI (.env key).")

    # Step 3: Google News RSS fallback / corporate disclosure supplement
    if len(raw_items) < max(3, max_articles // 2):
        rss_query = f"{company_name} stock"
        fallback_items = _fetch_google_news_rss(rss_query, max_articles, "google_news_rss")
        raw_items.extend(fallback_items)
        processing_steps.append(f"Fetched {len(fallback_items)} article(s) via Google News RSS.")

        if symbol.endswith(".NS") or symbol.endswith(".BO"):
            ann_query = f"{company_name} (NSE OR BSE OR earnings OR acquisition OR regulatory)"
            ann_items = _fetch_google_news_rss(ann_query, 5, "exchange_disclosure_rss")
            raw_items.extend(ann_items)
            if ann_items:
                processing_steps.append(
                    f"Supplemented {len(ann_items)} Indian exchange/corporate news item(s)."
                )

    # Step 4: Normalize-based deduplication
    deduped: List[Dict[str, Any]] = []
    seen_keys = set()
    duplicates_removed = 0
    for art in raw_items:
        norm_key = _normalize_title_key(art["title"]) or art["title"].lower()
        if norm_key in seen_keys:
            duplicates_removed += 1
            continue
        seen_keys.add(norm_key)
        deduped.append(art)
        if len(deduped) >= max_articles:
            break

    processing_steps.append(
        f"Deduplicated feed to {len(deduped)} unique article(s) ({duplicates_removed} duplicate(s) filtered)."
    )

    # Step 5: Sentiment scoring, corporate event classification, impact & reliability checks
    analyzed_articles: List[Dict[str, Any]] = []
    counts = {"Positive": 0, "Neutral": 0, "Negative": 0}
    scores: List[float] = []
    event_counts: Dict[str, int] = {}
    outdated_count = 0
    unverified_count = 0

    for art in deduped:
        combined_text = f"{art['title']} {art['summary']}"
        sentiment = _score_text_sentiment(combined_text)
        counts[sentiment["label"]] += 1
        scores.append(sentiment["score"])

        classification = _classify_event_and_impact(
            art["title"],
            art["summary"],
            sentiment["label"],
            bool(art.get("is_official")),
        )
        cat = classification["event_category"]
        event_counts[cat] = event_counts.get(cat, 0) + 1

        reliability = _assess_reliability(art, now)
        if reliability["is_outdated"]:
            outdated_count += 1
        if reliability["is_uncertain_or_unverified"]:
            unverified_count += 1

        short_summary = art["summary"] or (
            f"Headline report from {art['publisher']} categorized under {cat}."
        )

        analyzed_articles.append(
            {
                "title": art["title"],
                "summary": short_summary,
                "publisher": art["publisher"],
                "url": art["url"],
                "published_at": art["published_at"] or "Unavailable",
                "origin": art["origin"],
                "is_official": bool(art.get("is_official")),
                "sentiment_label": sentiment["label"],
                "sentiment_score": sentiment["score"],
                "keywords": {
                    "positive": sentiment["positive_keywords"],
                    "negative": sentiment["negative_keywords"],
                },
                "event_category": cat,
                "importance": classification["importance"],
                "potential_impact": classification["potential_impact"],
                "confidence_level": reliability["confidence_level"],
                "freshness_status": reliability["freshness_status"],
                "is_outdated": reliability["is_outdated"],
                "is_uncertain_or_unverified": reliability["is_uncertain_or_unverified"],
                "warnings": reliability["warnings"],
            }
        )

    total_articles = len(analyzed_articles)
    sentiment_percentages = {
        k: round((v / total_articles) * 100, 1) if total_articles else 0.0
        for k, v in counts.items()
    }

    avg_score = round(sum(scores) / total_articles, 3) if total_articles else 0.0
    if not analyzed_articles:
        overall_sentiment = "No Recent News"
    elif avg_score >= 0.15:
        overall_sentiment = "Positive"
    elif avg_score <= -0.15:
        overall_sentiment = "Negative"
    else:
        overall_sentiment = "Neutral"

    # Step 6: Detect conflicting reports and overall uncertainty warnings
    conflicting_reports = _detect_conflicting_reports(analyzed_articles)
    uncertainty_warnings: List[str] = []
    if total_articles == 0:
        uncertainty_warnings.append("No recent financial news or announcements were available.")
    if outdated_count > 0:
        uncertainty_warnings.append(f"{outdated_count} article(s) are older than 14 days and may be outdated.")
    if unverified_count > 0:
        uncertainty_warnings.append(
            f"{unverified_count} article(s) lack a verified URL, timestamp, or contain speculative phrasing."
        )
    if conflicting_reports:
        uncertainty_warnings.append(
            f"Detected {len(conflicting_reports)} conflicting sentiment signal(s) across news sources."
        )

    processing_steps.append(
        f"Analyzed {total_articles} article(s): overall='{overall_sentiment}' (avg_score={avg_score}), "
        f"conflicts={len(conflicting_reports)}, outdated={outdated_count}, unverified={unverified_count}."
    )

    sources = [
        {"label": f"Yahoo Finance News ({symbol})", "url": f"https://finance.yahoo.com/quote/{symbol}/news"}
    ]
    for art in analyzed_articles[:6]:
        if art.get("url"):
            sources.append({"label": f"{art['publisher']}: {art['title'][:55]}", "url": art["url"]})

    output_payload = {
        "ticker": symbol,
        "company_name": company_name,
        "article_count": total_articles,
        "duplicates_removed": duplicates_removed,
        "overall_sentiment": overall_sentiment,
        "average_sentiment_score": avg_score,
        "sentiment_distribution": counts,
        "sentiment_percentages": sentiment_percentages,
        "corporate_events_summary": event_counts,
        "official_announcements": official_announcements,
        "conflicting_reports": conflicting_reports,
        "uncertainty_warnings": uncertainty_warnings,
        "articles": analyzed_articles,
        "missing_news_warning": total_articles == 0,
    }

    result = {
        "agent_name": "news_sentiment_agent",
        "input": {"ticker": symbol, "max_articles": max_articles},
        "processing_steps": processing_steps,
        "output": output_payload,
        "sources": sources,
        "timestamp": now,
    }
    _NEWS_CACHE[cache_key] = (time.time(), result)
    return result
