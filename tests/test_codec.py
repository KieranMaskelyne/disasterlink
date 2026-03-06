"""Tests for the SMS protocol codec."""

import pytest
from server.codec import (
    decode_request,
    encode_response,
    SMS_MAX_LENGTH,
)


class TestDecodeRequest:
    def test_basic_decode(self):
        result = decode_request("DL1|-27.4698,153.0251|en")
        assert result["latitude"] == pytest.approx(-27.4698)
        assert result["longitude"] == pytest.approx(153.0251)
        assert result["language"] == "en"

    def test_language_normalised_to_lowercase(self):
        result = decode_request("DL1|0.0,0.0|EN")
        assert result["language"] == "en"

    def test_coordinate_boundaries(self):
        decode_request("DL1|90.0,180.0|en")
        decode_request("DL1|-90.0,-180.0|en")

    def test_raw_sms_preserved(self):
        result = decode_request("DL1|10.0,20.0|fr")
        assert result["raw_sms"] == "DL1|10.0,20.0|fr"

    def test_various_languages(self):
        for lang in ["en", "es", "fr", "de", "ja", "zh"]:
            result = decode_request(f"DL1|0.0,0.0|{lang}")
            assert result["language"] == lang

    def test_invalid_format_raises(self):
        with pytest.raises(ValueError, match="Invalid request format"):
            decode_request("hello world")

    def test_wrong_protocol_version_raises(self):
        with pytest.raises(ValueError, match="Invalid request format"):
            decode_request("DL2|0.0,0.0|en")

    def test_missing_fields_raises(self):
        with pytest.raises(ValueError, match="Invalid request format"):
            decode_request("DL1|0.0,0.0")

    def test_too_many_fields_raises(self):
        with pytest.raises(ValueError, match="Invalid request format"):
            decode_request("DL1|0.0,0.0|en|extra")

    def test_invalid_coordinates_raises(self):
        with pytest.raises(ValueError):
            decode_request("DL1|abc,def|en")

    def test_out_of_range_coordinates_raises(self):
        with pytest.raises(ValueError, match="out of range"):
            decode_request("DL1|91.0,0.0|en")

    def test_whitespace_stripped(self):
        result = decode_request("  DL1|0.0,0.0|en  \n")
        assert result["language"] == "en"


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
        reassembled = " ".join(
            p.split("|", 3)[3] for p in parts
        )
        assert reassembled == content

    def test_end_to_end_decode_generate_encode(self):
        """A decoded request can be processed and encoded within SMS limits."""
        req = decode_request("DL1|-27.4698,153.0251|en")
        from server.responder import generate
        resp = generate(req)
        parts = encode_response(resp["severity"], resp["content"])
        for part in parts:
            assert len(part) <= SMS_MAX_LENGTH
