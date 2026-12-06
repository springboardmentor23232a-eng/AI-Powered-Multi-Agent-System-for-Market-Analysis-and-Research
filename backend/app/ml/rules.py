"""Rule-based checks on a model prediction. The models are never trusted on their own:
these rules decide whether a prediction is shown as validated, flagged, or withheld."""
from .features import FEATURES, LABELS

FAVOURABLE, UNFAVOURABLE = 0.55, 0.45
AGREE_GAP = 0.20


def model_label(p: float) -> str:
    return "favourable" if p >= FAVOURABLE else "unfavourable" if p <= UNFAVOURABLE else "neutral"


def rule_verdict(signals: list[dict]) -> str:
    """The rule-based reading of growth, profitability and stability, from the agent's own signals."""
    core = [s["tone"] for s in signals if s["area"] in ("Growth", "Profitability", "Financial stability")]
    pos, cau = core.count("positive"), core.count("caution")
    if cau >= 2 or (cau >= 1 and pos == 0):
        return "unfavourable"
    return "favourable" if pos >= 2 and cau == 0 else "neutral"


def _check(name, passed, detail):
    return {"name": name, "passed": bool(passed), "detail": detail}


def validate(features: dict, p_xgb: float, p_rf: float, card: dict, signals: list[dict], data_issues: list[dict]) -> dict:
    """Returns {status, checks, rule_verdict, model_verdict, agreement, summary}.

    status is one of: validated, low_confidence, conflict.
    """
    ensemble = (p_xgb + p_rf) / 2
    mv, rv = model_label(ensemble), rule_verdict(signals)
    missing = [LABELS[f] for f in FEATURES if features.get(f) is None]
    stats = card["feature_stats"]
    outside = [LABELS[f] for f in FEATURES if features.get(f) is not None and not stats[f]["p1"] <= features[f] <= stats[f]["p99"]]
    problems = [i for i in data_issues if i["kind"] != "note"]
    agreement = "agree" if mv == rv else "conflict" if {mv, rv} == {"favourable", "unfavourable"} else "partial"

    checks = [
        _check("Inputs are present", len(missing) <= 3, "All inputs available." if not missing else f"Missing: {', '.join(missing)}."),
        _check("Inputs are within the range the models were trained on", len(outside) <= 3,
               "All inputs are typical of the training data." if not outside else f"Unusual values: {', '.join(outside)}."),
        _check("XGBoost and Random Forest agree", abs(p_xgb - p_rf) <= AGREE_GAP,
               f"XGBoost {p_xgb * 100:.0f}% and Random Forest {p_rf * 100:.0f}%, a gap of {abs(p_xgb - p_rf) * 100:.0f} points."),
        _check("Earnings are positive", features.get("pe") is not None, "P/E is available." if features.get("pe") is not None else "P/E could not be calculated because earnings per share is missing or not positive."),
        _check("Statements have no missing or inconsistent figures", not problems,
               "No problems found." if not problems else f"{len(problems)} problem{'s' if len(problems) != 1 else ''} found in the statements."),
        _check("Consistent with the rule-based analysis", agreement != "conflict",
               f"The models read this as {mv} and the rules read it as {rv}."),
    ]
    status = "conflict" if agreement == "conflict" else "validated" if all(c["passed"] for c in checks) else "low_confidence"
    failed = [c["name"] for c in checks if not c["passed"]]
    summary = {
        "validated": (f"The models and the rules agree on a {mv} reading, and every check passed." if agreement == "agree"
                      else f"The models read this as {mv} and the rules as {rv}. They do not contradict each other, and every check passed."),
        "conflict": f"The models read this as {mv} but the rule-based analysis reads it as {rv}. Do not rely on the model score for this company.",
        "low_confidence": "The model score is shown with low confidence because these checks failed: " + "; ".join(failed).lower() + ".",
    }[status]
    return {"status": status, "checks": checks, "rule_verdict": rv, "model_verdict": mv, "agreement": agreement, "summary": summary}
