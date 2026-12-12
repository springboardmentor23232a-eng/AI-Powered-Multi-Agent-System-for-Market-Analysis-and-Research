
from services.news_event_service import (
    detect_corporate_events
)


# --------------------------------------------------
# 1. TEST ARTICLES
# --------------------------------------------------

test_articles = [

    {
        "headline": "TCS reports strong quarterly earnings.",
        "summary": "The company reported record revenue and increased net profit.",
        "expected_event": "earnings",
        "expected_status": "unclear"
    },

    {
        "headline": "Company announces acquisition of technology business.",
        "summary": "The acquisition will expand its international operations.",
        "expected_event": "acquisition",
        "expected_status": "announced"
    },

    {
        "headline": "Board declares interim dividend for shareholders.",
        "summary": "The company announced its dividend payment.",
        "expected_event": "dividend",
        "expected_status": "announced"
    },

    {
        "headline": "SEBI imposes regulatory penalty on listed company.",
        "summary": "The regulator issued an order regarding compliance violations.",
        "expected_event": "regulatory",
        "expected_status": "unclear"
    },

    {
        "headline": "Company appoints new Chief Executive Officer.",
        "summary": "The new CEO will lead the company's global operations.",
        "expected_event": "management",
        "expected_status": "unclear"
    },

    {
        "headline": "Company wins major international technology contract.",
        "summary": "The contract will support its business expansion.",
        "expected_event": "contract",
        "expected_status": "unclear"
    },

    {
        "headline": "Two companies announce strategic partnership.",
        "summary": "Both organizations will collaborate on new technologies.",
        "expected_event": "partnership",
        "expected_status": "announced"
    },

    {
        "headline": "Company announces qualified institutional placement.",
        "summary": "The fundraising process will support future expansion.",
        "expected_event": "fundraising",
        "expected_status": "announced"
    },

    {
        "headline": "Company faces a lawsuit over contractual obligations.",
        "summary": "Legal proceedings have started in the matter.",
        "expected_event": "litigation",
        "expected_status": "unclear"
    },

    {
        "headline": "Company announces a share buyback.",
        "summary": "The board approved a stock repurchase programme.",
        "expected_event": "stock_action",
        "expected_status": "announced"
    },

    {
        "headline": "Company announces a new office location.",
        "summary": "The company plans to expand its workforce.",
        "expected_event": "other",
        "expected_status": "not_applicable"
    },

    {
        "headline": "TCS completes acquisition of technology business.",
        "summary": "The company completed the acquisition following regulatory approval.",
        "expected_event": "acquisition",
        "expected_status": "completed"
    },

    {
        "headline": "Company proposes acquisition of technology firm.",
        "summary": "The proposed acquisition remains subject to approval.",
        "expected_event": "acquisition",
        "expected_status": "proposed"
    },

    {
        "headline": "Company cancels planned acquisition.",
        "summary": "The company cancelled the acquisition after negotiations failed.",
        "expected_event": "acquisition",
        "expected_status": "cancelled"
    },

    {
        "headline": "Company denies acquisition reports.",
        "summary": "The company denied reports of a possible acquisition.",
        "expected_event": "acquisition",
        "expected_status": "denied"
    }
]


# --------------------------------------------------
# 2. RUN TESTS
# --------------------------------------------------

print("\n" + "=" * 90)

print("MARKETMIND AI - CORPORATE EVENT DETECTION TEST")

print("=" * 90)


passed = 0
failed = 0

for index, article in enumerate(test_articles, start=1):

    result = detect_corporate_events(article)

    detected_categories = result["event_categories"]

    actual_primary_event = result["primary_event"]

    actual_status = result["event_status"]

    expected_event = article["expected_event"]

    expected_status = article["expected_status"]

    # ----------------------------------------------
    # Validate event category
    # ----------------------------------------------

    if expected_event == "other":

        event_test_passed = (
            not result["event_detected"]
            and actual_primary_event == "other"
        )

    else:

        event_test_passed = (
            expected_event in detected_categories
        )

    # ----------------------------------------------
    # Validate event status
    # ----------------------------------------------

    status_test_passed = (
        actual_status == expected_status
    )

    test_passed = (
        event_test_passed
        and status_test_passed
    )

    if test_passed:
        passed += 1
    else:
        failed += 1

    # ----------------------------------------------
    # Print results
    # ----------------------------------------------

    print("\n" + "-" * 90)

    print(f"ARTICLE {index}")

    print("Headline:", article["headline"])

    print("\n[EVENT DETECTION]")

    print("Event detected:", result["event_detected"])

    print("Expected event:", expected_event)

    print("Detected categories:", detected_categories)

    print("Primary event:", actual_primary_event)

    print("Matched keywords:", result["matched_keywords"])

    print("\n[EVENT STATUS]")

    print("Expected status:", expected_status)

    print("Detected status:", actual_status)

    print("Status evidence:", result["status_evidence"])

    # ----------------------------------------------
    # Individual test result
    # ----------------------------------------------

    print("\n[TEST RESULT]")

    print(
        "Event category:",
        "PASS" if event_test_passed else "FAIL"
    )

    print(
        "Event status:",
        "PASS" if status_test_passed else "FAIL"
    )

    print(
        "Overall:",
        "PASS" if test_passed else "FAIL"
    )


# --------------------------------------------------
# 3. FINAL TEST SUMMARY
# --------------------------------------------------

print("\n" + "=" * 90)

print("CORPORATE EVENT DETECTION TEST SUMMARY")

print("=" * 90)

print("Total articles:", len(test_articles))

print("Passed:", passed)

print("Failed:", failed)

print(
    "Success rate:",
    f"{(passed / len(test_articles)) * 100:.2f}%"
)

print(
    "\nOverall result:",
    "SUCCESS" if failed == 0 else "NEEDS IMPROVEMENT"
)

print("\nCorporate event testing completed.")
