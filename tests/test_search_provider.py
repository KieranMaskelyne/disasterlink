"""Tests for the Brave Search provider — no live API calls."""

import pytest
from unittest.mock import patch, MagicMock

from server.search.base import SearchError
from server.search.brave_provider import BraveSearchProvider, _get_country_code


class TestBraveSearchProviderInit:
    def test_empty_api_key_raises_error(self):
        with pytest.raises(SearchError, match="BRAVE_API_KEY"):
            BraveSearchProvider(api_key="")

    def test_none_api_key_raises_error(self):
        with pytest.raises(SearchError, match="BRAVE_API_KEY"):
            BraveSearchProvider(api_key=None)

    def test_valid_api_key_creates_instance(self):
        provider = BraveSearchProvider(api_key="BSA-test-fake-key")
        assert provider is not None

    def test_custom_timeout(self):
        provider = BraveSearchProvider(api_key="BSA-test", timeout=10.0)
        assert provider._timeout == 10.0

    def test_custom_results_count(self):
        provider = BraveSearchProvider(api_key="BSA-test", results_count=3)
        assert provider._results_count == 3

    def test_custom_freshness(self):
        provider = BraveSearchProvider(api_key="BSA-test", freshness="pm")
        assert provider._freshness == "pm"

    def test_default_freshness_is_pw(self):
        provider = BraveSearchProvider(api_key="BSA-test")
        assert provider._freshness == "pw"


# ---------------------------------------------------------------------------
# Country code detection from coordinates
# ---------------------------------------------------------------------------
class TestCountryCodeDetection:
    def test_australian_coords(self):
        assert _get_country_code(-27.47, 153.02) == "AU"   # Brisbane
        assert _get_country_code(-37.81, 144.96) == "AU"   # Melbourne
        assert _get_country_code(-33.87, 151.21) == "AU"   # Sydney
        assert _get_country_code(-37.03, 145.14) == "AU"   # Seymour, VIC

    def test_us_coords(self):
        assert _get_country_code(40.71, -74.01) == "US"    # New York
        assert _get_country_code(34.05, -118.24) == "US"   # Los Angeles

    def test_nz_coords(self):
        assert _get_country_code(-36.85, 174.76) == "NZ"   # Auckland

    def test_uk_coords(self):
        assert _get_country_code(51.51, -0.13) == "GB"     # London

    def test_canada_coords(self):
        assert _get_country_code(43.65, -79.38) == "CA"    # Toronto

    def test_japan_coords(self):
        assert _get_country_code(35.68, 139.69) == "JP"    # Tokyo

    def test_mid_ocean_returns_none(self):
        assert _get_country_code(0.0, 0.0) is None         # Gulf of Guinea

    def test_antarctic_returns_none(self):
        assert _get_country_code(-80.0, 0.0) is None       # Antarctica


