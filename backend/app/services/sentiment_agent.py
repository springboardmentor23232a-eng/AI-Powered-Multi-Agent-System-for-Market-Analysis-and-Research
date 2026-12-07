from datetime import datetime, timezone
import time
from typing import Any
import xml.etree.ElementTree as ET
import requests
import yfinance as yf

from app.services.market_data import _resolve_symbol_with_fallback, utc_iso_now

_SENTIMENT_CACHE: dict[str, tuple[float, dict[str, Any]]] = {}
_CACHE_TTL_SEC = 600

POSITIVE_WORDS = {
    "surge", "surges", "surged", "rally", "rallies", "gain", "gains", "beat", "beats",
    "profit", "profits", "growth", "grows", "record", "upgrade", "upgraded", "outperform",
    "buyback", "dividend", "expansion", "partnership", "approval", "approved", "strong",
    "bullish", "rise", "rises", "rose", "jump", "jumps", "jumped", "boost", "boosts",
    "award", "wins", "won", "launch", "launches", "acquisition", "acquires", "positive",
    "soar", "soars", "high", "higher", "top", "tops", "exceed", "exceeds",
}

NEGATIVE_WORDS = {
    "drop", "drops", "dropped", "fall", "falls", "fell", "decline", "declines", "declined",
    "miss", "misses", "missed", "loss", "losses", "downgrade", "downgraded", "underperform",
    "lawsuit", "probe", "investigation", "fraud", "fine", "penalty", "debt", "layoff",
    "layoffs", "weak", "weaker", "warning", "warn", "warns", "delay", "delayed", "slump",
    "slumps", "bearish", "cut", "cuts", "plunge", "plunges", "crash", "risk", "concern",
    "negative", "recall", "suspend", "suspended", "halt", "halted", "deficit",
}

UNCERTAIN_PHRASES = (
    "reportedly", "sources say", "people familiar", "rumor", "rumour", "unconfirmed",
    "speculation", "uncertain", "may ", "might ", "could ", "considering", "exploring",
    "in talks", "possible ", "potential ", "likely to", "expected to", "alleged", "allegedly",
)


def _score_sentiment(text: str) -> tuple[str, float]:
    words = [w.strip(".,!?:;\"'()[]{}").lower() for w in (text or "").split()]
    pos_hits = sum(1 for w in words if w in POSITIVE_WORDS)
    neg_hits = sum(1 for w in words if w in NEGATIVE_WORDS)
    total = pos_hits + neg_hits
    if total == 0:
        return "Neutral", 0.0
    score = round((pos_hits - neg_hits) / total, 2)
    if score > 0.1:
        return "Positive", score
    if score < -0.1:
        return "Negative", score
    return "Neutral", score


def _classify_announcement(title: str) -> tuple[str | None, str]:
    lower = (title or "").lower()
    if any(k in lower for k in ("earnings", "q1", "q2", "q3", "q4", "results", "profit", "revenue", "guidance", "eps")):
        return (
            "Earnings Announcement",
            "Impacts investor expectations around revenue trajectory, margins, and forward earnings guidance.",
        )
    if any(k in lower for k in ("merger", "acquisition", "acquires", "acquire", "buyout", "takeover", "stake", "joint venture")):
        return (
            "Acquisition / M&A",
            "May alter market share, revenue synergies, capital allocation, or near-term balance-sheet leverage.",
        )
    if any(k in lower for k in ("sebi", "sec", "regulatory", "regulation", "approval", "court", "compliance", "filing", "fine", "penalty", "probe", "antitrust", "rbi", "fda")):
        return (
            "Regulatory Development",
            "Could affect legal compliance, operating licenses, fines, or institutional investor risk appetite.",
        )
    if any(k in lower for k in ("dividend", "buyback", "split", "bonus")):
        return (
            "Shareholder Return / Capital Action",
            "Signals management's capital return policy and cash flow confidence to shareholders.",
        )
    if any(k in lower for k in ("board", "agm", "egm", "ceo", "cfo", "appoints", "resigns")):
        return (
            "Governance & Leadership",
            "Leadership or board changes can influence strategic direction and investor confidence.",
        )
    if any(k in lower for k in ("contract", "order", "launch", "expands", "expansion", "partnership")):
        return (
            "Business & Operations Update",
            "Reflects commercial execution, pipeline visibility, and future revenue potential.",
        )
    return None, ""


def _format_ts(ts: Any) -> str:
    if not ts:
        return "Recent"
    try:
        if isinstance(ts, (int, float)):
            return datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
        return str(ts)[:19].replace("T", " ")
    except Exception:
        return str(ts)


