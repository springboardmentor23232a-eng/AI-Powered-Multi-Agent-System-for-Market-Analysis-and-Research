"""Sentiment engines for Module 5.

* "lexicon" (default): the finance word list in news_rules.py. No extra packages, works offline, easy to explain.
* "finbert": the pre-trained ProsusAI/finbert model (needs `transformers` and `torch`, ~440 MB download on first use).
* "auto": FinBERT when it can be loaded, otherwise the lexicon.
Choose with the SENTIMENT_ENGINE environment variable. If FinBERT is requested but cannot be loaded, the lexicon is used
and the report says so; the page always shows which engine produced the labels.
"""
import os
import threading
from typing import Dict, List, Optional, Tuple

from .news_rules import lexicon_sentiment

FINBERT_NAME = "ProsusAI/finbert"
_lock = threading.Lock()
_finbert = {"pipe": None, "error": None, "tried": False}


class LexiconEngine:
    name = "lexicon"
    label = "Finance word-list (rule-based)"
    note = ("Labels come from a finance word list with negation handling. 'Strength' shows how much word evidence was found; "
            "it is not a probability. Sarcasm and context can be missed.")

    def score(self, items: List[Dict]) -> List[Dict]:
        return [lexicon_sentiment(i["title"], i.get("summary", "")) for i in items]


class FinbertEngine:
    name = "finbert"
    label = "FinBERT (ProsusAI/finbert, pre-trained model)"
    note = ("Labels come from FinBERT, a language model trained on financial text. 'Confidence' is the model's probability for "
            "the chosen label; it is still an estimate and can be wrong.")

    def __init__(self, pipe):
        self.pipe = pipe

    def score(self, items: List[Dict]) -> List[Dict]:
        texts = [(i["title"] + (". " + i["summary"][:200] if i.get("summary") else ""))[:512] for i in items]
        out = []
        for res in self.pipe(texts, truncation=True, max_length=128, top_k=None):
            probs = {r["label"].lower(): float(r["score"]) for r in res}
            label = max(probs, key=probs.get)
            out.append({"label": label, "score": round(probs.get("positive", 0) - probs.get("negative", 0), 3),
                        "confidence": round(probs[label], 3), "confidence_kind": "model_probability",
                        "engine": "finbert", "basis": "text", "cues": [], "mixed": False})
        return out


def _load_finbert() -> Tuple[Optional[object], Optional[str]]:
    with _lock:
        if _finbert["tried"]:
            return _finbert["pipe"], _finbert["error"]
        _finbert["tried"] = True
        try:
            from transformers import pipeline          # imported lazily: not needed for the default engine
            _finbert["pipe"] = pipeline("text-classification", model=FINBERT_NAME)
        except Exception as exc:                        # missing package, no internet for the download, out of memory...
            _finbert["error"] = f"{type(exc).__name__}: {str(exc)[:160]}"
        return _finbert["pipe"], _finbert["error"]


def get_engine(requested: Optional[str] = None):
    """-> (engine, note). note is None unless a requested engine could not be used."""
    want = (requested or os.getenv("SENTIMENT_ENGINE", "lexicon")).strip().lower()
    if want in ("finbert", "auto"):
        pipe, err = _load_finbert()
        if pipe is not None:
            return FinbertEngine(pipe), None
        note = f"FinBERT could not be loaded ({err}); the finance word-list engine was used instead."
        return LexiconEngine(), note if want == "finbert" else None
    return LexiconEngine(), None
