"""Sentiment engine: score in [-1, 1] and a positive / negative / neutral label for a piece of financial text.

Engines (SENTIMENT_ENGINE = auto | lexicon | tfidf | finbert):
  lexicon  finance lexicon + phrases + negation + intensifiers. Works offline, fully explainable. (default fallback)
  tfidf    logistic regression trained by scripts/train_sentiment.py on a labelled financial corpus (Financial PhraseBank), blended with the lexicon.
  finbert  ProsusAI/finbert via transformers, the most accurate option. Needs `pip install transformers torch` and internet once.
auto picks finbert, then tfidf, then lexicon, whichever is available.
"""
import json
import logging
import math
import os
import re
from functools import lru_cache
from pathlib import Path

from .lexicon import INTENSIFIERS, NEG, NEGATORS, PHRASES, POS

log = logging.getLogger(__name__)
MODEL_DIR = Path(os.getenv("ORIONNEX_MODEL_DIR") or Path(__file__).resolve().parents[2] / "models")
POS_T, NEG_T = 0.15, -0.15
_TOKEN = re.compile(r"[a-z][a-z'\-]*|\d+(?:\.\d+)?%?")


def label_of(score: float) -> str:
    return "positive" if score >= POS_T else "negative" if score <= NEG_T else "neutral"


def lexicon_score(text: str) -> tuple[float, list[str]]:
    """Returns (score, the words and phrases that drove it)."""
    t = " " + text.lower().replace("’", "'") + " "
    total, drivers = 0.0, []
    for ph, w in PHRASES.items():  # phrases first, then blank them out
        if ph in t:
            total += w
            drivers.append(ph)
            t = t.replace(ph, " " * len(ph))
    toks = _TOKEN.findall(t)
    for i, tok in enumerate(toks):
        w = POS.get(tok, 0) - NEG.get(tok, 0)
        if not w:
            continue
        window = toks[max(0, i - 3):i]
        if any(x in NEGATORS for x in window):
            w *= -0.7
        mult = 1.0
        for x in window:
            mult *= INTENSIFIERS.get(x, 1.0)
        total += w * mult
        drivers.append(tok)
    return math.tanh(total / 3.0), drivers[:8]


@lru_cache(maxsize=1)
def _engine():
    want = os.getenv("SENTIMENT_ENGINE", "auto").lower()
    if want in ("auto", "finbert"):
        try:
            from transformers import pipeline  # noqa: PLC0415
            pipe = pipeline("text-classification", model="ProsusAI/finbert", top_k=None, truncation=True, max_length=128)
            return "finbert", pipe
        except Exception as e:
            if want == "finbert":
                log.warning("FinBERT requested but unavailable (%s); falling back.", e)
    if want in ("auto", "tfidf", "finbert"):
        try:
            import joblib  # noqa: PLC0415
            card = json.loads((MODEL_DIR / "sentiment_card.json").read_text())
            return "tfidf", (joblib.load(MODEL_DIR / "sentiment_tfidf.joblib"), card)
        except Exception:
            pass
    return "lexicon", None


def engine_name() -> str:
    return _engine()[0]


def engine_info() -> dict:
    name, obj = _engine()
    info = {"engine": name}
    if name == "tfidf":
        info["metrics"] = obj[1].get("metrics")
        info["trained_on"] = obj[1].get("trained_on")
    elif name == "finbert":
        info["trained_on"] = "ProsusAI/finbert (BERT fine-tuned on financial text, ~85-88% accuracy reported on Financial PhraseBank)"
    else:
        info["trained_on"] = "finance lexicon (no training data needed)"
    return info


def score_texts(texts: list[str]) -> list[dict]:
    """Batch scoring. Each result: {score, label, drivers, engine}."""
    name, obj = _engine()
    lex = [lexicon_score(t) for t in texts]
    if name == "finbert":
        out = []
        for t, (ls, drv) in zip(texts, lex):
            r = {d["label"].lower(): d["score"] for d in obj(t[:600])[0]}
            s = r.get("positive", 0) - r.get("negative", 0)
            out.append({"score": s, "label": label_of(s), "drivers": drv, "engine": name})
        return out
    if name == "tfidf":
        model, _ = obj
        proba, classes = model.predict_proba(texts), list(model.classes_)
        ip, ineg = classes.index("positive"), classes.index("negative")
        out = []
        for p, (ls, drv) in zip(proba, lex):
            s = 0.6 * (p[ip] - p[ineg]) + 0.4 * ls
            out.append({"score": float(s), "label": label_of(s), "drivers": drv, "engine": name})
        return out
    return [{"score": float(ls), "label": label_of(ls), "drivers": drv, "engine": name} for ls, drv in lex]
