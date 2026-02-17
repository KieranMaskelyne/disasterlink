"""Tests for the response generation module."""

import pytest
from server.codec import decode_request, DISASTER_TYPES, SEVERITY_MAP
from server.responder import generate


class TestResponder:
    def _make_request(self, disaster="FL", urgency=2, lat=-27.4698, lng=153.0251):
        return decode_request(f"DL1|{lat},{lng}|en|{disaster}|{urgency}")

    def test_returns_severity_and_content(self):
        resp = generate(self._make_request())
        assert "severity" in resp
        assert "content" in resp
        assert resp["severity"] in SEVERITY_MAP

    def test_all_disaster_types_produce_response(self):
        for dtype in DISASTER_TYPES:
            resp = generate(self._make_request(disaster=dtype))
            assert len(resp["content"]) > 50, f"{dtype} response too short"

    def test_flood_severity_scales_with_urgency(self):
        low = generate(self._make_request(disaster="FL", urgency=1))
        high = generate(self._make_request(disaster="FL", urgency=3))
        assert low["severity"] == "Y"
        assert high["severity"] == "R"

    def test_tsunami_always_extreme(self):
        for urg in [1, 2, 3]:
            resp = generate(self._make_request(disaster="TS", urgency=urg))
            assert resp["severity"] == "B"

    def test_response_contains_location_name(self):
        resp = generate(self._make_request(lat=-27.47, lng=153.02))
        assert "Brisbane" in resp["content"]

    def test_unknown_location_uses_coordinates(self):
        resp = generate(self._make_request(lat=0.0, lng=0.0))
        assert "0.00" in resp["content"]

    def test_response_contains_timestamp(self):
        resp = generate(self._make_request())
        assert "UTC" in resp["content"]