def _fetch_yahoo_search_news(query_sym: str) -> list[dict[str, Any]]:
    url = "https://query1.finance.yahoo.com/v1/finance/search"
    try:
        resp = requests.get(
            url,
            params={"q": query_sym, "quotesCount": 0, "newsCount": 14},
            headers={"User-Agent": "Mozilla/5.0"},
            timeout=8,
        )
        if resp.status_code != 200:
            return []
        data = resp.json()
        items = []
        for n in data.get("news") or []:
            title = (n.get("title") or "").strip()
            if not title:
                continue
            items.append({
                "title": title,
                "publisher": n.get("publisher") or "Yahoo Finance",
                "published_at": _format_ts(n.get("providerPublishTime")),
                "link": n.get("link") or f"https://finance.yahoo.com/quote/{query_sym}",
            })
        return items
    except Exception:
        return []


def _fetch_google_news_rss(company_name: str, yf_symbol: str) -> list[dict[str, Any]]:
    q = f"{company_name} stock news" if company_name else f"{yf_symbol} stock"
    url = "https://news.google.com/rss/search"
    try:
        resp = requests.get(
            url,
            params={"q": q, "hl": "en-IN", "gl": "IN", "ceid": "IN:en"},
            headers={"User-Agent": "Mozilla/5.0"},
            timeout=8,
        )
        if resp.status_code != 200:
            return []
        root = ET.fromstring(resp.text)
        items = []
        for item in root.findall("./channel/item")[:12]:
            title = (item.findtext("title") or "").strip()
            link = (item.findtext("link") or "").strip()
            pub_date = (item.findtext("pubDate") or "Recent").strip()
            source_el = item.find("source")
            publisher = (source_el.text.strip() if source_el is not None and source_el.text else "Google News")
            if title:
                items.append({
                    "title": title,
                    "publisher": publisher,
                    "published_at": pub_date[:25],
                    "link": link or f"https://finance.yahoo.com/quote/{yf_symbol}",
                })
        return items
    except Exception:
        return []


