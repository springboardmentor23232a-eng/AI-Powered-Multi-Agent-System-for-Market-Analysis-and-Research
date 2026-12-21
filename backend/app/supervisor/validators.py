"""Validation of each specialist agent's structured output. Returns (errors, warnings).
Errors mean the output is unusable or incomplete (the Supervisor retries, then marks the analysis unavailable).
Warnings mean the output is usable but a part is missing (kept, and reported as incomplete)."""

TECH_VERDICTS = {"Upward trend", "Downward trend", "Mixed signals"}


def _num(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def fundamental(r: dict):
    e, w = [], []
    if not r.get("signals"):
        e.append("no assessment signals were produced")
    if not r.get("latest_year") or not r.get("years"):
        e.append("no fiscal years were found in the statements")
    if not r.get("latest"):
        e.append("latest figures are missing")
    if not (r.get("ml") or {}).get("available"):
        w.append("the AI model could not be applied (rule-based result only)")
    bad = [i for i in r.get("data_issues", []) if i.get("kind") != "note"]
    if bad:
        w.append(f"{len(bad)} data-quality issue(s) in the statements")
    return e, w


def technical(r: dict):
    e, w = [], []
    if r.get("verdict") not in TECH_VERDICTS:
        e.append("trend verdict is missing or invalid")
    c = r.get("chart") or {}
    n = len(c.get("dates", []))
    if n < 30:
        e.append(f"only {n} price bars in the output")
    elif any(len(c.get(k, [])) != n for k in ("close", "rsi14", "macd", "volume")):
        e.append("indicator series have different lengths")
    if not _num((r.get("latest") or {}).get("close")) or (r.get("latest") or {}).get("close", 0) <= 0:
        e.append("latest close price is missing")
    if not r.get("conditions"):
        e.append("no technical conditions were evaluated")
    if not (r.get("ml") or {}).get("available"):
        w.append("the AI models could not be applied (rules only)")
    return e, w


def news(r: dict):
    e, w = [], []
    arts = r.get("articles") or []
    if not arts:
        e.append("no news articles in the output")
    for a in arts:
        if not a.get("title") or not a.get("date"):
            e.append("an article is missing its title or publication date")
            break
        if not _num(a.get("score")) or not -1 <= a["score"] <= 1 or a.get("sentiment") not in ("positive", "negative", "neutral"):
            e.append("an article has an invalid sentiment")
            break
    if arts and sum(1 for a in arts if not a.get("url")) > 0:
        w.append(f"{sum(1 for a in arts if not a.get('url'))} article(s) have no source link")
    if arts and len(arts) < 5:
        w.append(f"only {len(arts)} distinct stories were found")
    if r.get("official_count", 0) == 0:
        w.append("no official filings were found")
    return e, w


def risk(r: dict):
    e, w = [], []
    for k, name in (("risk", "risk score"), ("reliability", "reliability score")):
        s = (r.get(k) or {}).get("score")
        if not _num(s) or not 0 <= s <= 100:
            e.append(f"{name} is missing or out of range")
    if not r.get("scenarios"):
        e.append("no scenarios were produced")
    if (r.get("stats") or {}).get("vol_1y") is None:
        e.append("volatility could not be measured")
    if r.get("errors"):
        w.append("built without: " + ", ".join(r["errors"]))
    return e, w


VALIDATORS = {"Fundamental": fundamental, "Technical": technical, "News": news, "Risk": risk}
