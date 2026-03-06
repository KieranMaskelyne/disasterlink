"""Shared test fixtures — auto-mock the LLM and Search providers for all tests."""

import pytest

import server.llm as llm_module
import server.search as search_module
from server.llm.base import LLMProvider
from server.search.base import SearchProvider


# ---------------------------------------------------------------------------
# Mock Search Provider
# ---------------------------------------------------------------------------
MOCK_SEARCH_RESULTS = [
    {
        "title": "Bushfire warning issued for test region",
        "description": "Emergency services have issued a watch-and-act alert for the test area. Residents should monitor conditions.",
        "source": "emergency.gov.au",
    },
    {
        "title": "Road closures due to emergency conditions",
        "description": "Several roads in the area have been closed due to hazardous conditions. Avoid travel unless necessary.",
        "source": "transport.gov.au",
    },
]


class MockSearchProvider(SearchProvider):
    """Deterministic search provider for testing."""

    def __init__(self, results=None):
        self._results = results if results is not None else MOCK_SEARCH_RESULTS

    def search_emergencies(self, *, location_name, latitude, longitude):
        return self._results


# ---------------------------------------------------------------------------
# Mock LLM Provider
# ---------------------------------------------------------------------------
def _fake_generate_advisory(**kwargs):
    """Deterministic mock that assigns severity based on search context."""
    search_context = kwargs.get("search_context", "")
    if "No emergency alerts found" in search_context:
        sev = "G"
    elif "watch-and-act" in search_context or "monitor" in search_context.lower():
        sev = "Y"
    else:
        sev = "R"

    content = (
        f"ALERT ({kwargs['timestamp']}): {kwargs['location_name']} area. "
        f"Emergency advisory based on search results. Take appropriate action. "
        f"Follow local emergency services instructions. Stay safe. "
        f"Next update available on request."
    )
    return {"severity": sev, "content": content}


class MockProvider(LLMProvider):
    """Deterministic LLM provider for testing."""

    def generate_advisory(self, **kwargs) -> dict:
        return _fake_generate_advisory(**kwargs)


# ---------------------------------------------------------------------------
# Auto-fixtures — injected into every test automatically
# ---------------------------------------------------------------------------
@pytest.fixture(autouse=True)
def mock_llm_provider():
    """Inject mock LLM provider for every test automatically."""
    llm_module._provider_instance = MockProvider()
    yield
    llm_module._provider_instance = None


@pytest.fixture(autouse=True)
def mock_search_provider():
    """Inject mock search provider for every test automatically."""
    search_module._provider_instance = MockSearchProvider()
    yield
    search_module._provider_instance = None
