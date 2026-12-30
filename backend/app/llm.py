"""Access to a language model (Google Gemini) and the checks that every model answer must pass before the platform uses it.

The model never supplies data. It only writes wording about results that the agents already stored, and every answer is validated:
numbers must appear in the stored data, citations must point at real sources, and advice or predictions are rejected. If no key is set,
the call fails or the answer is rejected, the caller falls back to the rule-based text, so the platform works without a model.

Settings come from environment variables only (never from code):
  GEMINI_API_KEY (or GOOGLE_API_KEY)   key from Google AI Studio
  LLM_MODEL                            default gemini-helium
  LLM_ENABLED                          set to 0 to switch the model off
  LLM_TIMEOUT                          seconds per call (default 60)
  LLM_THINKING_LEVEL                   low (default) | medium | high | xhigh. Gemini 4 thinks at "high" by default and thinking tokens use up the
                                       output limit, which can cut the JSON answer off, so this platform asks for "low"; set "off" to send nothing
  LLM_PRICE_IN / LLM_PRICE_OUT         USD per million tokens, used for the cost estimate (defaults 1.50 / 7.50)
"""
import json
import os
import re
from typing import Any, Callable, Dict, Iterable, List, Optional, Set

DEFAULT_MODEL = "gemini-helium"
ENDPOINT = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"


class LLMError(Exception):
    """The model could not be used (no key, network, API error, unreadable answer)."""


def _thinking(v: Optional[str]) -> Optional[str]:
    v = (v or "low").strip().lower()
    return None if v in ("off", "none", "default") else v


