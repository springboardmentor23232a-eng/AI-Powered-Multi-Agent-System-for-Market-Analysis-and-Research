
import math
import yfinance as yf

from datetime import datetime, timezone
from typing import Any, Optional


# --------------------------------------------------
# 1. TICKER NORMALIZATION
# --------------------------------------------------

def normalize_ticker(ticker: str, market: str) -> str:
    """
    Normalize ticker symbols using MarketMind AI
    exchange conventions.
    """

    if not isinstance(ticker, str) or not ticker.strip():
        raise ValueError("Ticker symbol cannot be empty.")

    if not isinstance(market, str) or not market.strip():
        raise ValueError("Stock exchange cannot be empty.")

    ticker = ticker.strip().upper()
    market = market.strip().upper()

    if market in ["NSI", "NSE"]:

        if ticker != "^NSEI" and not ticker.endswith(".NS"):
            ticker += ".NS"

    elif market == "BSE":

        if not ticker.endswith(".BO"):
            ticker += ".BO"

    elif market in ["NMS", "NASDAQ", "NYQ", "NYSE"]:
        pass

    else:
        raise ValueError(
            f"Unsupported stock exchange: {market}."
        )

    return ticker


# --------------------------------------------------
# 2. SAFE NESTED VALUE EXTRACTION
# --------------------------------------------------

def get_nested_value(
    data: dict,
    key: str,
    nested_key: str
):
    """
    Safely extract a nested dictionary value.
    """

    if not isinstance(data, dict):
        return None

    nested_data = data.get(key)

    if not isinstance(nested_data, dict):
        return None

    return nested_data.get(nested_key)


# --------------------------------------------------
# 3. PUBLICATION DATE NORMALIZATION
# --------------------------------------------------

def normalize_publication_date(
    published_timestamp: Any
) -> Optional[str]:
    """
    Normalize publication timestamps into UTC ISO format.

    Supported formats:
    - ISO 8601 strings with timezone.
    - Unix timestamps in seconds.
    - Unix timestamps in milliseconds.
    - Numeric timestamps represented as strings.

    Timezone-naive ISO timestamps are rejected because
    their timezone cannot be reliably determined.
    """

    if published_timestamp is None:
        return None

    try:

        # ------------------------------------------
        # Numeric Unix timestamp
        # ------------------------------------------

        if (
            isinstance(published_timestamp, (int, float))
            and not isinstance(published_timestamp, bool)
        ):

            timestamp = float(published_timestamp)

            if not math.isfinite(timestamp):
                return None

            # Detect milliseconds instead of seconds.
            if abs(timestamp) >= 100_000_000_000:
                timestamp /= 1000

            parsed_date = datetime.fromtimestamp(
                timestamp,
                tz=timezone.utc
            )

            return parsed_date.isoformat()

        # ------------------------------------------
        # String timestamp
        # ------------------------------------------

        if not isinstance(published_timestamp, str):
            return None

        normalized_date = published_timestamp.strip()

        if not normalized_date:
            return None

        # Numeric timestamp stored as a string.
        try:

            numeric_timestamp = float(normalized_date)

            if not math.isfinite(numeric_timestamp):
                return None

            if abs(numeric_timestamp) >= 100_000_000_000:
                numeric_timestamp /= 1000

            parsed_date = datetime.fromtimestamp(
                numeric_timestamp,
                tz=timezone.utc
            )

            return parsed_date.isoformat()

        except ValueError:
            pass

        # ------------------------------------------
        # ISO 8601 timestamp
        # ------------------------------------------

        if normalized_date.endswith("Z"):
            normalized_date = (
                normalized_date[:-1] + "+00:00"
            )

        parsed_date = datetime.fromisoformat(
            normalized_date
        )

        # Do not assume a timezone for naive dates.
        if parsed_date.tzinfo is None:
            return None

        return parsed_date.astimezone(
            timezone.utc
        ).isoformat()

    except (
        ValueError,
        TypeError,
        OverflowError,
        OSError
    ):
        return None


