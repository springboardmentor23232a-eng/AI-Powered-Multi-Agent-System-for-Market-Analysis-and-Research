"""Structured OpenAI/LangChain LLM client with reachability verification, retries, and fallback telemetry."""

from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeoutError
from dataclasses import dataclass
import httpx
import json
import logging
import threading
import time
from typing import Any, Callable, Literal, Type, TypeVar, get_args, get_origin
from pydantic import BaseModel, ValidationError

from app.config import get_settings
from app.utils.security import redact_sensitive_text

logger = logging.getLogger(__name__)
T = TypeVar("T", bound=BaseModel)


def _redact_api_keys(text: str) -> str:
    """Ensure API keys, tokens, credentials, or masked key fragments are never exposed in logs or UI."""
    return redact_sensitive_text(text)


_DEADLINE_MIN_SECONDS = 0.2
_LOCAL_OLLAMA_SEMAPHORE = threading.BoundedSemaphore(1)
_ACTIVE_OLLAMA_LOCK = threading.Lock()
_ACTIVE_OLLAMA_STATE: dict[str, Any] = {
    "owner": None,
    "started_at": 0.0,
    "abandoned_workers": 0,
}

# Sequential gate for cloud providers with tight per-minute token budgets (e.g. Groq free tier).
# When settings.sequential_llm_calls is True, only one structured LLM call runs at a time,
# preventing all four agents from simultaneously exhausting the TPM quota.
_SEQUENTIAL_LLM_SEMAPHORE = threading.BoundedSemaphore(1)
_SEQUENTIAL_LLM_LOCK = threading.Lock()
_SEQUENTIAL_LLM_STATE: dict[str, Any] = {"owner": None, "started_at": 0.0}


def reset_local_ollama_gate() -> None:
    """Replace the local-Ollama concurrency semaphore and diagnostics (intended for test isolation)."""
    global _LOCAL_OLLAMA_SEMAPHORE, _SEQUENTIAL_LLM_SEMAPHORE
    _LOCAL_OLLAMA_SEMAPHORE = threading.BoundedSemaphore(1)
    _SEQUENTIAL_LLM_SEMAPHORE = threading.BoundedSemaphore(1)
    with _ACTIVE_OLLAMA_LOCK:
        _ACTIVE_OLLAMA_STATE["owner"] = None
        _ACTIVE_OLLAMA_STATE["started_at"] = 0.0
        _ACTIVE_OLLAMA_STATE["abandoned_workers"] = 0
    with _SEQUENTIAL_LLM_LOCK:
        _SEQUENTIAL_LLM_STATE["owner"] = None
        _SEQUENTIAL_LLM_STATE["started_at"] = 0.0


