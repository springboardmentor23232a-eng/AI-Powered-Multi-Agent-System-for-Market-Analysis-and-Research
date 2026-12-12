
import re
from typing import Any


# ==================================================
# 1. CORPORATE EVENT KEYWORDS
# ==================================================

EVENT_KEYWORDS = {

    "earnings": [
        "quarterly results",
        "quarterly earnings",
        "annual results",
        "annual earnings",
        "financial results",
        "revenue",
        "net profit",
        "net loss",
        "earnings",
        "profit",
        "loss",
        "eps",
        "ebitda",
        "guidance"
    ],

    "acquisition": [
        "acquisition",
        "acquires",
        "acquired",
        "takeover",
        "merger",
        "merges",
        "merging",
        "buyout",
        "business combination"
    ],

    "dividend": [
        "dividend",
        "interim dividend",
        "final dividend",
        "special dividend",
        "dividend payout",
        "dividend payment"
    ],

    "regulatory": [
        "regulatory action",
        "regulatory approval",
        "regulatory investigation",
        "regulatory notice",
        "sebi",
        "sec investigation",
        "antitrust",
        "compliance violation",
        "penalty",
        "fine imposed",
        "show cause notice"
    ],

    "management": [
        "appointed ceo",
        "new ceo",
        "chief executive officer",
        "chief financial officer",
        "resigns",
        "resignation",
        "steps down",
        "board appointment",
        "management change",
        "director appointment"
    ],

    "contract": [
        "contract",
        "contracts",
        "technology contract",
        "service contract",
        "business contract",
        "wins contract",
        "major contract",
        "new contract",
        "contract awarded",
        "order received",
        "large order",
        "business agreement",
        "project awarded"
    ],

    "partnership": [
        "strategic partnership",
        "joint venture",
        "partnership agreement",
        "collaboration agreement",
        "strategic alliance"
    ],

    "fundraising": [
        "fundraising",
        "fund raising",
        "raises capital",
        "capital raising",
        "rights issue",
        "follow-on offering",
        "qualified institutional placement",
        "qip",
        "share issuance",
        "debt issuance"
    ],

    "litigation": [
        "lawsuit",
        "legal dispute",
        "court ruling",
        "court order",
        "litigation",
        "arbitration",
        "legal proceedings"
    ],

    "stock_action": [
        "stock split",
        "share split",
        "bonus shares",
        "bonus issue",
        "share buyback",
        "stock repurchase",
        "buyback"
    ]
}


# ==================================================
# 2. EVENT STATUS VOCABULARY
# ==================================================

STATUS_EVENT_TERMS = (
    r"(?:acquisition|takeover|merger|deal|contract|"
    r"partnership|agreement|joint venture|collaboration|"
    r"transaction|dividend|lawsuit|investigation|"
    r"offering|issue|fundraising|fund raising|"
    r"qualified institutional placement|qip|"
    r"rights issue|capital raising|share issuance|"
    r"debt issuance|buyback|repurchase|stock split|"
    r"bonus issue|appointment|resignation|"
    r"ceo|cfo|director|earnings|financial results|"
    r"quarterly results|annual results|penalty|fine|"
    r"regulatory approval|regulatory action|"
    r"regulatory investigation|order|project)"
)


# ==================================================
# 3. EVENT STATUS PATTERNS
# ==================================================

