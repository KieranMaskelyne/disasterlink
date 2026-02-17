"""Tests for the SMS protocol codec."""

import pytest
from server.codec import (
    decode_request,
    encode_response,
    DISASTER_TYPES,
    URGENCY_LEVELS,
    SMS_MAX_LENGTH,
)


class TestDecodeRequest:
    def test_basic_decode(self):
        result = decode_request("DL1|-27.4698,153.0251|en|FL|2")
        assert result["latitude"] == pytest.approx(-27.4698)
        assert result["longitude"] == pytest.approx(153.0251)
        assert result["language"] == "en"
        assert result["disaster_type"] == "FL"
        assert result["urgency"] == 2

    def test_all_disaster_types(self):
        for dtype in DISASTER_TYPES:
            result = decode_request(f"DL1|0.0,0.0|en|{dtype}|1")
            assert result["disaster_type"] == dtype
            assert result["disaster_name"] == DISASTER_TYPES[dtype]

    def test_all_urgency_levels(self):
        for level in URGENCY_LEVELS:
            result = decode_request(f"DL1|0.0,0.0|en|GN|{level}")
            assert result["urgency"] == int(level)

    def test_language_normalised_to_lowercase(self):
        result = decode_request("DL1|0.0,0.0|EN|GN|1")
        assert result["language"] == "en"

    def test_coordinate_boundaries(self):
        # Extremes should work
        decode_request("DL1|90.0,180.0|en|GN|1")
        decode_request("DL1|-90.0,-180.0|en|GN|1")

    def test_invalid_format_raises(self):
        with pytest.raises(ValueError, match="Invalid request format"):
            decode_request("hello world")

    def test_wrong_protocol_version_raises(self):
        with pytest.raises(ValueError, match="Invalid request format"):
            decode_request("DL2|0.0,0.0|en|GN|1")

    def test_missing_fields_raises(self):
        with pytest.raises(ValueError, match="Invalid request format"):
            decode_request("DL1|0.0,0.0|en|FL")

    def test_invalid_coordinates_raises(self):
        with pytest.raises(ValueError):
            decode_request("DL1|abc,def|en|GN|1")

    def test_out_of_range_coordinates_raises(self):
        with pytest.raises(ValueError, match="out of range"):
            decode_request("DL1|91.0,0.0|en|GN|1")

    def test_unknown_disaster_type_raises(self):
        with pytest.raises(ValueError, match="Unknown disaster type"):
            decode_request("DL1|0.0,0.0|en|XX|1")

    def test_unknown_urgency_raises(self):
        with pytest.raises(ValueError, match="Unknown urgency level"):
            decode_request("DL1|0.0,0.0|en|GN|9")

    def test_whitespace_stripped(self):
        result = decode_request("  DL1|0.0,0.0|en|GN|1  \n")
        assert result["disaster_type"] == "GN"


class TestEncodeResponse:
    def test_short_content_single_part(self):
        parts = encode_response("Y", "Short message.")
        assert len(parts) == 1
        assert parts[0].startswith("DL1R|1/1|Y|")
        assert len(parts[0]) <= SMS_MAX_LENGTH

    def test_all_parts_within_sms_limit(self):
        long_content = "This is a test word. " * 30  # ~600 chars
        parts = encode_response("R", long_content)
        for part in parts:
            assert len(part) <= SMS_MAX_LENGTH, f"Part exceeds limit: {len(part)} chars"

    def test_parts_numbered_correctly(self):
        long_content = "word " * 200
        parts = encode_response("Y", long_content)
        total = len(parts)
        for i, part in enumerate(parts, 1):
            assert part.startswith(f"DL1R|{i}/{total}|Y|")

    def test_all_severity_codes(self):
        for code in ["G", "Y", "R", "B"]:
            parts = encode_response(code, "Test.")
            assert f"|{code}|" in parts[0]

    def test_invalid_severity_raises(self):
        with pytest.raises(ValueError, match="Unknown severity"):
            encode_response("X", "Test.")

    def test_content_preserved(self):
        content = "Alpha bravo charlie delta."
        parts = encode_response("G", content)
        # Reassemble content from parts
        reassembled = " ".join(
            p.split("|", 3)[3] for p in parts
        )
        assert reassembled == content

    def test_all_disaster_responses_fit_sms(self):
        """Every disaster type at every urgency level must produce valid SMS."""
        for dtype in DISASTER_TYPES:
            for urg in ["1", "2", "3"]:
                req = decode_request(f"DL1|-27.4698,153.0251|en|{dtype}|{urg}")
                # Import responder here to avoid circular deps in test
                from server.responder import generate
                resp = generate(req)
                parts = encode_response(resp["severity"], resp["content"])
                for part in parts:
                    assert len(part) <= SMS_MAX_LENGTH, (
                        f"{dtype}/urg={urg}: part is {len(part)} chars"
                    )
