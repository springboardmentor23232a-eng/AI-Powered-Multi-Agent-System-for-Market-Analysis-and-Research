"""Any OpenAI-compatible endpoint (Ollama by default). Every caller has a rule-based fallback."""
import json
import logging
import re

import httpx

from ..config import settings

log = logging.getLogger("llm")


def call_tool(system: str, user: str, name: str, parameters: dict) -> tuple[dict | None, int]:
    """Ask the model to call one tool. Returns (arguments or None, tokens used)."""
    if not settings.llm_base_url:
        return None, 0
    tokens = 0
    try:
        r = httpx.post(f"{settings.llm_base_url.rstrip('/')}/chat/completions", timeout=120,
                       headers={"Authorization": f"Bearer {settings.llm_api_key}"},
                       json={"model": settings.llm_model, "temperature": 0,
                             "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
                             "tools": [{"type": "function", "function": {"name": name, "parameters": parameters}}],
                             "tool_choice": {"type": "function", "function": {"name": name}}})
        r.raise_for_status()
        body = r.json()
        tokens = body.get("usage", {}).get("total_tokens", 0)
        msg = body["choices"][0]["message"]
        raw = msg["tool_calls"][0]["function"]["arguments"] if msg.get("tool_calls") else msg["content"]
        return (raw if isinstance(raw, dict) else json.loads(raw)), tokens
    except Exception as e:
        log.warning("LLM unavailable, using rule-based fallback: %s", e)
        return None, tokens


def numbers(text: str) -> set[str]:
    return {n.replace(",", "").rstrip(".") for n in re.findall(r"\d[\d,]*\.?\d*", text)}


def grounded(text: str, evidence: str) -> bool:
    """Reject generated text containing a number that is not in the evidence."""
    return numbers(text) <= numbers(evidence)
