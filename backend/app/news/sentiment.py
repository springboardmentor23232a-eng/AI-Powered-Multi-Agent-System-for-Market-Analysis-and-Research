"""Headline sentiment: a financial lexicon (Loughran-McDonald style) or, if available, a trained model.

`SentimentModel` is the interface the News Agent depends on:
    predict(text) -> SentimentResult(label, score in [-1, 1], matched_terms, explanation)
`LexiconSentiment` is the default. If app/ml/models/news_sentiment.joblib exists (notebook 04),
`get_sentiment_model()` returns `TrainedSentiment`, which still reports the lexicon words as its
explanation. If the file is missing, the lexicon is used.
"""

import re
from typing import Protocol

from app.news.types import MatchedTerm, SentimentResult

POSITIVE_THRESHOLD = 0.2
NEGATIVE_THRESHOLD = -0.2
NEGATION_WINDOW = 3  # tokens before a term that can negate it

POSITIVE_STEMS = """
beat exceed surpass outperform outpace surge soar jump rally gain growth grow improve improvement recover recovery
rebound rise profitable strong strength strengthen boost expand expansion upgrade approve approval win success
successful secure raise accelerate robust optimistic upbeat bullish favorable momentum milestone breakthrough
innovative award opportunity confident resilient stable efficient
""".split()
POSITIVE_FORMS = "rose risen grew grown won beaten higher".split()

NEGATIVE_STEMS = """
miss underperform fall drop plunge slump decline loss weak weakness downgrade lawsuit sue probe investigation
penalty penalties fraud recall bankruptcy default layoff warning warn concern slow sluggish disappoint shortfall
delay halt ban violation breach bearish crash tumble sink slide struggle headwind impairment writedown shrink
scandal crisis uncertainty pressure slowdown deteriorate cut lose fine sanction suspend
""".split()
NEGATIVE_FORMS = "fell fallen lost sank slid fined lower".split()

NEGATORS = {
    "not", "no", "never", "without", "cannot", "unable", "fail", "fails", "failed", "failing", "hardly",
    "nor", "neither", "lack", "lacks", "lacking",
}
CLAUSE_BREAKS = {".", ",", ";", ":", "!", "?", "(", ")", "but", "however", "although", "while", "yet"}
_TOKEN_RE = re.compile(r"[a-z]+(?:-[a-z]+)*(?:'[a-z]+)?|[.,;:!?()]")


def _forms(stem: str) -> set[str]:
    forms = {stem, stem + "s", stem + "es", stem + "ed", stem + "d", stem + "ing"}
    if stem.endswith("e"):
        forms.add(stem[:-1] + "ing")
    if stem.endswith("y"):
        forms |= {stem[:-1] + "ies", stem[:-1] + "ied"}
    return forms


def _build_lexicon() -> dict[str, tuple[str, int]]:
    lex: dict[str, tuple[str, int]] = {}
    for stems, extra, polarity in ((NEGATIVE_STEMS, NEGATIVE_FORMS, -1), (POSITIVE_STEMS, POSITIVE_FORMS, 1)):
        for stem in stems:
            for form in _forms(stem):
                lex.setdefault(form, (stem, polarity))
        for form in extra:
            lex.setdefault(form, (form, polarity))
    return lex


LEXICON = _build_lexicon()


def _is_negator(token: str) -> bool:
    return token in NEGATORS or token.endswith("n't")


def lexicon_terms(text: str) -> tuple[float, list[MatchedTerm]]:
    """Sum of term polarities (after negation) and the matched terms."""
    tokens = _TOKEN_RE.findall(text.lower())
    total, terms = 0.0, []
    for i, tok in enumerate(tokens):
        hit = LEXICON.get(tok)
        if hit is None:
            continue
        stem, polarity = hit
        negated = False
        for prev in reversed(tokens[max(0, i - NEGATION_WINDOW):i]):
            if prev in CLAUSE_BREAKS:
                break
            if _is_negator(prev):
                negated = True
                break
        if negated:
            polarity = -polarity
        total += polarity
        terms.append(MatchedTerm(term=stem, polarity=polarity, negated=negated))
    return total, terms


def _describe(terms: list[MatchedTerm]) -> str:
    if not terms:
        return "no finance sentiment words matched"
    return "matched words: " + ", ".join(f"{'not ' if t.negated else ''}{t.term} ({'+' if t.polarity > 0 else '-'})" for t in terms)


class SentimentModel(Protocol):
    method: str  # "lexicon" | "trained model"
    description: str

    def predict(self, text: str) -> SentimentResult: ...


class LexiconSentiment:
    method = "lexicon"
    description = "Financial word lists with negation handling (rule-based)"

    def predict(self, text: str) -> SentimentResult:
        total, terms = lexicon_terms(text)
        score = round(total / (len(terms) + 1.0), 3) if terms else 0.0  # +1 keeps one stray word from scoring +-1
        label = "positive" if score >= POSITIVE_THRESHOLD else "negative" if score <= NEGATIVE_THRESHOLD else "neutral"
        return SentimentResult(label=label, score=max(-1.0, min(1.0, score)), matched_terms=terms,
                               explanation=f"Lexicon: {_describe(terms)}.")


class TrainedSentiment:
    """Wraps the pipeline trained in notebook 04; score = P(positive) - P(negative)."""

    method = "trained model"

    def __init__(self, pipeline, info):
        self.pipeline = pipeline
        self.info = info
        self.description = f"{info.algorithm} trained on {info.dataset} ({info.test_accuracy * 100:.1f}% test accuracy)"

    def predict(self, text: str) -> SentimentResult:
        proba = self.pipeline.predict_proba([text])[0]
        p = dict(zip(self.pipeline.classes_, proba))
        label = max(p, key=p.get)
        score = float(p.get("positive", 0.0) - p.get("negative", 0.0))
        _, terms = lexicon_terms(text)
        return SentimentResult(
            label=label, score=round(max(-1.0, min(1.0, score)), 3), matched_terms=terms,
            explanation=f"Trained model: {label} ({p[label] * 100:.0f}% probability). Lexicon {_describe(terms)}.",
        )


def get_sentiment_model() -> SentimentModel:
    """The trained model if its file exists and loads, otherwise the lexicon."""
    from app.ml.registry import load_news_sentiment

    loaded = load_news_sentiment()
    return TrainedSentiment(*loaded) if loaded else LexiconSentiment()
