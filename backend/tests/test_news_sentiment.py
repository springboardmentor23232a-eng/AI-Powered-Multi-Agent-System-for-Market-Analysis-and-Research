"""News sentiment scoring.

1. Hand-written examples for every rule (direction x subject, negation, word list).
2. Accuracy on the Financial PhraseBank (tests/data/financial_phrasebank), an
   independent labelled dataset that was NOT used to tune the scorer: tuning
   used the 50%-agreement sentences, this test uses the all-agree ones.
"""

from collections import Counter
from pathlib import Path

import pytest

from app.agents.news.sentiment import score_text

DATASET = Path(__file__).parent / "data" / "financial_phrasebank" / "Sentences_AllAgree.txt"


@pytest.mark.parametrize(
    ("text", "label"),
    [
        ("Operating profit rose 20% to EUR 5 million", "positive"),  # good thing up
        ("Net loss narrowed to EUR 2 million from EUR 6 million", "positive"),  # bad thing down
        ("The company cut costs by 15 percent", "positive"),  # bad thing down
        ("Net sales decreased by 8 percent", "negative"),  # good thing down
        ("Operating expenses increased sharply", "negative"),  # bad thing up
        ("Quarterly earnings beat analyst estimates", "positive"),  # word list
        ("Regulator opens probe into accounting fraud", "negative"),  # word list
        ("Broker downgrades the stock after a disappointing quarter", "negative"),
        ("The annual general meeting will be held in Helsinki on 15 April", "neutral"),
        ("The company is headquartered in Espoo, Finland", "neutral"),
    ],
)
def test_rules_by_example(text, label):
    assert score_text(text).label == label


def test_negation_turns_the_meaning_around():
    assert score_text("Sales did not rise this quarter").label == "negative"
    assert score_text("The results were not disappointing").score > 0


def test_reasons_explain_the_label():
    result = score_text("Net loss narrowed while revenue grew")
    assert "loss narrowed (+)" in result.reasons
    assert "revenue grew (+)" in result.reasons
    assert result.score > 0


def test_score_stays_between_minus_one_and_one():
    very_good = " ".join(["profit rose and sales jumped and earnings beat"] * 20)
    assert 0.9 < score_text(very_good).score < 1.0
    assert score_text("").score == 0.0 and score_text("").label == "neutral"


# ---------- accuracy on the Financial PhraseBank ----------


@pytest.fixture(scope="module")
def phrasebank():
    rows = []
    for line in DATASET.read_text(encoding="latin-1").splitlines():
        sentence, _, label = line.strip().rpartition("@")
        if sentence:
            rows.append((sentence, label))
    return rows


def test_dataset_is_complete(phrasebank):
    assert len(phrasebank) == 2264
    assert Counter(label for _s, label in phrasebank) == {"neutral": 1391, "positive": 570, "negative": 303}


def test_accuracy_on_phrasebank(phrasebank):
    predictions = [(score_text(s).label, label) for s, label in phrasebank]
    accuracy = sum(p == t for p, t in predictions) / len(predictions)
    majority_baseline = 1391 / 2264  # always answering "neutral"
    assert accuracy >= 0.80, accuracy
    assert accuracy - majority_baseline >= 0.15

    # It must find a good share of the positive and negative sentences, not just say "neutral".
    recall = {
        label: sum(p == t == label for p, t in predictions) / sum(t == label for _p, t in predictions)
        for label in ("positive", "negative")
    }
    assert recall["positive"] >= 0.65 and recall["negative"] >= 0.5, recall

    # And when it does say positive or negative it should usually be right.
    for label in ("positive", "negative"):
        said = [t for p, t in predictions if p == label]
        assert sum(t == label for t in said) / len(said) >= 0.75, label
