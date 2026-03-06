"""Configuration loaded from environment variables."""

import os
import re
import sys

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass  # .env support is optional

# Twilio credentials
TWILIO_ACCOUNT_SID: str = os.environ.get("TWILIO_ACCOUNT_SID", "")
TWILIO_AUTH_TOKEN: str = os.environ.get("TWILIO_AUTH_TOKEN", "")
TWILIO_PHONE_NUMBER: str = os.environ.get("TWILIO_PHONE_NUMBER", "")
WEBHOOK_BASE_URL: str = os.environ.get("WEBHOOK_BASE_URL", "")

# Server
PORT: int = int(os.environ.get("PORT", "5000"))
LOG_LEVEL: str = os.environ.get("LOG_LEVEL", "INFO")
REQUEST_LOG_FILE: str = os.environ.get("REQUEST_LOG_FILE", "disasterlink_requests.jsonl")
FLASK_DEBUG: bool = os.environ.get("FLASK_DEBUG", "").lower() in ("1", "true", "yes")

# Security
API_KEY: str = os.environ.get("API_KEY", "")
ALLOWED_ORIGINS: list[str] = [
    o.strip() for o in os.environ.get("ALLOWED_ORIGINS", "http://localhost:5173").split(",") if o.strip()
]

# Derived
TWILIO_CONFIGURED: bool = all([TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN, TWILIO_PHONE_NUMBER])

# Check for Twilio SDK
try:
    import twilio  # noqa: F401
    TWILIO_AVAILABLE: bool = True
except ImportError:
    TWILIO_AVAILABLE = False

MODE: str = "TWILIO" if (TWILIO_AVAILABLE and TWILIO_CONFIGURED) else "LOCAL"

# Phone number validation pattern (E.164)
PHONE_REGEX: re.Pattern = re.compile(r"^\+?[1-9]\d{1,14}$")

# LLM Provider
ANTHROPIC_API_KEY: str = os.environ.get("ANTHROPIC_API_KEY", "")
LLM_MODEL: str = os.environ.get("LLM_MODEL", "claude-haiku-4-5-20251001")
LLM_MAX_TOKENS: int = int(os.environ.get("LLM_MAX_TOKENS", "300"))
LLM_TIMEOUT: float = float(os.environ.get("LLM_TIMEOUT", "10.0"))

# Search Provider (Brave Search)
BRAVE_API_KEY: str = os.environ.get("BRAVE_API_KEY", "")
SEARCH_TIMEOUT: float = float(os.environ.get("SEARCH_TIMEOUT", "5.0"))
SEARCH_RESULTS_COUNT: int = int(os.environ.get("SEARCH_RESULTS_COUNT", "5"))
SEARCH_FRESHNESS: str = os.environ.get("SEARCH_FRESHNESS", "pw")
