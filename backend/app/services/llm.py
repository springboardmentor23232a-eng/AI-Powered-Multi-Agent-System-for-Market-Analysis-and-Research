"""LLM access. The LLM writes words only: it never computes, retrieves or decides.

TemplateLLM is deterministic and offline (default, used in tests and when no key is set).
AnthropicLLM is an optional adapter; its output is rejected if it contains any number that
was not in the facts it was given, in which case the template text is used instead.
"""
import json
import random
import re
import threading
import time
from typing import Literal, Protocol

import httpx
from pydantic import BaseModel, Field, ValidationError

from app.core.config import settings


class LLMError(RuntimeError):
    """Base error for LLM provider failures."""

    def __init__(self, message: str, input_tokens: int | None = None, output_tokens: int | None = None):
        super().__init__(message)
        self.input_tokens = input_tokens
        self.output_tokens = output_tokens


class LLMConfigurationError(LLMError):
    """Raised when LLM provider configuration, API key, or model ID is invalid."""


class LLMProviderError(LLMError):
    """Raised when the configured LLM provider fails after bounded retries."""


class LLMQuotaError(LLMProviderError):
    """Raised when the LLM provider rate limit or quota (429 / RESOURCE_EXHAUSTED) is exhausted."""


class _SummaryResponse(BaseModel):
    summary: str = Field(min_length=1, max_length=2000)


class _SentimentResponse(BaseModel):
    labels: list[Literal["positive", "negative", "neutral"]]

POSITIVE = ("surge", "jump", "gain", "beat", "record", "growth", "upgrade", "win", "strong", "rise", "profit up", "outperform")
NEGATIVE = ("fall", "drop", "loss", "probe", "penalty", "downgrade", "fraud", "slump", "decline", "cut", "weak",
            "plunge", "ban", "fine", "miss", "slide", "investigation")


_NEGATION_PREFIX = r"(?:\b(?:not|no|never|without|fails?\s+to|failed\s+to)\s+)"
_INFLECT = r"(?:s|es|ed|ing)?"
_POS_RE = re.compile(r"\b(?:" + "|".join(re.escape(w) for w in POSITIVE) + r")" + _INFLECT + r"\b", re.IGNORECASE)
_NEG_RE = re.compile(r"\b(?:" + "|".join(re.escape(w) for w in NEGATIVE) + r")" + _INFLECT + r"\b", re.IGNORECASE)
_NEGATED_POS_RE = re.compile(_NEGATION_PREFIX + r"(?:" + "|".join(re.escape(w) for w in POSITIVE) + r")" + _INFLECT + r"\b", re.IGNORECASE)
_NEGATED_NEG_RE = re.compile(_NEGATION_PREFIX + r"(?:" + "|".join(re.escape(w) for w in NEGATIVE) + r")" + _INFLECT + r"\b", re.IGNORECASE)


class LLMClient(Protocol):
    tokens_used: int | None

    def summarize(self, agent: str, facts: dict[str, str]) -> str: ...

    def classify_sentiment(self, headlines: list[str]) -> list[str]: ...


# Auditable Anthropic API pricing (USD per 1M tokens).
# Source: Anthropic Platform Docs (https://docs.anthropic.com/en/docs/about-claude/pricing
# and https://docs.anthropic.com/en/docs/about-claude/model-deprecations).
# Retired models are retained strictly for historical record lookup; unknown models return cost_usd=None.
_ANTHROPIC_PRICING_URL = "https://docs.anthropic.com/en/docs/about-claude/pricing"
_ANTHROPIC_DEPRECATIONS_URL = "https://docs.anthropic.com/en/docs/about-claude/model-deprecations"

