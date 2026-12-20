"""Rule-based financial news sentiment + event detection (Milestone 2).

Deterministic and explainable (no API key, no randomness), so results are reproducible and testable. It is a transparent
baseline: a keyword lexicon with simple negation handling. It can be replaced by an LLM classifier later behind the same
function signature. It reads the HEADLINE (and summary when present) only - it cannot judge nuance or sarcasm.
"""
import re

POSITIVE = {
    "beat", "beats", "surge", "surges", "soar", "soars", "jump", "jumps", "rally", "rallies", "gain", "gains", "growth", "grows",
    "record", "profit", "profits", "profitable", "upgrade", "upgrades", "upgraded", "outperform", "strong", "stronger", "robust",
    "raises", "raised", "boost", "boosts", "expands", "expansion", "wins", "win", "approval", "approved", "dividend", "buyback",
    "optimistic", "recovery", "rebound", "milestone", "partnership", "breakthrough", "tops", "exceeds", "exceeded", "higher",
}
NEGATIVE = {
    "miss", "misses", "missed", "plunge", "plunges", "slump", "slumps", "fall", "falls", "drop", "drops", "decline", "declines",
    "loss", "losses", "cut", "cuts", "downgrade", "downgrades", "downgraded", "underperform", "weak", "weaker", "lawsuit", "sue",
    "sued", "probe", "investigation", "fine", "fined", "penalty", "recall", "layoffs", "layoff", "fraud", "bankruptcy", "default",
    "warning", "warns", "warn", "concern", "concerns", "risk", "risks", "slowdown", "lower", "halt", "halts", "scandal", "ban",
}
NEGATORS = {"not", "no", "never", "without", "fails", "failed", "fail", "unable", "lacks"}
UNCERTAIN = {"may", "might", "could", "reportedly", "rumor", "rumour", "rumors", "unconfirmed", "speculation", "allegedly",
             "sources", "expected", "plans", "considering", "talks"}

EVENT_PATTERNS = {
    "earnings": r"\b(earnings|quarterly|q[1-4]|results|revenue|eps|profit|guidance|outlook)\b",
    "acquisition": r"\b(acqui\w+|merger|merges|takeover|buyout|m&a|stake|divest\w*|spin-?off)\b",
    "regulatory": r"\b(sec|sebi|rbi|fda|ftc|doj|regulator\w*|antitrust|probe|investigation|lawsuit|fine[sd]?|approval|approved|compliance|tariff)\b",
    "dividend": r"\b(dividend|buyback|repurchase)\b",
    "leadership": r"\b(ceo|cfo|chairman|resigns?|appoints?|steps down|succession)\b",
    "product": r"\b(launch\w*|unveil\w*|new product|partnership|contract|deal)\b",
    "workforce": r"\b(layoffs?|job cuts|hiring freeze|restructuring)\b",
}
# Why an event type may matter to an investor (fixed wording - an interpretation, not a forecast of what the price will do).
WHY_IT_MATTERS = {
    "earnings": "Results show whether revenue and profit are growing, and a gap against what investors expected often moves the share price.",
    "acquisition": "A deal can change the company's size, debt and strategy, and brings both growth potential and integration risk.",
    "regulatory": "Regulatory action can bring fines, restrictions or approvals that change what the company may do and what it costs.",
    "dividend": "Dividends and buybacks return cash to shareholders and show how management views the company's cash flow.",
    "leadership": "A change of senior leadership can shift strategy and affect investor confidence.",
    "product": "New products, partnerships or contracts can open new revenue, but their size is often not yet known.",
    "workforce": "Job cuts or restructuring can lower costs later, but usually cost money now and can signal weaker demand.",
    "agreement": "A material agreement can add or remove revenue, partners or obligations.",
    "management": "Changes among directors and officers can affect strategy and investor confidence.",
    "debt": "New borrowing creates obligations that must be repaid and can affect financial stability.",
    "restructuring": "Restructuring can cut future costs but usually lowers near-term profit.",
    "financing": "Share or debt offerings can dilute existing owners or raise funds the company needs.",
    "ownership": "Large ownership filings show who is buying or selling big stakes in the company.",
    "governance": "Shareholder votes and proxy items shape who controls the board and how executives are paid.",
    "disclosure": "A general disclosure of company information; the document itself holds the specifics.",
}
WHY_ORDER = ("earnings", "acquisition", "regulatory", "dividend", "leadership", "agreement", "debt", "financing", "ownership",
             "management", "restructuring", "workforce", "product", "governance", "disclosure")


def why_it_matters(events: list[str]) -> str | None:
    """The explanation for the most important event in the list, or None."""
    for e in WHY_ORDER:
        if e in events:
            return WHY_IT_MATTERS[e]
    return None


_WORD = re.compile(r"[a-z][a-z'&-]*")
THRESHOLD = 0.2  # |score| below this = neutral


def classify(text: str) -> dict:
    """-> {sentiment: Positive|Negative|Neutral, score: -1..1, events: [...], uncertain: bool, matched: {pos, neg}}"""
    low = text.lower()
    words = _WORD.findall(low)
    pos = neg = 0
    matched_pos: list[str] = []
    matched_neg: list[str] = []
    for i, w in enumerate(words):
        flipped = any(p in NEGATORS for p in words[max(0, i - 2):i])
        if w in POSITIVE:
            (neg := neg + 1, matched_neg.append("not " + w)) if flipped else (pos := pos + 1, matched_pos.append(w))
        elif w in NEGATIVE:
            (pos := pos + 1, matched_pos.append("not " + w)) if flipped else (neg := neg + 1, matched_neg.append(w))
    total = pos + neg
    score = (pos - neg) / total if total else 0.0
    sentiment = "Positive" if score >= THRESHOLD else "Negative" if score <= -THRESHOLD else "Neutral"
    events = [name for name, pat in EVENT_PATTERNS.items() if re.search(pat, low)]
    return {"sentiment": sentiment, "score": round(score, 2), "events": events,
            "uncertain": any(w in UNCERTAIN for w in words), "matched": {"positive": matched_pos, "negative": matched_neg}}
