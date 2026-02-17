import { useState, useEffect, useCallback } from "react";

// --- SMS Protocol Codec (mirrors server-side logic) ---
const DISASTER_TYPES = {
  EQ: { name: "Earthquake", icon: "\u23DA", color: "#B8860B" },
  FL: { name: "Flood", icon: "\uD83C\uDF0A", color: "#1E6091" },
  CY: { name: "Cyclone", icon: "\uD83C\uDF00", color: "#6B21A8" },
  WF: { name: "Wildfire", icon: "\uD83D\uDD25", color: "#C2410C" },
  TS: { name: "Tsunami", icon: "\u3030", color: "#0E4D64" },
  GN: { name: "Unknown", icon: "\u26A0", color: "#525252" },
};

const SEVERITY = {
  G: { label: "SAFE", color: "#15803D", bg: "#052E16", desc: "All Clear" },
  Y: { label: "CAUTION", color: "#CA8A04", bg: "#422006", desc: "Monitor Situation" },
  R: { label: "DANGER", color: "#DC2626", bg: "#450A0A", desc: "Take Action Now" },
  B: { label: "EXTREME", color: "#FAFAFA", bg: "#18181B", desc: "Life Threatening" },
};

function encodeRequest(lat, lng, lang, disasterType, urgency) {
  return `DL1|${lat.toFixed(4)},${lng.toFixed(4)}|${lang}|${disasterType}|${urgency}`;
}

function decodeResponse(rawText) {
  // Accept either a single string with newlines or an array of SMS parts
  const lines = Array.isArray(rawText)
    ? rawText
    : rawText
        .split("\n")
        .map((l) => l.trim())
        .filter(Boolean);

  const decoded = [];
  for (const line of lines) {
    const match = line.match(/^DL1R\|(\d+)\/(\d+)\|([GYRB])\|(.+)$/);
    if (match) {
      decoded.push({
        part: parseInt(match[1]),
        total: parseInt(match[2]),
        severity: match[3],
        content: match[4],
      });
    }
  }

  if (decoded.length === 0) return null;

  decoded.sort((a, b) => a.part - b.part);
  return {
    severity: decoded[0].severity,
    content: decoded.map((d) => d.content).join(" "),
    parts: decoded.length,
    total: decoded[0].total,
  };
}

// --- UI Helpers ---
function PulseIndicator({ color, size = 8 }) {
  return (
    <span style={{ position: "relative", display: "inline-block", width: size, height: size }}>
      <span
        style={{
          position: "absolute",
          inset: 0,
          borderRadius: "50%",
          backgroundColor: color,
          animation: "dlpulse 2s ease-in-out infinite",
        }}
      />
      <span style={{ position: "absolute", inset: 0, borderRadius: "50%", backgroundColor: color }} />
    </span>
  );
}

function SeverityBanner({ severity, timestamp }) {
  const s = SEVERITY[severity] || SEVERITY.Y;
  return (
    <div
      style={{
        background: s.bg,
        border: `2px solid ${s.color}`,
        borderRadius: 8,
        padding: "12px 16px",
        display: "flex",
        alignItems: "center",
        justifyContent: "space-between",
        marginBottom: 16,
      }}
    >
      <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
        <PulseIndicator color={s.color} size={10} />
        <span style={{ color: s.color, fontWeight: 800, fontSize: 15, letterSpacing: 2, fontFamily: "monospace" }}>
          {s.label}
        </span>
      </div>
      <div style={{ display: "flex", flexDirection: "column", alignItems: "flex-end" }}>
        <span style={{ color: s.color, fontSize: 11, opacity: 0.8, fontFamily: "monospace" }}>{s.desc}</span>
        {timestamp && (
          <span style={{ color: s.color, fontSize: 10, opacity: 0.5, fontFamily: "monospace", marginTop: 2 }}>
            {timestamp}
          </span>
        )}
      </div>
    </div>
  );
}