class TestBraveSearchResults:
    @pytest.fixture()
    def provider(self):
        return BraveSearchProvider(api_key="BSA-test-fake-key")

    def _mock_response(self, results):
        """Build a mock requests.Response with Brave Search API structure."""
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {
            "web": {
                "results": [
                    {
                        "title": r["title"],
                        "description": r["description"],
                        "meta_url": {"hostname": r.get("source", "example.com")},
                    }
                    for r in results
                ]
            }
        }
        return mock_resp

    @patch("server.search.brave_provider.requests.get")
    def test_parses_results_correctly(self, mock_get, provider):
        mock_get.return_value = self._mock_response([
            {"title": "Fire Alert", "description": "Active fire near town", "source": "emergency.gov.au"},
            {"title": "Road Closure", "description": "Highway closed", "source": "transport.gov.au"},
        ])

        results = provider.search_emergencies(
            location_name="Brisbane", latitude=-27.47, longitude=153.02
        )

        assert len(results) == 2
        assert results[0]["title"] == "Fire Alert"
        assert results[0]["description"] == "Active fire near town"
        assert results[0]["source"] == "emergency.gov.au"

    @patch("server.search.brave_provider.requests.get")
    def test_query_includes_location(self, mock_get, provider):
        mock_get.return_value = self._mock_response([])

        provider.search_emergencies(
            location_name="Brisbane", latitude=-27.47, longitude=153.02
        )

        mock_get.assert_called_once()
        call_kwargs = mock_get.call_args
        params = call_kwargs[1]["params"]
        assert "Brisbane" in params["q"]
        assert "emergency" in params["q"]

    @patch("server.search.brave_provider.requests.get")
    def test_default_freshness_is_pw(self, mock_get, provider):
        mock_get.return_value = self._mock_response([])

        provider.search_emergencies(
            location_name="Test", latitude=0, longitude=0
        )

        params = mock_get.call_args[1]["params"]
        assert params["freshness"] == "pw"

    @patch("server.search.brave_provider.requests.get")
    def test_custom_freshness_passed_to_api(self, mock_get):
        provider = BraveSearchProvider(api_key="BSA-test", freshness="pm")
        mock_get.return_value = self._mock_response([])

        provider.search_emergencies(
            location_name="Test", latitude=0, longitude=0
        )

        params = mock_get.call_args[1]["params"]
        assert params["freshness"] == "pm"

    @patch("server.search.brave_provider.requests.get")
    def test_sends_api_key_header(self, mock_get, provider):
        mock_get.return_value = self._mock_response([])

        provider.search_emergencies(
            location_name="Test", latitude=0, longitude=0
        )

        headers = mock_get.call_args[1]["headers"]
        assert headers["X-Subscription-Token"] == "BSA-test-fake-key"

    @patch("server.search.brave_provider.requests.get")
    def test_country_param_set_for_australian_coords(self, mock_get, provider):
        mock_get.return_value = self._mock_response([])

        provider.search_emergencies(
            location_name="Seymour, VIC", latitude=-37.03, longitude=145.14
        )

        params = mock_get.call_args[1]["params"]
        assert params["country"] == "AU"

    @patch("server.search.brave_provider.requests.get")
    def test_country_param_set_for_us_coords(self, mock_get, provider):
        mock_get.return_value = self._mock_response([])

        provider.search_emergencies(
            location_name="New York", latitude=40.71, longitude=-74.01
        )

        params = mock_get.call_args[1]["params"]
        assert params["country"] == "US"

    @patch("server.search.brave_provider.requests.get")
    def test_no_country_param_for_unknown_coords(self, mock_get, provider):
        mock_get.return_value = self._mock_response([])

        provider.search_emergencies(
            location_name="Nowhere", latitude=0, longitude=0
        )

        params = mock_get.call_args[1]["params"]
        assert "country" not in params

    @patch("server.search.brave_provider.requests.get")
    def test_empty_results_returns_empty_list(self, mock_get, provider):
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {"web": {"results": []}}
        mock_get.return_value = mock_resp

        results = provider.search_emergencies(
            location_name="Nowhere", latitude=0, longitude=0
        )
        assert results == []


class TestBraveSearchErrorHandling:
    @pytest.fixture()
    def provider(self):
        return BraveSearchProvider(api_key="BSA-test-fake-key")

    @patch("server.search.brave_provider.requests.get")
    def test_timeout_returns_empty_list(self, mock_get, provider):
        import requests
        mock_get.side_effect = requests.Timeout("Connection timed out")

        results = provider.search_emergencies(
            location_name="Test", latitude=0, longitude=0
        )
        assert results == []

    @patch("server.search.brave_provider.requests.get")
    def test_connection_error_returns_empty_list(self, mock_get, provider):
        import requests
        mock_get.side_effect = requests.ConnectionError("DNS failure")

        results = provider.search_emergencies(
            location_name="Test", latitude=0, longitude=0
        )
        assert results == []

    @patch("server.search.brave_provider.requests.get")
    def test_http_error_returns_empty_list(self, mock_get, provider):
        import requests as req_lib
        mock_resp = MagicMock()
        mock_resp.status_code = 500
        mock_resp.raise_for_status.side_effect = req_lib.HTTPError("500 Server Error")
        mock_get.return_value = mock_resp

        results = provider.search_emergencies(
            location_name="Test", latitude=0, longitude=0
        )
        assert results == []

    @patch("server.search.brave_provider.requests.get")
    def test_invalid_json_returns_empty_list(self, mock_get, provider):
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.raise_for_status.return_value = None
        mock_resp.json.side_effect = ValueError("Not JSON")
        mock_get.return_value = mock_resp

        results = provider.search_emergencies(
            location_name="Test", latitude=0, longitude=0
        )
        assert results == []