def _run_with_deadline(
    fn: Callable[[], Any],
    timeout_seconds: float | None = None,
    use_local_ollama_gate: bool = False,
    queue_timeout_seconds: float | None = None,
    timing_out: dict[str, float] | None = None,
    slot_owner: str = "llm_call",
) -> Any:
    """Execute fn under an enforceable wall-clock deadline.

    httpx read timeouts can be reset indefinitely by a server that accepts the
    connection and then trickles or withholds bytes (observed with a local
    Ollama endpoint), so socket-level timeouts alone are not sufficient. Every
    LLM request (structured output calls and connectivity probes) runs inside a
    single-shot worker thread and is abandoned once the deadline passes; the
    abandoned transport thread cannot block the research workflow.

    When ``use_local_ollama_gate`` is True, requests share a bounded single-slot
    semaphore acquired before execution and released inside the worker thread's
    ``finally`` block, serializing local Ollama inference and ensuring abandoned
    worker threads prevent concurrent retry/sibling overload. Queue wait time
    and actual model inference time are measured separately in ``timing_out``.
    """
    settings = get_settings()
    budget = timeout_seconds if timeout_seconds is not None else settings.llm_timeout_seconds
    budget = max(_DEADLINE_MIN_SECONDS, float(budget))

    gate: threading.BoundedSemaphore | None = None
    queue_wait_ms = 0.0
    if use_local_ollama_gate:
        gate = _LOCAL_OLLAMA_SEMAPHORE
        wait_budget = (
            max(_DEADLINE_MIN_SECONDS, float(queue_timeout_seconds))
            if queue_timeout_seconds is not None
            else max(_DEADLINE_MIN_SECONDS, budget * 2.5)
        )
        wait_started = time.perf_counter()
        acquired = gate.acquire(timeout=wait_budget)
        queue_wait_ms = round((time.perf_counter() - wait_started) * 1000.0, 2)
        if timing_out is not None:
            timing_out["queue_wait_ms"] = round(timing_out.get("queue_wait_ms", 0.0) + queue_wait_ms, 2)
        if not acquired:
            with _ACTIVE_OLLAMA_LOCK:
                active_owner = _ACTIVE_OLLAMA_STATE.get("owner") or "unknown"
                started_at = float(_ACTIVE_OLLAMA_STATE.get("started_at") or 0.0)
                abandoned = int(_ACTIVE_OLLAMA_STATE.get("abandoned_workers") or 0)
            held_s = max(0.0, time.monotonic() - started_at) if started_at else 0.0
            raise TimeoutError(
                f"Local Ollama concurrency slot remained busy past {wait_budget:.1f}s wall-clock deadline "
                f"(active_request={active_owner}, held_for={held_s:.1f}s, abandoned_workers={abandoned})."
            )
        with _ACTIVE_OLLAMA_LOCK:
            _ACTIVE_OLLAMA_STATE["owner"] = slot_owner
            _ACTIVE_OLLAMA_STATE["started_at"] = time.monotonic()

    abandoned_flag = {"value": False}

    def _guarded_fn() -> Any:
        try:
            return fn()
        finally:
            if gate is not None:
                with _ACTIVE_OLLAMA_LOCK:
                    if abandoned_flag["value"]:
                        _ACTIVE_OLLAMA_STATE["abandoned_workers"] = max(
                            0, int(_ACTIVE_OLLAMA_STATE.get("abandoned_workers") or 0) - 1
                        )
                    if _ACTIVE_OLLAMA_STATE.get("owner") == slot_owner:
                        _ACTIVE_OLLAMA_STATE["owner"] = None
                        _ACTIVE_OLLAMA_STATE["started_at"] = 0.0
                gate.release()

    executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="llm-deadline")
    submitted = False
    infer_started = time.perf_counter()
    try:
        future = executor.submit(_guarded_fn)
        submitted = True
        try:
            result = future.result(timeout=budget)
            infer_ms = round((time.perf_counter() - infer_started) * 1000.0, 2)
            if timing_out is not None:
                timing_out["inference_ms"] = round(timing_out.get("inference_ms", 0.0) + infer_ms, 2)
            return result
        except FutureTimeoutError as exc:
            infer_ms = round((time.perf_counter() - infer_started) * 1000.0, 2)
            if timing_out is not None:
                timing_out["inference_ms"] = round(timing_out.get("inference_ms", 0.0) + infer_ms, 2)
            if gate is not None:
                abandoned_flag["value"] = True
                with _ACTIVE_OLLAMA_LOCK:
                    _ACTIVE_OLLAMA_STATE["abandoned_workers"] = (
                        int(_ACTIVE_OLLAMA_STATE.get("abandoned_workers") or 0) + 1
                    )
            future.cancel()
            raise TimeoutError(
                f"LLM request exceeded the {budget:.1f}s wall-clock deadline and was abandoned "
                f"(request={slot_owner}, queue_wait={queue_wait_ms:.1f}ms, inference={infer_ms:.1f}ms)."
            ) from exc
    except TimeoutError:
        raise
    except Exception:
        infer_ms = round((time.perf_counter() - infer_started) * 1000.0, 2)
        if timing_out is not None:
            timing_out["inference_ms"] = round(timing_out.get("inference_ms", 0.0) + infer_ms, 2)
        if gate is not None and not submitted:
            with _ACTIVE_OLLAMA_LOCK:
                if _ACTIVE_OLLAMA_STATE.get("owner") == slot_owner:
                    _ACTIVE_OLLAMA_STATE["owner"] = None
                    _ACTIVE_OLLAMA_STATE["started_at"] = 0.0
            gate.release()
        raise
    finally:
        # Never wait on the abandoned worker; it dies whenever the transport yields.
        executor.shutdown(wait=False)


@dataclass
class LLMInvocationResult:
    """Detailed outcome of a structured LLM call so agents never fall back silently."""

    data: BaseModel | None
    mode: Literal["REAL_LLM", "DETERMINISTIC_FALLBACK"]
    model_name: str | None
    duration_ms: float
    retries_used: int
    validation_status: Literal["VALIDATED", "VALIDATION_FAILED", "NOT_RUN"]
    error_category: str | None = None
    error_detail: str | None = None
    queue_wait_ms: float = 0.0
    inference_ms: float = 0.0