MODEL_PRICING_PER_MTOK: dict[str, dict[str, float | str]] = {
    "claude-sonnet-5-5": {
        "input": 2.00,
        "output": 10.00,
        "currency": "USD",
        "unit": "per_1M_tokens",
        "status": "active",
        "effective_date": "2026-06-15",
        "source_url": _ANTHROPIC_PRICING_URL,
    },
    "claude-sonnet-5": {
        "input": 2.00,
        "output": 10.00,
        "currency": "USD",
        "unit": "per_1M_tokens",
        "status": "legacy",
        "effective_date": "2026-01-01",
        "source_url": _ANTHROPIC_PRICING_URL,
    },
    "claude-3-5-sonnet-20241022": {
        "input": 3.00,
        "output": 15.00,
        "currency": "USD",
        "unit": "per_1M_tokens",
        "status": "retired",
        "effective_date": "2024-10-22",
        "source_url": _ANTHROPIC_DEPRECATIONS_URL,
    },
    "claude-3-5-haiku-20241022": {
        "input": 1.00,
        "output": 5.00,
        "currency": "USD",
        "unit": "per_1M_tokens",
        "status": "retired",
        "effective_date": "2024-10-22",
        "source_url": _ANTHROPIC_DEPRECATIONS_URL,
    },
    "claude-sonnet-4-20250514": {
        "input": 3.00,
        "output": 15.00,
        "currency": "USD",
        "unit": "per_1M_tokens",
        "status": "retired",
        "effective_date": "2025-05-22",
        "source_url": _ANTHROPIC_DEPRECATIONS_URL,
    },
    "claude-opus-4-20250514": {
        "input": 15.00,
        "output": 75.00,
        "currency": "USD",
        "unit": "per_1M_tokens",
        "status": "retired",
        "effective_date": "2025-05-22",
        "source_url": _ANTHROPIC_DEPRECATIONS_URL,
    },
}


def compute_cost_usd(model: str | None, input_tokens: int | None, output_tokens: int | None) -> float | None:
    """Calculate USD cost only when model pricing and both input/output token counts are known."""
    if not model or input_tokens is None or output_tokens is None:
        return None
    pricing = MODEL_PRICING_PER_MTOK.get(model)
    if not pricing:
        return None
    cost = (input_tokens * float(pricing["input"]) + output_tokens * float(pricing["output"])) / 1_000_000.0
    return round(cost, 6)


class TemplateLLM:
    provider = "template"
    tokens_used = 0
    input_tokens = 0
    output_tokens = 0
    cost_usd: float | None = None
    model: str | None = None

    def summarize(self, agent: str, facts: dict[str, str]) -> str:
        if not facts:
            return f"No {agent} figures were available."
        parts = "; ".join(f"{k.replace('_', ' ')}: {v}" for k, v in facts.items())
        return f"{agent.capitalize()} findings. {parts}."

    def classify_sentiment(self, headlines: list[str]) -> list[str]:
        out = []
        for h in headlines:
            text = (h or "").strip()
            if not text:
                out.append("neutral")
                continue
            negated_pos = len(_NEGATED_POS_RE.findall(text))
            negated_neg = len(_NEGATED_NEG_RE.findall(text))
            pos = len(_POS_RE.findall(text)) - negated_pos + negated_neg
            neg = len(_NEG_RE.findall(text)) - negated_neg + negated_pos
            out.append("positive" if pos > neg else "negative" if neg > pos else "neutral")
        return out


_NUM = re.compile(r"\d+(?:[.,]\d+)*")


def numbers_grounded(text: str, facts: dict[str, str]) -> bool:
    """True if every number in `text` appears in the formatted facts."""
    allowed = set(_NUM.findall(" ".join(facts.values())))
    return all(n in allowed for n in _NUM.findall(text))


