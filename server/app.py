"""
DisasterLink Host Server — Flask application and routes.

Run directly:  python -m server.app
"""

import json
import hashlib
import logging
from datetime import datetime, timezone

from flask import Flask, request, jsonify, abort

from server import config
from server.codec import decode_request, encode_response, SEVERITY_MAP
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
        "disaster_type": req_data["disaster_type"],
        "urgency": req_data["urgency"],
        "response_severity": severity,
        "sms_parts_sent": sms_count,
    }
    try:
        with open(config.REQUEST_LOG_FILE, "a") as f:
            f.write(json.dumps(record) + "\n")
    except Exception as e:
        log.error(f"Failed to write request log: {e}")


def _process_request(sms_text: str, from_number: str) -> tuple[dict, list[str]]:
    """Decode → generate → encode.  Returns (response_data, sms_parts)."""
    req_data = decode_request(sms_text)

    log.info(
        f"Decoded: {req_data['disaster_name']} at "
        f"{req_data['latitude']},{req_data['longitude']} "
        f"urgency={req_data['urgency']}"
    )

    resp_data = generate(req_data)
    sms_parts = encode_response(resp_data["severity"], resp_data["content"])

    log.info(f"Sending {len(sms_parts)} SMS parts back to {from_number}")
    _log_request(from_number, req_data, resp_data["severity"], len(sms_parts))

    return resp_data, sms_parts


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------
@app.route("/sms/incoming", methods=["POST"])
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
    from_number = request.form.get("From", "unknown")

    log.info(f"Incoming SMS from {from_number}: {sms_body}")

    try:
        resp_data, sms_parts = _process_request(sms_body, from_number)
    except ValueError as e:
        log.warning(f"Invalid request from {from_number}: {e}")
        help_text = (
            "DisasterLink: Message not recognised. "
            "Send via the DisasterLink app or use format: "
            "DL1|lat,lng|lang|TYPE|urgency"
        )
        if config.TWILIO_AVAILABLE:
            from twilio.twiml.messaging_response import MessagingResponse
            twiml = MessagingResponse()
            twiml.message(help_text)
            return str(twiml), 200, {"Content-Type": "text/xml"}
        return jsonify({"status": "error", "message": str(e)}), 400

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
def api_test():
    """Local testing endpoint — simulates receiving an SMS without Twilio."""
    data = request.get_json(force=True)
    sms_text = data.get("sms_text", "")
    from_number = data.get("from", "+61400000000")

    try:
        resp_data, sms_parts = _process_request(sms_text, from_number)
    except ValueError as e:
        return jsonify({"status": "error", "message": str(e)}), 400

    return jsonify({
        "status": "ok",
        "sms_parts": sms_parts,
        "sms_parts_count": len(sms_parts),
        "severity": resp_data["severity"],
        "severity_description": SEVERITY_MAP[resp_data["severity"]],
        "mode": config.MODE,
    })


@app.route("/api/test/send", methods=["POST"])
def api_test_send():
    """Test endpoint that sends a real SMS via Twilio."""
    if config.MODE != "TWILIO":
        return jsonify({"status": "error", "message": "Twilio not configured"}), 503

    data = request.get_json(force=True)
    to_number = data.get("to", "")
    sms_text = data.get("sms_text", "")

    if not to_number:
        return jsonify({"status": "error", "message": "Missing 'to' phone number"}), 400

    try:
        resp_data, sms_parts = _process_request(sms_text, to_number)
    except ValueError as e:
        return jsonify({"status": "error", "message": str(e)}), 400

    results = send_sms(to_number, sms_parts)
    return jsonify({"status": "ok", "sent_to": to_number, "sms_parts": sms_parts, "delivery_results": results})


@app.route("/api/health", methods=["GET"])
def health():
    """Health check."""
    return jsonify({
        "status": "ok",
        "service": "DisasterLink Host",
        "mode": config.MODE,
        "twilio_configured": config.TWILIO_CONFIGURED,
        "twilio_sdk_available": config.TWILIO_AVAILABLE,
        "twilio_phone": config.TWILIO_PHONE_NUMBER[:6] + "****" if config.TWILIO_PHONE_NUMBER else None,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    })


@app.route("/api/stats", methods=["GET"])
def stats():
    """Basic request statistics from the audit log."""
    try:
        with open(config.REQUEST_LOG_FILE, "r") as f:
            records = [json.loads(line) for line in f if line.strip()]
    except FileNotFoundError:
        records = []

    disaster_counts: dict[str, int] = {}
    severity_counts: dict[str, int] = {}
    for r in records:
        dt = r.get("disaster_type", "GN")
        sv = r.get("response_severity", "Y")
        disaster_counts[dt] = disaster_counts.get(dt, 0) + 1
        severity_counts[sv] = severity_counts.get(sv, 0) + 1

    return jsonify({
        "total_requests": len(records),
        "disaster_types": disaster_counts,
        "severities": severity_counts,
        "latest": records[-1] if records else None,
    })


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------
def main():
    print("=" * 60)
    print("  DisasterLink Host Server v0.2")
    print("=" * 60)
    print(f"  Mode:         {config.MODE}")
    print(f"  Port:         {config.PORT}")
    if config.MODE == "TWILIO":
        print(f"  Twilio #:     {config.TWILIO_PHONE_NUMBER}")
        wh = f"{config.WEBHOOK_BASE_URL}/sms/incoming" if config.WEBHOOK_BASE_URL else "(set WEBHOOK_BASE_URL)"
        print(f"  Webhook URL:  {wh}")
    else:
        print(f"  Test URL:     http://localhost:{config.PORT}/api/test")
    print(f"  Health:       http://localhost:{config.PORT}/api/health")
    print("=" * 60)
    print()
    app.run(host="0.0.0.0", port=config.PORT, debug=(config.MODE == "LOCAL"))


if __name__ == "__main__":
    main()
