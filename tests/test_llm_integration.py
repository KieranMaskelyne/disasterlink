"""Live integration tests for the LLM provider — require a real API key.

These tests are SKIPPED automatically when ANTHROPIC_API_KEY is not set.
Run them explicitly with:  py -m pytest tests/test_llm_integration.py -v
"""

import os

import pytest

from server.llm.base import LLMError

SKIP_REASON = "ANTHROPIC_API_KEY not set — skipping live LLM tests"
has_api_key = bool(os.environ.get("ANTHROPIC_API_KEY"))


@pytest.fixture()
def live_provider():
    """Create a real ClaudeProvider using the configured API key."""
    from server.llm.claude_provider import ClaudeProvider

    return ClaudeProvider(
        api_key=os.environ["ANTHROPIC_API_KEY"],
        model=os.environ.get("LLM_MODEL", "claude-haiku-4-5-20251001"),
        max_tokens=300,
        timeout=15.0,
    )


@pytest.mark.skipif(not has_api_key, reason=SKIP_REASON)
class TestLiveLLM:
    """Integration tests that call the real Anthropic API."""

    def test_emergency_search_results_response(self, live_provider):
        result = live_provider.generate_advisory(
            location_name="Brisbane, QLD",
            latitude=-27.4698,
            longitude=153.0251,
            language="en",
            timestamp="14:30 UTC",
            search_context=(
                "[1] Bushfire warning for SE QLD: Emergency services have "
                "issued a watch-and-act alert for areas south of Brisbane. "
                "Residents should prepare to leave.\n"
                "[2] Road closures on M1: Pacific Motorway closed between "
                "exits 41-57 due to hazardous conditions."
            ),
        )
        assert "severity" in result
        assert result["severity"] in ("G", "Y", "R", "B")
        assert "content" in result
        assert len(result["content"]) >= 50

    def test_no_emergencies_returns_green(self, live_provider):
        result = live_provider.generate_advisory(
            location_name="Melbourne, VIC",
            latitude=-37.8136,
            longitude=144.9631,
            language="en",
            timestamp="06:45 UTC",
            search_context="No emergency alerts found for this area.",
        )
        assert result["severity"] == "G", (
            f"No emergencies should return severity G, got {result['severity']}"
        )

    def test_spanish_language_response(self, live_provider):
        result = live_provider.generate_advisory(
            location_name="Santiago",
            latitude=-33.4489,
            longitude=-70.6693,
            language="es",
            timestamp="22:00 UTC",
            search_context=(
                "[1] Alerta de terremoto en la Region Metropolitana: "
                "Sismo de magnitud 5.2 registrado. No se reportan daños."
            ),
        )
        assert "severity" in result
        assert result["severity"] in ("G", "Y", "R", "B")
        assert len(result["content"]) >= 50

    def test_extreme_emergency_response(self, live_provider):
        result = live_provider.generate_advisory(
            location_name="Cairns, QLD",
            latitude=-16.9186,
            longitude=145.7781,
            language="en",
            timestamp="09:15 UTC",
            search_context=(
                "[1] EMERGENCY WARNING - Cyclone approaching Cairns: "
                "Category 4 cyclone expected to make landfall within 6 hours. "
                "Destructive winds up to 250km/h expected. EVACUATE NOW.\n"
                "[2] Tsunami warning issued for QLD coast: All coastal areas "
                "should move to higher ground immediately."
            ),
        )
        assert result["severity"] in ("R", "B"), (
            f"Extreme emergency should be R or B, got {result['severity']}"
        )