# --------------------------------------------------
# 4. PUBLICATION DATE EXTRACTION
# --------------------------------------------------

def extract_publication_date(
    item: dict,
    content: dict
) -> Optional[str]:
    """
    Extract publication dates from different Yahoo Finance
    response formats.

    Tries newer content metadata first, followed by
    legacy Yahoo Finance timestamp fields.
    """

    possible_timestamps = [

        content.get("pubDate"),

        content.get("providerPublishTime"),

        item.get("providerPublishTime"),

        item.get("pubDate")

    ]

    for timestamp in possible_timestamps:

        normalized_date = normalize_publication_date(
            timestamp
        )

        if normalized_date:
            return normalized_date

    return None


# --------------------------------------------------
# 5. ARTICLE EXTRACTION
# --------------------------------------------------

def extract_news_record(
    item: dict,
    ticker: str,
    news_type: str
) -> Optional[dict]:
    """
    Extract and standardize one Yahoo Finance
    news or press-release record.
    """

    if not isinstance(item, dict):
        return None

    content = item.get("content")

    if not isinstance(content, dict):
        return None

    # ----------------------------------------------
    # Headline
    # ----------------------------------------------

    title = content.get("title")

    if not isinstance(title, str) or not title.strip():
        return None

    title = title.strip()

    # ----------------------------------------------
    # Publisher
    # ----------------------------------------------

    publisher = get_nested_value(
        content,
        "provider",
        "displayName"
    )

    if not isinstance(publisher, str) or not publisher.strip():
        publisher = None
    else:
        publisher = publisher.strip()

    # ----------------------------------------------
    # Publication date
    # ----------------------------------------------

    published_datetime = extract_publication_date(
        item,
        content
    )

    # ----------------------------------------------
    # Article URL
    # ----------------------------------------------

    source_url = get_nested_value(
        content,
        "canonicalUrl",
        "url"
    )

    if not isinstance(source_url, str) or not source_url.strip():

        source_url = get_nested_value(
            content,
            "clickThroughUrl",
            "url"
        )

    if not isinstance(source_url, str) or not source_url.strip():
        source_url = None
    else:
        source_url = source_url.strip()

    # ----------------------------------------------
    # Article summary
    # ----------------------------------------------

    summary = content.get("summary")

    if not isinstance(summary, str) or not summary.strip():
        summary = content.get("description")

    if not isinstance(summary, str) or not summary.strip():
        summary = None
    else:
        summary = summary.strip()

    # ----------------------------------------------
    # Standardized record
    # ----------------------------------------------

    return {

        "ticker": ticker,

        "headline": title,

        "publisher": publisher,

        # Main normalized publication date.
        "published_datetime_utc": published_datetime,

        # Compatibility field for components that
        # expect published_date.
        "published_date": published_datetime,

        "source_url": source_url,

        "summary": summary,

        "news_type": news_type,

        "news_id": item.get("id")

    }


# --------------------------------------------------
# 6. DUPLICATE REMOVAL
# --------------------------------------------------

def deduplicate_news_records(
    news_records: list[dict]
) -> list[dict]:
    """
    Remove duplicate articles.

    Prefer article URL as the primary identifier.
    Fall back to normalized headline when no URL exists.
    """

    unique_records = {}

    for record in news_records:

        headline = (
            record.get("headline") or ""
        ).strip().lower()

        source_url = (
            record.get("source_url") or ""
        ).strip().lower()

        if source_url:
            key = ("url", source_url)

        else:
            key = ("headline", headline)

        if key not in unique_records:
            unique_records[key] = record

    return list(unique_records.values())


# --------------------------------------------------
# 7. PUBLICATION DATE SORTING
# --------------------------------------------------

def sort_news_records(
    news_records: list[dict]
) -> list[dict]:
    """
    Sort articles by publication date, newest first.

    Articles without valid dates appear last.
    """

    return sorted(
        news_records,
        key=lambda record: (
            record.get("published_datetime_utc") is not None,
            record.get("published_datetime_utc") or ""
        ),
        reverse=True
    )


