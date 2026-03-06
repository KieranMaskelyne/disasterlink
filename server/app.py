"""
DisasterLink Host Server — Flask application and routes.

Run directly:  python -m server.app
"""

import json
import hashlib
import logging
from datetime import datetime, timezone
from functools import wraps

from flask import Flask, request, jsonify, abort
from flask_cors import CORS
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address

from server import config
from server.codec import decode_request, encode_response, SEVERITY_MAP
from server.llm import LLMError
from server.responder import generate
from server.sms import send_sms, validate_signature

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------
logging.basicConfig(
    level=getattr(logging, config.LOG_LEVEL.upper(), logging.INFO),
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
log = logging.getLogger("disasterlink")

# ---------------------------------------------------------------------------
# Flask app
# ---------------------------------------------------------------------------
app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 1024  # 1KB max — SMS payloads are tiny

# ---------------------------------------------------------------------------
# CORS — only on /api/* routes, restricted to allowed origins
# ---------------------------------------------------------------------------
CORS(app, resources={r"/api/*": {"origins": config.ALLOWED_ORIGINS}})

# ---------------------------------------------------------------------------
# Rate limiting
# ---------------------------------------------------------------------------
limiter = Limiter(
    get_remote_address,
    app=app,
    default_limits=[],
    storage_uri="memory://",
)


# ---------------------------------------------------------------------------
# Security headers middleware
# ---------------------------------------------------------------------------
@app.after_request
def set_security_headers(response):
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Content-Security-Policy"] = "default-src 'none'"
    response.headers["X-Permitted-Cross-Domain-Policies"] = "none"
    return response


# ---------------------------------------------------------------------------
# Auth decorator for protected endpoints
# ---------------------------------------------------------------------------
def require_api_key(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if not config.API_KEY:
            log.warning("API_KEY not configured — rejecting protected request")
            abort(403)
        token = request.headers.get("X-API-Key", "")
        if not token or token != config.API_KEY:
            log.warning(f"Rejected request with invalid API key from {request.remote_addr}")
            abort(401)
        return f(*args, **kwargs)
    return decorated


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _log_request(from_number: str, req_data: dict, severity: str, sms_count: int):
    """Append a request record to the JSONL audit log."""
    record = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "from_hash": hashlib.sha256(from_number.encode()).hexdigest()[:16],
        "lat": req_data["latitude"],
        "lng": req_data["longitude"],
        "language": req_data.get("language", "en"),
        "response_severity": severity,
        "sms_parts_sent": sms_count,
    }
    try:
        with open(config.REQUEST_LOG_FILE, "a") as f:
            f.write(json.dumps(record) + "\n")
    except Exception as e:
        log.error(f"Failed to write request log: {e}")


def _process_request(sms_text: str, from_number: str) -> tuple[dict, list[str]]:
    """Decode → search → generate → encode.  Returns (response_data, sms_parts)."""
    req_data = decode_request(sms_text)

    log.info(
        f"Decoded: request at "
        f"{req_data['latitude']},{req_data['longitude']} "
        f"lang={req_data['language']}"
    )

    resp_data = generate(req_data)
    sms_parts = encode_response(resp_data["severity"], resp_data["content"])

    log.info(f"Sending {len(sms_parts)} SMS parts back to {from_number}")
    _log_request(from_number, req_data, resp_data["severity"], len(sms_parts))

    return resp_data, sms_parts


def _validate_phone_number(number: str) -> bool:
    """Validate phone number matches E.164-like pattern."""
    return bool(config.PHONE_REGEX.match(number.replace(" ", "")))


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------
@app.route("/sms/incoming", methods=["POST"])
@limiter.limit("30/hour")
def sms_incoming():
    """
    Twilio webhook endpoint.

    Twilio POSTs here when an SMS arrives on the configured Twilio number.
    Form fields: Body, From, To, MessageSid.
    """
    if config.MODE == "TWILIO":
        sig = request.headers.get("X-Twilio-Signature", "")
        if not validate_signature(request.url, request.form.to_dict(), sig):
            log.warning(f"Rejected invalid Twilio signature from {request.remote_addr}")
            abort(403)

    sms_body = request.form.get("Body", "").strip()
    from_number = request.form.get("From", "").strip()

    if not from_number:
        log.warning(f"Rejected SMS with missing From field from {request.remote_addr}")
        abort(400)

    log.info(f"Incoming SMS from {from_number}: {sms_body}")

    try:
        resp_data, sms_parts = _process_request(sms_body, from_number)
    except ValueError as e:
        log.warning(f"Invalid request from {from_number}: {e}")
        help_text = (
            "DisasterLink: Message not recognised. "
            "Send via the DisasterLink app or use format: "
            "DL1|lat,lng|lang"
        )
        if config.TWILIO_AVAILABLE:
            from twilio.twiml.messaging_response import MessagingResponse
            twiml = MessagingResponse()
            twiml.message(help_text)
            return str(twiml), 200, {"Content-Type": "text/xml"}
        return jsonify({"status": "error", "message": str(e)}), 400
    except LLMError as e:
        log.error(f"LLM generation failed for {from_number}: {e}")
        error_text = "DisasterLink: Service temporarily unavailable. Please try again shortly."
        if config.TWILIO_AVAILABLE:
            from twilio.twiml.messaging_response import MessagingResponse
            twiml = MessagingResponse()
            twiml.message(error_text)
            return str(twiml), 200, {"Content-Type": "text/xml"}
        return jsonify({"status": "error", "message": "Service temporarily unavailable"}), 503

    if config.MODE == "TWILIO":
        send_sms(from_number, sms_parts)
        from twilio.twiml.messaging_response import MessagingResponse
        return str(MessagingResponse()), 200, {"Content-Type": "text/xml"}

    # Local mode: return JSON
    return jsonify({
        "status": "ok",
        "from": from_number,
        "sms_parts": sms_parts,
        "severity": resp_data["severity"],
        "severity_description": SEVERITY_MAP[resp_data["severity"]],
    })


@app.route("/api/test", methods=["POST"])
@limiter.limit("60/hour")
def api_test():
    """Local testing endpoint — simulates receiving an SMS without Twilio."""
    data = request.get_json(force=True)
    sms_text = data.get("sms_text", "")
    from_number = data.get("from", "+61400000000")

    try:
        resp_data, sms_parts = _process_request(sms_text, from_number)
    except ValueError as e:
        return jsonify({"status": "error", "message": str(e)}), 400
    except LLMError as e:
        log.error(f"LLM generation failed: {e}")
        return jsonify({"status": "error", "message": f"Generation failed: {e}"}), 503

    return jsonify({
        "status": "ok",
        "sms_parts": sms_parts,
        "sms_parts_count": len(sms_parts),
        "severity": resp_data["severity"],
        "severity_description": SEVERITY_MAP[resp_data["severity"]],
    })


@app.route("/api/test/send", methods=["POST"])
@limiter.limit("10/hour")
@require_api_key
def api_test_send():
    """Test endpoint that sends a real SMS via Twilio. Requires API key."""
    data = request.get_json(force=True)
    to_number = data.get("to", "")
    sms_text = data.get("sms_text", "")

    if not to_number:
        return jsonify({"status": "error", "message": "Missing 'to' phone number"}), 400

    if not _validate_phone_number(to_number):
        return jsonify({"status": "error", "message": "Invalid phone number format"}), 400

    if config.MODE != "TWILIO":
        return jsonify({"status": "error", "message": "Twilio not configured"}), 503

    try:
        resp_data, sms_parts = _process_request(sms_text, to_number)
    except ValueError as e:
        return jsonify({"status": "error", "message": str(e)}), 400
    except LLMError as e:
        log.error(f"LLM generation failed: {e}")
        return jsonify({"status": "error", "message": f"Generation failed: {e}"}), 503

    results = send_sms(to_number, sms_parts)
    return jsonify({"status": "ok", "sent_to": to_number, "sms_parts": sms_parts, "delivery_results": results})


@app.route("/api/health", methods=["GET"])
@limiter.limit("120/hour")
def health():
    """Health check — minimal info only."""
    return jsonify({
        "status": "ok",
        "service": "DisasterLink Host",
        "timestamp": datetime.now(timezone.utc).isoformat(),
    })


@app.route("/api/stats", methods=["GET"])
@limiter.limit("30/hour")
@require_api_key
def stats():
    """Basic request statistics from the audit log. Requires API key."""
    try:
        with open(config.REQUEST_LOG_FILE, "r") as f:
            records = [json.loads(line) for line in f if line.strip()]
    except FileNotFoundError:
        records = []

    severity_counts: dict[str, int] = {}
    for r in records:
        sv = r.get("response_severity", "Y")
        severity_counts[sv] = severity_counts.get(sv, 0) + 1

    return jsonify({
        "total_requests": len(records),
        "severities": severity_counts,
    })


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------
def main():
    print("=" * 60)
    print("  DisasterLink Host Server v0.5")
    print("=" * 60)
    print(f"  Mode:         {config.MODE}")
    print(f"  Port:         {config.PORT}")
    print(f"  CORS origins: {config.ALLOWED_ORIGINS}")
    print(f"  API key:      {'configured' if config.API_KEY else 'NOT SET (protected endpoints will reject)'}")
    print(f"  Search:       {'Brave API configured' if config.BRAVE_API_KEY else 'NOT SET (search will fail)'}")
    if config.MODE == "TWILIO":
        print(f"  Twilio #:     {config.TWILIO_PHONE_NUMBER}")
        wh = f"{config.WEBHOOK_BASE_URL}/sms/incoming" if config.WEBHOOK_BASE_URL else "(set WEBHOOK_BASE_URL)"
        print(f"  Webhook URL:  {wh}")
    else:
        print(f"  Test URL:     http://localhost:{config.PORT}/api/test")
    print(f"  Health:       http://localhost:{config.PORT}/api/health")
    print("=" * 60)
    print()
    app.run(host="0.0.0.0", port=config.PORT, debug=config.FLASK_DEBUG)


if __name__ == "__main__":
    main()
