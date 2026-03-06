"""Brave Search API provider for emergency information retrieval."""

import logging

import requests

from server.search.base import SearchProvider, SearchError

log = logging.getLogger("disasterlink")

_BRAVE_SEARCH_URL = "https://api.search.brave.com/res/v1/web/search"

# Bounding boxes for country code inference: (lat_min, lat_max, lng_min, lng_max, code)
# Order matters — more specific regions (Canada) must come before overlapping broader
# regions (US) so the first match wins.
_COUNTRY_REGIONS = [
    (-43.6, -10.0, 113.0, 154.0, "AU"),   # Australia
    (-47.3, -34.3, 166.5, 178.6, "NZ"),    # New Zealand
    ( 42.0,  83.1, -141.0, -52.6, "CA"),   # Canada (before US — overlapping latitudes)
    ( 25.8,  49.4, -125.0, -66.9, "US"),   # Continental US
    ( 50.0,  60.0,  -8.6,   2.0,  "GB"),   # UK & Ireland
    ( 30.0,  46.0, 127.0, 146.0,  "JP"),   # Japan
    (  1.1,   7.4, 100.0, 119.5,  "PH"),   # Philippines
    (-11.0,   6.0,  95.0, 141.0,  "ID"),   # Indonesia
]


def _get_country_code(latitude: float, longitude: float) -> str | None:
    """Infer 2-letter country code from coordinates using bounding boxes."""
    for lat_min, lat_max, lng_min, lng_max, code in _COUNTRY_REGIONS:
        if lat_min <= latitude <= lat_max and lng_min <= longitude <= lng_max:
            return code
    return None


class BraveSearchProvider(SearchProvider):
    """Brave Search API implementation of the search provider interface."""

    def __init__(
        self,
        api_key: str,
        timeout: float = 5.0,
        results_count: int = 5,
        freshness: str = "pd",
    ):
        if not api_key:
            raise SearchError("BRAVE_API_KEY is not configured")

        self._api_key = api_key
        self._timeout = timeout
        self._results_count = results_count
        self._freshness = freshness

    def search_emergencies(
        self,
        *,
        location_name: str,
        latitude: float,
        longitude: float,
    ) -> list[dict]:
        query = f"emergency {location_name}"

        params = {
            "q": query,
            "count": self._results_count,
            "freshness": self._freshness,
        }

        # Detect country from coordinates so Brave searches the right region
        country = _get_country_code(latitude, longitude)
        if country:
            params["country"] = country
            log.debug(f"Brave Search country={country} (from lat={latitude}, lng={longitude})")

        headers = {
            "X-Subscription-Token": self._api_key,
            "Accept": "application/json",
        }

        log.debug(f"Brave Search query: '{query}' params={params}")

        try:
            resp = requests.get(
                _BRAVE_SEARCH_URL,
                params=params,
                headers=headers,
                timeout=self._timeout,
            )
            resp.raise_for_status()
        except requests.Timeout:
            log.warning("Brave Search API timed out")
            return []
        except requests.RequestException as e:
            log.warning(f"Brave Search API error: {e}")
            return []

        log.debug(f"Brave Search HTTP {resp.status_code}, content-length={len(resp.text)}")

        try:
            data = resp.json()
        except ValueError:
            log.warning("Brave Search returned non-JSON response")
            return []

        log.debug(f"Brave Search response keys: {list(data.keys())}")
        if "web" in data:
            raw_results = data["web"].get("results", [])
            log.debug(f"Brave Search web.results count: {len(raw_results)}")
            for i, item in enumerate(raw_results[:3]):
                log.debug(f"  [{i}] {item.get('title', '(no title)')}")
        else:
            log.debug(f"Brave Search response has no 'web' key — full response: {data}")

        results = []
        for item in data.get("web", {}).get("results", []):
            results.append({
                "title": item.get("title", ""),
                "description": item.get("description", ""),
                "source": item.get("meta_url", {}).get("hostname", ""),
            })

        log.info(f"Brave Search returned {len(results)} results for '{query}'")
        return results