EVENT_STATUS_PATTERNS = {

    # Highest priority: explicit denial
    "denied": [

        r"\b(?:denies|deny|denied|denying|"
        r"rejects|rejected|refutes|refuted|"
        r"disputes|disputed)\b"
        r".{0,120}\b"
        + STATUS_EVENT_TERMS,

        r"\b"
        + STATUS_EVENT_TERMS
        + r".{0,120}\b"
        r"(?:denied|rejected|refuted|disputed)\b",

        r"\b(?:no|not)\s+(?:such\s+)?"
        r"(?:acquisition|takeover|merger|deal|"
        r"agreement|transaction|partnership)\b",

        r"\b(?:false|incorrect|untrue)\s+"
        r"(?:reports?|rumou?rs?|claims?)\b",

        r"\bdenied\s+(?:any\s+)?"
        r"(?:involvement|plans?|reports?|rumou?rs?)\b"
    ],

    # Event cancelled, withdrawn or terminated
    "cancelled": [

        r"\b(?:cancelled|canceled|terminated|"
        r"abandoned|scrapped|withdrawn|"
        r"called off|discontinued)\b"
        r".{0,120}\b"
        + STATUS_EVENT_TERMS,

        r"\b"
        + STATUS_EVENT_TERMS
        + r".{0,120}\b"
        r"(?:cancelled|canceled|terminated|"
        r"abandoned|scrapped|withdrawn|"
        r"discontinued)\b",

        r"\b(?:deal|transaction|agreement|"
        r"acquisition|merger|partnership)\s+"
        r"(?:fell through|was called off)\b",

        r"\b(?:company|board|parties)\s+"
        r"(?:has\s+|have\s+)?"
        r"(?:called off|cancelled|canceled)\b"
    ],

    # Event completed
    "completed": [

        r"\b(?:completed|finalized|finalised|"
        r"closed|concluded|consummated|"
        r"settled|fulfilled|executed)\b"
        r".{0,120}\b"
        + STATUS_EVENT_TERMS,

        r"\b"
        + STATUS_EVENT_TERMS
        + r".{0,120}\b"
        r"(?:completed|finalized|finalised|"
        r"closed|concluded|consummated|"
        r"settled|fulfilled|executed)\b",

        r"\b(?:has|have|had)\s+"
        r"(?:successfully\s+)?"
        r"(?:acquired|bought|merged|completed|"
        r"finalized|finalised|settled|"
        r"concluded|consummated)\b",

        r"\b(?:deal|transaction|acquisition|"
        r"merger|takeover)\s+has\s+closed\b",

        r"\b(?:order|contract|project)\s+"
        r"(?:has\s+been\s+)?"
        r"(?:executed|fulfilled|completed)\b",

        r"\b(?:court|tribunal)\s+"
        r"(?:has\s+)?(?:ruled|ordered|decided)\b",

        r"\b(?:appointed|named|elected)\s+"
        r".{0,80}\b(?:ceo|chief executive officer|"
        r"chief financial officer|director)\b"
    ],

    # Event proposed, planned or under consideration
    "proposed": [

        r"\b(?:proposed|proposes|proposing|"
        r"plans?|planned|planning|intends?|"
        r"intended|seeks?|seeking|considering|"
        r"exploring|evaluating|contemplating|"
        r"expects?|expected|aims?|aiming|"
        r"in talks to)\b"
        r".{0,120}\b"
        + STATUS_EVENT_TERMS,

        r"\b(?:proposal|plan|proposal to)\b"
        r".{0,100}\b"
        r"(?:acquire|merge|buy|purchase|"
        r"partner|issue|raise|appoint|"
        r"launch|enter)\b",

        r"\b(?:may|might|could|would)\s+"
        r"(?:acquire|merge|buy|purchase|"
        r"partner|issue|raise|launch)\b"
    ],

    # Event formally announced
    # Event was formally announced
    "announced": [

        # Announcement verb followed by event
        r"\b(?:announce|announced|announces|announcing|"
        r"unveiled|revealed|disclosed|"
        r"declared|confirmed)\b"
        r".{0,120}\b"
        + STATUS_EVENT_TERMS,

        # Event followed by announcement verb
        r"\b"
        + STATUS_EVENT_TERMS
        + r".{0,120}\b"
        r"(?:announce|announced|announces|announcing|"
        r"unveiled|revealed|disclosed|"
        r"declared|confirmed)\b",

        # Partnership announcement
        r"\b(?:strategic\s+)?"
        r"(?:partnership|joint venture|"
        r"collaboration|strategic alliance)\b"
        r".{0,100}\b"
        r"(?:announce|announced|announces|announcing|"
        r"unveiled|revealed|confirmed|signed)\b",

        # Fundraising announcement
        r"\b(?:announce|announced|announces|announcing)\b"
        r".{0,120}\b"
        r"(?:fundraising|fund raising|"
        r"qualified institutional placement|"
        r"qip|rights issue|capital raising|"
        r"share issuance|debt issuance)\b",

        # Management announcement
        r"\b(?:announce|announced|announces|announcing)\b"
        r".{0,100}\b"
        r"(?:appointment|resignation|"
        r"departure|retirement|nomination)\b",

        # Board-approved corporate actions
        r"\b(?:board|company|shareholders)\b"
        r".{0,100}\b"
        r"(?:approved|declared|announced)\b"
        r".{0,100}\b"
        r"(?:dividend|buyback|stock split|"
        r"bonus issue|fundraising|qip)\b"
    ]

}


# ==================================================
# 4. TEXT NORMALIZATION
# ==================================================

def normalize_text(text: str) -> str:

    if not isinstance(text, str):
        return ""

    text = text.lower()

    text = re.sub(
        r"\s+",
        " ",
        text
    )

    return text.strip()


# ==================================================
# 5. KEYWORD MATCHING
# ==================================================

def contains_keyword(
    text: str,
    keyword: str
) -> bool:

    pattern = (
        r"(?<!\w)"
        + re.escape(keyword.lower())
        + r"(?!\w)"
    )

    return bool(
        re.search(
            pattern,
            text,
            flags=re.IGNORECASE
        )
    )


# ==================================================
# 6. FLEXIBLE CONTRACT DETECTION
# ==================================================