def _classify_llm_exception(exc: Exception) -> tuple[str, str, bool]:
    """Return (error_category, redacted_message, is_retryable)."""
    name = type(exc).__name__
    raw_msg = str(exc).strip() or name
    safe_msg = _redact_api_keys(raw_msg)
    lower = f"{name} {raw_msg}".lower()

    if isinstance(exc, ValidationError) or "validationerror" in lower or "json" in lower:
        return "validation_error", f"Structured output validation failed: {safe_msg}", True
    if "authenticationerror" in lower or "invalid_api_key" in lower or "401" in lower or "incorrect api key" in lower:
        settings = get_settings()
        if settings.is_groq:
            return (
                "authentication_error",
                "Groq API authentication failed (HTTP 401). "
                "Set a valid GROQ_API_KEY from https://console.groq.com/ in backend/.env and restart.",
                False,
            )
        return (
            "authentication_error",
            "OpenAI API authentication failed (HTTP 401 invalid_api_key). "
            "Set a valid OPENAI_API_KEY from https://platform.openai.com/api-keys in backend/.env and restart the backend.",
            False,
        )
    if "ratelimiterror" in lower or "429" in lower or "rate limit" in lower or "insufficient_quota" in lower:
        settings = get_settings()
        provider = "Groq" if settings.is_groq else "OpenAI"
        return (
            "rate_limit_error",
            f"{provider} API rate limit or quota exceeded (HTTP 429): {safe_msg}",
            True,
        )
    if "timeout" in lower or isinstance(exc, TimeoutError):
        return "timeout_error", f"OpenAI API request timed out: {safe_msg}", True
    if "apiconnectionerror" in lower or "connection" in lower or "dns" in lower or "name resolution" in lower or "connecterror" in lower:
        if get_settings().is_local_ollama:
            return (
                "connection_error",
                "Local Ollama server is not reachable. Start Ollama ('ollama serve') and pull your model "
                "(e.g. 'ollama pull llama3.2'). Falling back to deterministic analysis.",
                True,
            )
        if get_settings().is_groq:
            return (
                "connection_error",
                "Groq API is not reachable. Check your network connection and that GROQ_API_KEY is valid. "
                "Falling back to deterministic analysis.",
                True,
            )
        return "connection_error", f"LLM API network connection failed: {safe_msg}", True
    if "notfounderror" in lower or "model_not_found" in lower or "404" in lower:
        return "model_error", f"Configured LLM model unavailable or not found: {safe_msg}", False
    return "unknown_error", f"LLM API error ({name}): {safe_msg}", True


def _extract_retry_after(exc: Exception) -> float | None:
    """Extract the Retry-After delay (seconds) from a rate-limit exception if the provider supplies it.

    Groq (and OpenAI) embed retry timing in the exception body or response headers.
    Returns None when no value is extractable so callers fall back to their own backoff.
    """
    # groq SDK: RateLimitError carries response headers or body with retry_after / x-ratelimit-reset-tokens
    for attr in ("response", "_response"):
        response = getattr(exc, attr, None)
        if response is None:
            continue
        # httpx / requests Response objects expose .headers as a dict-like
        headers = getattr(response, "headers", None)
        if headers:
            for header_name in ("retry-after", "x-ratelimit-reset-requests", "x-ratelimit-reset-tokens"):
                raw = headers.get(header_name)
                if raw:
                    try:
                        return float(raw)
                    except (ValueError, TypeError):
                        pass

    # Fallback: look for "try again in Xs" in the string representation
    import re
    raw_msg = str(exc)
    m = re.search(r"(?:try again in|retry after|wait)\s+([\d.]+)\s*s", raw_msg, re.IGNORECASE)
    if m:
        try:
            return float(m.group(1))
        except ValueError:
            pass
    # "X tokens per minute" / "resets in Xs" patterns
    m2 = re.search(r"resets? in ([\d.]+)\s*s", raw_msg, re.IGNORECASE)
    if m2:
        try:
            return float(m2.group(1))
        except ValueError:
            pass
    return None


def get_chat_llm(timeout_override: int | None = None, max_retries_override: int | None = None):
    """Return configured LangChain chat client (ChatGroq, ChatOpenAI for Ollama, or standard OpenAI), else None."""
    settings = get_settings()
    if not settings.has_llm_config:
        return None

    try:
        request_timeout = float(
            timeout_override if timeout_override is not None else settings.llm_timeout_seconds
        )
        max_retries = max_retries_override if max_retries_override is not None else 0

        if settings.is_groq:
            from langchain_groq import ChatGroq
            return ChatGroq(
                api_key=settings.effective_llm_api_key,
                model=settings.llm_model,
                temperature=settings.llm_temperature,
                timeout=request_timeout,
                max_retries=max_retries,
            )

        from langchain_openai import ChatOpenAI

        kwargs: dict[str, Any] = {
            "api_key": settings.resolved_llm_api_key,
            "model": settings.llm_model,
            "temperature": settings.llm_temperature,
            "timeout": httpx.Timeout(
                connect=min(5.0, request_timeout),
                read=request_timeout,
                write=request_timeout,
                pool=min(5.0, request_timeout),
            ),
            "max_retries": max_retries,
        }
        if settings.is_local_ollama and timeout_override is None:
            # Cap verbose generation on small local models so responses fit cleanly in the deadline
            kwargs["max_tokens"] = 700
        base_url = settings.resolved_llm_base_url
        if base_url:
            kwargs["base_url"] = base_url
        return ChatOpenAI(**kwargs)
    except Exception as exc:
        logger.warning("Failed to initialize LLM client: %s", _redact_api_keys(str(exc)))
        return None