class AnthropicLLM:
    """Unverified against the live API in this repo; failures fall back to TemplateLLM output."""

    provider = "anthropic"

    def __init__(self, api_key: str, model: str | None = None, fallback: TemplateLLM | None = None):
        self.api_key, self.model = api_key, model or settings.llm_model
        self.fallback = fallback or TemplateLLM()
        self._lock = threading.Lock()
        self.tokens_used = 0
        self.input_tokens = 0
        self.output_tokens = 0

    def _call_with_usage(self, system: str, prompt: str, max_tokens: int = 400) -> tuple[str, int | None, int | None]:
        r = httpx.post(
            "https://api.anthropic.com/v1/messages", timeout=60,
            headers={"x-api-key": self.api_key, "anthropic-version": "2023-06-01", "content-type": "application/json"},
            json={"model": self.model, "max_tokens": max_tokens, "system": system,
                  "messages": [{"role": "user", "content": prompt}]})
        r.raise_for_status()
        body = r.json()
        usage = body.get("usage")
        in_tok: int | None = None
        out_tok: int | None = None
        if isinstance(usage, dict) and "input_tokens" in usage and "output_tokens" in usage:
            in_tok = int(usage["input_tokens"])
            out_tok = int(usage["output_tokens"])
            with self._lock:
                self.input_tokens += in_tok
                self.output_tokens += out_tok
                self.tokens_used += in_tok + out_tok
        text = "".join(b.get("text", "") for b in body["content"] if b.get("type") == "text").strip()
        return text, in_tok, out_tok

    def _call(self, system: str, prompt: str, max_tokens: int = 400) -> str:
        text, _, _ = self._call_with_usage(system, prompt, max_tokens=max_tokens)
        return text

    def _summarize_with_usage(self, agent: str, facts: dict[str, str]) -> tuple[str, int | None, int | None]:
        try:
            text, in_tok, out_tok = self._call_with_usage(
                "You write 2-3 sentence equity research summaries. Use ONLY the figures provided. "
                "Do not introduce any other number, date, fact, forecast or advice.",
                f"Agent: {agent}\nFacts: {json.dumps(facts)}")
            if text and numbers_grounded(text, facts):
                return text, in_tok, out_tok
            return self.fallback.summarize(agent, facts), in_tok, out_tok
        except (httpx.HTTPError, KeyError, ValueError):
            return self.fallback.summarize(agent, facts), 0, 0

    def summarize(self, agent: str, facts: dict[str, str]) -> str:
        text, _, _ = self._summarize_with_usage(agent, facts)
        return text

    def _classify_sentiment_with_usage(self, headlines: list[str]) -> tuple[list[str], int | None, int | None]:
        try:
            raw, in_tok, out_tok = self._call_with_usage(
                "Classify each headline's sentiment for the named company's investors. "
                'Reply with only a JSON array of "positive", "negative" or "neutral", one per headline, in order.',
                json.dumps(headlines))
            labels = json.loads(raw)
            if (isinstance(labels, list) and len(labels) == len(headlines)
                    and all(x in ("positive", "negative", "neutral") for x in labels)):
                return labels, in_tok, out_tok
            return self.fallback.classify_sentiment(headlines), in_tok, out_tok
        except (httpx.HTTPError, KeyError, ValueError):
            return self.fallback.classify_sentiment(headlines), 0, 0

    def classify_sentiment(self, headlines: list[str]) -> list[str]:
        labels, _, _ = self._classify_sentiment_with_usage(headlines)
        return labels