# --------------------------------------------------
# 8. FEED COLLECTION
# --------------------------------------------------

def retrieve_news_feed(
    stock,
    count: int,
    news_type: str
) -> dict:
    """
    Retrieve one Yahoo Finance feed.

    Returns feed status, collected records and
    an error message when retrieval fails.
    """

    try:

        items = stock.get_news(
            count=count,
            tab=news_type
        )

        if items is None:
            items = []

        if not isinstance(items, list):

            raise ValueError(
                "The news provider returned an unexpected response."
            )

        records = []

        for item in items:

            record = extract_news_record(
                item,
                "",
                news_type
            )

            if record:
                records.append(record)

        return {

            "status": "completed",

            "records": records,

            "records_received": len(items),

            "records_extracted": len(records),

            "error": None

        }

    except Exception as error:

        return {

            "status": "failed",

            "records": [],

            "records_received": 0,

            "records_extracted": 0,

            "error": str(error)

        }


# --------------------------------------------------
# 9. COMPLETE FINANCIAL NEWS COLLECTION
# --------------------------------------------------

def collect_financial_news(
    ticker: str,
    market: str,
    count: int = 50
) -> dict:
    """
    Collect financial news and press releases.

    count represents the maximum TOTAL number
    of unique articles returned across both feeds.
    """

    # ----------------------------------------------
    # Validate count
    # ----------------------------------------------

    if (
        not isinstance(count, int)
        or isinstance(count, bool)
        or not 1 <= count <= 100
    ):

        raise ValueError(
            "News count must be between 1 and 100."
        )

    # ----------------------------------------------
    # Normalize ticker
    # ----------------------------------------------

    normalized_ticker = normalize_ticker(
        ticker,
        market
    )

    stock = yf.Ticker(normalized_ticker)

    # ----------------------------------------------
    # Retrieve both feeds independently
    # ----------------------------------------------

    news_result = retrieve_news_feed(
        stock=stock,
        count=count,
        news_type="news"
    )

    press_release_result = retrieve_news_feed(
        stock=stock,
        count=count,
        news_type="press releases"
    )

    # ----------------------------------------------
    # Combine records
    # ----------------------------------------------

    news_records = (
        news_result["records"]
        + press_release_result["records"]
    )

    for record in news_records:
        record["ticker"] = normalized_ticker

    # ----------------------------------------------
    # Determine collection status
    # ----------------------------------------------

    news_succeeded = (
        news_result["status"] == "completed"
    )

    press_releases_succeeded = (
        press_release_result["status"] == "completed"
    )

    if news_succeeded and press_releases_succeeded:

        collection_status = "completed"

    elif news_succeeded or press_releases_succeeded:

        collection_status = "partial"

    else:

        raise ValueError(
            "Unable to retrieve financial news or press releases "
            f"for {normalized_ticker}. "
            f"News error: {news_result['error']}. "
            f"Press release error: "
            f"{press_release_result['error']}."
        )

    # ----------------------------------------------
    # Remove duplicates
    # ----------------------------------------------

    unique_records = deduplicate_news_records(
        news_records
    )

    # ----------------------------------------------
    # Sort newest first
    # ----------------------------------------------

    sorted_records = sort_news_records(
        unique_records
    )

    # ----------------------------------------------
    # Apply total article limit
    # ----------------------------------------------

    final_records = sorted_records[:count]

    # ----------------------------------------------
    # Collection metadata
    # ----------------------------------------------

    return {

        "ticker": normalized_ticker,

        "requested_count": count,

        "total_news": len(final_records),

        "collection_status": collection_status,

        "feed_status": {

            "news": {

                "status": news_result["status"],

                "records_received": (
                    news_result["records_received"]
                ),

                "records_extracted": (
                    news_result["records_extracted"]
                ),

                "error": news_result["error"]

            },

            "press_releases": {

                "status": press_release_result["status"],

                "records_received": (
                    press_release_result["records_received"]
                ),

                "records_extracted": (
                    press_release_result["records_extracted"]
                ),

                "error": press_release_result["error"]

            }

        },

        "news": final_records

    }
