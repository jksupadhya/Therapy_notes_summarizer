import { useState } from "react";
import type { RiskFlag } from "../api";

interface Props {
  flags: RiskFlag[];
  alertLevel: "critical" | "high" | "moderate" | "none";
  onDismiss?: () => void;
}

const SEV_CONFIG = {
  critical: {
    bg: "#fef2f2",
    border: "#fca5a5",
    text: "#7f1d1d",
    badge: "#dc2626",
    badgeTxt: "#fff",
    icon: "🚨",
    label: "CRITICAL",
  },
  high: {
    bg: "#fff7ed",
    border: "#fdba74",
    text: "#7c2d12",
    badge: "#ea580c",
    badgeTxt: "#fff",
    icon: "⚠️",
    label: "HIGH",
  },
  moderate: {
    bg: "#fefce8",
    border: "#fde047",
    text: "#713f12",
    badge: "#ca8a04",
    badgeTxt: "#fff",
    icon: "⚑",
    label: "MODERATE",
  },
};

const BANNER_CONFIG = {
  critical: { bg: "#dc2626", text: "#fff", icon: "🚨" },
  high: { bg: "#ea580c", text: "#fff", icon: "⚠️" },
  moderate: { bg: "#ca8a04", text: "#fff", icon: "⚑" },
  none: { bg: "#059669", text: "#fff", icon: "✓" },
};

export default function RiskFlagPanel({ flags, alertLevel, onDismiss }: Props) {
  const [expanded, setExpanded] = useState(alertLevel === "critical" || alertLevel === "high");
  const [dismissed, setDismissed] = useState(false);

  if (dismissed) return null;

  const banner = BANNER_CONFIG[alertLevel];
  const criticalCount = flags.filter((f) => f.severity === "critical").length;
  const highCount = flags.filter((f) => f.severity === "high").length;
  const moderateCount = flags.filter((f) => f.severity === "moderate").length;

  const summaryText =
    alertLevel === "none"
      ? "No clinical risk indicators detected in this transcript."
      : `${flags.length} risk indicator${flags.length !== 1 ? "s" : ""} detected` +
        (criticalCount ? ` — ${criticalCount} critical` : "") +
        (highCount ? `, ${highCount} high` : "") +
        (moderateCount ? `, ${moderateCount} moderate` : "");

  return (
    <div style={{ marginBottom: "1.25rem" }}>
      {/* Banner header */}
      <div
        style={{
          display: "flex",
          alignItems: "center",
          gap: "0.75rem",
          background: banner.bg,
          color: banner.text,
          borderRadius: expanded ? "12px 12px 0 0" : "12px",
          padding: "0.75rem 1rem",
          cursor: flags.length > 0 ? "pointer" : "default",
          userSelect: "none",
        }}
        onClick={() => flags.length > 0 && setExpanded((e) => !e)}
        role={flags.length > 0 ? "button" : undefined}
        aria-expanded={expanded}
      >
        <span style={{ fontSize: "1.2rem" }}>{banner.icon}</span>
        <div style={{ flex: 1 }}>
          <span style={{ fontWeight: 700, fontSize: "0.9rem", letterSpacing: "0.04em", textTransform: "uppercase" }}>
            Risk Flag Detection
          </span>
          <span style={{ fontSize: "0.9rem", marginLeft: "0.75rem", opacity: 0.92 }}>{summaryText}</span>
        </div>
        {flags.length > 0 && (
          <span style={{ fontSize: "0.8rem", opacity: 0.85 }}>{expanded ? "▲ Collapse" : "▼ Expand"}</span>
        )}
        <button
          style={{
            border: "none",
            background: "rgba(255,255,255,0.2)",
            color: banner.text,
            borderRadius: "6px",
            padding: "0.2rem 0.5rem",
            cursor: "pointer",
            fontSize: "0.9rem",
            lineHeight: 1,
          }}
          onClick={(e) => {
            e.stopPropagation();
            setDismissed(true);
            onDismiss?.();
          }}
          aria-label="Dismiss risk flag panel"
          title="Dismiss"
        >
          ✕
        </button>
      </div>

      {/* Expanded flag list */}
      {expanded && flags.length > 0 && (
        <div
          style={{
            border: `1px solid ${alertLevel !== "none" ? BANNER_CONFIG[alertLevel].bg : "#d1d5db"}`,
            borderTop: "none",
            borderRadius: "0 0 12px 12px",
            background: "#fff",
            overflow: "hidden",
          }}
        >
          {/* Crisis resource notice for critical */}
          {criticalCount > 0 && (
            <div
              style={{
                background: "#fef2f2",
                borderBottom: "1px solid #fecaca",
                padding: "0.65rem 1rem",
                fontSize: "0.87rem",
                color: "#7f1d1d",
                display: "flex",
                gap: "0.5rem",
                alignItems: "flex-start",
              }}
            >
              <span>📋</span>
              <span>
                <strong>Clinical action required:</strong> One or more critical indicators detected. Conduct a
                comprehensive safety assessment. Document in session notes and follow your organization's crisis
                protocol.
              </span>
            </div>
          )}

          <div style={{ display: "flex", flexDirection: "column", gap: 0 }}>
            {flags.map((flag, idx) => {
              const cfg = SEV_CONFIG[flag.severity];
              return (
                <div
                  key={idx}
                  style={{
                    display: "grid",
                    gridTemplateColumns: "auto 1fr",
                    gap: "0 1rem",
                    padding: "0.85rem 1rem",
                    borderBottom: idx < flags.length - 1 ? "1px solid #f1f5f9" : "none",
                    background: cfg.bg,
                  }}
                >
                  {/* Severity badge */}
                  <div style={{ paddingTop: "2px" }}>
                    <span
                      style={{
                        display: "inline-block",
                        background: cfg.badge,
                        color: cfg.badgeTxt,
                        borderRadius: "6px",
                        padding: "0.15rem 0.45rem",
                        fontSize: "0.72rem",
                        fontWeight: 700,
                        letterSpacing: "0.06em",
                        whiteSpace: "nowrap",
                      }}
                    >
                      {cfg.icon} {cfg.label}
                    </span>
                  </div>

                  {/* Content */}
                  <div style={{ display: "flex", flexDirection: "column", gap: "0.3rem" }}>
                    <div style={{ display: "flex", alignItems: "center", gap: "0.5rem", flexWrap: "wrap" }}>
                      <span style={{ fontWeight: 700, color: cfg.text, fontSize: "0.95rem" }}>
                        {flag.category}
                      </span>
                    </div>

                    {/* Matched text */}
                    <div
                      style={{
                        background: cfg.border + "44",
                        border: `1px solid ${cfg.border}`,
                        borderRadius: "6px",
                        padding: "0.3rem 0.6rem",
                        fontSize: "0.88rem",
                        color: cfg.text,
                        fontStyle: "italic",
                        maxWidth: "100%",
                        wordBreak: "break-word",
                      }}
                    >
                      "{flag.context || flag.text}"
                    </div>

                    {/* Recommendation */}
                    <div style={{ fontSize: "0.85rem", color: "#374151", display: "flex", gap: "0.4rem" }}>
                      <span style={{ color: cfg.badge, fontWeight: 600 }}>→</span>
                      <span>{flag.recommendation}</span>
                    </div>
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      )}
    </div>
  );
}