def check_llm_connectivity() -> dict[str, Any]:
    """Verify whether the configured LLM (local Ollama, Groq, or API endpoint) is reachable before agent execution."""
    settings = get_settings()
    if settings.is_groq:
        provider_label = "groq"
    elif settings.is_local_ollama:
        provider_label = "ollama"
    elif settings.resolved_llm_base_url:
        provider_label = "openai-compatible"
    else:
        provider_label = "openai"

    if settings.is_placeholder_llm_key and (settings.llm_provider or "auto").strip().lower() not in {"ollama", "groq"}:
        reason = (
            "A placeholder OPENAI_API_KEY was detected. Configure free local Ollama "
            "(LLM_PROVIDER=ollama), Groq (LLM_PROVIDER=groq), or replace the key in backend/.env and restart the backend."
        )
        logger.warning("LLM pre-flight check: placeholder key rejected.")
        return {
            "configured": False,
            "reachable": False,
            "provider": provider_label,
            "is_free_local": False,
            "model": settings.llm_model,
            "duration_ms": 0.0,
            "error_category": "placeholder_api_key",
            "error": reason,
        }

    if not settings.has_llm_config:
        reason = (
            "No LLM provider is configured. Set LLM_PROVIDER=ollama with local Ollama "
            "(free/open-source) or configure an API key in backend/.env to enable REAL_LLM execution."
        )
        logger.info("LLM pre-flight check: %s", reason)
        return {
            "configured": False,
            "reachable": False,
            "provider": provider_label,
            "is_free_local": False,
            "model": settings.llm_model,
            "duration_ms": 0.0,
            "error_category": "missing_api_key",
            "error": reason,
        }

    if not settings.llm_verify_connectivity:
        return {
            "configured": True,
            "reachable": True,
            "provider": provider_label,
            "is_free_local": settings.is_local_ollama,
            "model": settings.llm_model,
            "duration_ms": 0.0,
            "error_category": None,
            "error": None,
        }

    start = time.perf_counter()
    llm = get_chat_llm(timeout_override=min(settings.llm_timeout_seconds, 12), max_retries_override=0)
    if llm is None:
        return {
            "configured": True,
            "reachable": False,
            "provider": provider_label,
            "is_free_local": settings.is_local_ollama,
            "model": settings.llm_model,
            "duration_ms": round((time.perf_counter() - start) * 1000.0, 2),
            "error_category": "client_init_error",
            "error": "Unable to initialize ChatOpenAI client.",
        }

    try:
        from langchain_core.messages import HumanMessage

        probe_timeout = min(settings.llm_timeout_seconds, 12)
        resp = _run_with_deadline(
            lambda: llm.invoke([HumanMessage(content="Reply with OK.")]),
            timeout_seconds=probe_timeout,
            use_local_ollama_gate=settings.is_local_ollama,
            queue_timeout_seconds=probe_timeout,
            slot_owner="connectivity_probe",
        )
        content = getattr(resp, "content", None)
        elapsed_ms = round((time.perf_counter() - start) * 1000.0, 2)
        if content is None or not str(content).strip():
            return {
                "configured": True,
                "reachable": False,
                "provider": provider_label,
                "is_free_local": settings.is_local_ollama,
                "model": settings.llm_model,
                "duration_ms": elapsed_ms,
                "error_category": "empty_response",
                "error": "LLM connectivity probe returned an empty response.",
            }
        logger.info("LLM connectivity verified (%s/%s in %.1f ms).", provider_label, settings.llm_model, elapsed_ms)
        return {
            "configured": True,
            "reachable": True,
            "provider": provider_label,
            "is_free_local": settings.is_local_ollama,
            "model": settings.llm_model,
            "duration_ms": elapsed_ms,
            "error_category": None,
            "error": None,
        }
    except Exception as exc:
        elapsed_ms = round((time.perf_counter() - start) * 1000.0, 2)
        cat, msg, _ = _classify_llm_exception(exc)
        logger.warning("LLM connectivity check failed [%s]: %s", cat, msg)
        return {
            "configured": True,
            "reachable": False,
            "provider": provider_label,
            "is_free_local": settings.is_local_ollama,
            "model": settings.llm_model,
            "duration_ms": elapsed_ms,
            "error_category": cat,
            "error": msg,
        }


def _is_unsupported_structured_output_error(exc: Exception) -> bool:
    """Detect errors showing the endpoint/model lacks tool-calling or json_schema structured output."""
    if isinstance(exc, (NotImplementedError, AttributeError)):
        return True
    lower = f"{type(exc).__name__} {exc}".lower()
    if any(tok in lower for tok in ("validationerror", "timeout", "401", "429", "authentication", "rate limit")):
        return False
    markers = (
        "does not support tools",
        "tool_choice",
        "tool calling",
        "tool-calling",
        "function calling",
        "with_structured_output",
        "response_format",
        "json_schema",
        "structured output",
        "unrecognized request argument",
        "tools is not supported",
    )
    return any(marker in lower for marker in markers)