def run_sentiment_analysis(ticker: str, market: str = "NSE") -> dict[str, Any]:
    """News and Sentiment Analysis Agent: Permitted financial news, official announcements, corporate events, sentiment classification, and conflicting/uncertain report detection."""
    clean_ticker = ticker.strip().upper()
    mkt = (market or "NSE").upper()
    cache_key = f"{clean_ticker}:{mkt}"

    now = time.time()
    if cache_key in _SENTIMENT_CACHE:
        ts, cached = _SENTIMENT_CACHE[cache_key]
        if now - ts < _CACHE_TTL_SEC:
            return cached

    try:
        yf_symbol, _, meta = _resolve_symbol_with_fallback(clean_ticker, mkt, "5d")
    except Exception:
        yf_symbol = f"{clean_ticker}.NS" if mkt == "NSE" else f"{clean_ticker}.BO" if mkt == "BSE" else clean_ticker
        meta = {}

    company_name = meta.get("longName") or meta.get("shortName") or yf_symbol

    # 1. Retrieve recent financial news from permitted sources
    raw_news: list[dict[str, Any]] = []
    seen_titles: set[str] = set()
    permitted_sources: list[str] = []

    try:
        t_obj = yf.Ticker(yf_symbol)
        yf_news = getattr(t_obj, "news", None) or []
        for n in yf_news[:14]:
            content = n.get("content") if isinstance(n.get("content"), dict) else n
            title = (content.get("title") or n.get("title") or "").strip()
            if not title or title.lower() in seen_titles:
                continue
            seen_titles.add(title.lower())
            provider = content.get("provider") if isinstance(content.get("provider"), dict) else {}
            pub = provider.get("displayName") or n.get("publisher") or "Yahoo Finance"
            canon = content.get("canonicalUrl") if isinstance(content.get("canonicalUrl"), dict) else {}
            link = canon.get("url") or n.get("link") or f"https://finance.yahoo.com/quote/{yf_symbol}"
            pub_time = content.get("pubDate") or n.get("providerPublishTime")
            raw_news.append({
                "title": title,
                "publisher": pub,
                "published_at": _format_ts(pub_time),
                "link": link,
            })
        if raw_news:
            permitted_sources.append("Yahoo Finance News API")
    except Exception:
        t_obj = None

    if len(raw_news) < 6:
        for item in _fetch_yahoo_search_news(yf_symbol):
            if item["title"].lower() not in seen_titles:
                seen_titles.add(item["title"].lower())
                raw_news.append(item)
        if raw_news and "Yahoo Finance Search Feed" not in permitted_sources:
            permitted_sources.append("Yahoo Finance Search Feed")

    if len(raw_news) < 5:
        for item in _fetch_google_news_rss(company_name, yf_symbol):
            if item["title"].lower() not in seen_titles:
                seen_titles.add(item["title"].lower())
                raw_news.append(item)
        if raw_news and "Google News Financial RSS" not in permitted_sources:
            permitted_sources.append("Google News Financial RSS")

    # Classify sentiment (Positive, Negative, Neutral) + flag uncertain wording
    scored_news: list[dict[str, Any]] = []
    pos_items: list[dict[str, Any]] = []
    neg_items: list[dict[str, Any]] = []
    neu_count = 0
    score_sum = 0.0
    uncertain_reports: list[dict[str, Any]] = []

    for item in raw_news[:14]:
        label, score = _score_sentiment(item["title"])
        lower_t = item["title"].lower()
        matched_uncertain = [p.strip() for p in UNCERTAIN_PHRASES if p in lower_t]
        is_uncertain = len(matched_uncertain) > 0

        enriched = {
            **item,
            "sentiment": label,
            "sentiment_score": score,
            "is_uncertain": is_uncertain,
            "uncertainty_cues": matched_uncertain,
        }
        if label == "Positive":
            pos_items.append(enriched)
        elif label == "Negative":
            neg_items.append(enriched)
        else:
            neu_count += 1
        score_sum += score
        scored_news.append(enriched)

        if is_uncertain:
            uncertain_reports.append({
                "title": item["title"],
                "source": item["publisher"],
                "date": item["published_at"],
                "link": item["link"],
                "reason": f"Contains speculative or unconfirmed phrasing ({', '.join(matched_uncertain[:3])}).",
            })

    pos_count = len(pos_items)
    neg_count = len(neg_items)
    total_news = len(scored_news)
    avg_score = round(score_sum / total_news, 2) if total_news > 0 else 0.0
    if avg_score >= 0.15 or pos_count > neg_count + 1:
        overall_sentiment = "Positive"
    elif avg_score <= -0.15 or neg_count > pos_count + 1:
        overall_sentiment = "Negative"
    else:
        overall_sentiment = "Neutral / Mixed"

    # 2. Analyze official company announcements & categorize Earnings, Acquisitions, Regulatory
    announcements: list[dict[str, Any]] = []
    earnings_list: list[dict[str, Any]] = []
    acquisitions_list: list[dict[str, Any]] = []
    regulatory_list: list[dict[str, Any]] = []

    for item in scored_news:
        ann_type, relevance = _classify_announcement(item["title"])
        if ann_type:
            ann_obj = {
                "type": ann_type,
                "title": item["title"],
                "source": item["publisher"],
                "date": item["published_at"],
                "impact": item["sentiment"],
                "investor_relevance": relevance,
                "link": item["link"],
            }
            announcements.append(ann_obj)
            if ann_type == "Earnings Announcement":
                earnings_list.append(ann_obj)
            elif ann_type == "Acquisition / M&A":
                acquisitions_list.append(ann_obj)
            elif ann_type == "Regulatory Development":
                regulatory_list.append(ann_obj)

    # 3. Important Corporate Events Summary
    corporate_events: list[dict[str, str]] = []
    quote_news_url = f"https://finance.yahoo.com/quote/{yf_symbol}/news"
    try:
        if t_obj is None:
            t_obj = yf.Ticker(yf_symbol)
        divs = getattr(t_obj, "dividends", None)
        if divs is not None and not divs.empty:
            last_div_date = str(divs.index[-1])[:10]
            last_div_val = round(float(divs.iloc[-1]), 2)
            corporate_events.append({
                "event_type": "Dividend Distribution",
                "date": last_div_date,
                "details": f"Latest recorded dividend of {last_div_val} per share.",
                "investor_relevance": "Indicates direct cash return to shareholders and balance-sheet liquidity.",
                "source": "Yahoo Finance Corporate Actions",
                "link": f"https://finance.yahoo.com/quote/{yf_symbol}",
            })
        splits = getattr(t_obj, "splits", None)
        if splits is not None and not splits.empty:
            last_split_date = str(splits.index[-1])[:10]
            last_split_val = float(splits.iloc[-1])
            corporate_events.append({
                "event_type": "Stock Split",
                "date": last_split_date,
                "details": f"Recorded stock split ratio: {last_split_val}:1.",
                "investor_relevance": "Improves share affordability and trading liquidity without changing market capitalization.",
                "source": "Yahoo Finance Corporate Actions",
                "link": f"https://finance.yahoo.com/quote/{yf_symbol}",
            })
        cal = getattr(t_obj, "calendar", None)
        if isinstance(cal, dict) and cal.get("Earnings Date"):
            ed = cal["Earnings Date"]
            ed_str = str(ed[0])[:10] if isinstance(ed, list) and ed else str(ed)[:10]
            corporate_events.append({
                "event_type": "Scheduled Earnings Release",
                "date": ed_str,
                "details": "Upcoming or most recent earnings announcement window.",
                "investor_relevance": "Key catalyst for quarterly revenue, margin, and guidance updates.",
                "source": "Yahoo Finance Earnings Calendar",
                "link": f"https://finance.yahoo.com/quote/{yf_symbol}",
            })
    except Exception:
        pass

    for ann in announcements[:6]:
        corporate_events.append({
            "event_type": ann["type"],
            "date": ann["date"],
            "details": ann["title"],
            "investor_relevance": ann["investor_relevance"],
            "source": ann["source"],
            "link": ann["link"],
        })

    if not corporate_events:
        corporate_events.append({
            "event_type": "Corporate Event Check",
            "date": "Recent",
            "details": f"No major corporate actions (splits/dividends) or filing alerts flagged for {yf_symbol} in this snapshot.",
            "investor_relevance": "Stable corporate calendar with no immediate event-driven catalysts detected.",
            "source": "Yahoo Finance",
            "link": quote_news_url,
        })

    # 4. Identify conflicting reports & uncertain information
    conflicting_summary = (
        f"Conflicting sentiment detected across recent coverage: {pos_count} Positive vs. {neg_count} Negative articles."
        if (pos_count > 0 and neg_count > 0)
        else "No direct Positive-vs-Negative headline conflict detected in this snapshot."
    )
    conflicting_pairs = []
    if pos_items and neg_items:
        conflicting_pairs.append({
            "positive_headline": pos_items[0]["title"],
            "positive_source": f"{pos_items[0]['publisher']} ({pos_items[0]['published_at']})",
            "positive_link": pos_items[0]["link"],
            "negative_headline": neg_items[0]["title"],
            "negative_source": f"{neg_items[0]['publisher']} ({neg_items[0]['published_at']})",
            "negative_link": neg_items[0]["link"],
        })

    summary_text = (
        f"News and Sentiment Analysis for {company_name} ({yf_symbol}) reviewed {total_news} recent articles "
        f"from {', '.join(permitted_sources) if permitted_sources else 'permitted financial feeds'}. "
        f"Overall sentiment is {overall_sentiment} (Positive: {pos_count}, Neutral: {neu_count}, Negative: {neg_count}; "
        f"average score: {avg_score:+.2f}). Identified {len(earnings_list)} earnings announcement(s), "
        f"{len(acquisitions_list)} acquisition/M&A update(s), {len(regulatory_list)} regulatory development(s), "
        f"and {len(uncertain_reports)} report(s) with uncertain/speculative phrasing."
    )

    result = {
        "agent": "News and Sentiment Analysis Agent",
        "ticker": clean_ticker,
        "yf_symbol": yf_symbol,
        "company_name": company_name,
        "overall_sentiment": overall_sentiment,
        "sentiment_metrics": {
            "total_articles": total_news,
            "positive_count": pos_count,
            "neutral_count": neu_count,
            "negative_count": neg_count,
            "average_score": avg_score,
        },
        "key_developments": {
            "earnings_announcements": earnings_list,
            "acquisitions": acquisitions_list,
            "regulatory_developments": regulatory_list,
        },
        "recent_news": scored_news,
        "official_announcements": announcements,
        "corporate_events": corporate_events,
        "conflicting_and_uncertain": {
            "has_conflict": pos_count > 0 and neg_count > 0,
            "conflict_summary": conflicting_summary,
            "conflicting_pairs": conflicting_pairs,
            "uncertain_reports": uncertain_reports,
        },
        "permitted_sources": permitted_sources or ["Yahoo Finance News"],
        "summary_text": summary_text,
        "data_source": ", ".join(permitted_sources) if permitted_sources else "Yahoo Finance & Google News RSS",
        "source_url": quote_news_url,
        "retrieved_at": utc_iso_now(),
    }
    _SENTIMENT_CACHE[cache_key] = (time.time(), result)
    return result