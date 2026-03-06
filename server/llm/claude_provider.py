"""Anthropic Claude LLM provider for emergency advisory generation."""

import logging
import re

from anthropic import Anthropic, APITimeoutError, RateLimitError, APIError

from server.llm.base import LLMProvider, LLMError
from server.llm.prompts import SYSTEM_PROMPT, USER_PROMPT_TEMPLATE

log = logging.getLogger("disasterlink")

# Precompiled regex for response parsing
_SEVERITY_RE = re.compile(r"^SEVERITY:\s*([GYRB])\s*$", re.MULTILINE)
_CONTENT_RE = re.compile(r"^CONTENT:\s*(.+)", re.MULTILINE | re.DOTALL)


class ClaudeProvider(LLMProvider):
    """Anthropic Claude implementation of the LLM provider interface."""

    def __init__(
        self,
        api_key: str,
        model: str = "claude-haiku-4-5-20251001",
        max_tokens: int = 300,
        timeout: float = 10.0,
    ):
        if not api_key:
            raise LLMError("ANTHROPIC_API_KEY is not configured")

        self._client = Anthropic(api_key=api_key, timeout=timeout)
        self._model = model
        self._max_tokens = max_tokens

    def generate_advisory(
        self,
        *,
        location_name: str,
        latitude: float,
        longitude: float,
        language: str,
        timestamp: str,
        search_context: str,
    ) -> dict:
        user_prompt = USER_PROMPT_TEMPLATE.format(
            location_name=location_name,
            latitude=latitude,
            longitude=longitude,
            timestamp=timestamp,
            language=language,
            search_context=search_context,
        )

        try:
            message = self._client.messages.create(
                model=self._model,
                max_tokens=self._max_tokens,
                system=SYSTEM_PROMPT,
                messages=[{"role": "user", "content": user_prompt}],
            )
        except APITimeoutError:
            log.error("Anthropic API timed out")
            raise LLMError("LLM request timed out")
        except RateLimitError:
            log.error("Anthropic API rate limited")
            raise LLMError("LLM rate limit exceeded")
        except APIError as e:
            log.error(f"Anthropic API error: {e}")
            raise LLMError(f"LLM API error: {e}")

        raw_text = message.content[0].text
        return self._parse_response(raw_text)

    def _parse_response(self, raw_text: str) -> dict:
        """Extract severity and content from the LLM's structured response."""
        severity_match = _SEVERITY_RE.search(raw_text)
        content_match = _CONTENT_RE.search(raw_text)

        if not severity_match:
            log.error(f"LLM response missing valid severity. Raw: {raw_text[:200]}")
            raise LLMError("LLM returned invalid severity code")

        if not content_match:
            log.error(f"LLM response missing content. Raw: {raw_text[:200]}")
            raise LLMError("LLM returned no content")

        severity = severity_match.group(1)
        content = content_match.group(1).strip()

        if len(content) < 50:
            log.error(f"LLM content too short ({len(content)} chars)")
            raise LLMError("LLM response content too short")

        return {"severity": severity, "content": content}
