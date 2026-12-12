
import re


# --------------------------------------------------
# 1. IMPORTANT FINANCIAL TERMS
# --------------------------------------------------

IMPORTANT_TERMS = [

    "revenue",
    "profit",
    "loss",
    "earnings",
    "growth",
    "decline",
    "acquisition",
    "merger",
    "dividend",
    "investment",
    "contract",
    "partnership",
    "regulatory",
    "penalty",
    "ceo",
    "director",
    "quarter",
    "financial",
    "market",
    "guidance",
    "shares",
    "debt",
    "capital",
    "order",
    "cash flow",
    "margin",
    "expenses",
    "shareholders",
    "transaction"
]


# --------------------------------------------------
# 2. ABBREVIATION PROTECTION PATTERN
# --------------------------------------------------

ABBREVIATION_PATTERN = re.compile(
    r"(?<!\w)(?:U\.S\.|Mrs\.|Prof\.|Mr\.|Dr\.|Inc\.|Ltd\.|Rs\.)",
    flags=re.IGNORECASE
)


# --------------------------------------------------
# 3. TEXT NORMALIZATION
# --------------------------------------------------

def normalize_text(text: str) -> str:

    if not isinstance(text, str):
        return ""

    text = re.sub(
        r"\s+",
        " ",
        text
    )

    return text.strip()


# --------------------------------------------------
# 4. SENTENCE EXTRACTION
# --------------------------------------------------

def split_sentences(text: str) -> list[str]:

    if not isinstance(text, str) or not text.strip():
        return []

    protected_abbreviations = {}

    def protect_abbreviation(match):

        original = match.group(0)

        # Generate a unique placeholder for each occurrence.
        # Private-use Unicode characters avoid collisions
        # with normal English words.

        placeholder = (
            "\uE000"
            + str(len(protected_abbreviations))
            + "\uE001"
        )

        protected_abbreviations[placeholder] = original

        return placeholder

    # Protect recognized abbreviations before splitting.

    protected_text = ABBREVIATION_PATTERN.sub(
        protect_abbreviation,
        text
    )

    # Split at sentence-ending punctuation.

    sentences = re.split(
        r"(?<=[.!?])\s+",
        protected_text
    )

    # Restore abbreviations using exact string replacement.
    # This avoids modifying ordinary words containing "rs".

    restored_sentences = []

    for sentence in sentences:

        for placeholder, original in protected_abbreviations.items():

            sentence = sentence.replace(
                placeholder,
                original
            )

        sentence = sentence.strip()

        if sentence:

            restored_sentences.append(sentence)

    return restored_sentences


# --------------------------------------------------
# 5. SENTENCE SCORING
# --------------------------------------------------

def score_sentence(sentence: str) -> int:

    normalized = sentence.lower()

    score = 0

    # Financial keyword importance.

    for term in IMPORTANT_TERMS:

        pattern = (
            r"(?<!\w)"
            + re.escape(term)
            + r"(?!\w)"
        )

        if re.search(pattern, normalized):

            score += 2

    # Numerical information is important.

    if re.search(r"\d", sentence):

        score += 2

    # Prefer informative sentence lengths.

    words = sentence.split()

    if 8 <= len(words) <= 40:

        score += 2

    elif len(words) > 40:

        score += 1

    # Penalize very short sentences.

    if len(words) < 5:

        score -= 2

    return score


# --------------------------------------------------
# 6. SUMMARY GENERATION
# --------------------------------------------------

def generate_news_summary(
    article: dict,
    max_sentences: int = 2
) -> dict:

    if not isinstance(article, dict):

        raise TypeError(
            "Article must be a dictionary."
        )

    if (
        not isinstance(max_sentences, int)
        or isinstance(max_sentences, bool)
        or max_sentences < 1
    ):

        raise ValueError(
            "max_sentences must be a positive integer."
        )

    headline = normalize_text(
        article.get("headline") or ""
    )

    original_summary = normalize_text(
        article.get("summary") or ""
    )

    # --------------------------------------------------
    # CHECK AVAILABLE CONTENT
    # --------------------------------------------------

    if not headline and not original_summary:

        return {

            "summary": (
                "Insufficient article content for summarization."
            ),

            "summary_available": False,

            "source_text": "",

            "summary_method": "extractive"

        }

    # --------------------------------------------------
    # PREFER ARTICLE SUMMARY OVER HEADLINE
    # --------------------------------------------------

    if original_summary:

        source_text = original_summary

    else:

        source_text = headline

    sentences = split_sentences(source_text)

    if not sentences:

        return {

            "summary": (
                "Insufficient article content for summarization."
            ),

            "summary_available": False,

            "source_text": source_text,

            "summary_method": "extractive"

        }

    # --------------------------------------------------
    # SCORE ALL SENTENCES
    # --------------------------------------------------

    scored_sentences = []

    for index, sentence in enumerate(sentences):

        score = score_sentence(sentence)

        # Give the first sentence a small priority.

        if index == 0:

            score += 1

        scored_sentences.append(
            (index, sentence, score)
        )

    # --------------------------------------------------
    # SELECT THE MOST IMPORTANT SENTENCES
    # --------------------------------------------------

    ranked_sentences = sorted(
        scored_sentences,
        key=lambda item: (-item[2], item[0])
    )

    selected = ranked_sentences[:max_sentences]

    # Restore original article order.

    selected.sort(
        key=lambda item: item[0]
    )

    summary = " ".join(
        sentence
        for _, sentence, _ in selected
    )

    # --------------------------------------------------
    # RETURN STRUCTURED RESULT
    # --------------------------------------------------

    return {

        "summary": summary,

        "summary_available": True,

        "source_text": source_text,

        "summary_method": "extractive",

        "sentences_considered": len(sentences),

        "sentences_selected": len(selected)

    }


# --------------------------------------------------
# 7. PUBLIC HELPER FUNCTION
# --------------------------------------------------

def summarize_financial_news(
    article: dict,
    max_sentences: int = 2
) -> dict:

    return generate_news_summary(
        article=article,
        max_sentences=max_sentences
    )
