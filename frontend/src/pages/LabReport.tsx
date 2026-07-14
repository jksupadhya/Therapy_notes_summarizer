import { useRef, useState } from "react";
import { api } from "../api";
import { useSession } from "../session";
import Header from "../components/Header";
import ExportToolbar from "../components/ExportToolbar";
import { exportLabReportPDF } from "../utils/export";

function download(name: string, text: string) {
  const blob = new Blob([text], { type: "text/plain" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  a.click();
  URL.revokeObjectURL(url);
}

/** Render the structured lab report summary with section headings highlighted */
function LabReportOutput({ text }: { text: string }) {
  const SECTION_HEADINGS = [
    "Patient Overview:",
    "Key Findings:",
    "Critical Values:",
    "Clinical Interpretation:",
    "Recommended Follow-up:",
  ];

  const lines = text.split("\n");

  return (
    <div className="transcript-view" style={{ lineHeight: 1.7 }}>
      {lines.map((line, i) => {
        const isHeading = SECTION_HEADINGS.some((h) => line.trim().startsWith(h));
        if (isHeading) {
          return (
            <p key={i} style={{ fontWeight: 700, marginTop: "1rem", marginBottom: "0.25rem", color: "var(--accent, #2563eb)" }}>
              {line}
            </p>
          );
        }
        const isCritical =
          /critical|panic/i.test(line) && line.trim().startsWith("-");
        return (
          <p
            key={i}
            style={{
              margin: "0.15rem 0",
              color: isCritical ? "var(--error, #dc2626)" : undefined,
              fontWeight: isCritical ? 600 : undefined,
            }}
          >
            {line}
          </p>
        );
      })}
    </div>
  );
}

export default function LabReport() {
  const { labReport, setLabReport, addMedications } = useSession();
  const [reportText, setReportText] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const fileInputRef = useRef<HTMLInputElement>(null);

  async function handleFileUpload(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (!file) return;
    const text = await file.text();
    setReportText(text);
    setError("");
  }

  async function generate() {
    const text = reportText.trim();
    if (!text) {
      setError("Please paste or upload lab report content first.");
      return;
    }
    setBusy(true);
    setError("");
    try {
      const res = await api.labReport(text);
      setLabReport(res.lab_report_summary);
      // Auto-extract medications from the lab report in the background
      try {
        const medRes = await api.medications(text, "lab_report");
        if (medRes.medications.length > 0) {
          addMedications(medRes.medications.map((m) => ({ ...m, extractedAt: new Date().toISOString() })));
        }
      } catch { /* medication extraction is optional */ }
    } catch (err) {
      setError(
        (err instanceof Error ? err.message : "Failed") +
          ". Is the backend running?"
      );
    } finally {
      setBusy(false);
    }
  }

  function clear() {
    setReportText("");
    setLabReport("");
    setError("");
    if (fileInputRef.current) fileInputRef.current.value = "";
  }

  return (
    <>
      <Header
        title="Lab Report"
        subtitle="Paste or upload a medical lab report to generate a structured clinical summary."
      />

      {/* Input area */}
      <div className="card" style={{ marginBottom: "1rem" }}>
        <div className="row" style={{ marginBottom: "0.75rem", flexWrap: "wrap", gap: "0.5rem" }}>
          <label
            htmlFor="lab-file-input"
            className="btn btn-secondary"
            style={{ cursor: "pointer", display: "inline-flex", alignItems: "center", gap: "0.4rem" }}
          >
            ⇪ Upload .txt / .csv
          </label>
          <input
            id="lab-file-input"
            ref={fileInputRef}
            type="file"
            accept=".txt,.csv,.md"
            style={{ display: "none" }}
            onChange={handleFileUpload}
          />
          {reportText && (
            <button className="btn btn-secondary" onClick={clear}>
              ✕ Clear
            </button>
          )}
        </div>

        <textarea
          value={reportText}
          onChange={(e) => setReportText(e.target.value)}
          placeholder="Paste your lab report content here (CBC, metabolic panel, lipid panel, HbA1c, etc.)…"
          rows={10}
          style={{
            width: "100%",
            resize: "vertical",
            fontFamily: "monospace",
            fontSize: "0.85rem",
            padding: "0.6rem",
            borderRadius: "6px",
            border: "1px solid var(--border, #d1d5db)",
            background: "var(--surface, #f9fafb)",
            color: "var(--text, #111)",
            boxSizing: "border-box",
          }}
        />
      </div>

      {error && <div className="alert alert-error">{error}</div>}

      <div className="row" style={{ marginBottom: "1rem" }}>
        <button
          className="btn btn-primary"
          onClick={generate}
          disabled={busy || !reportText.trim()}
        >
          {busy ? <span className="spinner" /> : "Generate Lab Summary"}
        </button>
        {labReport && (
          <button
            className="btn btn-secondary"
            onClick={() => download("lab_report_summary.txt", labReport)}
          >
            ⤓ TXT
          </button>
        )}
      </div>

      {labReport && (
        <ExportToolbar
          content={labReport}
          mode="lab"
          onExportPDF={() => exportLabReportPDF(labReport)}
        />
      )}

      {labReport ? (
        <LabReportOutput text={labReport} />
      ) : (
        reportText.trim() && (
          <div className="alert alert-info">
            Click <strong>Generate Lab Summary</strong> to analyse the report.
          </div>
        )
      )}
    </>
  );
}
