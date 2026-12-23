"""Optional language model for the report's executive summary (Module 8).

Works with any service that offers the common "chat completions" HTTP API
(many hosted services do, and so do local model servers). Without LLM_BASE_URL
and LLM_MODEL the app writes the summary with fixed rules, so no key or budget
is needed. The API key is only read from the environment.
"""

import json
import logging
import urllib.request
from functools import lru_cache
from typing import Protocol

from app.core.config import get_settings

logger = logging.getLogger(__name__)


class LanguageModelError(Exception):
    pass


class LanguageModel(Protocol):
    name: str

    def complete(self, system: str, user: str) -> str: ...


class ChatCompletionsModel:
    def __init__(self, base_url: str, model: str, api_key: str = "", timeout: float = 30):
        self.url = base_url.rstrip("/") + "/chat/completions"
        self.name = model
        self.api_key = api_key
        self.timeout = timeout

    def complete(self, system: str, user: str) -> str:
        body = {"model": self.name, "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        request = urllib.request.Request(self.url, data=json.dumps(body).encode(), headers=headers)
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                text = json.loads(response.read())["choices"][0]["message"]["content"]
        except Exception as exc:
            # Only the error type is logged: messages could contain request details.
            logger.warning("Language model request failed: %s", type(exc).__name__)
            raise LanguageModelError("The language model did not answer") from exc
        if not isinstance(text, str) or not text.strip():
            raise LanguageModelError("The language model returned no text")
        return text.strip()


@lru_cache
def get_language_model() -> LanguageModel | None:
    settings = get_settings()
    if not (settings.llm_base_url and settings.llm_model):
        return None
    return ChatCompletionsModel(settings.llm_base_url, settings.llm_model, settings.llm_api_key)
