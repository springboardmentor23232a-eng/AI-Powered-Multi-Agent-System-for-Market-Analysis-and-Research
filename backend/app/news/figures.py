"""Pull key figures (money, percentages, EPS, reporting periods) out of a headline and summary."""

import re

from app.news.types import Figure, KeyFigures

_UNIT = {"trillion": 1e12, "tn": 1e12, "billion": 1e9, "bn": 1e9, "b": 1e9, "million": 1e6, "mn": 1e6, "m": 1e6,
         "crore": 1e7, "cr": 1e7, "lakh": 1e5, "thousand": 1e3, "k": 1e3}
_WORDS = r"trillion|tn|billion|bn|million|mn|crore|cr|lakh|thousand"
_MONEY = re.compile(
    rf"(?:[$€£₹]|rs\.?\s?|inr\s?|usd\s?)\s?(\d[\d,]*(?:\.\d+)?)\s?({_WORDS}|[bmk](?![a-z]))?"
    rf"|(\d[\d,]*(?:\.\d+)?)\s?({_WORDS})\b(?:\s?(?:dollars|rupees|usd|inr))?",
    re.IGNORECASE,
)
_PERCENT = re.compile(r"(\d+(?:\.\d+)?)\s?(?:%|per ?cent)", re.IGNORECASE)
_EPS = re.compile(
    r"\b(?:EPS|earnings per share)\b[^.\d$₹€£-]{0,25}((?:[$₹€£]|Rs\.?\s?)?\s?-?\d+(?:\.\d+)?)", re.IGNORECASE
)
_PERIOD = re.compile(
    r"\bQ[1-4](?:\s?(?:FY)?\s?'?\d{2,4})?\b|\bFY\s?'?\d{2,4}\b|\bfiscal (?:year )?\d{4}\b|"
    r"\b(?:first|second|third|fourth)[- ]quarter\b|\bH[12]\s?(?:FY)?\s?'?\d{2,4}\b",
    re.IGNORECASE,
)


def _dedupe(figures: list[Figure]) -> list[Figure]:
    seen, out = set(), []
    for f in figures:
        key = f.text.lower()
        if key not in seen:
            seen.add(key)
            out.append(f)
    return out


def extract_figures(text: str) -> KeyFigures:
    money = []
    for m in _MONEY.finditer(text):
        num, unit = (m.group(1), m.group(2)) if m.group(1) else (m.group(3), m.group(4))
        value = round(float(num.replace(",", "")) * _UNIT.get((unit or "").lower(), 1.0), 2)
        money.append(Figure(text=m.group(0).strip(), value=value))
    percentages = [Figure(text=m.group(0).strip(), value=float(m.group(1))) for m in _PERCENT.finditer(text)]
    eps = []
    for m in _EPS.finditer(text):
        digits = re.search(r"-?\d+(?:\.\d+)?", m.group(1))
        eps.append(Figure(text=f"EPS {m.group(1).strip()}", value=float(digits.group(0)) if digits else None))
    periods = list(dict.fromkeys(m.group(0).strip() for m in _PERIOD.finditer(text)))
    return KeyFigures(money=_dedupe(money), percentages=_dedupe(percentages), eps=_dedupe(eps), periods=periods)
