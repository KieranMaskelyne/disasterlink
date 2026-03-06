"""Unit tests for the Claude LLM provider — parsing and initialisation.

These tests do NOT call the Anthropic API. They exercise _parse_response()
and constructor validation only.
"""

import pytest

from server.llm.base import LLMError
from server.llm.claude_provider import ClaudeProvider


class TestParseResponse:
    """Tests for ClaudeProvider._parse_response() — no API calls needed."""

    @pytest.fixture()
    def provider(self):
        """Create a ClaudeProvider with a dummy key (API is never called)."""
        return ClaudeProvider(api_key="sk-ant-test-fake-key-for-unit-tests")

    # ------------------------------------------------------------------
    # Valid responses
    # ------------------------------------------------------------------
    def test_parses_green_severity(self, provider):
        raw = "SEVERITY: G\nCONTENT: All clear in the Brisbane area. No immediate threat detected. Continue to monitor local news. Next update available on request."
        result = provider._parse_response(raw)
        assert result["severity"] == "G"
        assert "Brisbane" in result["content"]

    def test_parses_yellow_severity(self, provider):
        raw = "SEVERITY: Y\nCONTENT: FLOOD ALERT (14:30 UTC): Brisbane area. Monitor water levels. Move valuables to higher ground. Avoid low-lying areas. Next update available on request."
        result = provider._parse_response(raw)
        assert result["severity"] == "Y"

    def test_parses_red_severity(self, provider):
        raw = "SEVERITY: R\nCONTENT: EARTHQUAKE ALERT (14:30 UTC): Brisbane area. Move to open ground immediately. Stay away from buildings. Check for gas leaks. Call 000. Next update available on request."
        result = provider._parse_response(raw)
        assert result["severity"] == "R"

    def test_parses_black_severity(self, provider):
        raw = "SEVERITY: B\nCONTENT: TSUNAMI ALERT (14:30 UTC): Brisbane coast. Move to high ground IMMEDIATELY. Do not return until official all-clear. Call 000 for emergencies. Next update available on request."
        result = provider._parse_response(raw)
        assert result["severity"] == "B"

    def test_strips_content_whitespace(self, provider):
        raw = "SEVERITY: Y\nCONTENT:   Flood advisory for the area. Move valuables to higher ground. Avoid low-lying roads and paths. Follow emergency instructions. Next update available on request.   "
        result = provider._parse_response(raw)
        assert not result["content"].startswith(" ")
        assert not result["content"].endswith(" ")

    def test_multiline_content(self, provider):
        raw = (
            "SEVERITY: R\n"
            "CONTENT: WILDFIRE ALERT (09:00 UTC): Sydney region.\n"
            "Evacuate immediately if in fire zone.\n"
            "Close all windows and doors.\n"
            "Call 000 for emergencies. Next update available on request."
        )
        result = provider._parse_response(raw)
        assert result["severity"] == "R"
        assert "Evacuate" in result["content"]
        assert "Next update" in result["content"]

    # ------------------------------------------------------------------
    # Invalid responses — should raise LLMError
    # ------------------------------------------------------------------
    def test_missing_severity_raises_error(self, provider):
        raw = "CONTENT: Some valid content that is long enough to pass the length check. Emergency advisory for the area. Next update available on request."
        with pytest.raises(LLMError, match="invalid severity"):
            provider._parse_response(raw)

    def test_invalid_severity_code_raises_error(self, provider):
        raw = "SEVERITY: X\nCONTENT: Emergency advisory for the area. Move to safety immediately. Follow local emergency services. Next update available on request."
        with pytest.raises(LLMError, match="invalid severity"):
            provider._parse_response(raw)

    def test_missing_content_raises_error(self, provider):
        raw = "SEVERITY: Y"
        with pytest.raises(LLMError, match="no content"):
            provider._parse_response(raw)

    def test_short_content_raises_error(self, provider):
        raw = "SEVERITY: Y\nCONTENT: Too short."
        with pytest.raises(LLMError, match="too short"):
            provider._parse_response(raw)

    def test_empty_string_raises_error(self, provider):
        with pytest.raises(LLMError):
            provider._parse_response("")

    def test_garbage_text_raises_error(self, provider):
        with pytest.raises(LLMError):
            provider._parse_response("Hello, I'm an AI assistant! How can I help?")


class TestProviderInit:
    """Tests for ClaudeProvider constructor validation."""

    def test_empty_api_key_raises_error(self):
        with pytest.raises(LLMError, match="ANTHROPIC_API_KEY"):
            ClaudeProvider(api_key="")

    def test_none_api_key_raises_error(self):
        with pytest.raises(LLMError, match="ANTHROPIC_API_KEY"):
            ClaudeProvider(api_key=None)

    def test_valid_api_key_creates_instance(self):
        provider = ClaudeProvider(api_key="sk-ant-test-fake-key")
        assert provider is not None
        assert provider._model == "claude-haiku-4-5-20251001"

    def test_custom_model_parameter(self):
        provider = ClaudeProvider(api_key="sk-ant-test", model="claude-3-5-sonnet-20241022")
        assert provider._model == "claude-3-5-sonnet-20241022"

    def test_custom_max_tokens(self):
        provider = ClaudeProvider(api_key="sk-ant-test", max_tokens=500)
        assert provider._max_tokens == 500