def _extract_json_text(raw_content: Any) -> str:
    """Extract clean JSON text from a raw model response without inventing missing content."""
    if isinstance(raw_content, dict):
        return json.dumps(raw_content)
    if isinstance(raw_content, list):
        parts = []
        for block in raw_content:
            if isinstance(block, dict) and "text" in block:
                parts.append(str(block["text"]))
            else:
                parts.append(str(block))
        text = "\n".join(parts).strip()
    else:
        text = str(raw_content or "").strip()

    if not text:
        raise ValueError("Malformed JSON response from LLM: empty response.")

    if text.startswith("```"):
        lines = text.splitlines()
        if lines and lines[0].lstrip().startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        text = "\n".join(lines).strip()

    return text


def _format_type_hint(
    annotation: Any,
    depth: int = 0,
    field_name: str | None = None,
    enum_constraints: dict[str, tuple[str, ...]] | None = None,
) -> Any:
    """Produce a compact JSON template using single valid sample values (never pipe-separated placeholders)."""
    if depth > 3 or annotation is None:
        return "string"
    if isinstance(annotation, type) and issubclass(annotation, BaseModel):
        return {
            name: _format_type_hint(
                info.annotation,
                depth + 1,
                field_name=name,
                enum_constraints=enum_constraints,
            )
            for name, info in annotation.model_fields.items()
        }
    origin = get_origin(annotation)
    args = get_args(annotation)
    if origin is Literal and args:
        choices = tuple(str(a) for a in args)
        if enum_constraints is not None and field_name:
            enum_constraints[field_name] = choices
        # Use a single unbiased concrete valid value in the JSON example so small
        # models do not copy pipe-separated placeholders or bias toward "earnings".
        for preferred in ("general", "neutral", "Base Case"):
            if preferred in choices:
                return preferred
        return choices[0]
    if origin in (list, tuple):
        inner = (
            _format_type_hint(
                args[0],
                depth + 1,
                field_name=field_name,
                enum_constraints=enum_constraints,
            )
            if args
            else "string"
        )
        return [inner]
    if args:
        non_none = [a for a in args if a is not type(None)]
        if non_none:
            return _format_type_hint(
                non_none[0],
                depth,
                field_name=field_name,
                enum_constraints=enum_constraints,
            )
    if annotation is int:
        return 0
    if annotation is float:
        return 0.0
    if annotation is bool:
        return False
    return "Provide a concise, evidence-based statement (no placeholders)."


def _compact_schema_spec(schema_cls: Type[BaseModel]) -> str:
    """Build a concise JSON template with single valid enum examples and separate enum constraints."""
    enum_constraints: dict[str, tuple[str, ...]] = {}
    template = _format_type_hint(schema_cls, enum_constraints=enum_constraints)
    parts = [json.dumps(template, indent=2)]
    if enum_constraints:
        parts.append(
            "Allowed enum values (pick EXACTLY ONE valid value per field; NEVER combine values with '|'):"
        )
        for fname, choices in enum_constraints.items():
            parts.append(f"- {fname}: {json.dumps(list(choices))}")
    return "\n".join(parts)


def _invoke_json_fallback(
    llm: Any,
    schema_cls: Type[T],
    system_prompt: str,
    user_content: str,
    attempt_budget: float,
    use_local_ollama_gate: bool = False,
    queue_timeout_seconds: float | None = None,
    timing_out: dict[str, float] | None = None,
) -> T:
    """Invoke LLM in JSON-object / strict-JSON-prompt mode and validate against schema_cls."""
    from langchain_core.messages import HumanMessage, SystemMessage

    schema_spec = _compact_schema_spec(schema_cls)
    json_system_prompt = (
        f"{system_prompt}\n\n"
        "Return ONLY one valid JSON object matching these exact keys (no markdown fences, keep values concise; "
        "write real evidence-based explanations of at least 15 characters and NEVER output placeholder words like 'string', 'N/A', or 'TBD'):\n"
        f"{schema_spec}"
    )
    messages = [
        SystemMessage(content=json_system_prompt),
        HumanMessage(content=user_content),
    ]
    slot_owner = schema_cls.__name__

    runnable = llm
    if hasattr(llm, "bind"):
        try:
            bound = llm.bind(response_format={"type": "json_object"})
            raw_resp = _run_with_deadline(
                lambda: bound.invoke(messages),
                timeout_seconds=attempt_budget,
                use_local_ollama_gate=use_local_ollama_gate,
                queue_timeout_seconds=queue_timeout_seconds,
                timing_out=timing_out,
                slot_owner=slot_owner,
            )
        except Exception as bind_exc:
            if _is_unsupported_structured_output_error(bind_exc):
                raw_resp = _run_with_deadline(
                    lambda: runnable.invoke(messages),
                    timeout_seconds=attempt_budget,
                    use_local_ollama_gate=use_local_ollama_gate,
                    queue_timeout_seconds=queue_timeout_seconds,
                    timing_out=timing_out,
                    slot_owner=slot_owner,
                )
            else:
                raise
    else:
        raw_resp = _run_with_deadline(
            lambda: runnable.invoke(messages),
            timeout_seconds=attempt_budget,
            use_local_ollama_gate=use_local_ollama_gate,
            queue_timeout_seconds=queue_timeout_seconds,
            timing_out=timing_out,
            slot_owner=slot_owner,
        )

    content = getattr(raw_resp, "content", raw_resp)
    cleaned = _extract_json_text(content)
    try:
        parsed_obj = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Malformed JSON response from LLM: {exc}") from exc

    if not isinstance(parsed_obj, dict):
        raise ValueError(f"Expected JSON object matching {schema_cls.__name__}, got {type(parsed_obj).__name__}.")

    return schema_cls.model_validate(parsed_obj)


