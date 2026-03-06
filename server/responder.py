"""
Emergency response generation.

Searches for real emergency information, then delegates to the configured
LLM provider to compress search results into an SMS advisory.
"""

import logging
from datetime import datetime, timezone

from server.geocode import rough_reverse_geocode
from server.llm import get_provider
from server.search import get_search_provider
from server.search.base import SearchError

log = logging.getLogger("disasterlink")


def generate(request_data: dict) -> dict:
    """
    Generate an emergency advisory for the decoded request.

    Flow: geocode → search → LLM compress → return.

    Args:
        request_data: Output of codec.decode_request().

    Returns:
        Dict with keys ``severity`` (str) and ``content`` (str).

    Raises:
        LLMError: If the LLM provider fails.
    """
    lat = request_data["latitude"]
    lng = request_data["longitude"]
    language = request_data.get("language", "en")

    location_name = rough_reverse_geocode(lat, lng)
    timestamp = datetime.now(timezone.utc).strftime("%H:%M UTC")

    # Search for real emergencies near this location
    search_provider = get_search_provider()
    try:
        search_results = search_provider.search_emergencies(
            location_name=location_name,
            latitude=lat,
            longitude=lng,
        )
    except SearchError as e:
        log.warning(f"Search failed, proceeding without results: {e}")
        search_results = []

    search_context = _format_search_context(search_results)

    provider = get_provider()
    return provider.generate_advisory(
        location_name=location_name,
        latitude=lat,
        longitude=lng,
        language=language,
        timestamp=timestamp,
        search_context=search_context,
    )


def _format_search_context(results: list[dict]) -> str:
    """Format search results into a text block for the LLM prompt."""
    if not results:
        return "No emergency alerts found for this area."
    lines = []
    for i, r in enumerate(results, 1):
        lines.append(f"[{i}] {r['title']}: {r['description']}")
    return "\n".join(lines)
