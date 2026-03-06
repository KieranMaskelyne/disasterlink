"""LLM provider package — factory for configured provider."""

from server.llm.base import LLMProvider, LLMError
from server import config

_provider_instance: LLMProvider | None = None


def get_provider() -> LLMProvider:
    """Return the configured LLM provider (singleton).

    Raises ``LLMError`` if the provider cannot be initialised
    (e.g. missing API key).
    """
    global _provider_instance
    if _provider_instance is None:
        from server.llm.claude_provider import ClaudeProvider

        _provider_instance = ClaudeProvider(
            api_key=config.ANTHROPIC_API_KEY,
            model=config.LLM_MODEL,
            max_tokens=config.LLM_MAX_TOKENS,
            timeout=config.LLM_TIMEOUT,
        )
    return _provider_instance


def reset_provider() -> None:
    """Reset the singleton — used by tests to inject mocks."""
    global _provider_instance
    _provider_instance = None