def detect_contract_event(text: str) -> bool:

    flexible_patterns = [

        r"\bwin(?:s|ning|won)?\b"
        r".{0,100}\bcontracts?\b",

        r"\bcontracts?\b"
        r".{0,100}\bawarded\b",

        r"\bawarded\b"
        r".{0,100}\bcontracts?\b",

        r"\b(?:receives?|received|"
        r"secures?|secured|wins?|won)\b"
        r".{0,100}\b(?:orders?|contracts?)\b",

        r"\b(?:order|contract)\s+"
        r"(?:worth|valued at|of)\b"
    ]

    return any(
        re.search(
            pattern,
            text,
            flags=re.IGNORECASE
        )
        for pattern in flexible_patterns
    )


# ==================================================
# 7. EVENT STATUS DETECTION
# ==================================================

def detect_event_status(
    text: str,
    event_detected: bool
) -> dict:
    """
    Detect the reported status of a corporate event.

    Priority:
        denied
        cancelled
        completed
        proposed
        announced
        unclear

    This is textual classification only.
    It does not verify whether the event actually occurred.
    """

    if not event_detected:

        return {
            "event_status": "not_applicable",
            "status_evidence": None,
            "status_detection_method": "rule_based"
        }

    normalized_text = normalize_text(text)

    status_priority = [
        "denied",
        "cancelled",
        "completed",
        "proposed",
        "announced"
    ]

    for status in status_priority:

        patterns = EVENT_STATUS_PATTERNS[status]

        for pattern in patterns:

            match = re.search(
                pattern,
                normalized_text,
                flags=re.IGNORECASE
            )

            if match:

                return {
                    "event_status": status,
                    "status_evidence": match.group(0).strip(),
                    "status_detection_method": "rule_based"
                }

    return {
        "event_status": "unclear",
        "status_evidence": None,
        "status_detection_method": "rule_based"
    }


# ==================================================
# 8. CORPORATE EVENT DETECTION
# ==================================================

def detect_corporate_events(article: dict) -> dict:
    """
    Detect corporate event categories and reported status
    from an article headline and summary.

    Important:
    - Rule-based text classification.
    - Does not verify the underlying event.
    - Does not establish the truth of article claims.
    """

    if not isinstance(article, dict):

        raise TypeError(
            "Article must be a dictionary."
        )

    headline = article.get("headline") or ""
    summary = article.get("summary") or ""

    if not isinstance(headline, str):
        headline = ""

    if not isinstance(summary, str):
        summary = ""

    normalized_headline = normalize_text(headline)
    normalized_summary = normalize_text(summary)

    combined_text = (
        normalized_headline
        + " "
        + normalized_summary
    ).strip()

    # ----------------------------------------------
    # Empty article
    # ----------------------------------------------

    if not combined_text:

        return {
            "event_detected": False,
            "event_categories": [],
            "matched_keywords": {},
            "primary_event": "other",
            "event_status": "not_applicable",
            "status_evidence": None,
            "status_detection_method": "rule_based",
            "detection_method": "rule_based"
        }

    detected_events = {}
    event_scores = {}

    # ----------------------------------------------
    # Detect event categories
    # ----------------------------------------------

    for category, keywords in EVENT_KEYWORDS.items():

        matched_keywords = []

        for keyword in keywords:

            if contains_keyword(
                combined_text,
                keyword
            ):

                matched_keywords.append(keyword)

        # Flexible contract detection
        if category == "contract":

            if detect_contract_event(combined_text):

                matched_keywords.append(
                    "flexible contract announcement"
                )

        # Remove duplicate matches
        matched_keywords = list(
            dict.fromkeys(matched_keywords)
        )

        if matched_keywords:

            detected_events[category] = matched_keywords

            # --------------------------------------
            # Headline-weighted scoring
            # --------------------------------------

            headline_matches = sum(

                contains_keyword(
                    normalized_headline,
                    keyword
                )

                for keyword in matched_keywords

                if keyword != "flexible contract announcement"

            )

            if (
                category == "contract"
                and detect_contract_event(normalized_headline)
            ):

                headline_matches += 1

            event_scores[category] = (
                headline_matches * 2
                + len(matched_keywords)
            )

    # ----------------------------------------------
    # Select primary event
    # ----------------------------------------------

    if detected_events:

        primary_event = max(
            event_scores,
            key=event_scores.get
        )

    else:

        primary_event = "other"

    # ----------------------------------------------
    # Detect event status
    # ----------------------------------------------

    status_result = detect_event_status(
        text=combined_text,
        event_detected=bool(detected_events)
    )

    # ----------------------------------------------
    # Return structured results
    # ----------------------------------------------

    return {

        "event_detected": bool(detected_events),

        "event_categories": list(
            detected_events.keys()
        ),

        "matched_keywords": detected_events,

        "primary_event": primary_event,

        "event_status": status_result["event_status"],

        "status_evidence": status_result["status_evidence"],

        "status_detection_method": (
            status_result["status_detection_method"]
        ),

        "detection_method": "rule_based"

    }