class ScopedLLMClient:
    """Concurrency-safe per-agent proxy that attributes actual provider token usage without double-counting."""

    def __init__(self, base: LLMClient):
        self._base = base
        self._lock = threading.Lock()
        self.provider: str | None = getattr(base, "provider", None)
        self.model: str | None = getattr(base, "model", None)
        self._known_input = 0
        self._known_output = 0
        self._has_known = False
        self._has_unknown = False

    def _record(self, in_tok: int | None, out_tok: int | None) -> None:
        with self._lock:
            if in_tok is None or out_tok is None:
                self._has_unknown = True
            else:
                self._known_input += in_tok
                self._known_output += out_tok
                self._has_known = True

    @property
    def input_tokens(self) -> int | None:
        with self._lock:
            if self._has_unknown and not self._has_known:
                return None
            return self._known_input if self._has_known else (0 if isinstance(self._base, TemplateLLM) else None)

    @property
    def output_tokens(self) -> int | None:
        with self._lock:
            if self._has_unknown and not self._has_known:
                return None
            return self._known_output if self._has_known else (0 if isinstance(self._base, TemplateLLM) else None)

    @property
    def tokens_used(self) -> int | None:
        in_t, out_t = self.input_tokens, self.output_tokens
        if in_t is None or out_t is None:
            return None
        return in_t + out_t

    @property
    def cost_usd(self) -> float | None:
        if self._has_unknown or self.provider in ("gemini", "template"):
            return None
        return compute_cost_usd(self.model, self.input_tokens, self.output_tokens)

    def summarize(self, agent: str, facts: dict[str, str]) -> str:
        if hasattr(self._base, "_summarize_with_usage"):
            try:
                text, in_tok, out_tok = self._base._summarize_with_usage(agent, facts)  # type: ignore[attr-defined]
            except LLMError as exc:
                if exc.input_tokens is not None or exc.output_tokens is not None:
                    self._record(exc.input_tokens, exc.output_tokens)
                raise
            self._record(in_tok, out_tok)
            return text
        text = self._base.summarize(agent, facts)
        if isinstance(self._base, TemplateLLM):
            self._record(0, 0)
        else:
            self._record(None, None)
        return text

    def classify_sentiment(self, headlines: list[str]) -> list[str]:
        if hasattr(self._base, "_classify_sentiment_with_usage"):
            try:
                labels, in_tok, out_tok = self._base._classify_sentiment_with_usage(headlines)  # type: ignore[attr-defined]
            except LLMError as exc:
                if exc.input_tokens is not None or exc.output_tokens is not None:
                    self._record(exc.input_tokens, exc.output_tokens)
                raise
            self._record(in_tok, out_tok)
            return labels
        labels = self._base.classify_sentiment(headlines)
        if isinstance(self._base, TemplateLLM):
            self._record(0, 0)
        else:
            self._record(None, None)
        return labels


