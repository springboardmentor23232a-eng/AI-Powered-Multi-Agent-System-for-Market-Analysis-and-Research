"""Thin wrapper around the Gemini API (google-genai SDK) for structured JSON output."""

import logging
from typing import Protocol, TypeVar

from pydantic import BaseModel

from app.config import get_settings

log = logging.getLogger(__name__)
M = TypeVar("M", bound=BaseModel)


class LLMError(Exception):
    pass


class StructuredLLM(Protocol):
    model_name: str

    def generate(self, system: str, prompt: str, schema: type[M]) -> M: ...


class GeminiLLM:
    def __init__(self, api_key: str, model: str):
        from google import genai  # imported lazily so the app runs without the SDK configured

        self._genai = genai
        self._client = genai.Client(api_key=api_key)
        self.model_name = model

    def generate(self, system: str, prompt: str, schema: type[M]) -> M:
        from google.genai import types

        try:
            response = self._client.models.generate_content(
                model=self.model_name,
                contents=prompt,
                config=types.GenerateContentConfig(
                    system_instruction=system,
                    temperature=0.2,
                    response_mime_type="application/json",
                    response_schema=schema,
                ),
            )
        except Exception as exc:
            raise LLMError(f"Gemini request failed: {exc}") from exc

        parsed = getattr(response, "parsed", None)
        try:
            if isinstance(parsed, schema):
                return parsed
            if parsed is not None:
                return schema.model_validate(parsed)
            return schema.model_validate_json(response.text or "")
        except Exception as exc:
            raise LLMError(f"Gemini returned output that does not match the schema: {exc}") from exc


def get_llm() -> StructuredLLM | None:
    """Return the configured LLM, or None when no API key is set (agents then use rule-based text)."""
    settings = get_settings()
    if not settings.gemini_api_key:
        return None
    try:
        return GeminiLLM(api_key=settings.gemini_api_key, model=settings.gemini_model)
    except ImportError:  # the Vercel bundle leaves the SDK out (size); add google-genai to requirements.txt to use a key there
        log.warning("GEMINI_API_KEY is set but the google-genai package is not installed; using rule-based text")
        return None
