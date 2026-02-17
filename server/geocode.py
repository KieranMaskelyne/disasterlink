"""Reverse geocoding utilities for location name estimation."""

import math

# Known locations for prototype reverse geocoding.
# In production, replace with a real geocoding API (Google, Nominatim, etc.)
_KNOWN_LOCATIONS: list[tuple[float, float, str]] = [
    (-27.47, 153.02, "Brisbane CBD"),
    (-27.50, 153.10, "Brisbane East"),
    (-27.40, 153.05, "Brisbane North"),
    (-27.56, 153.07, "Brisbane South"),
    (-33.87, 151.21, "Sydney CBD"),
    (-37.81, 144.96, "Melbourne CBD"),
    (-28.00, 153.43, "Gold Coast"),
    (-26.65, 153.07, "Sunshine Coast"),
    (40.71, -74.01, "New York City"),
    (34.05, -118.24, "Los Angeles"),
    (35.68, 139.69, "Tokyo"),
]

# Maximum distance (in degrees, ~0.5° ≈ 55km) to consider a match
_MAX_DISTANCE = 0.5


def rough_reverse_geocode(lat: float, lng: float) -> str:
    """
    Return a human-readable location name for the given coordinates.

    Uses a simple nearest-neighbour lookup against a small table of known
    locations.  Returns a coordinate string if nothing is close enough.
    """
    closest_name: str | None = None
    min_dist = float("inf")

    for loc_lat, loc_lng, name in _KNOWN_LOCATIONS:
        dist = math.sqrt((lat - loc_lat) ** 2 + (lng - loc_lng) ** 2)
        if dist < min_dist:
            min_dist = dist
            closest_name = name

    if min_dist < _MAX_DISTANCE and closest_name:
        return closest_name
    return f"coordinates {lat:.2f},{lng:.2f}"