def settings() -> Dict[str, Any]:
    def f(name, default):
        try:
            return float(os.getenv(name, default))
        except ValueError:
            return float(default)
    key = (os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY") or "").strip()
    return {"key": key, "model": (os.getenv("LLM_MODEL") or DEFAULT_MODEL).strip(), "enabled": os.getenv("LLM_ENABLED", "1").strip().lower() not in ("0", "false", "no", "off"),
            "timeout": f("LLM_TIMEOUT", 60), "thinking": _thinking(os.getenv("LLM_THINKING_LEVEL")),
            "price_in": f("LLM_PRICE_IN", 1.5), "price_out": f("LLM_PRICE_OUT", 7.5)}


def available() -> bool:
    s = settings()
    return bool(s["key"]) and s["enabled"]


def status() -> Dict[str, Any]:
    """What the pages may show: whether the model is configured. The key itself is never exposed."""
    s = settings()
    return {"configured": bool(s["key"]), "enabled": s["enabled"], "active": bool(s["key"]) and s["enabled"], "model": s["model"] if s["key"] and s["enabled"] else None}


def _post(url: str, headers: Dict[str, str], body: Dict[str, Any], timeout: float) -> Dict[str, Any]:
    import httpx
    try:
        r = httpx.post(url, headers=headers, json=body, timeout=timeout)
    except httpx.HTTPError as exc:
        raise LLMError(f"The language model could not be reached ({type(exc).__name__}).")
    if r.status_code >= 400:
        try:
            detail = (r.json().get("error") or {}).get("message") or ""
        except Exception:
            detail = ""
        raise LLMError(f"The language model API returned HTTP {r.status_code}. {detail[:200]}".strip())
    try:
        return r.json()
    except ValueError:
        raise LLMError("The language model API returned an unreadable response.")


def usage_cost(prompt_tokens: int, output_tokens: int, cfg: Optional[Dict[str, Any]] = None) -> float:
    c = cfg or settings()
    return round(prompt_tokens * c["price_in"] / 1e6 + output_tokens * c["price_out"] / 1e6, 6)


def add_usage(*parts: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    tot = {"calls": 0, "prompt_tokens": 0, "output_tokens": 0, "cost_usd": 0.0}
    for p in parts:
        if p:
            for k in tot:
                tot[k] += p.get(k, 0) or 0
    tot["cost_usd"] = round(tot["cost_usd"], 6)
    return tot


def generate(system: str, prompt: str, max_tokens: int = 8192, http: Optional[Callable[..., Dict[str, Any]]] = None) -> Dict[str, Any]:
    """One JSON-mode call. Returns {"data": parsed JSON, "model", "usage"}. Raises LLMError for any problem."""
    cfg = settings()
    if not cfg["key"]:
        raise LLMError("No language model key is set (GEMINI_API_KEY).")
    if not cfg["enabled"]:
        raise LLMError("The language model is switched off (LLM_ENABLED=0).")
    gen: Dict[str, Any] = {"responseMimeType": "application/json", "temperature": 0.2, "maxOutputTokens": max_tokens}
    if cfg["thinking"]:
        gen["thinkingConfig"] = {"thinkingLevel": cfg["thinking"]}
    body = {"systemInstruction": {"parts": [{"text": system}]}, "contents": [{"role": "user", "parts": [{"text": prompt}]}], "generationConfig": gen}
    resp = (http or _post)(ENDPOINT.format(model=cfg["model"]), {"x-goog-api-key": cfg["key"], "Content-Type": "application/json"}, body, cfg["timeout"])
    try:
        cand = (resp.get("candidates") or [])[0]
        text = "".join(p.get("text", "") for p in (cand.get("content") or {}).get("parts", []) if not p.get("thought"))
    except (IndexError, AttributeError, TypeError):
        block = (resp.get("promptFeedback") or {}).get("blockReason")
        raise LLMError("The language model returned no answer" + (f" (blocked: {block})." if block else "."))
    finish = str(cand.get("finishReason") or "")
    um = resp.get("usageMetadata") or {}
    pt, ot = int(um.get("promptTokenCount") or 0), int(um.get("candidatesTokenCount") or 0) + int(um.get("thoughtsTokenCount") or 0)
    usage = {"calls": 1, "prompt_tokens": pt, "output_tokens": ot, "cost_usd": usage_cost(pt, ot, cfg)}
    try:
        data = parse_json(text)
    except ValueError:
        why = " It was cut off at the output limit (thinking tokens count towards it)." if finish.upper() == "MAX_TOKENS" else ""
        raise LLMError("The language model's answer was not valid JSON." + why) from None
    return {"data": data, "model": cfg["model"], "usage": usage}


def parse_json(text: str) -> Any:
    t = (text or "").strip()
    t = re.sub(r"^```(?:json)?\s*|\s*```$", "", t, flags=re.I).strip()
    try:
        return json.loads(t)
    except ValueError:
        m = re.search(r"\{.*\}", t, re.S)                       # tolerate a sentence around the JSON
        if not m:
            raise
        return json.loads(m.group(0))


# ------------------------------------------------------------------ guards
_DATE = re.compile(r"\b\d{4}-\d{2}-\d{2}\b")
_CITE = re.compile(r"\[(\d{1,3})\]")
_NUM = re.compile(r"(?<![\w.])[-+]?\d[\d,]*(?:\.\d+)?")
BANNED = re.compile(
    r"\b(you should (?:buy|sell|hold|invest)|we recommend|i recommend|recommend(?:s|ed)? (?:to )?(?:buy|sell|hold|investing)|(?:strong )?(?:buy|sell) (?:rating|signal|recommendation)|"
    r"price target|target price|guarantee[sd]?|risk[- ]free|safe investment|will (?:rise|fall|increase|decrease|go up|go down|outperform|underperform|reach|drop|surge|crash)|"
    r"is (?:certain|sure) to|bound to|(?:cannot|can't) lose)\b", re.I)


def numbers_in(text: str) -> List[float]:
    """Numeric values a sentence states. Dates and [n] citation markers are not counted."""
    t = _CITE.sub(" ", _DATE.sub(" ", text or ""))
    out = []
    for m in _NUM.findall(t):
        try:
            out.append(float(m.replace(",", "")))
        except ValueError:
            pass
    return out


def allowed_numbers(*sources: Any) -> Set[float]:
    """Every number that appears anywhere in the data given to the model (dates included, as their parts)."""
    s = json.dumps(sources, default=str, ensure_ascii=False)
    vals: Set[float] = set()
    for m in _NUM.findall(s):
        try:
            vals.add(float(m.replace(",", "")))
        except ValueError:
            pass
    return vals


def _decimals(text: str, x: float) -> int:
    for m in _NUM.findall(text):
        try:
            if float(m.replace(",", "")) == x:
                return len(m.split(".")[1]) if "." in m else 0
        except ValueError:
            continue
    return 0


def number_supported(x: float, text: str, allowed: Set[float]) -> bool:
    if abs(x) <= 10 and float(x).is_integer():
        return True                                             # counts such as "three analyses"
    d = _decimals(text, x)
    for a in allowed:
        for v in (a, a * 100):                                  # a ratio such as 0.153 may be written as 15.3%
            if abs(x - v) <= 1e-9 + 1e-6 * abs(v) or round(v, d) == x or round(abs(v), d) == abs(x):
                return True
    return False


def check_text(text: Any, allowed: Set[float], valid_refs: Iterable[int], max_len: int = 700) -> List[str]:
    """Problems that make a model sentence unusable. An empty list means it passed."""
    if not isinstance(text, str) or not text.strip():
        return ["empty text"]
    p: List[str] = []
    if len(text) > max_len:
        p.append("too long")
    if BANNED.search(text):
        p.append("contains advice, a prediction or a guarantee")
    refs = set(valid_refs)
    bad = [int(n) for n in _CITE.findall(text) if int(n) not in refs]
    if bad:
        p.append(f"cites sources that do not exist: {bad}")
    odd = [x for x in numbers_in(text) if not number_supported(x, text, allowed)]
    if odd:
        p.append(f"states numbers that are not in the stored data: {odd[:4]}")
    return p


def clean_refs(refs: Any, valid: Iterable[int]) -> List[int]:
    v = set(valid)
    out: List[int] = []
    for r in refs if isinstance(refs, list) else []:
        if isinstance(r, int) and not isinstance(r, bool) and r in v and r not in out:
            out.append(r)
    return out
