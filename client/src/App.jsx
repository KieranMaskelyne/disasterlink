import { useState, useEffect, useCallback } from "react";
import { useRegisterSW } from "virtual:pwa-register/react";
import DisasterLink from "./components/DisasterLink.jsx";

function UpdateBanner() {
  const {
    needRefresh: [needRefresh],
    updateServiceWorker,
  } = useRegisterSW();

  if (!needRefresh) return null;

  return (
    <div
      style={{
        position: "fixed",
        bottom: 0,
        left: 0,
        right: 0,
        zIndex: 9999,
        background: "#1C1917",
        borderTop: "2px solid #DC2626",
        padding: "12px 20px",
        display: "flex",
        alignItems: "center",
        justifyContent: "space-between",
        fontFamily: "system-ui, -apple-system, sans-serif",
        maxWidth: 480,
        margin: "0 auto",
      }}
    >
      <span style={{ color: "#E5E5E5", fontSize: 13, fontWeight: 600 }}>
        New version available
      </span>
      <button
        onClick={() => updateServiceWorker(true)}
        style={{
          background: "#DC2626",
          color: "white",
          border: "none",
          borderRadius: 6,
          padding: "8px 16px",
          fontSize: 12,
          fontWeight: 700,
          cursor: "pointer",
          textTransform: "uppercase",
          letterSpacing: 0.5,
        }}
      >
        Update
      </button>
    </div>
  );
}

export default function App() {
  return (
    <>
      <DisasterLink />
      <UpdateBanner />
    </>
  );
}
