import hashlib
import re
import unicodedata
from collections import Counter, defaultdict
from datetime import datetime
from difflib import SequenceMatcher
from functools import lru_cache
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import joblib

LABELS = ("positive", "negative", "neutral")
EVENTS = {
    "Earnings": (r"earnings|quarterly results|financial results|profit|eps|revenue guidance",
                 "Results and guidance can change expectations for future cash flow and profitability."),
    "Acquisitions": (r"acqui\w*|merger|takeover|buyout|demerger",
                     "A deal can change the company's earnings mix, debt and integration costs."),
    "Regulatory": (r"regulat\w*|antitrust|lawsuit|sebi|investigation|court|tariffs?",
                   "A ruling or investigation could affect costs, operating restrictions or timing."),
    "Capital returns": (r"dividends?|buybacks?|repurchases?",
                        "Capital returns affect cash available for reinvestment and shares outstanding."),
    "Operations": (r"partnership|launch\w*|contract|expansion|layoffs?",
                   "Operating changes may affect sales, costs or the company's competitive position."),
    "Leadership": (r"resigns?|appoint\w*|chief executive|ceo|leadership",
                   "Leadership changes can affect strategy and execution."),
    "Other": (r"", "Check the original source for any effect on operations, finances or strategy."),
}
UNCERTAIN = re.compile(r"\b(rumou?rs?|unconfirmed|reportedly|could|may|might|allegedly|considering|talks|sources say|pending|subject to|expected)\b", re.I)
OPPOSING = [
    (r"approv(?:es|ed|al)|clear(?:s|ed)", r"reject(?:s|ed|ion)|block(?:s|ed)|den(?:ies|ied|ial)"),
    (r"complet(?:es|ed|ion)|clos(?:es|ed)", r"cancel(?:s|led|ed)|abandons?|terminat(?:es|ed|ion)"),
    (r"beat(?:s|en)?|exceed(?:s|ed)", r"miss(?:es|ed)|falls? short"),
]


@lru_cache(maxsize=1)
def load_model():
    return joblib.load(Path(__file__).with_name("sentiment.joblib"))


def normalized(text):
    return " ".join(re.findall(r"\w+", unicodedata.normalize("NFKC", text).casefold()))


def article_id(item):
    url = urlsplit(item["url"])
    query = urlencode(sorted((key, value) for key, value in parse_qsl(url.query)
                             if not key.startswith("utm_") and key not in {"guccounter", "ncid"}))
    canonical = urlunsplit(("https", url.netloc.lower(), url.path.rstrip("/"), query, ""))
    return hashlib.sha256(canonical.encode()).hexdigest()


def duplicate(left, right):
    if left["id"] == right["id"]:
        return True
    first, second = normalized(left["title"]), normalized(right["title"])
    # Keep near-identical opposing headlines so the conflict detector can compare them.
    return first == second or (
        len(first) > 45 and set(first.split()) == set(second.split())
        and SequenceMatcher(None, first, second).ratio() > 0.90
    )


def potential_conflict(left, right):
    if left["source"] == right["source"] or left["event"] == "Other" or left["event"] != right["event"]:
        return False
    if not left["published_at"] or not right["published_at"]:
        return False
    days = abs((datetime.fromisoformat(left["published_at"]) - datetime.fromisoformat(right["published_at"])).total_seconds()) / 86400
    first, second = (set(normalized(item["title"]).split()) for item in (left, right))
    if days > 4 or len(first & second) < 3 or len(first & second) / len(first | second) < 0.35:
        return False
    for positive, negative in OPPOSING:
        a = r"\b(?:" + positive + r")\b"
        b = r"\b(?:" + negative + r")\b"
        if any(re.search(a, x["title"], re.I) and re.search(b, y["title"], re.I)
               for x, y in [(left, right), (right, left)]):
            return True
    return False


def analyze(raw_items):
    unique = []
    for raw in raw_items:
        item = {**raw, "id": article_id(raw)}
        if any(prior["official"] == item["official"] and duplicate(prior, item) for prior in unique):
            continue
        unique.append(item)
    if not unique:
        return []
    predictions = load_model().predict([item["title"] for item in unique])
    for item, sentiment in zip(unique, predictions):
        excerpt = item["excerpt"]
        content = f'{item["title"]} {excerpt}'
        summary = re.split(r"(?<=[.!?])\s+(?=[A-Z])", excerpt, maxsplit=2)[:2]
        item["summary"] = (" ".join(summary) or item["title"])[:500]
        item["event"], item["investor_relevance"] = next(
            (name, explanation) for name, (pattern, explanation) in EVENTS.items()
            if not pattern or re.search(r"\b(?:" + pattern + r")\b", content, re.I)
        )
        item["sentiment"] = str(sentiment)
        item["uncertainty"] = []
        if not item["official"]:
            item["uncertainty"].append("Media report. Claims have not been independently verified.")
        if UNCERTAIN.search(content):
            item["uncertainty"].append("The feed text contains provisional or uncertain wording.")
        if not item["published_at"]:
            item["uncertainty"].append("The feed did not provide a usable publication date.")
        item["conflicts"] = []
    for index, left in enumerate(unique):
        for right in unique[index + 1:]:
            if potential_conflict(left, right):
                for item, other in [(left, right), (right, left)]:
                    item["conflicts"].append({
                        "title": other["title"], "source": other["source"], "url": other["url"],
                    })
    return unique


def summarize(items):
    counts = Counter(item["sentiment"] for item in items)
    distribution = [
        {"sentiment": label, "count": counts[label],
         "percentage": round(100 * counts[label] / len(items), 1) if items else 0}
        for label in LABELS
    ]
    daily = defaultdict(Counter)
    for item in items:
        if item["published_at"]:
            daily[item["published_at"][:10]][item["sentiment"]] += 1
    events = Counter(item["event"] for item in items)
    highest = max(counts.values(), default=0)
    leaders = [label for label in LABELS if counts[label] == highest]
    return {
        "overall_sentiment": (leaders[0] if len(leaders) == 1 else "mixed") if items else None,
        "distribution": distribution,
        "sentiment_over_time": [
            {"date": date, **{label: daily[date][label] for label in LABELS}} for date in sorted(daily)
        ],
        "event_distribution": [{"event": event, "count": count} for event, count in events.most_common()],
    }
