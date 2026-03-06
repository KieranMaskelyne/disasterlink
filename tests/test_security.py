"""Security tests for DisasterLink server."""

import json
import os
import pytest
from unittest.mock import patch

from server.app import app


@pytest.fixture
def client():
    app.config["TESTING"] = True
    with app.test_client() as client:
        yield client


# ---------------------------------------------------------------------------
# Security headers
# ---------------------------------------------------------------------------
class TestSecurityHeaders:
    def test_health_has_security_headers(self, client):
        resp = client.get("/api/health")
        assert resp.headers.get("X-Content-Type-Options") == "nosniff"
        assert resp.headers.get("X-Frame-Options") == "DENY"
        assert "max-age=31536000" in resp.headers.get("Strict-Transport-Security", "")
        assert resp.headers.get("Referrer-Policy") == "strict-origin-when-cross-origin"
        assert resp.headers.get("Content-Security-Policy") == "default-src 'none'"
        assert resp.headers.get("X-Permitted-Cross-Domain-Policies") == "none"

    def test_api_test_has_security_headers(self, client):
        resp = client.post("/api/test", json={"sms_text": "DL1|0.0,0.0|en"})
        assert resp.headers.get("X-Content-Type-Options") == "nosniff"
        assert resp.headers.get("X-Frame-Options") == "DENY"

    def test_error_responses_have_security_headers(self, client):
        resp = client.post("/api/test", json={"sms_text": "invalid"})
        assert resp.status_code == 400
        assert resp.headers.get("X-Content-Type-Options") == "nosniff"


# ---------------------------------------------------------------------------
# API key authentication
# ---------------------------------------------------------------------------
class TestApiKeyAuth:
    def test_stats_rejects_without_api_key(self, client):
        resp = client.get("/api/stats")
        assert resp.status_code in [401, 403]

    def test_stats_rejects_wrong_api_key(self, client):
        with patch("server.config.API_KEY", "correct-key"):
            resp = client.get("/api/stats", headers={"X-API-Key": "wrong-key"})
            assert resp.status_code == 401

    def test_stats_accepts_valid_api_key(self, client):
        with patch("server.config.API_KEY", "test-secret-key"):
            resp = client.get("/api/stats", headers={"X-API-Key": "test-secret-key"})
            assert resp.status_code == 200

    def test_test_send_rejects_without_api_key(self, client):
        resp = client.post("/api/test/send", json={"to": "+61400000000", "sms_text": "DL1|0.0,0.0|en"})
        assert resp.status_code in [401, 403]

    def test_test_send_rejects_wrong_api_key(self, client):
        with patch("server.config.API_KEY", "correct-key"):
            resp = client.post(
                "/api/test/send",
                json={"to": "+61400000000", "sms_text": "DL1|0.0,0.0|en"},
                headers={"X-API-Key": "wrong-key"},
            )
            assert resp.status_code == 401

    def test_api_test_does_not_require_key(self, client):
        """The /api/test endpoint should remain open for the PWA frontend."""
        resp = client.post("/api/test", json={"sms_text": "DL1|0.0,0.0|en"})
        assert resp.status_code == 200

    def test_health_does_not_require_key(self, client):
        """Health check should remain open for monitoring."""
        resp = client.get("/api/health")
        assert resp.status_code == 200


# ---------------------------------------------------------------------------
# Health endpoint hardening
# ---------------------------------------------------------------------------
class TestHealthEndpointHardening:
    def test_health_does_not_expose_twilio_config(self, client):
        resp = client.get("/api/health")
        data = resp.get_json()
        assert "twilio_configured" not in data
        assert "twilio_sdk_available" not in data
        assert "twilio_phone" not in data
        assert "mode" not in data

    def test_health_returns_minimal_info(self, client):
        resp = client.get("/api/health")
        data = resp.get_json()
        assert set(data.keys()) == {"status", "service", "timestamp"}


# ---------------------------------------------------------------------------
# Request size limits
# ---------------------------------------------------------------------------
class TestRequestSizeLimits:
    def test_oversized_payload_rejected(self, client):
        huge_payload = json.dumps({"sms_text": "x" * 2000})
        resp = client.post(
            "/api/test",
            data=huge_payload,
            content_type="application/json",
        )
        assert resp.status_code == 413


# ---------------------------------------------------------------------------
# Input validation
# ---------------------------------------------------------------------------
class TestInputValidation:
    def test_sms_incoming_rejects_missing_from(self, client):
        with patch("server.config.MODE", "LOCAL"):
            resp = client.post(
                "/sms/incoming",
                data={"Body": "DL1|0.0,0.0|en", "From": "", "MessageSid": "SM0"},
            )
            assert resp.status_code == 400

    def test_sms_incoming_rejects_no_from_field(self, client):
        with patch("server.config.MODE", "LOCAL"):
            resp = client.post(
                "/sms/incoming",
                data={"Body": "DL1|0.0,0.0|en", "MessageSid": "SM0"},
            )
            assert resp.status_code == 400

    def test_test_send_rejects_invalid_phone_format(self, client):
        with patch("server.config.API_KEY", "test-key"):
            resp = client.post(
                "/api/test/send",
                json={"to": "not-a-number", "sms_text": "DL1|0.0,0.0|en"},
                headers={"X-API-Key": "test-key"},
            )
            assert resp.status_code == 400
            data = resp.get_json()
            assert "Invalid phone number" in data["message"]

    def test_test_send_accepts_valid_e164_phone(self, client):
        with patch("server.config.API_KEY", "test-key"), \
             patch("server.config.MODE", "LOCAL"):
            resp = client.post(
                "/api/test/send",
                json={"to": "+61412345678", "sms_text": "DL1|0.0,0.0|en"},
                headers={"X-API-Key": "test-key"},
            )
            # Will be 503 because Twilio not configured, but auth + validation passed
            assert resp.status_code == 503


# ---------------------------------------------------------------------------
# Stats endpoint protection
# ---------------------------------------------------------------------------
class TestStatsEndpoint:
    def test_stats_does_not_expose_latest_record(self, client):
        """Stats should not include raw record data."""
        with patch("server.config.API_KEY", "test-key"):
            resp = client.get("/api/stats", headers={"X-API-Key": "test-key"})
            data = resp.get_json()
            assert "latest" not in data
