import { useState } from "react";
import {
  copyToClipboard,
  openEmailDraft,
  downloadFHIRJson,
  toFHIRClinicalImpression,
  toFHIRDiagnosticReport,
  toFHIRDocumentReference,
} from "../utils/export";

export type ExportMode = "summary" | "soap" | "birp" | "entities" | "lab";

interface Props {
  content: string;
  mode: ExportMode;
  onExportPDF: () => void;
}

const EMAIL_SUBJECTS: Record<ExportMode, string> = {
  summary: "Session Summary — Therapy Notes",
  soap: "SOAP Clinical Note — Therapy Notes",
  birp: "BIRP Clinical Note — Therapy Notes",
  entities: "Key Clinical Entities — Therapy Notes",
  lab: "Lab Report Summary — Therapy Notes",
};

const FHIR_RESOURCE_LABELS: Record<ExportMode, string> = {
  soap: "ClinicalImpression (SOAP)",
  birp: "ClinicalImpression (BIRP)",
  lab: "DiagnosticReport",
  summary: "DocumentReference",
  entities: "DocumentReference",
};

export default function ExportToolbar({ content, mode, onExportPDF }: Props) {
  const [copied, setCopied] = useState(false);
  const [fhirOpen, setFhirOpen] = useState(false);

  async function handleCopy() {
    await copyToClipboard(content);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  }

  function handleEmail() {
    openEmailDraft(EMAIL_SUBJECTS[mode], content);
  }

  function handleFHIR() {
    if (mode === "soap") {
      downloadFHIRJson("ClinicalImpression", toFHIRClinicalImpression(content, "SOAP"));
    } else if (mode === "birp") {
      downloadFHIRJson("ClinicalImpression", toFHIRClinicalImpression(content, "BIRP"));
    } else if (mode === "lab") {
      downloadFHIRJson("DiagnosticReport", toFHIRDiagnosticReport(content));
    } else {
      downloadFHIRJson(
        "DocumentReference",
        toFHIRDocumentReference(content, mode === "entities" ? "Key Entities" : "Summary")
      );
    }
    setFhirOpen(false);
  }

  return (
    <div
      style={{
        display: "flex",
        flexWrap: "wrap",
        gap: "0.5rem",
        alignItems: "center",
        padding: "0.6rem 1rem",
        background: "var(--app-bg)",
        border: "1px solid var(--border)",
        borderRadius: "10px",
        marginBottom: "1rem",
      }}
    >
      <span
        style={{
          fontSize: "0.78rem",
          fontWeight: 700,
          color: "var(--muted)",
          textTransform: "uppercase",
          letterSpacing: "0.07em",
          marginRight: "0.25rem",
        }}
      >
        Export
      </span>

      {/* ── PDF ── */}
      <button
        className="btn btn-secondary"
        style={{ fontSize: "0.88rem", minHeight: 36, padding: "0.35rem 0.8rem" }}
        onClick={onExportPDF}
        title="Export as PDF (opens print dialog)"
      >
        <IconFile />
        PDF
      </button>

      {/* ── FHIR R4 ── */}
      <div style={{ position: "relative" }}>
        <button
          className="btn btn-secondary"
          style={{ fontSize: "0.88rem", minHeight: 36, padding: "0.35rem 0.8rem" }}
          onClick={() => setFhirOpen((o) => !o)}
          title="Export as HL7 FHIR R4 JSON"
          aria-haspopup="true"
          aria-expanded={fhirOpen}
        >
          <IconCode />
          FHIR R4
        </button>
        {fhirOpen && (
          <>
            {/* click-outside backdrop */}
            <div
              style={{ position: "fixed", inset: 0, zIndex: 49 }}
              onClick={() => setFhirOpen(false)}
            />
            <div
              style={{
                position: "absolute",
                top: "calc(100% + 6px)",
                left: 0,
                background: "var(--surface)",
                border: "1px solid var(--border)",
                borderRadius: "10px",
                boxShadow: "var(--shadow-lg)",
                zIndex: 50,
                minWidth: 230,
                padding: "0.4rem 0",
              }}
            >
              <button
                onClick={handleFHIR}
                style={{
                  display: "block",
                  width: "100%",
                  textAlign: "left",
                  padding: "0.55rem 1rem",
                  background: "none",
                  border: "none",
                  cursor: "pointer",
                  fontSize: "0.9rem",
                  color: "var(--text)",
                  fontFamily: "inherit",
                }}
                onMouseEnter={(e) =>
                  (e.currentTarget.style.background = "var(--app-bg)")
                }
                onMouseLeave={(e) =>
                  (e.currentTarget.style.background = "none")
                }
              >
                ↓ {FHIR_RESOURCE_LABELS[mode]}
              </button>
              <div
                style={{
                  borderTop: "1px solid var(--border)",
                  margin: "0.3rem 0",
                }}
              />
              <p
                style={{
                  padding: "0.25rem 1rem",
                  margin: 0,
                  fontSize: "0.76rem",
                  color: "var(--muted)",
                }}
              >
                HL7 FHIR R4 · application/fhir+json
              </p>
            </div>
          </>
        )}
      </div>

      {/* ── Copy ── */}
      <button
        className={`btn ${copied ? "btn-accent" : "btn-secondary"}`}
        style={{ fontSize: "0.88rem", minHeight: 36, padding: "0.35rem 0.8rem" }}
        onClick={handleCopy}
        title="Copy to clipboard"
      >
        {copied ? (
          <>
            <IconCheck />
            Copied!
          </>
        ) : (
          <>
            <IconCopy />
            Copy
          </>
        )}
      </button>

      {/* ── Email Draft ── */}
      <button
        className="btn btn-secondary"
        style={{ fontSize: "0.88rem", minHeight: 36, padding: "0.35rem 0.8rem" }}
        onClick={handleEmail}
        title="Open as email draft in default mail client"
      >
        <IconMail />
        Email Draft
      </button>
    </div>
  );
}

// ── Inline SVG icons ─────────────────────────────────────────────────────

function IconFile() {
  return (
    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" />
      <polyline points="14 2 14 8 20 8" />
      <line x1="9" y1="13" x2="15" y2="13" />
      <line x1="9" y1="17" x2="15" y2="17" />
    </svg>
  );
}

function IconCode() {
  return (
    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <polyline points="16 18 22 12 16 6" />
      <polyline points="8 6 2 12 8 18" />
    </svg>
  );
}

function IconCopy() {
  return (
    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <rect x="9" y="9" width="13" height="13" rx="2" ry="2" />
      <path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1" />
    </svg>
  );
}

function IconCheck() {
  return (
    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round">
      <polyline points="20 6 9 17 4 12" />
    </svg>
  );
}

function IconMail() {
  return (
    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <path d="M4 4h16c1.1 0 2 .9 2 2v12c0 1.1-.9 2-2 2H4c-1.1 0-2-.9-2-2V6c0-1.1.9-2 2-2z" />
      <polyline points="22,6 12,13 2,6" />
    </svg>
  );
}
