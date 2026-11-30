"""OpenAI-backed structured extraction for programme form fields."""

from __future__ import annotations

import os
from typing import Any

import openai
from pydantic import ValidationError

from .claude_extractor import (
    DEFAULT_MAX_TOKENS,
    SYSTEM_PROMPT,
    ExtractionResult,
    ExtractionUnavailable,
    ProposedExtraction,
    describe_fields,
    load_template,
    sanitize_utterance,
    validate,
    _optional_float,
)

DEFAULT_MODEL = "gpt-4o-mini"


class OpenAIExtractor:
    def __init__(self, client: openai.OpenAI | None = None) -> None:
        self.client = client or openai.OpenAI(timeout=15.0, max_retries=1)
        self.model = os.getenv("OPENAI_MODEL") or DEFAULT_MODEL
        self.max_tokens = int(_optional_float("OPENAI_MAX_TOKENS") or DEFAULT_MAX_TOKENS)
        self.temperature = _optional_float("OPENAI_TEMPERATURE")

    def extract(self, programme: str, utterance: str) -> ExtractionResult:
        template = load_template(programme)
        safe_utterance = sanitize_utterance(utterance)
        request: dict[str, Any] = {
            "model": self.model,
            "max_tokens": self.max_tokens,
            "messages": [
                {"role": "system", "content": f"{SYSTEM_PROMPT}\nForm fields:\n{describe_fields(template)}"},
                {"role": "user", "content": f"<utterance>\n{safe_utterance}\n</utterance>"},
            ],
            "response_format": ProposedExtraction,
        }
        if self.temperature is not None:
            request["temperature"] = self.temperature

        try:
            response = self.client.chat.completions.parse(**request)
        except openai.RateLimitError as exc:
            raise ExtractionUnavailable("rate_limited") from exc
        except openai.APIStatusError as exc:
            raise ExtractionUnavailable(f"api_error_{exc.status_code}") from exc
        except openai.APIConnectionError as exc:
            raise ExtractionUnavailable("connection_error") from exc
        except (ValidationError, ValueError) as exc:
            raise ExtractionUnavailable("invalid_output") from exc

        choice = response.choices[0] if response.choices else None
        message = choice.message if choice else None
        parsed = getattr(message, "parsed", None)
        finish_reason = getattr(choice, "finish_reason", None)
        if finish_reason != "stop" or parsed is None:
            raise ExtractionUnavailable(f"finish_reason_{finish_reason}")
        return validate(programme, safe_utterance, parsed)


def openai_configured() -> bool:
    mode = os.getenv("ASHA_EXTRACTOR", "").strip().lower()
    if mode in {"openai", "claude", "rules"}:
        return mode == "openai"
    return bool(os.getenv("OPENAI_API_KEY"))
