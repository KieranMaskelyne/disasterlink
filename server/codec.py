"""
SMS Protocol Codec for DisasterLink.

Request format:  DL1|<lat>,<lng>|<lang>|<type>|<urgency>
Response format: DL1R|<part>/<total>|<severity>|<content>

See docs/PROTOCOL.md for full specification.
"""

SMS_MAX_LENGTH = 160

DISASTER_TYPES: dict[str, str] = {
    "EQ": "Earthquake",
    "FL": "Flood",
    "CY": "Cyclone/Hurricane/Typhoon",
    "WF": "Wildfire/Bushfire",
    "TS": "Tsunami",
    "GN": "General/Unknown Emergency",
}

URGENCY_LEVELS: dict[str, str] = {
    "1": "Information request only",
    "2": "Need guidance and recommendations",
    "3": "Immediate danger - need urgent help",
}

SEVERITY_MAP: dict[str, str] = {
    "G": "GREEN - Safe / All Clear",
    "Y": "YELLOW - Caution / Monitor",
    "R": "RED - Danger / Take Action",
    "B": "BLACK - Extreme / Life Threatening",
}


def decode_request(sms_text: str) -> dict:
    """
    Decode an incoming DL1 SMS request into structured data.

    Args:
        sms_text: Raw SMS body, e.g. "DL1|-27.4698,153.0251|en|FL|2"

    Returns:
        Dict with keys: latitude, longitude, language, disaster_type,
        disaster_name, urgency, urgency_description, raw_sms

    Raises:
        ValueError: If the message format is invalid.
    """
    sms_text = sms_text.strip()
    parts = sms_text.split("|")

    if len(parts) != 5 or parts[0] != "DL1":
        raise ValueError(f"Invalid request format: {sms_text}")

    coords = parts[1].split(",")
    if len(coords) != 2:
        raise ValueError(f"Invalid coordinates: {parts[1]}")

    try:
        lat, lng = float(coords[0]), float(coords[1])
    except ValueError:
        raise ValueError(f"Non-numeric coordinates: {parts[1]}")

    if not (-90 <= lat <= 90) or not (-180 <= lng <= 180):
        raise ValueError(f"Coordinates out of range: {lat}, {lng}")

    lang = parts[2].lower()
    disaster_type = parts[3].upper()
    urgency = parts[4]

    if disaster_type not in DISASTER_TYPES:
        raise ValueError(f"Unknown disaster type: {disaster_type}")
    if urgency not in URGENCY_LEVELS:
        raise ValueError(f"Unknown urgency level: {urgency}")

    return {
        "latitude": lat,
        "longitude": lng,
        "language": lang,
        "disaster_type": disaster_type,
        "disaster_name": DISASTER_TYPES[disaster_type],
        "urgency": int(urgency),
        "urgency_description": URGENCY_LEVELS[urgency],
        "raw_sms": sms_text,
    }


def encode_response(severity: str, content: str) -> list[str]:
    """
    Encode a response into SMS-compatible message parts (<=160 chars each).

    Args:
        severity: One of G, Y, R, B.
        content: The advisory text to send.

    Returns:
        List of SMS message strings, each <=160 chars.

    Raises:
        ValueError: If severity code is invalid.
    """
    severity = severity.upper()
    if severity not in SEVERITY_MAP:
        raise ValueError(f"Unknown severity: {severity}")

    # Overhead: "DL1R|X/Y|S|" ≈ 12 chars (up to 14 for double-digit parts)
    overhead = 12
    max_content_per_msg = SMS_MAX_LENGTH - overhead

    words = content.split()
    parts: list[str] = []
    current_part = ""

    for word in words:
        test = f"{current_part} {word}".strip() if current_part else word
        if len(test) <= max_content_per_msg:
            current_part = test
        else:
            if current_part:
                parts.append(current_part)
            current_part = word

    if current_part:
        parts.append(current_part)

    total = len(parts)
    messages: list[str] = []
    for i, part_content in enumerate(parts, 1):
        msg = f"DL1R|{i}/{total}|{severity}|{part_content}"
        messages.append(msg)

    return messages
