"""Abstract LLM provider interface for emergency advisory generation."""

from abc import ABC, abstractmethod


class LLMError(Exception):
    """Raised when LLM generation fails and no response can be produced."""
    pass


class LLMProvider(ABC):
    """Abstract interface for LLM response generation.

    Any concrete provider (Claude, OpenAI, etc.) must implement
    ``generate_advisory`` with the same signature and return contract.
    """

    @abstractmethod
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
        """
        Generate an emergency advisory from search results.

        Returns:
            Dict with keys:
                severity: str — one of "G", "Y", "R", "B"
                content: str  — SMS-optimised advisory text

        Raises:
            LLMError: If the provider is unavailable or returns invalid data.
        """
        ...
