import { useState, useEffect, useCallback } from "react";
import AU_POSTCODES from "../data/au_postcodes.json";

// --- Configuration ---
const API_URL = import.meta.env.VITE_API_URL || "http://localhost:5000";

// --- Postcode lookup (O(1) by postcode string) ---
const POSTCODE_MAP = new Map(AU_POSTCODES.map((e) => [e.pc, e]));

// --- Response severity codes ---
const SEVERITY = {
  G: { label: "ALL CLEAR", color: "#15803D", bg: "#052E16", desc: "No Active Emergencies" },
  Y: { label: "CAUTION", color: "#CA8A04", bg: "#422006", desc: "Monitor Situation" },
  R: { label: "DANGER", color: "#DC2626", bg: "#450A0A", desc: "Take Action Now" },
  B: { label: "EXTREME", color: "#FAFAFA", bg: "#18181B", desc: "Life Threatening" },
};

// --- Phone number validation (E.164) ---
const PHONE_REGEX = /^\+?[1-9]\d{1,14}$/;
function isValidPhone(number) {
  return PHONE_REGEX.test(number.replace(/[\s\-()]/g, ""));
}

function encodeRequest(lat, lng, lang) {
  return `DL1|${lat.toFixed(4)},${lng.toFixed(4)}|${lang}`;
}