class GeminiLLM:
    """Primary live LLM provider using the official Google Gen AI SDK (`google-genai`)."""

    provider = "gemini"

    def __init__(
        self,
        api_key: str,
        model: str | None = None,
        timeout_seconds: int | None = None,
        max_retries: int | None = None,
        backoff_seconds: float = 1.0,
        client: object | None = None,
    ):
        self.api_key = (api_key or "").strip()
        if not self.api_key:
            raise LLMConfigurationError(
                "LLM_PROVIDER='gemini' requires GEMINI_API_KEY to be set "
                "(or set LLM_PROVIDER=template for offline deterministic mode)."
            )
        self.model = (model or settings.gemini_model or "").strip()
        if not self.model or not self.model.startswith("gemini-"):
            raise LLMConfigurationError(
                f"Unsupported Gemini model identifier '{self.model}'. Expected a 'gemini-*' model ID."
            )
        self.timeout_seconds = timeout_seconds if timeout_seconds is not None else settings.llm_timeout_seconds
        self.max_retries = max_retries if max_retries is not None else settings.llm_max_retries
        self.backoff_seconds = backoff_seconds
        self._lock = threading.Lock()
        self.tokens_used = 0
        self.input_tokens = 0
        self.output_tokens = 0
        if client is not None:
            self._client = client
        else:
            from google import genai
            from google.genai import types

            self._client = genai.Client(
                api_key=self.api_key,
                http_options=types.HttpOptions(
                    timeout=int(self.timeout_seconds * 1000),
                    retry_options=types.HttpRetryOptions(attempts=1),
                ),
            )

    @staticmethod
    def _parse_retry_delay_seconds(exc: Exception) -> float | None:
        text = str(exc)
        for pat in (
            r"""['"]?retryDelay['"]?\s*[:=]\s*['"]?(\d+(?:\.\d+)?)s['"]?""",
            r"please retry in\s+(\d+(?:\.\d+)?)s",
            r"retry[- ]after[:\s]+(\d+(?:\.\d+)?)",
        ):
            m = re.search(pat, text, re.IGNORECASE)
            if m:
                return float(m.group(1))
        return None

    @staticmethod
    def _is_exhausted_quota(exc: Exception) -> bool:
        low = str(exc).lower()
        return any(k in low for k in ("perday", "requestsperday", "generate_requests_per_day", "daily", "limit: 0"))

    def _sanitize_error(self, exc: Exception) -> str:
        msg = f"{type(exc).__name__}: {exc}"
        if self.api_key:
            msg = msg.replace(self.api_key, "[REDACTED]")
        return msg[:300]

    def _call_structured(
        self,
        *,
        system: str,
        prompt: str,
        schema: type[BaseModel],
        validator=None,
    ) -> tuple[BaseModel, int | None, int | None]:
        from google.genai import types

        total_in = 0
        total_out = 0
        has_known = False
        has_unknown = False
        last_exc: Exception | None = None
        deadline = time.monotonic() + max(1.0, float(self.timeout_seconds))

        for attempt in range(self.max_retries + 1):
            try:
                resp = self._client.models.generate_content(
                    model=self.model,
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        system_instruction=system,
                        response_mime_type="application/json",
                        response_schema=schema,
                        temperature=0.1,
                    ),
                )
                um = getattr(resp, "usage_metadata", None)
                in_tok = getattr(um, "prompt_token_count", None) if um is not None else None
                out_tok = getattr(um, "candidates_token_count", None) if um is not None else None
                if isinstance(in_tok, int) and isinstance(out_tok, int):
                    total_in += in_tok
                    total_out += out_tok
                    has_known = True
                    with self._lock:
                        self.input_tokens += in_tok
                        self.output_tokens += out_tok
                        self.tokens_used += in_tok + out_tok
                else:
                    has_unknown = True

                raw_text = (getattr(resp, "text", None) or "").strip()
                if not raw_text:
                    raise ValueError("Empty structured response from Gemini")
                parsed = schema.model_validate_json(raw_text)
                if validator is not None and not validator(parsed):
                    raise ValueError("Structured response failed grounding or length validation")
                ret_in = None if (has_unknown and not has_known) else (total_in if has_known else None)
                ret_out = None if (has_unknown and not has_known) else (total_out if has_known else None)
                return parsed, ret_in, ret_out
            except Exception as exc:  # noqa: BLE001
                last_exc = exc
                low = str(exc).lower()
                code = getattr(exc, "code", None) or getattr(exc, "status_code", None)
                if code in (401, 403) or any(k in low for k in ("401", "403", "api_key_invalid", "permission_denied", "unauthenticated")):
                    raise LLMConfigurationError(
                        f"Gemini authentication/access error ({code or '401/403'}). Verify GEMINI_API_KEY.",
                        input_tokens=total_in if has_known else None,
                        output_tokens=total_out if has_known else None,
                    ) from exc
                if code == 404 or "not_found" in low or ("model" in low and "not found" in low):
                    raise LLMConfigurationError(
                        f"Configured Gemini model '{self.model}' was not found or is unsupported.",
                        input_tokens=total_in if has_known else None,
                        output_tokens=total_out if has_known else None,
                    ) from exc
                is_429 = code == 429 or "429" in low or "resource_exhausted" in low or "quota" in low
                if is_429 and self._is_exhausted_quota(exc):
                    break
                if attempt < self.max_retries:
                    retry_delay = self._parse_retry_delay_seconds(exc)
                    if retry_delay is not None:
                        wait_s = retry_delay
                    elif self.backoff_seconds > 0:
                        base_wait = min(15.0, self.backoff_seconds * (2 ** attempt))
                        wait_s = base_wait * random.uniform(0.5, 1.5)
                    else:
                        wait_s = 0.0
                    remaining = deadline - time.monotonic()
                    if wait_s > remaining:
                        break
                    if wait_s > 0:
                        time.sleep(wait_s)

        assert last_exc is not None
        low = str(last_exc).lower()
        code = getattr(last_exc, "code", None) or getattr(last_exc, "status_code", None)
        err_in = total_in if has_known else None
        err_out = total_out if has_known else None
        if code == 429 or "429" in low or "resource_exhausted" in low or "quota" in low:
            raise LLMQuotaError(
                "Gemini free-tier quota or rate limit exceeded (429). Please retry later.",
                input_tokens=err_in,
                output_tokens=err_out,
            ) from last_exc
        if isinstance(last_exc, (ValidationError, ValueError, json.JSONDecodeError)):
            raise LLMProviderError(
                f"Gemini returned invalid or ungrounded structured output: {self._sanitize_error(last_exc)}",
                input_tokens=err_in,
                output_tokens=err_out,
            ) from last_exc
        raise LLMProviderError(
            f"Gemini request failed: {self._sanitize_error(last_exc)}",
            input_tokens=err_in,
            output_tokens=err_out,
        ) from last_exc

    def _summarize_with_usage(self, agent: str, facts: dict[str, str]) -> tuple[str, int | None, int | None]:
        parsed, in_tok, out_tok = self._call_structured(
            system=(
                "You write concise 2-3 sentence equity research summaries. Use ONLY the figures provided. "
                "Do not introduce any other number, date, fact, forecast or investment advice."
            ),
            prompt=json.dumps({"agent": agent, "facts": facts}),
            schema=_SummaryResponse,
            validator=lambda p: bool(p.summary.strip()) and numbers_grounded(p.summary, facts),
        )
        return parsed.summary.strip(), in_tok, out_tok  # type: ignore[attr-defined]

    def summarize(self, agent: str, facts: dict[str, str]) -> str:
        text, _, _ = self._summarize_with_usage(agent, facts)
        return text

    def _classify_sentiment_with_usage(self, headlines: list[str]) -> tuple[list[str], int | None, int | None]:
        if not headlines:
            return [], 0, 0
        parsed, in_tok, out_tok = self._call_structured(
            system=(
                "Classify each financial headline's sentiment for the named company's investors as "
                "'positive', 'negative', or 'neutral'. Return one label per headline in exact order."
            ),
            prompt=json.dumps({"headlines": headlines}),
            schema=_SentimentResponse,
            validator=lambda p: len(p.labels) == len(headlines),
        )
        return list(parsed.labels), in_tok, out_tok  # type: ignore[attr-defined]

    def classify_sentiment(self, headlines: list[str]) -> list[str]:
        labels, _, _ = self._classify_sentiment_with_usage(headlines)
        return labels


