# DisasterLink

**SMS-based emergency intelligence for natural disaster victims.**

When mobile data networks fail during a natural disaster, DisasterLink lets users send a compact SMS containing their GPS coordinates to a host server. The server generates a situational emergency advisory and replies via SMS — all over GSM, no data connection needed.

## How It Works

1. User opens the app, selects disaster type and urgency
2. App encodes GPS coordinates into a compact SMS (~35 characters)
3. SMS is sent to the DisasterLink host phone number (Twilio)
4. Server decodes the request, generates an emergency advisory
5. Server replies via SMS with actionable safety information (3-4 messages)
6. User reads the decoded advisory on their phone

## Quick Start

```bash
# Clone and install
git clone <your-repo-url>
cd disasterlink
pip install -r requirements.txt

# Run locally (no Twilio needed)
python -m server.app

# Test it
curl -X POST http://localhost:5000/api/test \
  -H "Content-Type: application/json" \
  -d '{"sms_text": "DL1|-27.4698,153.0251|en|FL|2"}'

# Run tests
python -m pytest tests/ -v
```

For full setup with real SMS via Twilio, see [docs/SETUP.md](docs/SETUP.md).

## Project Structure

```
disasterlink/
├── server/          # Python/Flask host server
│   ├── app.py       # Routes and entry point
│   ├── codec.py     # SMS protocol encode/decode
│   ├── responder.py # Response generation
│   ├── sms.py       # Twilio integration
│   └── ...
├── app/             # React mobile app
├── tests/           # Test suite
└── docs/            # Protocol spec and setup guide
```

## Status

**Prototype (v0.2)** — Working SMS transport via Twilio with templated emergency responses. LLM-powered responses and trusted data source integration are on the roadmap.

## License

TBD
