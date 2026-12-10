"""Finance-aware sentiment scoring for news headlines and summaries.

General sentiment tools read "loss narrowed" or "costs fell" as negative because
they see the words "loss" and "fell". In finance those are good news. This
scorer looks at what moved and in which direction:

  * a GOOD thing going UP (profit rose, sales grew)         -> positive
  * a BAD thing going UP   (losses widened, costs rose)     -> negative
  * a GOOD thing going DOWN (revenue fell, margin declined) -> negative
  * a BAD thing going DOWN  (loss narrowed, debt reduced)   -> positive

On top of that it uses a small list of words that are positive or negative
on their own in financial news (beat, upgrade, record / miss, downgrade,
lawsuit, fraud) and turns a word around after a negation ("did not rise").

The result is a score between -1 and +1, a label, and the exact words that
decided it, so every label can be explained. Accuracy is measured on the
Financial PhraseBank dataset (see tests and docs/test-reports/module-05).
"""

import re
from dataclasses import dataclass, field

# Things that are good for a company when they go up ...
GOOD_THINGS = {
    "profit", "profits", "profitability", "earnings", "income", "revenue", "revenues", "sales",
    "turnover", "ebit", "ebitda", "eps", "margin", "margins", "order", "orders", "backlog", "demand",
    "dividend", "dividends", "growth", "output", "production", "volume", "volumes", "market share",
    "cash flow", "share price", "shares", "stock", "price target", "rating", "guidance", "outlook",
    "deliveries", "subscribers", "customers", "users", "bookings", "result", "results", "value",
    "index", "price", "prices", "capacity", "workforce", "net sales", "operating profit", "ownership",
    "presence", "offering", "clients", "contracts", "market",
}
# ... and things that are bad for it when they go up.
BAD_THINGS = {
    "loss", "losses", "costs", "cost", "expenses", "debt", "debts", "deficit", "layoffs", "job cuts",
    "unemployment", "writedown", "write-down", "impairment", "provisions", "npa", "npas", "bad loans",
    "liabilities", "inventory", "inventories", "churn", "delays", "risk", "risks", "pressure",
}

UP_WORDS = {
    "doubles", "increasing", "strengthen", "strengthens", "higher-than-expected",
    "rose", "rise", "rises", "rising", "risen", "increase", "increased", "increases", "increasing",
    "grew", "grow", "grows", "growing", "grown", "up", "higher", "jumped", "jump", "jumps", "surged",
    "surge", "surges", "soared", "soar", "climbed", "climb", "gained", "gain", "gains", "improved",
    "improve", "improves", "doubled", "tripled", "boosted", "boost", "expanded", "expand", "widened",
    "widen", "rebounded", "rebound", "record", "strengthened", "accelerated", "raised", "raise",
    "advanced", "added", "exceeded", "topped",
}
DOWN_WORDS = {
    "fell", "fall", "falls", "falling", "fallen", "decrease", "decreased", "decreases", "decreasing",
    "declined", "decline", "declines", "declining", "dropped", "drop", "drops", "down", "lower",
    "lowered", "slumped", "slump", "plunged", "plunge", "tumbled", "tumble", "sank", "sink", "slid",
    "slide", "shrank", "shrink", "contracted", "narrowed", "narrow", "cut", "cuts", "reduced",
    "reduce", "reduces", "weakened", "weaker", "slowed", "slower", "eased", "halved", "dipped", "dip",
    "lost", "shed", "trimmed", "squeezed",
}

# Words that carry a direction-free meaning of their own in financial news.
POSITIVE_WORDS = {
    "beat": 1.0, "beats": 1.0, "outperform": 1.0, "outperformed": 1.0, "upgrade": 1.0, "upgraded": 1.0,
    "upgrades": 1.0, "bullish": 1.0, "strong": 0.7, "stronger": 0.7, "robust": 0.7,
    "solid": 0.5, "best": 0.6, "positive": 0.6, "profitable": 0.7, "success": 0.7, "successful": 0.7,
    "win": 0.7, "wins": 0.7, "won": 0.7, "award": 0.6, "awarded": 0.6, "approval": 0.6, "approved": 0.6,
    "breakthrough": 0.8, "milestone": 0.5, "partnership": 0.4, "agreement": 0.3, "contract": 0.4,
    "expansion": 0.5, "acquire": 0.2, "launch": 0.3, "launched": 0.3, "recovery": 0.5, "upbeat": 0.8,
    "optimistic": 0.7, "momentum": 0.4, "rally": 0.8, "rallied": 0.8, "boom": 0.6, "upside": 0.5,
    "efficient": 0.4, "efficiency": 0.4, "improvement": 0.7, "favorable": 0.6, "favourable": 0.6,
    "exceeds": 0.8, "tops": 0.6, "growth": 0.4, "largest": 0.4, "leading": 0.4, "strengthen": 0.5,
    "strengthens": 0.5, "strengthened": 0.5, "signed": 0.3, "higher-than-expected": 0.9,
    "better-than-expected": 0.9, "record-high": 0.8, "profit": 0.3, "doubles": 0.6, "double": 0.4,
}
NEGATIVE_WORDS = {
    "miss": 1.0, "missed": 1.0, "misses": 1.0, "downgrade": 1.0, "downgraded": 1.0, "downgrades": 1.0,
    "bearish": 1.0, "weak": 0.7, "poor": 0.8, "worst": 0.8, "negative": 0.6, "loss-making": 0.8,
    "lawsuit": 0.8, "sued": 0.8, "probe": 0.7, "investigation": 0.6, "fraud": 1.0, "scandal": 1.0,
    "penalty": 0.8, "fine": 0.4, "fined": 0.8, "ban": 0.7, "banned": 0.8, "recall": 0.7, "bankruptcy": 1.0,
    "bankrupt": 1.0, "default": 0.8, "defaulted": 0.9, "layoff": 0.8, "resign": 0.5, "resigns": 0.5,
    "resigned": 0.5, "warning": 0.7, "warns": 0.7, "warned": 0.7, "concern": 0.5, "concerns": 0.5,
    "crisis": 0.9, "slowdown": 0.7, "disappointing": 0.9, "disappointed": 0.8, "uncertainty": 0.4,
    "volatile": 0.3, "dispute": 0.6, "strike": 0.5, "shutdown": 0.7, "closure": 0.6, "terminated": 0.6,
    "delay": 0.5, "delayed": 0.6, "breach": 0.8, "hack": 0.8, "outage": 0.6, "plunge": 0.8,
    "slump": 0.8, "worse": 0.7, "difficult": 0.5, "challenging": 0.4, "headwinds": 0.6, "deteriorated": 0.8,
    "insolvency": 1.0, "redundancies": 0.7, "dismissed": 0.4, "underperform": 0.9, "loss": 0.6,
    "losses": 0.6, "fell": 0.3, "decline": 0.3, "declined": 0.3, "dropped": 0.3,
}
NEGATIONS = {"not", "no", "never", "without", "n't", "neither", "nor", "failed", "fails", "unable"}