def invoke_structured_llm(
    schema_cls: Type[T],
    system_prompt: str,
    context_payload: dict[str, Any],
    validator_fn: Callable[[T], None] | None = None,
    preflight_status: dict[str, Any] | None = None,
) -> LLMInvocationResult:
    """Invoke LLM with Pydantic structured output, validation retries, and explicit fallback telemetry."""
    settings = get_settings()
    start = time.perf_counter()

    if settings.is_placeholder_llm_key and (settings.llm_provider or "auto").strip().lower() not in {"ollama", "groq"}:
        return LLMInvocationResult(
            data=None,
            mode="DETERMINISTIC_FALLBACK",
            model_name=None,
            duration_ms=0.0,
            retries_used=0,
            validation_status="NOT_RUN",
            error_category="placeholder_api_key",
            error_detail=(
                "Placeholder API key detected. Configure free local Ollama (LLM_PROVIDER=ollama), "
                "Groq (LLM_PROVIDER=groq), or replace the key in backend/.env."
            ),
        )

    if not settings.has_llm_config:
        return LLMInvocationResult(
            data=None,
            mode="DETERMINISTIC_FALLBACK",
            model_name=None,
            duration_ms=0.0,
            retries_used=0,
            validation_status="NOT_RUN",
            error_category="missing_api_key",
            error_detail="No LLM provider or API key is configured in backend/.env or environment variables.",
        )

    if preflight_status is not None and not preflight_status.get("reachable", True):
        return LLMInvocationResult(
            data=None,
            mode="DETERMINISTIC_FALLBACK",
            model_name=settings.llm_model,
            duration_ms=0.0,
            retries_used=0,
            validation_status="NOT_RUN",
            error_category=preflight_status.get("error_category") or "connectivity_failed",
            error_detail=preflight_status.get("error") or "OpenAI pre-flight connectivity check failed.",
        )

    llm = get_chat_llm(max_retries_override=0)
    if llm is None:
        return LLMInvocationResult(
            data=None,
            mode="DETERMINISTIC_FALLBACK",
            model_name=settings.llm_model,
            duration_ms=round((time.perf_counter() - start) * 1000.0, 2),
            retries_used=0,
            validation_status="NOT_RUN",
            error_category="client_init_error",
            error_detail="ChatOpenAI client could not be initialized.",
        )

    from langchain_core.messages import HumanMessage, SystemMessage

    is_local_ollama = settings.is_local_ollama
    is_sequential = settings.sequential_llm_calls and not is_local_ollama
    structured_llm = None
    # On local Ollama clients supporting native JSON mode (bind + invoke), avoid slow OpenAI
    # tools/function-calling emulation that frequently exceeds 45s on 3B local models.
    use_json_fallback = (
        is_local_ollama
        and callable(getattr(llm, "invoke", None))
        and callable(getattr(llm, "bind", None))
    )
    if not use_json_fallback:
        try:
            structured_llm = llm.with_structured_output(schema_cls)
        except Exception as exc:
            if _is_unsupported_structured_output_error(exc):
                # For local Ollama AND for any other provider whose client/model
                # does not support tool-calling / json_schema structured output,
                # fall through to the JSON-prompt fallback path.
                logger.info(
                    "with_structured_output unsupported for %s on %s (%s); using JSON-mode fallback.",
                    schema_cls.__name__,
                    settings.llm_model,
                    type(exc).__name__,
                )
                use_json_fallback = True
            else:
                raise

    max_attempts = max(1, 1 + settings.llm_max_retries)
    feedback_note = ""
    queue_wait_budget = max(_DEADLINE_MIN_SECONDS, float(settings.llm_timeout_seconds) * 3.0)
    overall_deadline_seconds = max(
        _DEADLINE_MIN_SECONDS,
        float(settings.llm_timeout_seconds) * (3.5 if is_local_ollama else 1.5),
    )
    timing_totals: dict[str, float] = {"queue_wait_ms": 0.0, "inference_ms": 0.0}
    last_cat = "unknown_error"
    last_msg = "LLM invocation did not produce a valid response."
    retries_used = 0

    for attempt in range(1, max_attempts + 1):
        try:
            user_content = (
                "Analyze ONLY the verified structured data below. "
                "Do NOT invent any numbers, metrics, dates, URLs, or news items. "
                "If a field is null or missing, explicitly acknowledge it is unavailable.\n\n"
                + json.dumps(context_payload, default=str)
            )
            if feedback_note:
                user_content += f"\n\nVALIDATION FEEDBACK FROM PREVIOUS ATTEMPT: {feedback_note}"

            messages = [
                SystemMessage(content=system_prompt),
                HumanMessage(content=user_content),
            ]
            # For local Ollama attempt 1, allow full per-call timeout once the
            # semaphore slot is acquired so queued parallel agents are not starved.
            if is_local_ollama and attempt == 1:
                attempt_budget = max(_DEADLINE_MIN_SECONDS, float(settings.llm_timeout_seconds))
            else:
                attempt_budget = max(
                    _DEADLINE_MIN_SECONDS,
                    min(
                        settings.llm_timeout_seconds,
                        overall_deadline_seconds - (time.perf_counter() - start),
                    ),
                )
            if use_json_fallback or structured_llm is None:
                if is_sequential:
                    # Serialise Groq calls: acquire the gate, make the call, release.
                    slot = schema_cls.__name__
                    gate_wait = max(_DEADLINE_MIN_SECONDS, attempt_budget * 4.0)
                    acquired = _SEQUENTIAL_LLM_SEMAPHORE.acquire(timeout=gate_wait)
                    if not acquired:
                        raise TimeoutError(
                            f"Sequential LLM gate timed out waiting for slot "
                            f"(schema={slot}, waited={gate_wait:.0f}s)."
                        )
                    with _SEQUENTIAL_LLM_LOCK:
                        _SEQUENTIAL_LLM_STATE["owner"] = slot
                        _SEQUENTIAL_LLM_STATE["started_at"] = time.monotonic()
                    try:
                        parsed = _invoke_json_fallback(
                            llm,
                            schema_cls,
                            system_prompt,
                            user_content,
                            attempt_budget,
                            use_local_ollama_gate=False,
                            queue_timeout_seconds=None,
                            timing_out=timing_totals,
                        )
                    finally:
                        with _SEQUENTIAL_LLM_LOCK:
                            _SEQUENTIAL_LLM_STATE["owner"] = None
                            _SEQUENTIAL_LLM_STATE["started_at"] = 0.0
                        _SEQUENTIAL_LLM_SEMAPHORE.release()
                else:
                    parsed = _invoke_json_fallback(
                        llm,
                        schema_cls,
                        system_prompt,
                        user_content,
                        attempt_budget,
                        use_local_ollama_gate=is_local_ollama,
                        queue_timeout_seconds=queue_wait_budget,
                        timing_out=timing_totals,
                    )
            else:
                try:
                    raw_result = _run_with_deadline(
                        lambda: structured_llm.invoke(messages),
                        timeout_seconds=attempt_budget,
                        use_local_ollama_gate=is_local_ollama,
                        queue_timeout_seconds=queue_wait_budget,
                        timing_out=timing_totals,
                        slot_owner=schema_cls.__name__,
                    )
                except Exception as struct_exc:
                    if _is_unsupported_structured_output_error(struct_exc):
                        logger.info(
                            "Structured/tool-calling output unsupported for %s on %s (%s); switching to JSON-mode fallback.",
                            schema_cls.__name__,
                            settings.llm_model,
                            type(struct_exc).__name__,
                        )
                        use_json_fallback = True
                        remaining_budget = max(_DEADLINE_MIN_SECONDS, float(settings.llm_timeout_seconds))
                        if is_sequential:
                            slot = schema_cls.__name__
                            gate_wait = max(_DEADLINE_MIN_SECONDS, remaining_budget * 4.0)
                            acquired = _SEQUENTIAL_LLM_SEMAPHORE.acquire(timeout=gate_wait)
                            if not acquired:
                                raise TimeoutError(
                                    f"Sequential LLM gate timed out waiting for slot "
                                    f"(schema={slot}, waited={gate_wait:.0f}s)."
                                )
                            with _SEQUENTIAL_LLM_LOCK:
                                _SEQUENTIAL_LLM_STATE["owner"] = slot
                                _SEQUENTIAL_LLM_STATE["started_at"] = time.monotonic()
                            try:
                                parsed = _invoke_json_fallback(
                                    llm, schema_cls, system_prompt, user_content, remaining_budget,
                                    use_local_ollama_gate=False, queue_timeout_seconds=None,
                                    timing_out=timing_totals,
                                )
                            finally:
                                with _SEQUENTIAL_LLM_LOCK:
                                    _SEQUENTIAL_LLM_STATE["owner"] = None
                                    _SEQUENTIAL_LLM_STATE["started_at"] = 0.0
                                _SEQUENTIAL_LLM_SEMAPHORE.release()
                        else:
                            parsed = _invoke_json_fallback(
                                llm, schema_cls, system_prompt, user_content, remaining_budget,
                                use_local_ollama_gate=is_local_ollama,
                                queue_timeout_seconds=queue_wait_budget, timing_out=timing_totals,
                            )
                    else:
                        raise
                else:
                    if raw_result is None and is_local_ollama:
                        logger.info(
                            "Local Ollama structured output returned None for %s; switching to validated JSON-mode fallback.",
                            schema_cls.__name__,
                        )
                        use_json_fallback = True
                        remaining_budget = max(_DEADLINE_MIN_SECONDS, float(settings.llm_timeout_seconds))
                        parsed = _invoke_json_fallback(
                            llm,
                            schema_cls,
                            system_prompt,
                            user_content,
                            remaining_budget,
                            use_local_ollama_gate=is_local_ollama,
                            queue_timeout_seconds=queue_wait_budget,
                            timing_out=timing_totals,
                        )
                    elif isinstance(raw_result, schema_cls):
                        parsed = raw_result
                    elif isinstance(raw_result, dict):
                        parsed = schema_cls.model_validate(raw_result)
                    else:
                        raise ValueError(f"Unexpected structured response type: {type(raw_result).__name__}")

            if validator_fn is not None:
                validator_fn(parsed)

            elapsed_ms = round((time.perf_counter() - start) * 1000.0, 2)
            logger.info(
                "Structured LLM call (%s via %s, json_fallback=%s) succeeded on attempt %d/%d "
                "(queue_wait=%.1f ms, inference=%.1f ms, total=%.1f ms).",
                schema_cls.__name__,
                settings.llm_model,
                use_json_fallback,
                attempt,
                max_attempts,
                timing_totals["queue_wait_ms"],
                timing_totals["inference_ms"],
                elapsed_ms,
            )
            return LLMInvocationResult(
                data=parsed,
                mode="REAL_LLM",
                model_name=settings.llm_model,
                duration_ms=elapsed_ms,
                retries_used=retries_used,
                validation_status="VALIDATED",
                error_category=None,
                error_detail=None,
                queue_wait_ms=timing_totals["queue_wait_ms"],
                inference_ms=timing_totals["inference_ms"],
            )
        except ValueError as val_exc:
            last_cat = "unsupported_claim_error" if "unsupported" in str(val_exc).lower() else "validation_error"
            last_msg = _redact_api_keys(str(val_exc))
            enum_hint = (
                " For enum fields, pick EXACTLY ONE allowed value and NEVER return pipe-separated choices like 'a|b'."
                if ("literal_error" in last_msg or "|" in last_msg)
                else ""
            )
            feedback_note = (
                f"{last_msg}.{enum_hint} Return strictly valid structured fields matching {schema_cls.__name__} "
                "using only verified numbers from the input."
            )
            logger.warning(
                "LLM output validation failed for %s (attempt %d/%d): %s",
                schema_cls.__name__,
                attempt,
                max_attempts,
                last_msg,
            )
            if (
                attempt < max_attempts
                and time.perf_counter() - start <= overall_deadline_seconds
            ):
                retries_used += 1
                continue
        except Exception as exc:
            cat, msg, retryable = _classify_llm_exception(exc)
            last_cat, last_msg = cat, msg
            logger.warning(
                "LLM invocation failed for %s [%s] (attempt %d/%d): %s",
                schema_cls.__name__,
                cat,
                attempt,
                max_attempts,
                msg,
            )
            if (
                not retryable
                or (is_local_ollama and cat == "timeout_error")
                or attempt >= max_attempts
                or time.perf_counter() - start > overall_deadline_seconds
            ):
                break
            retries_used += 1
            if cat == "rate_limit_error":
                # Respect Retry-After when the provider supplies it; otherwise use
                # capped exponential backoff (2s, 4s … capped at 60s).
                retry_after = _extract_retry_after(exc)
                if retry_after is not None:
                    sleep_s = min(retry_after, 90.0)
                    logger.info(
                        "Rate limit hit for %s — sleeping %.1fs (Retry-After from provider).",
                        schema_cls.__name__, sleep_s,
                    )
                else:
                    sleep_s = min(60.0, 2.0 ** attempt)
                    logger.info(
                        "Rate limit hit for %s — sleeping %.1fs (exponential backoff attempt %d).",
                        schema_cls.__name__, sleep_s, attempt,
                    )
                time.sleep(sleep_s)

    elapsed_ms = round((time.perf_counter() - start) * 1000.0, 2)
    final_validation_status = (
        # Structured output was returned but failed schema/validator checks after retries.
        "VALIDATION_FAILED"
        if last_cat in ("validation_error", "unsupported_claim_error")
        # The structured-output path never ran to completion (auth, network, model errors).
        else "NOT_RUN"
    )
    return LLMInvocationResult(
        data=None,
        mode="DETERMINISTIC_FALLBACK",
        model_name=settings.llm_model,
        duration_ms=elapsed_ms,
        retries_used=retries_used,
        validation_status=final_validation_status,
        error_category=last_cat,
        error_detail=last_msg,
        queue_wait_ms=timing_totals["queue_wait_ms"],
        inference_ms=timing_totals["inference_ms"],
    )