function decodeResponse(rawText) {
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

// --- localStorage helpers ---
function loadSettings() {
  try {
    const raw = localStorage.getItem("dl_settings");
    if (raw) return JSON.parse(raw);
  } catch {
    // Corrupted data — start fresh
  }
  return {};
}

function saveSettings(settings) {
  try {
    localStorage.setItem("dl_settings", JSON.stringify(settings));
  } catch {
    // localStorage full or unavailable — fail silently
  }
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

function OfflineBanner() {
  return (
    <div
      style={{
        background: "#422006",
        border: "1px solid #CA8A04",
        borderRadius: 8,
        padding: "10px 14px",
        marginBottom: 16,
        fontSize: 12,
        color: "#CA8A04",
        fontFamily: "'Courier New', monospace",
        display: "flex",
        alignItems: "center",
        gap: 8,
      }}
    >
      <PulseIndicator color="#CA8A04" size={6} />
      NO DATA CONNECTION — SMS mode only
    </div>
  );
}

// --- Main Application ---
export default function DisasterLink() {
  const saved = loadSettings();

  const [screen, setScreen] = useState("home");
  const [location, setLocation] = useState(null);
  const [locationError, setLocationError] = useState(null);
  const [gpsFailure, setGpsFailure] = useState(null);
  const [postcodeInput, setPostcodeInput] = useState("");
  const [language, setLanguage] = useState(saved.language || "en");
  const [hostNumber, setHostNumber] = useState(saved.hostNumber || "");
  const [encodedSMS, setEncodedSMS] = useState("");
  const [rawResponse, setRawResponse] = useState("");
  const [response, setResponse] = useState(null);
  const [decodeError, setDecodeError] = useState("");
  const [history, setHistory] = useState([]);
  const [connectionMode, setConnectionMode] = useState(saved.connectionMode || "sms");
  const [httpError, setHttpError] = useState(null);
  const [isOnline, setIsOnline] = useState(navigator.onLine);
  const [phoneError, setPhoneError] = useState("");

  // --- Postcode lookup result ---
  const postcodeMatch = postcodeInput.length >= 3 ? POSTCODE_MAP.get(postcodeInput) : null;

  // --- Online/offline detection ---
  useEffect(() => {
    const goOnline = () => setIsOnline(true);
    const goOffline = () => setIsOnline(false);
    window.addEventListener("online", goOnline);
    window.addEventListener("offline", goOffline);
    return () => {
      window.removeEventListener("online", goOnline);
      window.removeEventListener("offline", goOffline);
    };
  }, []);

  // --- Persist settings when they change ---
  useEffect(() => {
    saveSettings({ hostNumber, connectionMode, language });
  }, [hostNumber, connectionMode, language]);

  // --- GPS acquisition function (reusable for retry) ---
  const attemptGPS = useCallback(() => {
    setGpsFailure(null);
    setLocationError(null);

    if (!("geolocation" in navigator)) {
      setGpsFailure("Geolocation not supported by this browser");
      setLocationError("Geolocation not supported");
      return;
    }

    navigator.geolocation.getCurrentPosition(
      (pos) => {
        setLocation({ lat: pos.coords.latitude, lng: pos.coords.longitude, accuracy: pos.coords.accuracy });
        setGpsFailure(null);
        setLocationError(null);
      },
      (err) => {
        if (err.code === err.PERMISSION_DENIED) {
          setGpsFailure("GPS permission denied");
          setLocationError("GPS permission denied \u2014 enter your postcode below for accurate advisories");
        } else {
          setGpsFailure("GPS unavailable");
          setLocationError("GPS unavailable \u2014 enter your postcode below for accurate advisories");
        }
      },
      { enableHighAccuracy: true, timeout: 10000, maximumAge: 60000 }
    );
  }, []);

  // Acquire GPS on mount
  useEffect(() => {
    attemptGPS();
  }, [attemptGPS]);

  // --- Set location from postcode ---
  const handlePostcodeSelect = useCallback(() => {
    if (!postcodeMatch) return;
    setLocation({
      lat: postcodeMatch.lat,
      lng: postcodeMatch.lng,
      simulated: true,
      placeName: `${postcodeMatch.name}, ${postcodeMatch.state}`,
    });
    setLocationError(null);
    setGpsFailure(null);
  }, [postcodeMatch]);

  // Generate the encoded SMS whenever inputs change
  useEffect(() => {
    if (location) {
      setEncodedSMS(encodeRequest(location.lat, location.lng, language));
    }
  }, [location, language]);

  // --- Validate phone number ---
  const validateAndSetPhone = useCallback((value) => {
    setHostNumber(value);
    if (value && !isValidPhone(value)) {
      setPhoneError("Enter a valid phone number (e.g. +61400000000)");
    } else {
      setPhoneError("");
    }
  }, []);

  // --- Send via native SMS (opens device SMS app) ---
  const handleSendSMS = () => {
    if (!location || !hostNumber.trim()) return;
    if (!isValidPhone(hostNumber)) {
      setPhoneError("Enter a valid phone number before sending");
      return;
    }

    const encoded = encodeRequest(location.lat, location.lng, language);
    setEncodedSMS(encoded);

    const cleanNumber = hostNumber.trim().replace(/[\s\-()]/g, "");
    const smsUri = `sms:${cleanNumber}?body=${encodeURIComponent(encoded)}`;
    window.open(smsUri, "_self");

    setScreen("awaiting");
  };

  // --- Send via HTTP (server mode) ---
  const handleSendHTTP = async () => {
    if (!location) return;
    if (!isOnline) {
      setHttpError("No data connection. Switch to SMS mode.");
      return;
    }
    setHttpError(null);
    setScreen("sending");

    const encoded = encodeRequest(location.lat, location.lng, language);
    setEncodedSMS(encoded);

    try {
      const resp = await fetch(`${API_URL}/api/test`, {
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
    } catch {
      setHttpError("Cannot reach server. Check your connection or switch to SMS mode.");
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
      { timestamp: new Date().toLocaleTimeString(), ...decoded },
      ...prev.slice(0, 9),
    ]);
  };

  // --- Navigate to settings ---
  const goToSettings = () => setScreen("settings");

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
        .dl-input-error { border-color: #EF4444; }
        .dl-input-error:focus { border-color: #EF4444; }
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
              SMS EMERGENCY INTEL v0.5
            </div>
          </div>
          <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
            {/* Settings gear */}
            <button
              onClick={goToSettings}
              style={{
                background: "none",
                border: "1px solid #262626",
                borderRadius: 6,
                padding: "6px 8px",
                cursor: "pointer",
                color: "#737373",
                fontSize: 14,
                lineHeight: 1,
              }}
              aria-label="Settings"
            >
              &#9881;
            </button>
            <div style={{ textAlign: "right" }}>
              <div style={{ display: "flex", alignItems: "center", gap: 6, justifyContent: "flex-end" }}>
                <PulseIndicator color={location ? "#22C55E" : "#EF4444"} size={6} />
                <span style={{ ...mono, fontSize: 10, color: location ? "#22C55E" : "#EF4444" }}>
                  {location
                    ? location.simulated
                      ? "POSTCODE"
                      : "GPS LOCKED"
                    : "NO LOCATION"}
                </span>
              </div>
              {location && (
                <div style={{ ...mono, fontSize: 9, color: "#404040", marginTop: 2 }}>
                  {location.placeName
                    ? location.placeName
                    : `${location.lat.toFixed(4)}, ${location.lng.toFixed(4)}`}
                </div>
              )}
            </div>
          </div>
        </header>

        {/* Offline banner */}
        {!isOnline && <OfflineBanner />}

        {/* ============================================================ */}
        {/* SETTINGS SCREEN                                              */}
        {/* ============================================================ */}
        {screen === "settings" && (
          <div style={{ animation: "dlslide 0.3s ease-out" }}>
            <h2 style={{ fontSize: 16, fontWeight: 700, marginTop: 0, marginBottom: 20 }}>Settings</h2>

            {/* Host Phone Number */}
            <div style={{ marginBottom: 20 }}>
              <div style={labelStyle}>DisasterLink Host Number</div>
              <input
                className={`dl-input ${phoneError ? "dl-input-error" : ""}`}
                type="tel"
                placeholder="+61400000000 or +1234567890"
                value={hostNumber}
                onChange={(e) => validateAndSetPhone(e.target.value)}
              />
              {phoneError ? (
                <div style={{ ...mono, fontSize: 10, color: "#EF4444", marginTop: 4 }}>{phoneError}</div>
              ) : (
                <div style={{ ...mono, fontSize: 10, color: "#333", marginTop: 4 }}>
                  The Twilio number running the DisasterLink server
                </div>
              )}
            </div>

            {/* Connection Mode */}
            <div style={{ marginBottom: 20 }}>
              <div style={labelStyle}>Connection Mode</div>
              <div style={{ display: "flex", gap: 8 }}>
                {[
                  { id: "sms", label: "SMS", desc: "Send via device SMS" },
                  { id: "http", label: "Server", desc: "HTTP to backend" },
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

            {/* Language */}
            <div style={{ marginBottom: 20 }}>
              <div style={labelStyle}>Response Language</div>
              <div style={{ display: "flex", gap: 8 }}>
                {[
                  { code: "en", label: "English" },
                  { code: "es", label: "Espa\u00F1ol" },
                  { code: "zh", label: "\u4E2D\u6587" },
                  { code: "ar", label: "\u0627\u0644\u0639\u0631\u0628\u064A\u0629" },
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

            {/* Server URL info */}
            {connectionMode === "http" && (
              <div className="dl-card" style={{ padding: "12px 16px" }}>
                <div style={labelStyle}>Server Endpoint</div>
                <div className="dl-sms-preview">{API_URL}/api/test</div>
              </div>
            )}

            <button className="dl-btn dl-btn-outline" onClick={() => setScreen("home")}>
              {"\u2190"} Back
            </button>
          </div>
        )}

        {/* ============================================================ */}
        {/* HOME SCREEN                                                  */}
        {/* ============================================================ */}
        {screen === "home" && (
          <div style={{ animation: "dlslide 0.3s ease-out" }}>
            {/* GPS failure — postcode entry fallback */}
            {!location && gpsFailure && (
              <div
                style={{
                  background: "#1C0505",
                  border: "2px solid #DC2626",
                  borderRadius: 8,
                  padding: "16px",
                  marginBottom: 16,
                }}
              >
                <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 12 }}>
                  <PulseIndicator color="#DC2626" size={8} />
                  <span style={{ ...mono, fontSize: 12, color: "#DC2626", fontWeight: 700 }}>
                    GPS UNAVAILABLE
                  </span>
                </div>
                <p style={{ ...mono, fontSize: 12, color: "#A3A3A3", margin: "0 0 14px", lineHeight: 1.5 }}>
                  Enter your Australian postcode for accurate emergency advisories.
                </p>
                <div style={{ display: "flex", gap: 8, alignItems: "flex-start" }}>
                  <input
                    className="dl-input"
                    type="text"
                    inputMode="numeric"
                    pattern="[0-9]*"
                    maxLength={4}
                    placeholder="e.g. 4870"
                    value={postcodeInput}
                    onChange={(e) => setPostcodeInput(e.target.value.replace(/\D/g, "").slice(0, 4))}
                    style={{ flex: "0 0 100px", textAlign: "center", fontSize: 18, fontWeight: 700, letterSpacing: 4 }}
                  />
                  <div style={{ flex: 1, minHeight: 44, display: "flex", flexDirection: "column", justifyContent: "center" }}>
                    {postcodeMatch ? (
                      <>
                        <div style={{ ...mono, fontSize: 13, color: "#22C55E", fontWeight: 600 }}>
                          {postcodeMatch.name}, {postcodeMatch.state}
                        </div>
                        <div style={{ ...mono, fontSize: 9, color: "#404040", marginTop: 2 }}>
                          {postcodeMatch.lat.toFixed(4)}, {postcodeMatch.lng.toFixed(4)}
                        </div>
                      </>
                    ) : postcodeInput.length >= 4 ? (
                      <div style={{ ...mono, fontSize: 11, color: "#EF4444" }}>
                        Postcode not found — try a nearby one
                      </div>
                    ) : postcodeInput.length > 0 ? (
                      <div style={{ ...mono, fontSize: 11, color: "#525252" }}>
                        Keep typing...
                      </div>
                    ) : null}
                  </div>
                </div>
                <div style={{ display: "flex", gap: 8, marginTop: 14 }}>
                  <button
                    className="dl-btn dl-btn-red"
                    style={{ flex: 1, padding: "12px 14px", fontSize: 13 }}
                    onClick={handlePostcodeSelect}
                    disabled={!postcodeMatch}
                  >
                    Use This Location
                  </button>
                  <button
                    className="dl-btn dl-btn-outline"
                    style={{ flex: "0 0 auto", padding: "12px 14px", fontSize: 13, width: "auto" }}
                    onClick={attemptGPS}
                  >
                    Retry GPS
                  </button>
                </div>
              </div>
            )}

            {/* Location set via postcode — show confirmation */}
            {location && location.simulated && location.placeName && (
              <div
                style={{
                  background: "#052E16",
                  border: "1px solid #15803D",
                  borderRadius: 8,
                  padding: "10px 14px",
                  marginBottom: 16,
                  fontSize: 12,
                  color: "#22C55E",
                  ...mono,
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "space-between",
                }}
              >
                <span>Location: {location.placeName}</span>
                <button
                  onClick={() => {
                    setLocation(null);
                    setGpsFailure("Change location");
                    setPostcodeInput("");
                  }}
                  style={{
                    background: "none",
                    border: "1px solid #15803D",
                    borderRadius: 4,
                    color: "#22C55E",
                    fontSize: 10,
                    padding: "4px 8px",
                    cursor: "pointer",
                    ...mono,
                  }}
                >
                  Change
                </button>
              </div>
            )}

            {/* GPS location info (non-simulated) */}
            {location && !location.simulated && locationError && (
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

            {/* SMS mode: show warning if no host number saved */}
            {connectionMode === "sms" && !hostNumber.trim() && (
              <div
                style={{
                  background: "#172554",
                  border: "1px solid #1D4ED8",
                  borderRadius: 8,
                  padding: "10px 14px",
                  marginBottom: 16,
                  fontSize: 12,
                  color: "#60A5FA",
                  ...mono,
                  cursor: "pointer",
                }}
                onClick={goToSettings}
              >
                Tap here to set your DisasterLink host number in Settings
              </div>
            )}

            {/* Info card — explains what the app does */}
            {location && (
              <div className="dl-card" style={{ padding: "14px 16px", marginBottom: 20 }}>
                <div style={{ ...mono, fontSize: 11, color: "#A3A3A3", lineHeight: 1.6 }}>
                  DisasterLink will search for active emergency alerts near your location
                  and deliver a compressed advisory via SMS.
                </div>
              </div>
            )}

            {/* SMS Preview */}
            <div style={{ marginBottom: 20 }}>
              <div style={labelStyle}>Encoded SMS Message</div>
              <div className="dl-sms-preview">{encodedSMS || "Waiting for location..."}</div>
              <div style={{ ...mono, fontSize: 10, color: "#333", marginTop: 4, textAlign: "right" }}>
                {encodedSMS ? `${encodedSMS.length}/160 chars` : ""}
              </div>
            </div>

            {/* Send Button */}
            {connectionMode === "sms" ? (
              <button
                className="dl-btn dl-btn-red"
                onClick={handleSendSMS}
                disabled={!location || !hostNumber.trim() || !!phoneError}
              >
                Get Emergency Update
              </button>
            ) : (
              <button className="dl-btn dl-btn-red" onClick={handleSendHTTP} disabled={!location || !isOnline}>
                Get Emergency Update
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
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}

        {/* ============================================================ */}
        {/* SENDING SCREEN (Server mode)                                 */}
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
            <div style={{ ...mono, fontSize: 13, color: "#737373" }}>Searching for active emergencies...</div>
            <div style={{ ...mono, fontSize: 11, color: "#404040", marginTop: 8 }}>
              {location?.placeName || `${location?.lat.toFixed(4)}, ${location?.lng.toFixed(4)}`}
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
                placeholder={"DL1R|1/2|R|BUSHFIRE ALERT...\nDL1R|2/2|R|ACTIONS: Evacuate..."}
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
              {"\u2190"} Back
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
                  const isAction = /^(ACTION|SHELTER|CRITICAL|EVACUATE)/i.test(trimmed);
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
              {"\u2190"} Back to Home
            </button>
          </div>
        )}

        {/* Footer */}
        <div style={{ marginTop: 40, paddingTop: 16, borderTop: "1px solid #1A1A1A", textAlign: "center" }}>
          <div style={{ ...mono, fontSize: 9, color: "#262626", letterSpacing: 2 }}>
            DISASTERLINK v0.5 PWA
          </div>
        </div>
      </div>
    </div>
  );
}
