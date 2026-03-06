"""Abstract search provider interface for emergency information retrieval."""

from abc import ABC, abstractmethod


class SearchError(Exception):
    """Raised when the search provider fails."""
    pass


class SearchProvider(ABC):
    """Abstract interface for web search providers.

    Any concrete provider (Brave, Google, Tavily, etc.) must implement
    ``search_emergencies`` with the same signature and return contract.
    """

    @abstractmethod
    def search_emergencies(
        self,
        *,
        location_name: str,
        latitude: float,
        longitude: float,
    ) -> list[dict]:
        """Search for active emergencies near a location.

        Returns:
            List of dicts with keys:
                title: str       — headline / result title
                description: str — snippet / summary text
                source: str      — domain or source name

        Raises:
            SearchError: If the provider is unavailable or returns invalid data.
        """
        ...
