"""
Emergency response generation.

Currently uses templated responses keyed by disaster type.
Designed so the LLM/RAG integration can replace `generate()` without
touching any other module.
"""

from datetime import datetime, timezone

from server.geocode import rough_reverse_geocode


def generate(request_data: dict) -> dict:
    """
    Generate an emergency advisory for the decoded request.

    Args:
        request_data: Output of codec.decode_request().

    Returns:
        Dict with keys ``severity`` (str) and ``content`` (str).
    """
    lat = request_data["latitude"]
    lng = request_data["longitude"]
    disaster = request_data["disaster_type"]
    urgency = request_data["urgency"]

    location_name = rough_reverse_geocode(lat, lng)
    timestamp = datetime.now(timezone.utc).strftime("%H:%M UTC")

    templates: dict[str, dict] = {
        "FL": {
            "severity": "Y" if urgency < 3 else "R",
            "content": (
                f"FLOOD ALERT ({timestamp}): {location_name} area. "
                f"Water levels rising in nearby waterways. "
                f"Your location is in a {'high' if urgency >= 3 else 'moderate'} risk zone. "
                f"ACTIONS: Move to higher ground immediately if you see rising water. "
                f"Do NOT walk or drive through floodwater. "
                f"Prepare emergency kit: water, phone, medications, documents. "
                f"SHELTERS: Check with local emergency services for nearest evacuation centre. "
                f"Monitor conditions. Boil water advisory may be in effect. "
                f"If trapped, move to highest point and signal for help. "
                f"Next automated update available on request."
            ),
        },
        "EQ": {
            "severity": "R" if urgency >= 2 else "Y",
            "content": (
                f"EARTHQUAKE ALERT ({timestamp}): Seismic activity detected near {location_name}. "
                f"ACTIONS: If shaking - DROP, COVER, HOLD ON. Stay away from windows. "
                f"If shaking stopped: Check for injuries, check gas/water lines. "
                f"Expect aftershocks. Move outside if building is damaged. "
                f"Do NOT re-enter damaged buildings. "
                f"Avoid elevators. Stay clear of downed power lines. "
                f"If near coast, move to high ground (tsunami risk). "
                f"Next automated update available on request."
            ),
        },
        "CY": {
            "severity": "R",
            "content": (
                f"CYCLONE WARNING ({timestamp}): {location_name} area. "
                f"Destructive winds expected. "
                f"ACTIONS: Shelter in the strongest part of your building NOW. "
                f"Stay away from windows, doors, external walls. "
                f"Shelter in interior room, bathroom, or under stairs. "
                f"Fill bathtubs and containers with water. "
                f"Do NOT go outside during the eye - winds will return. "
                f"If building is not safe, move to designated cyclone shelter. "
                f"Next automated update available on request."
            ),
        },
        "WF": {
            "severity": "R" if urgency >= 2 else "Y",
            "content": (
                f"BUSHFIRE ALERT ({timestamp}): {location_name} area. "
                f"Fire activity detected in your region. "
                f"ACTIONS: If fire approaching, LEAVE NOW via clear route. "
                f"If too late to leave: shelter inside, close all windows/doors/vents. "
                f"Move to room furthest from fire front. "
                f"Wear protective clothing: long sleeves, cotton, sturdy shoes. "
                f"Keep low to avoid smoke. Wet towel over face. "
                f"Do NOT shelter in vehicles. "
                f"After fire passes: check for embers, spot fires. "
                f"Next automated update available on request."
            ),
        },
        "TS": {
            "severity": "B",
            "content": (
                f"TSUNAMI WARNING ({timestamp}): {location_name} area. "
                f"CRITICAL: Move to high ground IMMEDIATELY. Get above 30m elevation. "
                f"Move inland and uphill. Do NOT stay near coast or low areas. "
                f"Do NOT wait to see the wave. Do NOT return until official all-clear. "
                f"Multiple waves may arrive over hours. First may not be largest. "
                f"If caught: grab floating object, do not swim against current. "
                f"LIFE THREATENING situation. Act now. "
                f"Next automated update available on request."
            ),
        },
        "GN": {
            "severity": "Y",
            "content": (
                f"EMERGENCY INFO ({timestamp}): {location_name} area. "
                f"General emergency conditions reported in your region. "
                f"ACTIONS: Stay indoors if safe. Secure water and supplies. "
                f"Keep phone charged for emergency calls. "
                f"Follow instructions from local emergency services. "
                f"If in immediate danger, call 000 (AU) / 911 (US) / 112 (EU). "
                f"Avoid unnecessary travel. Check on vulnerable neighbours. "
                f"Next automated update available on request."
            ),
        },
    }

    return templates.get(disaster, templates["GN"])
