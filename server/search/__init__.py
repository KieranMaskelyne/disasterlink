"""Search provider package — factory for configured provider."""

from server.search.base import SearchProvider, SearchError
from server import config

_provider_instance: SearchProvider | None = None


def get_search_provider() -> SearchProvider:
    """Return the configured search provider (singleton).

    Raises ``SearchError`` if the provider cannot be initialised
    (e.g. missing API key).
    """
    global _provider_instance
    if _provider_instance is None:
        from server.search.brave_provider import BraveSearchProvider

        _provider_instance = BraveSearchProvider(
            api_key=config.BRAVE_API_KEY,
            timeout=config.SEARCH_TIMEOUT,
            results_count=config.SEARCH_RESULTS_COUNT,
            freshness=config.SEARCH_FRESHNESS,
        )
    return _provider_instance


def reset_search_provider() -> None:
    """Reset the singleton — used by tests to inject mocks."""
    global _provider_instance
    _provider_instance = None
