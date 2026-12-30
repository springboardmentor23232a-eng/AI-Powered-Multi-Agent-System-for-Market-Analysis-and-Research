"""Headline sentiment (lexicon by default, FinBERT optional) and event tags."""
import re
from functools import lru_cache

from ..config import settings

POSITIVE = set("beat beats surge surges gain gains jump jumps rise rises rally record upgrade upgrades profit growth wins win "
               "strong outperform raises raised expands approval dividend buyback soars".split())
NEGATIVE = set("miss misses fall falls drop drops plunge plunges slump decline declines loss losses downgrade downgrades probe "
               "fraud lawsuit penalty fine weak cuts cut recall resigns layoffs ban slides crash".split())
EVENTS = {
    "earnings": r"\b(results|earnings|quarter|q[1-4]|profit|revenue|guidance)\b",
    "acquisition": r"\b(acquir\w*|merger|takeover|buys?|stake)\b",
    "regulatory": r"\b(sebi|sec|rbi|regulat\w*|probe|penalty|court|lawsuit|antitrust|ban|approval)\b",
    "corporate_action": r"\b(dividend|buyback|split|bonus|appoint\w*|resign\w*)\b",
}
UNCERTAIN = r"\b(may|might|reportedly|rumou?rs?|sources say|could|unconfirmed|speculat\w*)\b"


def lexicon(text: str) -> str:
    words = re.findall(r"[a-z]+", text.lower())
    score = sum(w in POSITIVE for w in words) - sum(w in NEGATIVE for w in words)
    return "positive" if score > 0 else "negative" if score < 0 else "neutral"


@lru_cache(maxsize=1)
def _finbert():
    from transformers import pipeline
    return pipeline("text-classification", model="ProsusAI/finbert")


def classify(texts: list[str]) -> tuple[list[str], str]:
    if settings.sentiment_model == "finbert" and texts:
        try:
            return [r["label"].lower() for r in _finbert()(texts, truncation=True)], "FinBERT (ProsusAI/finbert)"
        except Exception:
            pass
    return [lexicon(t) for t in texts], "keyword lexicon"


def events(text: str) -> list[str]:
    return [k for k, p in EVENTS.items() if re.search(p, text.lower())]


def is_uncertain(text: str) -> bool:
    return bool(re.search(UNCERTAIN, text.lower()))