def build_llm() -> LLMClient:
    provider = (settings.llm_provider or "gemini").strip().lower()
    if provider == "gemini":
        return GeminiLLM(
            api_key=settings.gemini_api_key,
            model=settings.gemini_model,
            timeout_seconds=settings.llm_timeout_seconds,
            max_retries=settings.llm_max_retries,
        )
    if provider == "anthropic":
        if not (settings.llm_api_key or "").strip():
            raise LLMConfigurationError("LLM_PROVIDER='anthropic' requires LLM_API_KEY to be set.")
        return AnthropicLLM(settings.llm_api_key)
    if provider == "template":
        return TemplateLLM()
    raise LLMConfigurationError(
        f"Unsupported LLM_PROVIDER '{settings.llm_provider}'. Expected 'gemini', 'anthropic', or 'template'."
    )


def safe_llm_summarize(llm: LLMClient, agent: str, facts: dict[str, str], limitations: list[str]) -> tuple[str, bool]:
    """Run LLM summarization while preserving deterministic agent results if the LLM is unavailable."""
    try:
        return llm.summarize(agent, facts), True
    except LLMError as exc:
        limitations.append(f"LLM interpretation unavailable: {exc}")
        return f"{agent.capitalize()} AI interpretation unavailable: {exc}", False


def safe_llm_classify_sentiment(llm: LLMClient, headlines: list[str], limitations: list[str]) -> list[str]:
    """Run LLM sentiment classification while preserving deterministic event extraction if unavailable."""
    if not headlines:
        return []
    try:
        labels = llm.classify_sentiment(headlines)
        if len(labels) == len(headlines):
            return labels
        limitations.append("LLM sentiment classification returned mismatched length; marked unavailable.")
        return ["unavailable"] * len(headlines)
    except LLMError as exc:
        limitations.append(f"LLM sentiment classification unavailable: {exc}")
        return ["unavailable"] * len(headlines)
