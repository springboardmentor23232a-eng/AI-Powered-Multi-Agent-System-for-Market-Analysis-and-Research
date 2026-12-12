
from services.news_summarization_service import (
    split_sentences,
    summarize_financial_news
)


print("=" * 75)
print("NEWS SUMMARIZATION REGRESSION TEST")
print("=" * 75)


# --------------------------------------------------
# TEST 1: ORDINARY WORD PRESERVATION
# --------------------------------------------------

test_sentences = [

    "The company works with technology integrators. Its revenue increased.",

    "The company reported growth over several years. Investors welcomed the results.",

    "The company supports other businesses. Its earnings improved."

]

for index, text in enumerate(test_sentences, start=1):

    sentences = split_sentences(text)

    print(f"\nTEST {index}")
    print("Original:", text)
    print("Sentences:", sentences)

    assert len(sentences) == 2, (
        f"TEST {index}: Expected 2 sentences, got {len(sentences)}"
    )

    combined_text = " ".join(sentences).lower()

    if index == 1:

        assert "integrators" in combined_text, (
            "The word 'integrators' was corrupted or missing."
        )

    elif index == 2:

        assert "years" in combined_text, (
            "The word 'years' was corrupted or missing."
        )

    elif index == 3:

        assert "other businesses" in combined_text, (
            "The phrase 'other businesses' was corrupted or missing."
        )


# --------------------------------------------------
# TEST 2: ABBREVIATION PRESERVATION
# --------------------------------------------------

abbreviation_tests = [

    (
        "The company declared a dividend of Rs. 10 per share. "
        "Investors welcomed the announcement."
    ),

    (
        "Dr. Sharma discussed the financial results. "
        "Revenue increased."
    ),

    (
        "The company operates in the U.S. market. "
        "Its profits increased."
    ),

    (
        "ABC Inc. reported strong revenue. "
        "Its earnings increased."
    ),

    (
        "Mr. Sharma discussed the results. "
        "The company reported growth."
    )

]

for index, text in enumerate(abbreviation_tests, start=1):

    sentences = split_sentences(text)

    print(f"\nABBREVIATION TEST {index}")
    print("Original:", text)
    print("Sentences:", sentences)

    assert len(sentences) == 2, (
        f"ABBREVIATION TEST {index}: "
        f"Expected 2 sentences, got {len(sentences)}"
    )

    # Verify that the original abbreviation remains present.

    combined_text = " ".join(sentences)

    abbreviation = [
        "Rs.",
        "Dr.",
        "U.S.",
        "Inc.",
        "Mr."
    ][index - 1]

    assert abbreviation.lower() in combined_text.lower(), (
        f"Abbreviation '{abbreviation}' was not preserved."
    )


# --------------------------------------------------
# TEST 3: SUMMARY WORD PRESERVATION
# --------------------------------------------------

article = {

    "headline": "TCS business update",

    "summary": (
        "TCS works with global technology integrators. "
        "The company expanded its operations over several years. "
        "It also supports others."
    )

}

summary_result = summarize_financial_news(
    article,
    max_sentences=3
)

summary_text = summary_result["summary"].lower()

print("\nSUMMARY OUTPUT")
print(summary_result)

assert summary_result["summary_available"] is True

assert "integrators" in summary_text

assert "years" in summary_text

assert "others" in summary_text

assert "integrators" not in summary_text.replace("integrators", "")

assert "integrators" not in summary_text.replace("integrators", "")


# --------------------------------------------------
# TEST 4: EMPTY ARTICLE
# --------------------------------------------------

empty_result = summarize_financial_news(
    {},
    max_sentences=2
)

print("\nEMPTY ARTICLE TEST")
print(empty_result)

assert empty_result["summary_available"] is False


# --------------------------------------------------
# TEST 5: INVALID INPUT
# --------------------------------------------------

try:

    summarize_financial_news(
        article,
        max_sentences=0
    )

    raise AssertionError(
        "Invalid max_sentences was not rejected."
    )

except ValueError:

    print("\nInvalid input validation passed.")


# --------------------------------------------------
# TEST 6: INVALID ARTICLE TYPE
# --------------------------------------------------

try:

    summarize_financial_news(
        "This is not a dictionary",
        max_sentences=2
    )

    raise AssertionError(
        "Invalid article type was not rejected."
    )

except TypeError:

    print("Invalid article type validation passed.")


# --------------------------------------------------
# FINAL RESULT
# --------------------------------------------------

print("\n" + "=" * 75)

print("ALL SUMMARIZATION REGRESSION TESTS PASSED")

print("=" * 75)
