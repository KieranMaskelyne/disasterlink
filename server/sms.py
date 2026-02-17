"""Twilio SMS send/receive helpers."""

import logging

from server import config

log = logging.getLogger("disasterlink")

# Lazy-loaded Twilio objects (only initialised if SDK + credentials available)
_twilio_client = None
_twilio_validator = None


def _init_twilio():
    """Initialise the Twilio client and validator once."""
    global _twilio_client, _twilio_validator
    if _twilio_client is not None:
        return

    if not config.TWILIO_AVAILABLE or not config.TWILIO_CONFIGURED:
        return

    from twilio.rest import Client as TwilioClient
    from twilio.request_validator import RequestValidator

    _twilio_client = TwilioClient(config.TWILIO_ACCOUNT_SID, config.TWILIO_AUTH_TOKEN)
    _twilio_validator = RequestValidator(config.TWILIO_AUTH_TOKEN)


def send_sms(to_number: str, messages: list[str]) -> list[dict]:
    """
    Send one or more SMS messages to a phone number via Twilio.

    Returns a list of result dicts with SID and status.
    Falls back to simulated results if Twilio is not available.
    """
    _init_twilio()

    if _twilio_client is None:
        log.warning("Twilio not configured — simulating SMS send")
        return [{"status": "simulated", "body": m} for m in messages]

    results = []
    for body in messages:
        try:
            message = _twilio_client.messages.create(
                body=body,
                from_=config.TWILIO_PHONE_NUMBER,
                to=to_number,
            )
            results.append({"sid": message.sid, "status": message.status, "body": body})
            log.info(f"SMS sent to {to_number}: SID={message.sid} ({len(body)} chars)")
        except Exception as e:
            log.error(f"Failed to send SMS to {to_number}: {e}")
            results.append({"status": "error", "error": str(e), "body": body})

    return results


def validate_signature(url: str, post_vars: dict, signature: str) -> bool:
    """
    Validate a Twilio webhook signature.

    Returns False if Twilio is not configured (caller should decide how
    to handle that).
    """
    _init_twilio()

    if _twilio_validator is None:
        return False

    # If behind a proxy / ngrok, use the configured base URL
    if config.WEBHOOK_BASE_URL:
        from urllib.parse import urlparse
        parsed = urlparse(url)
        url = config.WEBHOOK_BASE_URL.rstrip("/") + parsed.path

    return _twilio_validator.validate(url, post_vars, signature)
