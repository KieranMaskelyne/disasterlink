"""Reverse geocoding utilities using Australian postcode dataset."""

import json
import math
import os

# Maximum distance (in degrees, ~0.5 deg ~ 55km) to consider a match
_MAX_DISTANCE = 0.5

# Lazy-loaded postcode data (singleton)
_postcode_data: list[dict] | None = None


def _load_postcodes() -> list[dict]:
    """Load the Australian postcode dataset once, on first call."""
    global _postcode_data
    if _postcode_data is not None:
        return _postcode_data

    data_path = os.path.join(os.path.dirname(__file__), "data", "au_postcodes.json")
    with open(data_path, "r", encoding="utf-8") as f:
        _postcode_data = json.load(f)
    return _postcode_data


def rough_reverse_geocode(lat: float, lng: float) -> str:
    """
    Return a human-readable location name for the given coordinates.

    Uses nearest-neighbour lookup against ~3,300 Australian postcode entries.
    Returns "{place_name}, {state_code}" for unambiguous identification
    (avoids duplicate town name confusion, e.g. Esk QLD vs Esk elsewhere).
    Falls back to a coordinate string if nothing is within ~55km.
    """
    postcodes = _load_postcodes()

    closest_name: str | None = None
    min_dist = float("inf")

    for entry in postcodes:
        dist = math.sqrt((lat - entry["lat"]) ** 2 + (lng - entry["lng"]) ** 2)
        if dist < min_dist:
            min_dist = dist
            closest_name = f"{entry['name']}, {entry['state']}"

    if min_dist < _MAX_DISTANCE and closest_name:
        return closest_name
    return f"coordinates {lat:.2f},{lng:.2f}"
