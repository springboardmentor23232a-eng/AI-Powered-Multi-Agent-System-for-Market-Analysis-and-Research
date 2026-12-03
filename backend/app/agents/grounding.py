"""Grounding check for LLM-written text.

Every number in an agent's explanation should come from the computed data it
was given. This finds numbers in the text that don't match any provided value
at common scales (fraction vs percent, millions, billions, crore, ...) and
roundings. Results are stored with the agent output and shown in the report.
"""

import re
from collections.abc import Iterable
from typing import Any

_NUM_RE = re.compile(r"(?<![\w.])-?\d[\d,]*\.?\d*")
_SCALES = (1, 100, 1e-3, 1e-5, 1e-6, 1e-7, 1e-9, 1e-12)


def collect_numbers(obj: Any, out: list[float]) -> None:
    if isinstance(obj, bool) or obj is None:
        return
    if isinstance(obj, (int, float)):
        out.append(float(obj))
    elif isinstance(obj, dict):
        for v in obj.values():
            collect_numbers(v, out)
    elif isinstance(obj, (list, tuple, set)):
        for v in obj:
            collect_numbers(v, out)


def ungrounded_numbers(text: str, *data: Any, extra_allowed: Iterable[float] = ()) -> list[str]:
    allowed: list[float] = list(extra_allowed)
    for d in data:
        collect_numbers(d, allowed)
    candidates = sorted({abs(v) * s for v in allowed for s in _SCALES} | {float(i) for i in range(13)})

    unmatched: list[str] = []
    for token in _NUM_RE.findall(text):
        try:
            value = abs(float(token.replace(",", "")))
        except ValueError:
            continue
        if 1900 <= value <= 2100 and value.is_integer():  # years
            continue
        if not any(abs(value - c) <= max(0.051, 0.015 * c) for c in candidates):
            unmatched.append(token)
    return sorted(set(unmatched))
