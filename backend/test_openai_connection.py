"""Standalone LLM connectivity pre-flight verification script.

Loads environment variables using python-dotenv (via app.config), supports free local
Ollama (no paid API key required) as well as OpenAI-compatible endpoints without ever
printing or exposing API keys, and verifies live reachability.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

# Ensure backend/ is on sys.path when invoked directly
_BACKEND_DIR = Path(__file__).resolve().parent
if str(_BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(_BACKEND_DIR))

from app.agents.llm_client import check_llm_connectivity
from app.config import get_settings


def _resolve_provider_and_flags(settings) -> tuple[str, bool, bool, bool, str]:
    """Read settings with getattr fallbacks for lightweight test settings stubs."""
    base_url = (
        getattr(settings, "resolved_llm_base_url", None)
        or getattr(settings, "llm_base_url", "")
        or ""
    ).strip()
    raw_provider = (getattr(settings, "llm_provider", "auto") or "auto").strip().lower()

    if hasattr(settings, "is_local_ollama"):
        is_local_ollama = bool(getattr(settings, "is_local_ollama"))
    else:
        is_local_ollama = raw_provider == "ollama" or any(
            marker in base_url.lower()
            for marker in ("11434", "ollama", "localhost:", "127.0.0.1:", "host.docker.internal:")
        )

    is_placeholder = bool(getattr(settings, "is_placeholder_llm_key", False))
    if hasattr(settings, "has_llm_config"):
        has_config = bool(getattr(settings, "has_llm_config"))
    else:
        has_config = bool(getattr(settings, "has_llm_key", False)) or is_local_ollama or bool(base_url)

    provider = (
        "ollama"
        if is_local_ollama
        else ("openai-compatible" if base_url else "openai")
    )
    return provider, is_local_ollama, is_placeholder, has_config, raw_provider


def main() -> int:
    if hasattr(get_settings, "cache_clear"):
        get_settings.cache_clear()
    settings = get_settings()

    provider, is_local_ollama, is_placeholder, has_config, raw_provider = _resolve_provider_and_flags(settings)
    model_name = getattr(settings, "llm_model", "gpt-4o-mini")

    if is_placeholder and raw_provider != "ollama":
        msg = (
            "A placeholder/masked API key was found. "
            "For 100% free local AI, set LLM_PROVIDER=ollama, LLM_BASE_URL=http://localhost:11434/v1, "
            "and LLM_MODEL=llama3.2 in backend/.env (with OPENAI_API_KEY left empty), or paste a valid secret key."
        )
        payload = {
            "status": "PLACEHOLDER_API_KEY",
            "reachable": False,
            "provider": provider,
            "model": model_name,
            "error_category": "placeholder_api_key",
            "error_message": msg,
            "message": msg,
        }
        print(json.dumps(payload, indent=2))
        return 1

    if not has_config:
        msg = (
            "No LLM provider is configured. For free local execution, set LLM_PROVIDER=ollama, "
            "LLM_BASE_URL=http://localhost:11434/v1, and LLM_MODEL=llama3.2 in backend/.env."
        )
        payload = {
            "status": "MISSING_LLM_CONFIG",
            "reachable": False,
            "provider": provider,
            "model": model_name,
            "error_category": "missing_api_key",
            "error_message": msg,
            "message": msg,
        }
        print(json.dumps(payload, indent=2))
        return 1

    result = check_llm_connectivity()
    reachable = bool(result.get("reachable"))
    resolved_provider = result.get("provider", provider)
    resolved_model = result.get("model", model_name)
    error_detail = result.get("error") or result.get("error_message")
    latency_ms = (
        result.get("duration_ms")
        if result.get("duration_ms") is not None
        else result.get("latency_ms")
    )
    status_message = (
        f"Successfully connected to {resolved_provider} model '{resolved_model}'."
        if reachable
        else (error_detail or "LLM authentication or connectivity check failed.")
    )

    payload = {
        "status": "SUCCESS" if reachable else "API_CONNECTION_FAILED",
        "reachable": reachable,
        "provider": resolved_provider,
        "is_free_local": result.get("is_free_local", is_local_ollama),
        "model": resolved_model,
        "latency_ms": latency_ms,
        "error_category": result.get("error_category"),
        "error_message": status_message,
        "message": status_message,
    }
    print(json.dumps(payload, indent=2))
    return 0 if reachable else 1


if __name__ == "__main__":
    raise SystemExit(main())
