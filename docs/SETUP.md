# DisasterLink — Setup & Deployment Guide

## What is DisasterLink?

DisasterLink is an SMS-based emergency information system. When mobile data networks
go down during a natural disaster (but GSM/SMS still works), users can send a compact
SMS from the app containing their GPS coordinates. A host server receives the SMS
via Twilio, generates a situational advisory, and replies via SMS — all without
needing mobile data on the user's end.

---

## Architecture

```
┌──────────────┐     SMS (GSM)      ┌─────────────┐     Webhook (HTTPS)     ┌──────────────────┐
│  User Phone  │ ──────────────────► │   Twilio    │ ──────────────────────► │  Host Server     │
│  (App)       │                     │   (Gateway) │                         │  (Flask + Python) │
│              │ ◄────────────────── │             │ ◄────────────────────── │                  │
└──────────────┘     SMS (GSM)      └─────────────┘     Twilio REST API     └──────────────────┘
```

**User Phone** → Encodes GPS coordinates into a compact SMS → sends to Twilio number
**Twilio** → Receives SMS → forwards to your server as an HTTPS webhook
**Host Server** → Decodes request → generates advisory → calls Twilio API to send reply
**User Phone** → Receives reply SMS(es) → app decodes and displays advisory

---

## Prerequisites

- **Python 3.10+** installed on your server/laptop
- A **Twilio account** (free trial works for testing): https://twilio.com
- **ngrok** (for local development): https://ngrok.com/download
- A mobile phone to test with

---

## Step 1: Twilio Account Setup

### 1a. Create Account
1. Go to https://www.twilio.com/try-twilio and sign up
2. Verify your email and phone number

### 1b. Get a Phone Number
1. In the Twilio Console, go to **Phone Numbers → Manage → Buy a Number**
2. Select a number with **SMS capability** (in a country relevant to you)
3. Note this number — it's your `TWILIO_PHONE_NUMBER`

### 1c. Find Your Credentials
1. Go to the **Twilio Console Dashboard**
2. Copy your **Account SID** → this is `TWILIO_ACCOUNT_SID`
3. Copy your **Auth Token** → this is `TWILIO_AUTH_TOKEN`

### 1d. Trial Account Limitations
On a free Twilio trial:
- You can only send SMS to **verified phone numbers** (add yours under Verified Caller IDs)
- Outgoing SMS will be prefixed with "Sent from your Twilio trial account"
- You get ~$15 of free credit (enough for hundreds of test messages)

To remove these limits, upgrade your Twilio account (pay-as-you-go, ~$0.01/SMS).

---

## Step 2: Server Setup

### 2a. Install Dependencies
```bash
cd disasterlink
pip install -r requirements.txt
```

This installs Flask, the Twilio SDK, and python-dotenv.

### 2b. Configure Environment
```bash
cp .env.example .env
```

Edit `.env` with your values:
```
TWILIO_ACCOUNT_SID=ACxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
TWILIO_AUTH_TOKEN=xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
TWILIO_PHONE_NUMBER=+61400000000
WEBHOOK_BASE_URL=https://your-ngrok-url.ngrok-free.app
PORT=5000
```

Leave `WEBHOOK_BASE_URL` blank for now — we'll set it in the next step.

### 2c. Start the Server
```bash
python server.py
```

You should see:
```
============================================================
  DisasterLink Host Server v0.2
============================================================
  Mode:         TWILIO
  Port:         5000
  Twilio #:     +61400000000
  ...
```

If mode says `LOCAL`, double-check your `.env` values and that `twilio` is installed.

---

## Step 3: Expose Server to the Internet (ngrok)

Twilio needs to reach your server via HTTPS. For local development, use ngrok:

### 3a. Install & Start ngrok
```bash
# Install (macOS)
brew install ngrok

# Or download from https://ngrok.com/download

# Start tunnel
ngrok http 5000
```

### 3b. Copy the URL
ngrok will show something like:
```
Forwarding  https://abc123.ngrok-free.app → http://localhost:5000
```

Copy the `https://...` URL.

### 3c. Update Config
1. Edit your `.env` file and set:
   ```
   WEBHOOK_BASE_URL=https://abc123.ngrok-free.app
   ```
2. Restart the server (`Ctrl+C`, then `python server.py`)

### 3d. Configure Twilio Webhook
1. In Twilio Console → **Phone Numbers → Manage → Active Numbers**
2. Click your number
3. Under **Messaging Configuration**:
   - Set "A message comes in" to **Webhook**
   - URL: `https://abc123.ngrok-free.app/sms/incoming`
   - Method: **HTTP POST**
4. Click **Save configuration**

---

## Step 4: Test the System

### 4a. Test via HTTP (no SMS needed)
```bash
curl -X POST http://localhost:5000/api/test \
  -H "Content-Type: application/json" \
  -d '{"sms_text": "DL1|-27.4698,153.0251|en|FL|2"}'
```

You should get a JSON response with the encoded SMS parts.

### 4b. Test Real SMS Delivery
```bash
curl -X POST http://localhost:5000/api/test/send \
  -H "Content-Type: application/json" \
  -d '{"to": "+61412345678", "sms_text": "DL1|-27.4698,153.0251|en|FL|2"}'
```
(Replace with your real phone number)

You should receive SMS messages on your phone within seconds.

### 4c. Test Full Round-Trip
1. From your phone, send this SMS to your Twilio number:
   ```
   DL1|-27.4698,153.0251|en|FL|2
   ```
2. Watch the server logs — you should see the incoming request being processed
3. You should receive reply SMS(es) with the flood advisory

### 4d. Test via the App
1. Open the DisasterLink app (the .jsx file)
2. In "Real SMS" mode: enter your Twilio number as the host number
3. Select disaster type and urgency
4. Tap "Open SMS App to Send" — your phone's SMS app opens with the message
5. Send it
6. Wait for reply SMS(es)
7. Paste them into the app's decode screen

---

## Step 5: Health & Monitoring

- **Health check**: `GET /api/health` — shows server status and Twilio config
- **Request stats**: `GET /api/stats` — shows request counts by disaster type
- **Request log**: All requests are logged to `disasterlink_requests.jsonl`
  (phone numbers are hashed for privacy)

---

## Production Deployment Considerations

For moving beyond prototype:

### Server Hosting
Replace ngrok with a real server. Options:
- **Railway / Render / Fly.io** — easy Python deployment, free tiers available
- **AWS EC2 / DigitalOcean** — more control
- **Heroku** — simple but paid

The key requirement: a publicly accessible HTTPS endpoint.

### Security
- The server validates Twilio webhook signatures (prevents spoofed requests)
- Phone numbers are hashed in logs (privacy)
- Consider rate limiting to prevent abuse (e.g., max 10 requests per phone per hour)

### Reliability
- The server is stateless — can be deployed behind a load balancer
- Consider adding a message queue (Redis/SQS) between webhook receipt and processing
- Add monitoring/alerting (e.g., if the server goes down during a disaster)

### SMS Costs
- Twilio SMS costs vary by country (~$0.01-0.08 per message)
- Each request uses 1 inbound + 3-4 outbound SMS ≈ $0.05-0.40 per interaction
- Budget accordingly for expected disaster-event volumes

---

## File Reference

| File | Purpose |
|---|---|
| `server.py` | Host server — Twilio webhook + response generation |
| `.env.example` | Configuration template |
| `requirements.txt` | Python dependencies |
| `app.jsx` | User-facing mobile app (React) |
| `PROTOCOL.md` | SMS encoding protocol specification |
| `SETUP.md` | This file |
