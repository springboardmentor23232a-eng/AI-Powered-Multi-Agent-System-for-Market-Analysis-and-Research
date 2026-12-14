"""Finance sentiment lexicon (compiled for this project; categories follow the Loughran-McDonald idea that general-purpose
sentiment words such as 'liability' or 'tax' are not negative in finance). Weights: 1 = mild, 2 = strong."""

POS = {
    "beat": 2, "beats": 2, "surge": 2, "surges": 2, "surged": 2, "soar": 2, "soars": 2, "soared": 2, "jump": 1, "jumps": 1, "jumped": 1,
    "rally": 2, "rallies": 2, "rallied": 2, "rise": 1, "rises": 1, "rose": 1, "gain": 1, "gains": 1, "gained": 1, "climb": 1, "climbs": 1,
    "growth": 1, "grow": 1, "grows": 1, "grew": 1, "record": 1, "strong": 1, "stronger": 1, "robust": 2, "solid": 1, "improve": 1,
    "improves": 1, "improved": 1, "improvement": 1, "profit": 1, "profits": 1, "profitable": 1, "profitability": 1, "outperform": 2,
    "outperforms": 2, "outperformed": 2, "upgrade": 2, "upgrades": 2, "upgraded": 2, "raises": 1, "raised": 1, "boost": 1, "boosts": 1,
    "boosted": 1, "expands": 1, "expansion": 1, "expand": 1, "win": 1, "wins": 1, "won": 1, "award": 1, "awarded": 1, "approval": 2,
    "approved": 2, "approves": 2, "breakthrough": 2, "innovative": 1, "launch": 1, "launches": 1, "launched": 1, "partnership": 1,
    "partners": 1, "dividend": 1, "buyback": 1, "repurchase": 1, "upbeat": 2, "optimistic": 1, "confident": 1, "bullish": 2,
    "recovery": 1, "recover": 1, "recovers": 1, "rebound": 1, "rebounds": 1, "milestone": 1, "exceed": 2, "exceeds": 2, "exceeded": 2,
    "tops": 2, "topped": 2, "accelerate": 1, "accelerates": 1, "accelerating": 1, "demand": 1, "resilient": 1, "momentum": 1,
    "efficient": 1, "savings": 1, "backlog": 1, "contract": 1, "contracts": 1, "deal": 1, "acquires": 1, "secures": 1, "secured": 1,
    "successful": 1, "success": 1, "positive": 1, "favourable": 1, "favorable": 1, "lucrative": 1, "cleared": 1, "wins approval": 2,
}
NEG = {
    "miss": 2, "misses": 2, "missed": 2, "plunge": 2, "plunges": 2, "plunged": 2, "tumble": 2, "tumbles": 2, "tumbled": 2, "slump": 2,
    "slumps": 2, "slumped": 2, "sink": 2, "sinks": 2, "sank": 2, "fall": 1, "falls": 1, "fell": 1, "drop": 1, "drops": 1, "dropped": 1,
    "decline": 1, "declines": 1, "declined": 1, "decrease": 1, "decreased": 1, "lower": 1, "weak": 1, "weaker": 1, "weakness": 1,
    "loss": 2, "losses": 2, "lose": 1, "loses": 1, "lost": 1, "downgrade": 2, "downgrades": 2, "downgraded": 2, "underperform": 2,
    "cut": 1, "cuts": 1, "slash": 2, "slashes": 2, "slashed": 2, "layoff": 2, "layoffs": 2, "lawsuit": 2, "lawsuits": 2, "sue": 1,
    "sued": 2, "sues": 2, "probe": 2, "investigation": 2, "investigate": 2, "investigating": 2, "fine": 1, "fined": 2, "penalty": 2,
    "penalties": 2, "fraud": 2, "scandal": 2, "violation": 2, "violations": 2, "breach": 2, "hack": 2, "hacked": 2, "recall": 2,
    "recalls": 2, "recalled": 2, "default": 2, "defaults": 2, "bankruptcy": 2, "bankrupt": 2, "insolvency": 2, "debt": 1, "warning": 1,
    "warns": 2, "warned": 2, "risk": 1, "risks": 1, "concern": 1, "concerns": 1, "worries": 1, "worry": 1, "fear": 1, "fears": 1,
    "uncertainty": 1, "volatile": 1, "volatility": 1, "disappoint": 2, "disappoints": 2, "disappointing": 2, "disappointed": 2,
    "shortfall": 2, "headwind": 1, "headwinds": 1, "slowdown": 2, "slowing": 1, "slows": 1, "crisis": 2, "trouble": 1, "struggle": 1,
    "struggles": 1, "struggling": 1, "halt": 2, "halts": 2, "halted": 2, "suspend": 2, "suspends": 2, "suspended": 2, "delay": 1,
    "delays": 1, "delayed": 1, "ban": 2, "banned": 2, "bans": 2, "reject": 2, "rejects": 2, "rejected": 2, "denied": 1, "fail": 2,
    "fails": 2, "failed": 2, "failure": 2, "bearish": 2, "selloff": 2, "sell-off": 2, "impairment": 2, "writedown": 2, "write-down": 2,
    "restructuring": 1, "shutdown": 2, "closure": 1, "closes": 1, "strike": 1, "dispute": 1, "negative": 1, "unfavourable": 1,
    "downturn": 2, "outflow": 1, "outflows": 1, "dilution": 1, "overvalued": 1, "plummet": 2, "plummets": 2, "resigns": 1,
}
# Phrases are matched first and override the single words inside them.
PHRASES = {
    "beats estimates": 2.5, "beat estimates": 2.5, "beats expectations": 2.5, "tops estimates": 2.5, "above expectations": 2,
    "better than expected": 2, "record revenue": 2.5, "record profit": 2.5, "record high": 2, "raises guidance": 2.5, "raised guidance": 2.5,
    "raises outlook": 2.5, "raises forecast": 2.5, "lifts forecast": 2.5, "strong demand": 2, "share buyback": 1.5, "dividend hike": 2,
    "increases dividend": 2, "wins contract": 2, "wins approval": 2.5, "fda approval": 2.5, "price target raised": 2, "raises price target": 2,
    "misses estimates": -2.5, "missed estimates": -2.5, "misses expectations": -2.5, "below expectations": -2, "worse than expected": -2,
    "cuts guidance": -2.5, "cut guidance": -2.5, "lowers outlook": -2.5, "lowers guidance": -2.5, "cuts forecast": -2.5, "profit warning": -3,
    "price target cut": -2, "cuts price target": -2, "lowers price target": -2, "job cuts": -2, "lays off": -2, "class action": -2.5,
    "regulatory probe": -2.5, "sec investigation": -3, "going concern": -3, "data breach": -2.5, "product recall": -2.5, "files for bankruptcy": -3,
    "credit downgrade": -2.5, "ceo resigns": -2, "ceo steps down": -1.5, "steps down": -1.5, "step down": -1.5, "stock falls": -2, "shares fall": -2, "shares drop": -2, "shares slump": -2,
    "shares jump": 2, "shares surge": 2.5, "stock jumps": 2, "stock surges": 2.5, "net loss": -2.5, "net profit rises": 2.5, "profit rises": 2,
    "profit falls": -2.5, "profit jumps": 2.5, "profit declines": -2.5, "revenue growth": 1.5, "revenue falls": -2.5, "revenue declines": -2.5,
}
NEGATORS = {"not", "no", "never", "without", "neither", "nor", "cannot", "can't", "won't", "isn't", "wasn't", "aren't", "weren't",
            "doesn't", "didn't", "don't", "hasn't", "haven't", "hadn't", "fails", "failed", "unlikely", "denies", "denied", "avoids", "avoided", "averts"}
INTENSIFIERS = {"sharply": 1.4, "significantly": 1.3, "substantially": 1.3, "massive": 1.4, "huge": 1.4, "major": 1.2, "steep": 1.3,
                "slightly": 0.6, "modestly": 0.6, "marginally": 0.5, "slight": 0.6, "modest": 0.6, "small": 0.7}
HEDGES = ["reportedly", "reported to", "rumor", "rumour", "rumors", "rumours", "speculation", "speculate", "unconfirmed", "allegedly",
          "sources said", "sources say", "people familiar", "according to sources", "said to", "in talks", "considering", "weighs", "weighing",
          "exploring", "may ", "might ", "could ", "possible", "possibly", "potential", "likely to", "expected to", "set to", "plans to",
          "eyes", "eyeing", "mulls", "mulling", "poised", "tentative", "talks", "not confirmed", "yet to confirm"]
CONFIRM = ["announced", "announces", "said in a statement", "filed", "files", "reported results", "reports results", "confirmed", "confirms",
           "completed", "completes", "signed", "signs", "press release", "8-k", "form 8-k", "according to a filing", "disclosed", "discloses"]
