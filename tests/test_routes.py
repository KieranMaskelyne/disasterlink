"""Integration tests for Flask routes."""

import json
import pytest
from server.app import app


@pytest.fixture
def client():
    app.config["TESTING"] = True
    with app.test_client() as client:
        yield client


class TestHealthEndpoint:
    def test_health_returns_ok(self, client):
        resp = client.get("/api/health")
        assert resp.status_code == 200
        data = resp.get_json()
        assert data["status"] == "ok"
        assert data["service"] == "DisasterLink Host"


class TestApiTest:
    def test_valid_request(self, client):
        resp = client.post(
            "/api/test",
            json={"sms_text": "DL1|-27.4698,153.0251|en|FL|2"},
        )
        assert resp.status_code == 200
        data = resp.get_json()
        assert data["status"] == "ok"
        assert len(data["sms_parts"]) > 0
        assert data["severity"] in ["G", "Y", "R", "B"]

    def test_invalid_request_returns_400(self, client):
        resp = client.post(
            "/api/test",
            json={"sms_text": "not a valid message"},
        )
        assert resp.status_code == 400
        data = resp.get_json()
        assert data["status"] == "error"

    def test_all_disaster_types(self, client):
        from server.codec import DISASTER_TYPES
        for dtype in DISASTER_TYPES:
            resp = client.post(
                "/api/test",
                json={"sms_text": f"DL1|0.0,0.0|en|{dtype}|2"},
            )
            assert resp.status_code == 200

    def test_sms_parts_within_limit(self, client):
        resp = client.post(
            "/api/test",
            json={"sms_text": "DL1|-27.4698,153.0251|en|TS|3"},
        )
        data = resp.get_json()
        for part in data["sms_parts"]:
            assert len(part) <= 160


class TestSmsIncoming:
    def test_local_mode_form_post(self, client):
        """In LOCAL mode, the webhook should work without signature validation."""
        resp = client.post(
            "/sms/incoming",
            data={
                "Body": "DL1|-33.87,151.21|en|EQ|2",
                "From": "+61412345678",
                "MessageSid": "SMtest123",
            },
        )
        # In local mode, should return JSON
        assert resp.status_code == 200

    def test_invalid_sms_body(self, client):
        resp = client.post(
            "/sms/incoming",
            data={"Body": "hello", "From": "+61400000000", "MessageSid": "SM0"},
        )
        # Should still return 200 (or 400 in local mode) with a help message
        assert resp.status_code in [200, 400]
