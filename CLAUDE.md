# DisasterLink

## What This Project Does

DisasterLink is an SMS-based emergency information system for natural disaster victims. When mobile data networks go down during a disaster (but GSM/SMS still works), users send a compact encoded SMS containing their GPS coordinates to a host server via Twilio. The server generates a situational emergency advisory and replies via SMS — no mobile data required on the user's end.

## Architecture

```
User Phone (App)  --SMS (GSM)--> Twilio (Gateway) --Webhook (HTTPS)--> Host Server (Flask/Python)
User Phone (App)  <--SMS (GSM)-- Twilio (Gateway) <--Twilio REST API-- Host Server (Flask/Python)
```

The system has two sides:
- **User app** (`app/`): React-based mobile UI that encodes GPS into SMS and decodes response SMS
- **Host server** (`server/`): Python/Flask backend that receives SMS via Twilio webhook, generates emergency advisories, and replies via Twilio API

## Tech Stack

- **Server**: Python 3.10+, Flask, Twilio SDK
- **App**: React (JSX), designed as mobile-first single-file component
- **SMS Gateway**: Twilio (webhook inbound, REST API outbound)
- **Protocol**: Custom compact text encoding (see `docs/PROTOCOL.md`)

## Folder Structure

```
disasterlink/
├── CLAUDE.md              # This file — project context for Claude Code
├── README.md              # Public-facing project README
├── .gitignore
├── .env.example           # Environment config template
├── requirements.txt       # Python dependencies
├── server/
│   ├── __init__.py
│   ├── app.py             # Flask application factory & routes
│   ├── codec.py           # SMS protocol encode/decode logic
│   ├── responder.py       # Response generation (templates now, LLM later)
│   ├── geocode.py         # Reverse geocoding utilities
│   ├── sms.py             # Twilio SMS send/receive helpers
│   └── config.py          # Configuration from environment
├── app/
│   └── DisasterLink.jsx   # User-facing React mobile app
├── tests/
│   ├── test_codec.py      # Protocol encoding/decoding tests
│   ├── test_responder.py  # Response generation tests
│   └── test_routes.py     # HTTP endpoint integration tests
└── docs/
    ├── PROTOCOL.md         # SMS encoding protocol specification
    └── SETUP.md            # Deployment & Twilio setup guide
```

## Key Commands

```bash
# Install dependencies
pip install -r requirements.txt

# Run the server (local mode, no Twilio needed)
python -m server.app

# Run tests
python -m pytest tests/ -v

# Test endpoint (while server is running)
curl -X POST http://localhost:5000/api/test \
  -H "Content-Type: application/json" \
  -d '{"sms_text": "DL1|-27.4698,153.0251|en|FL|2"}'
```

## Environment Variables

Configured via `.env` file (copy `.env.example`):
- `TWILIO_ACCOUNT_SID` — Twilio account identifier
- `TWILIO_AUTH_TOKEN` — Twilio auth token (keep secret)
- `TWILIO_PHONE_NUMBER` — Your Twilio phone number (E.164 format)
- `WEBHOOK_BASE_URL` — Public URL for Twilio webhooks (ngrok for dev)
- `PORT` — Server port (default: 5000)

## Development Conventions

- Server code uses Python type hints throughout
- All SMS messages must stay within 160 characters per part
- Phone numbers in logs are SHA-256 hashed (privacy)
- Twilio webhook signatures are validated in production mode
- The server gracefully degrades to LOCAL mode if Twilio SDK/credentials are missing
- Tests should cover: protocol encoding/decoding, all 6 disaster types, SMS length limits, invalid input handling

## Current State & Roadmap

### Done (v0.2)
- SMS protocol codec (encode/decode) with 160-char compliance
- Templated emergency responses for 6 disaster types
- Flask server with Twilio webhook integration
- Twilio signature validation for security
- Request audit logging (JSONL, phone numbers hashed)
- React user app with native SMS sending and response decoding
- Local test mode (HTTP) and real SMS mode

### Next Up
- [ ] LLM integration for intelligent response generation (Claude API)
- [ ] RAG from trusted data sources (BOM, FEMA, GDACS, ReliefWeb)
- [ ] Rate limiting per phone number
- [ ] Multi-language response generation
- [ ] Native mobile app packaging (React Native or PWA)
- [ ] Production deployment (Railway/Render/Fly.io)
- [ ] Monitoring and alerting