// --- Main Application ---
export default function DisasterLink() {
  const [screen, setScreen] = useState("home");
  const [location, setLocation] = useState(null);
  const [locationError, setLocationError] = useState(null);
  const [disasterType, setDisasterType] = useState("GN");
  const [urgency, setUrgency] = useState(2);
  const [language, setLanguage] = useState("en");
  const [hostNumber, setHostNumber] = useState("");
  const [encodedSMS, setEncodedSMS] = useState("");
  const [rawResponse, setRawResponse] = useState("");
  const [response, setResponse] = useState(null);
  const [decodeError, setDecodeError] = useState("");
  const [history, setHistory] = useState([]);
  const [connectionMode, setConnectionMode] = useState("sms"); // "sms" or "http"
  const [httpError, setHttpError] = useState(null);

  // Acquire GPS on mount
  useEffect(() => {
    if ("geolocation" in navigator) {
      navigator.geolocation.getCurrentPosition(
        (pos) => setLocation({ lat: pos.coords.latitude, lng: pos.coords.longitude, accuracy: pos.coords.accuracy }),
        () => {
          setLocation({ lat: -27.4698, lng: 153.0251, simulated: true });
          setLocationError("GPS unavailable \u2014 using simulated location (Brisbane)");
        },
        { enableHighAccuracy: true, timeout: 10000, maximumAge: 60000 }
      );
    } else {
      setLocation({ lat: -27.4698, lng: 153.0251, simulated: true });
      setLocationError("Geolocation not supported");
    }
  }, []);

  // Generate the encoded SMS whenever inputs change
  useEffect(() => {
    if (location) {
      setEncodedSMS(encodeRequest(location.lat, location.lng, language, disasterType, urgency));
    }
  }, [location, language, disasterType, urgency]);

  // --- Send via native SMS (opens device SMS app) ---
  const handleSendSMS = () => {
    if (!location || !hostNumber.trim()) return;
    const encoded = encodeRequest(location.lat, location.lng, language, disasterType, urgency);
    setEncodedSMS(encoded);

    // sms: URI scheme works on both Android and iOS
    // Android: sms:+number?body=text
    // iOS:     sms:+number&body=text (but most browsers handle ? too)
    const smsUri = `sms:${hostNumber.trim()}?body=${encodeURIComponent(encoded)}`;
    window.open(smsUri, "_self");

    setScreen("awaiting");
  };

  // --- Send via HTTP (for local testing with server running) ---
  const handleSendHTTP = async () => {
    if (!location) return;
    setHttpError(null);
    setScreen("sending");

    const encoded = encodeRequest(location.lat, location.lng, language, disasterType, urgency);
    setEncodedSMS(encoded);

    try {
      const resp = await fetch("http://localhost:5000/api/test", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ sms_text: encoded }),
      });
      const data = await resp.json();

      if (data.status === "ok") {
        const decoded = decodeResponse(data.sms_parts);
        if (decoded) {
          setResponse(decoded);
          addToHistory(decoded);
          setScreen("result");
        }
      } else {
        setHttpError(data.message || "Unknown error");
        setScreen("home");
      }
    } catch (err) {
      setHttpError("Cannot reach server at localhost:5000. Is it running?");
      setScreen("home");
    }
  };

  // --- Decode a pasted/received SMS response ---
  const handleDecodeResponse = () => {
    setDecodeError("");
    const decoded = decodeResponse(rawResponse);
    if (!decoded) {
      setDecodeError("Could not decode. Paste all DL1R|... messages, one per line.");
      return;
    }
    setResponse(decoded);
    addToHistory(decoded);
    setScreen("result");
  };

  const addToHistory = (decoded) => {
    setHistory((prev) => [
      { timestamp: new Date().toLocaleTimeString(), ...decoded, disasterType },
      ...prev.slice(0, 9),
    ]);
  };

  // --- Shared styles ---
  const mono = { fontFamily: "'Courier New', Courier, monospace" };
  const labelStyle = {
    fontSize: 10,
    color: "#737373",
    fontWeight: 600,
    textTransform: "uppercase",
    letterSpacing: 1.5,
    marginBottom: 10,
  };

  return (
    <div
      style={{
        minHeight: "100vh",
        background: "#0A0A0A",
        color: "#E5E5E5",
        fontFamily: "system-ui, -apple-system, 'Segoe UI', sans-serif",
        maxWidth: 480,
        margin: "0 auto",
        position: "relative",
      }}
    >
      <style>{`
        @keyframes dlpulse {
          0%, 100% { opacity: 1; transform: scale(1); }
          50% { opacity: 0.3; transform: scale(2); }
        }
        @keyframes dlslide {
          from { opacity: 0; transform: translateY(16px); }
          to { opacity: 1; transform: translateY(0); }
        }
        .dl-btn {
          border: none; border-radius: 8px; font-size: 15px; font-weight: 700;
          cursor: pointer; width: 100%; letter-spacing: 0.5px; transition: all 0.15s;
          padding: 15px 20px; font-family: inherit; text-transform: uppercase;
        }
        .dl-btn:active { transform: scale(0.98); }
        .dl-btn:disabled { opacity: 0.35; cursor: not-allowed; transform: none; }
        .dl-btn-red { background: #DC2626; color: white; }
        .dl-btn-red:hover:not(:disabled) { background: #EF4444; }
        .dl-btn-outline { background: transparent; color: #A3A3A3; border: 1px solid #333; }
        .dl-btn-outline:hover { border-color: #555; color: #E5E5E5; }
        .dl-chip {
          padding: 10px 14px; border-radius: 8px; border: 2px solid #262626;
          background: #171717; cursor: pointer; transition: all 0.15s; text-align: center;
        }
        .dl-chip:hover { border-color: #404040; }
        .dl-input {
          width: 100%; padding: 12px 14px; border-radius: 8px; border: 1px solid #262626;
          background: #111; color: #E5E5E5; font-size: 14px; font-family: inherit;
          box-sizing: border-box; outline: none; transition: border-color 0.15s;
        }
        .dl-input:focus { border-color: #DC2626; }
        .dl-input::placeholder { color: #404040; }
        .dl-textarea {
          width: 100%; padding: 12px 14px; border-radius: 8px; border: 1px solid #262626;
          background: #111; color: #E5E5E5; font-size: 12px; font-family: 'Courier New', monospace;
          box-sizing: border-box; outline: none; resize: vertical; min-height: 100px;
          transition: border-color 0.15s;
        }
        .dl-textarea:focus { border-color: #DC2626; }
        .dl-textarea::placeholder { color: #404040; }
        .dl-card {
          background: #111; border: 1px solid #1A1A1A; border-radius: 12px; padding: 20px; margin-bottom: 16px;
        }
        .dl-sms-preview {
          font-family: 'Courier New', monospace; font-size: 12px; color: #525252;
          background: #0D0D0D; padding: 10px 12px; border-radius: 6px; border: 1px solid #1A1A1A;
          word-break: break-all;
        }
      `}</style>

      {/* Subtle grid */}
      <div
        style={{
          position: "fixed",
          inset: 0,
          opacity: 0.03,
          backgroundImage: "linear-gradient(#fff 1px, transparent 1px), linear-gradient(90deg, #fff 1px, transparent 1px)",
          backgroundSize: "40px 40px",
          pointerEvents: "none",
        }}
      />

      <div style={{ position: "relative", zIndex: 1, padding: "0 20px 40px" }}>
        {/* Header */}
        <header
          style={{
            padding: "20px 0 16px",
            borderBottom: "1px solid #1A1A1A",
            marginBottom: 24,
            display: "flex",
            alignItems: "center",
            justifyContent: "space-between",
          }}
        >
          <div>
            <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
              <span style={{ fontSize: 20, fontWeight: 800, letterSpacing: -0.5 }}>DISASTER</span>
              <span style={{ fontSize: 20, fontWeight: 800, color: "#DC2626" }}>LINK</span>
            </div>
            <div style={{ ...mono, fontSize: 10, color: "#525252", marginTop: 2, letterSpacing: 2 }}>
              SMS EMERGENCY INTEL v0.2
            </div>
          </div>
          <div style={{ textAlign: "right" }}>
            <div style={{ display: "flex", alignItems: "center", gap: 6, justifyContent: "flex-end" }}>
              <PulseIndicator color={location ? "#22C55E" : "#EF4444"} size={6} />
              <span style={{ ...mono, fontSize: 10, color: location ? "#22C55E" : "#EF4444" }}>
                {location ? "GPS LOCKED" : "NO GPS"}
              </span>
            </div>
            {location && (
              <div style={{ ...mono, fontSize: 9, color: "#404040", marginTop: 2 }}>
                {location.lat.toFixed(4)}, {location.lng.toFixed(4)}
                {location.simulated && " (SIM)"}
              </div>
            )}
          </div>
        </header>

        {/* ============================================================ */}
        {/* HOME SCREEN                                                  */}
        {/* ============================================================ */}
        {screen === "home" && (
          <div style={{ animation: "dlslide 0.3s ease-out" }}>
            {/* Connection Mode Toggle */}
            <div style={{ marginBottom: 20 }}>
              <div style={labelStyle}>Connection Mode</div>
              <div style={{ display: "flex", gap: 8 }}>
                {[
                  { id: "sms", label: "Real SMS", desc: "Send via device SMS" },
                  { id: "http", label: "Local Test", desc: "HTTP to server" },
                ].map((m) => (
                  <div
                    key={m.id}
                    className="dl-chip"
                    style={{
                      flex: 1,
                      borderColor: connectionMode === m.id ? "#DC2626" : undefined,
                      background: connectionMode === m.id ? "#1A0505" : undefined,
                    }}
                    onClick={() => setConnectionMode(m.id)}
                  >
                    <div style={{ fontSize: 13, fontWeight: 600, color: connectionMode === m.id ? "#DC2626" : "#737373" }}>
                      {m.label}
                    </div>
                    <div style={{ fontSize: 10, color: "#525252", marginTop: 2 }}>{m.desc}</div>
                  </div>
                ))}
              </div>
            </div>

            {/* Host Phone Number (SMS mode only) */}
            {connectionMode === "sms" && (
              <div style={{ marginBottom: 20 }}>
                <div style={labelStyle}>Host Phone Number (Twilio)</div>
                <input
                  className="dl-input"
                  type="tel"
                  placeholder="+61400000000 or +1234567890"
                  value={hostNumber}
                  onChange={(e) => setHostNumber(e.target.value)}
                />
                <div style={{ ...mono, fontSize: 10, color: "#333", marginTop: 4 }}>
                  The Twilio number running DisasterLink server
                </div>
              </div>
            )}

            {locationError && (
              <div
                style={{
                  background: "#1C1917",
                  border: "1px solid #422006",
                  borderRadius: 8,
                  padding: "10px 14px",
                  marginBottom: 16,
                  fontSize: 12,
                  color: "#CA8A04",
                  ...mono,
                }}
              >
                {locationError}
              </div>
            )}

            {httpError && (
              <div
                style={{
                  background: "#1C0505",
                  border: "1px solid #7F1D1D",
                  borderRadius: 8,
                  padding: "10px 14px",
                  marginBottom: 16,
                  fontSize: 12,
                  color: "#EF4444",
                  ...mono,
                }}
              >
                {httpError}
              </div>
            )}

            {/* Disaster Type */}
            <div style={{ marginBottom: 20 }}>
              <div style={labelStyle}>Disaster Type</div>
              <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr 1fr", gap: 8 }}>
                {Object.entries(DISASTER_TYPES).map(([key, val]) => (
                  <div
                    key={key}
                    className="dl-chip"
                    style={{
                      borderColor: disasterType === key ? val.color : undefined,
                      background: disasterType === key ? `${val.color}11` : undefined,
                    }}
                    onClick={() => setDisasterType(key)}
                  >
                    <div style={{ fontSize: 20, marginBottom: 4 }}>{val.icon}</div>
                    <div style={{ fontSize: 11, color: disasterType === key ? val.color : "#737373", fontWeight: 600 }}>
                      {val.name}
                    </div>
                  </div>
                ))}
              </div>
            </div>

            {/* Urgency */}
            <div style={{ marginBottom: 20 }}>
              <div style={labelStyle}>Urgency Level</div>
              <div style={{ display: "flex", gap: 8 }}>
                {[
                  { level: 1, label: "Info Only", color: "#22C55E", bg: "#052E16" },
                  { level: 2, label: "Need Guidance", color: "#EAB308", bg: "#422006" },
                  { level: 3, label: "Immediate Danger", color: "#EF4444", bg: "#450A0A" },
                ].map((u) => (
                  <div
                    key={u.level}
                    className="dl-chip"
                    style={{
                      flex: 1,
                      borderColor: urgency === u.level ? u.color : undefined,
                      background: urgency === u.level ? u.bg : undefined,
                    }}
                    onClick={() => setUrgency(u.level)}
                  >
                    <div style={{ fontSize: 18, fontWeight: 700, color: urgency === u.level ? u.color : "#525252" }}>
                      {u.level}
                    </div>
                    <div style={{ fontSize: 11, color: urgency === u.level ? u.color : "#525252", marginTop: 2 }}>
                      {u.label}
                    </div>
                  </div>
                ))}
              </div>
            </div>

            {/* Language */}
            <div style={{ marginBottom: 20 }}>
              <div style={labelStyle}>Response Language</div>
              <div style={{ display: "flex", gap: 8 }}>
                {[
                  { code: "en", label: "English" },
                  { code: "es", label: "Español" },
                  { code: "zh", label: "中文" },
                  { code: "ar", label: "العربية" },
                ].map((l) => (
                  <div
                    key={l.code}
                    className="dl-chip"
                    style={{
                      flex: 1,
                      borderColor: language === l.code ? "#3B82F6" : undefined,
                      background: language === l.code ? "#172554" : undefined,
                    }}
                    onClick={() => setLanguage(l.code)}
                  >
                    <div style={{ fontSize: 13, fontWeight: 600, color: language === l.code ? "#3B82F6" : "#525252" }}>
                      {l.label}
                    </div>
                  </div>
                ))}
              </div>
            </div>

            {/* SMS Preview */}
            <div style={{ marginBottom: 20 }}>
              <div style={labelStyle}>Encoded SMS Message</div>
              <div className="dl-sms-preview">{encodedSMS || "Waiting for GPS..."}</div>
              <div style={{ ...mono, fontSize: 10, color: "#333", marginTop: 4, textAlign: "right" }}>
                {encodedSMS ? `${encodedSMS.length}/160 chars` : ""}
              </div>
            </div>

            {/* Send Button */}
            {connectionMode === "sms" ? (
              <button
                className="dl-btn dl-btn-red"
                onClick={handleSendSMS}
                disabled={!location || !hostNumber.trim()}
              >
                Open SMS App to Send
              </button>
            ) : (
              <button className="dl-btn dl-btn-red" onClick={handleSendHTTP} disabled={!location}>
                Send to Local Server
              </button>
            )}

            {connectionMode === "sms" && (
              <div style={{ ...mono, fontSize: 10, color: "#404040", marginTop: 8, textAlign: "center" }}>
                Opens your device SMS app with the message pre-filled
              </div>
            )}

            {/* History */}
            {history.length > 0 && (
              <div style={{ marginTop: 28 }}>
                <div style={labelStyle}>Recent Updates</div>
                {history.map((h, i) => (
                  <div
                    key={i}
                    className="dl-card"
                    style={{ padding: "10px 14px", cursor: "pointer", marginBottom: 6 }}
                    onClick={() => {
                      setResponse(h);
                      setScreen("result");
                    }}
                  >
                    <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
                      <PulseIndicator color={SEVERITY[h.severity]?.color || "#CA8A04"} size={6} />
                      <span style={{ ...mono, fontSize: 11, color: "#737373" }}>{h.timestamp}</span>
                      <span style={{ fontSize: 12, color: SEVERITY[h.severity]?.color, fontWeight: 600 }}>
                        {SEVERITY[h.severity]?.label}
                      </span>
                      <span style={{ fontSize: 12, color: "#525252", marginLeft: "auto" }}>
                        {DISASTER_TYPES[h.disasterType]?.icon}
                      </span>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}

        {/* ============================================================ */}
        {/* SENDING SCREEN (HTTP mode)                                   */}
        {/* ============================================================ */}
        {screen === "sending" && (
          <div style={{ animation: "dlslide 0.3s ease-out", textAlign: "center", paddingTop: 60 }}>
            <div
              style={{
                width: 56,
                height: 56,
                borderRadius: "50%",
                border: "3px solid #262626",
                borderTopColor: "#DC2626",
                animation: "dlspin 1s linear infinite",
                margin: "0 auto 24px",
              }}
            />
            <style>{`@keyframes dlspin { to { transform: rotate(360deg); } }`}</style>
            <div style={{ ...mono, fontSize: 13, color: "#737373" }}>Sending to server...</div>
            <div className="dl-sms-preview" style={{ maxWidth: 300, margin: "20px auto 0" }}>
              {encodedSMS}
            </div>
          </div>
        )}

        {/* ============================================================ */}
        {/* AWAITING RESPONSE SCREEN (SMS mode)                          */}
        {/* ============================================================ */}
        {screen === "awaiting" && (
          <div style={{ animation: "dlslide 0.3s ease-out" }}>
            <div className="dl-card">
              <div style={labelStyle}>SMS Sent</div>
              <p style={{ fontSize: 14, color: "#A3A3A3", lineHeight: 1.5, marginTop: 0 }}>
                Your request was opened in your SMS app. After sending, wait for the reply SMS(es)
                from the host, then paste them below to decode the response.
              </p>
              <div className="dl-sms-preview" style={{ marginBottom: 12 }}>
                To: {hostNumber}
                {"\n"}
                Body: {encodedSMS}
              </div>
            </div>

            <div className="dl-card">
              <div style={labelStyle}>Paste Response SMS(es)</div>
              <p style={{ fontSize: 13, color: "#737373", lineHeight: 1.4, margin: "0 0 12px" }}>
                Copy the reply SMS messages from your inbox and paste them below. 
                If you received multiple messages, paste each one on a new line.
              </p>
              <textarea
                className="dl-textarea"
                placeholder={"DL1R|1/3|Y|FLOOD ALERT...\nDL1R|2/3|Y|ACTIONS: Move to...\nDL1R|3/3|Y|SHELTERS: Check..."}
                value={rawResponse}
                onChange={(e) => setRawResponse(e.target.value)}
                rows={5}
              />
              {decodeError && (
                <div style={{ ...mono, fontSize: 11, color: "#EF4444", marginTop: 8 }}>{decodeError}</div>
              )}
              <button
                className="dl-btn dl-btn-red"
                style={{ marginTop: 12 }}
                onClick={handleDecodeResponse}
                disabled={!rawResponse.trim()}
              >
                Decode Response
              </button>
            </div>

            <button className="dl-btn dl-btn-outline" onClick={() => setScreen("home")}>
              \u2190 Back
            </button>
          </div>
        )}

        {/* ============================================================ */}
        {/* RESULT SCREEN                                                */}
        {/* ============================================================ */}
        {screen === "result" && response && (
          <div style={{ animation: "dlslide 0.3s ease-out" }}>
            <SeverityBanner severity={response.severity} timestamp={new Date().toLocaleTimeString()} />

            <div className="dl-card">
              <div style={labelStyle}>Emergency Advisory</div>
              <div style={{ ...mono, fontSize: 13, lineHeight: 1.7, color: "#D4D4D4", whiteSpace: "pre-wrap" }}>
                {response.content.split(". ").map((sentence, i) => {
                  const trimmed = sentence.trim();
                  if (!trimmed) return null;
                  const isAction = /^(ACTION|SHELTER|CRITICAL)/i.test(trimmed);
                  const isAlert = /ALERT|WARNING/i.test(trimmed);
                  const sColor = SEVERITY[response.severity]?.color || "#CA8A04";
                  return (
                    <div
                      key={i}
                      style={{
                        marginBottom: 8,
                        paddingLeft: isAction ? 10 : 0,
                        borderLeft: isAction ? `2px solid ${sColor}` : "none",
                        color: isAlert ? sColor : undefined,
                        fontWeight: isAlert ? 600 : undefined,
                      }}
                    >
                      {trimmed}
                      {/[.!:]$/.test(trimmed) ? "" : "."}
                    </div>
                  );
                })}
              </div>
            </div>

            {/* Stats */}
            <div style={{ display: "flex", gap: 8, marginBottom: 16 }}>
              {[
                { value: response.parts || response.total, label: "SMS Parts" },
                { value: response.content.length, label: "Characters" },
                { value: response.severity, label: "Severity", color: SEVERITY[response.severity]?.color },
              ].map((s, i) => (
                <div
                  key={i}
                  className="dl-card"
                  style={{ flex: 1, textAlign: "center", padding: "10px 14px", marginBottom: 0 }}
                >
                  <div style={{ ...mono, fontSize: 18, fontWeight: 700, color: s.color || "#E5E5E5" }}>{s.value}</div>
                  <div style={{ fontSize: 9, color: "#525252", textTransform: "uppercase", letterSpacing: 1 }}>
                    {s.label}
                  </div>
                </div>
              ))}
            </div>

            <button className="dl-btn dl-btn-red" onClick={() => { setRawResponse(""); setScreen("home"); }}>
              New Request
            </button>
            <button className="dl-btn dl-btn-outline" style={{ marginTop: 8 }} onClick={() => setScreen("home")}>
              \u2190 Back to Home
            </button>
          </div>
        )}

        {/* Footer */}
        <div style={{ marginTop: 40, paddingTop: 16, borderTop: "1px solid #1A1A1A", textAlign: "center" }}>
          <div style={{ ...mono, fontSize: 9, color: "#262626", letterSpacing: 2 }}>
            DISASTERLINK v0.2 PROTOTYPE
          </div>
        </div>
      </div>
    </div>
  );
}