LONE_DIRECTION_WEIGHT = 0.25  # "shares rose" without a known subject
WINDOW = 5  # words between a thing and its direction word
NEUTRAL_BAND = 0.25  # scores closer to 0 than this are neutral (tuned on the dev set)

TOKEN = re.compile(r"[a-z][a-z\-']*|\d+(?:[.,]\d+)?%?")


@dataclass
class SentimentResult:
    score: float  # -1 (very negative) .. +1 (very positive)
    label: str  # positive | negative | neutral
    reasons: list[str] = field(default_factory=list)  # e.g. ["profit rose (+)", "downgrade (-)"]


def _tokens(text: str) -> list[str]:
    text = text.lower().replace("’", "'")
    return TOKEN.findall(text)


def _match_things(tokens: list[str], i: int, things: set[str]) -> str | None:
    """Return the thing starting at position i (one or two words), or None."""
    two = " ".join(tokens[i : i + 2])
    if two in things:
        return two
    return tokens[i] if tokens[i] in things else None


def _negated(tokens: list[str], i: int) -> bool:
    return any(t in NEGATIONS for t in tokens[max(0, i - 3) : i])


def score_text(text: str) -> SentimentResult:
    tokens = _tokens(text)
    total = 0.0
    reasons: list[str] = []
    used: set[int] = set()  # direction words already paired with a thing

    # 1. Thing + direction pairs ("operating profit rose", "loss narrowed", "cut costs").
    for i in range(len(tokens)):
        for things, good in ((GOOD_THINGS, True), (BAD_THINGS, False)):
            thing = _match_things(tokens, i, things)
            if not thing:
                continue
            lo, hi = max(0, i - WINDOW), min(len(tokens), i + WINDOW + 1)
            for j in range(lo, hi):
                if j in used or not (tokens[j] in UP_WORDS or tokens[j] in DOWN_WORDS):
                    continue
                up = tokens[j] in UP_WORDS
                sign = 1 if up == good else -1
                if _negated(tokens, j):
                    sign = -sign
                total += 1.0 * sign
                used.add(j)
                reasons.append(f"{thing} {tokens[j]} ({'+' if sign > 0 else '-'})")
                break

    # 2. Words that are positive or negative on their own.
    for i, token in enumerate(tokens):
        if i in used:
            continue
        weight = POSITIVE_WORDS.get(token, 0.0) - NEGATIVE_WORDS.get(token, 0.0)
        if weight == 0:
            continue
        # "loss" was already counted if it was paired with a direction word
        if any(r.startswith(f"{token} ") for r in reasons):
            continue
        if _negated(tokens, i):
            weight = -weight
        total += weight
        reasons.append(f"{token} ({'+' if weight > 0 else '-'})")

    # 3. Direction words that were not paired with anything count a little.
    for i, token in enumerate(tokens):
        if i in used or token in POSITIVE_WORDS or token in NEGATIVE_WORDS:
            continue
        if token in UP_WORDS or token in DOWN_WORDS:
            weight = LONE_DIRECTION_WEIGHT * (1 if token in UP_WORDS else -1)
            if _negated(tokens, i):
                weight = -weight
            total += weight
            reasons.append(f"{token} ({'+' if weight > 0 else '-'})")

    # Squash into -1..+1 so long texts do not get extreme scores.
    score = total / (abs(total) + 1.0)
    label = "positive" if score > NEUTRAL_BAND else "negative" if score < -NEUTRAL_BAND else "neutral"
    return SentimentResult(score=round(score, 3), label=label, reasons=reasons)
