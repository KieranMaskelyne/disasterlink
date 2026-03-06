"""Tests for the response generation module."""

import pytest
from unittest.mock import MagicMock

import server.llm as llm_module
import server.search as search_module
from server.codec import decode_request, SEVERITY_MAP
from server.responder import generate
from server.llm.base import LLMError
from server.search.base import SearchError
from tests.conftest import MockSearchProvider


class TestResponder:
    def _make_request(self, lat=-27.4698, lng=153.0251, lang="en"):
        return decode_request(f"DL1|{lat},{lng}|{lang}")

    def test_returns_severity_and_content(self):
        resp = generate(self._make_request())
        assert "severity" in resp
        assert "content" in resp
        assert resp["severity"] in SEVERITY_MAP

    def test_response_content_has_substance(self):
        resp = generate(self._make_request())
        assert len(resp["content"]) > 50

    def test_response_contains_location_name(self):
        resp = generate(self._make_request(lat=-27.47, lng=153.02))
        assert "Brisbane" in resp["content"]

    def test_unknown_location_uses_coordinates(self):
        resp = generate(self._make_request(lat=0.0, lng=0.0))
        assert "0.00" in resp["content"]

    def test_response_contains_timestamp(self):
        resp = generate(self._make_request())
        assert "UTC" in resp["content"]

    def test_no_search_results_returns_green(self):
        """When search finds nothing, severity should be G (no emergency)."""
        search_module._provider_instance = MockSearchProvider(results=[])
        resp = generate(self._make_request())
        assert resp["severity"] == "G"

    def test_search_results_passed_to_llm(self):
        """When search returns results, the LLM receives them as context."""
        mock_llm = MagicMock()
        mock_llm.generate_advisory.return_value = {"severity": "Y", "content": "Test advisory content for the area. Follow instructions."}
        llm_module._provider_instance = mock_llm

        generate(self._make_request())

        mock_llm.generate_advisory.assert_called_once()
        call_kwargs = mock_llm.generate_advisory.call_args[1]
        assert "search_context" in call_kwargs
        assert "Bushfire warning" in call_kwargs["search_context"]

    def test_search_failure_degrades_gracefully(self):
        """SearchError should be caught — LLM gets empty context."""
        mock_search = MagicMock()
        mock_search.search_emergencies.side_effect = SearchError("API down")
        search_module._provider_instance = mock_search

        resp = generate(self._make_request())
        assert resp["severity"] == "G"

    def test_llm_error_propagates(self):
        """LLMError from the provider should not be swallowed."""
        mock = MagicMock()
        mock.generate_advisory.side_effect = LLMError("timeout")
        llm_module._provider_instance = mock
        with pytest.raises(LLMError):
            generate(self._make_request())
