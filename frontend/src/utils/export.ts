// ── PDF Export (browser print → Save as PDF, zero extra deps) ──────────

const PDF_STYLES = `
  body { font-family: 'Segoe UI', Arial, sans-serif; color: #111; margin: 2cm; font-size: 12pt; line-height: 1.6; }
  h1 { font-size: 18pt; color: #0891b2; border-bottom: 2px solid #0891b2; padding-bottom: 8px; margin-bottom: 4px; }
  .meta { font-size: 10pt; color: #555; margin-bottom: 1.5em; }
  .section { margin-bottom: 1.2em; }
  .label { font-weight: 700; color: #0891b2; text-transform: uppercase; font-size: 10pt; letter-spacing: 0.06em; }
  pre { white-space: pre-wrap; font-family: inherit; margin: 0.3em 0; }
  table { width: 100%; border-collapse: collapse; margin-top: 0.5em; }
  th, td { border: 1px solid #d1d5db; padding: 6px 10px; text-align: left; font-size: 11pt; }
  th { background: #ecfeff; font-weight: 700; }
  .critical { color: #b91c1c; font-weight: 600; }
  @media print { body { margin: 1.5cm; } }
`;

function escapeHtml(s: string) {
  return s
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;");
}

function buildPrintWindow(title: string, bodyHtml: string) {
  const win = window.open("", "_blank");
  if (!win) {
    alert("Pop-up blocked. Please allow pop-ups for this site to export PDFs.");
    return;
  }
  win.document.write(`<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <title>${escapeHtml(title)}</title>
  <style>${PDF_STYLES}</style>
</head>
<body>
  <h1>${escapeHtml(title)}</h1>
  <p class="meta">Generated: ${new Date().toLocaleString()} &nbsp;|&nbsp; Therapy Notes Summarizer</p>
  ${bodyHtml}
  <script>window.onload = () => { window.print(); };<\/script>
</body>
</html>`);
  win.document.close();
}

/** Convert SOAP/BIRP plain text into section-aware HTML */
function noteToHtml(text: string): string {
  const SECTION_RE = /^(Subjective|Objective|Assessment|Plan|Behavior|Intervention|Response|Progress):/im;
  let html = "";
  for (const raw of text.split("\n")) {
    const line = raw.trim();
    if (!line) { html += "<br>"; continue; }
    if (SECTION_RE.test(line)) {
      const colon = line.indexOf(":");
      html += `<p class="section"><span class="label">${escapeHtml(line.slice(0, colon))}</span>${escapeHtml(line.slice(colon))}</p>`;
    } else {
      html += `<p style="margin:0.15em 0">${escapeHtml(line)}</p>`;
    }
  }
  return html;
}

function labReportToHtml(text: string): string {
  const HEADINGS = [
    "Patient Overview:",
    "Key Findings:",
    "Critical Values:",
    "Clinical Interpretation:",
    "Recommended Follow-up:",
  ];
  let html = "";
  for (const raw of text.split("\n")) {
    const line = raw.trim();
    if (!line) { html += "<br>"; continue; }
    if (HEADINGS.some((h) => line.startsWith(h))) {
      html += `<p class="label" style="margin-top:1em">${escapeHtml(line)}</p>`;
    } else if (/critical|panic/i.test(line) && line.startsWith("-")) {
      html += `<p class="critical" style="margin:0.15em 0">${escapeHtml(line)}</p>`;
    } else {
      html += `<p style="margin:0.15em 0">${escapeHtml(line)}</p>`;
    }
  }
  return html;
}

export function exportSummaryPDF(
  type: "summary" | "soap" | "birp" | "entities",
  content: string
) {
  const titles: Record<string, string> = {
    summary: "Session Summary",
    soap: "SOAP Clinical Note",
    birp: "BIRP Clinical Note",
    entities: "Key Clinical Entities",
  };
  const bodyHtml =
    type === "soap" || type === "birp"
      ? noteToHtml(content)
      : `<pre>${escapeHtml(content)}</pre>`;
  buildPrintWindow(titles[type], bodyHtml);
}

export function exportLabReportPDF(content: string) {
  buildPrintWindow("Lab Report Summary", labReportToHtml(content));
}

// ── Clipboard ────────────────────────────────────────────────────────────

export async function copyToClipboard(text: string): Promise<void> {
  if (navigator.clipboard) {
    await navigator.clipboard.writeText(text);
  } else {
    // Fallback for older browsers
    const ta = document.createElement("textarea");
    ta.value = text;
    ta.style.position = "fixed";
    ta.style.opacity = "0";
    document.body.appendChild(ta);
    ta.select();
    document.execCommand("copy");
    document.body.removeChild(ta);
  }
}

// ── Email Draft ──────────────────────────────────────────────────────────

export function openEmailDraft(subject: string, body: string) {
  // mailto: is limited to ~2000 chars in some clients; truncate gracefully
  const MAX = 1800;
  const truncated =
    body.length > MAX
      ? body.slice(0, MAX) + "\n\n[...truncated — see full note in app]"
      : body;
  window.location.href = `mailto:?subject=${encodeURIComponent(subject)}&body=${encodeURIComponent(truncated)}`;
}

// ── HL7 FHIR R4 Formatters ───────────────────────────────────────────────

function fhirId(): string {
  return typeof crypto.randomUUID === "function"
    ? crypto.randomUUID()
    : Math.random().toString(36).slice(2);
}

/** FHIR R4 ClinicalImpression resource for SOAP / BIRP notes */
export function toFHIRClinicalImpression(noteText: string, noteType: "SOAP" | "BIRP") {
  return {
    resourceType: "ClinicalImpression",
    id: fhirId(),
    meta: {
      profile: ["http://hl7.org/fhir/StructureDefinition/ClinicalImpression"],
    },
    status: "completed",
    description: `${noteType} Clinical Note`,
    date: new Date().toISOString(),
    summary: noteText,
    extension: [
      {
        url: "http://hl7.org/fhir/StructureDefinition/note-format",
        valueString: noteType,
      },
    ],
  };
}

/** FHIR R4 DiagnosticReport resource for lab summaries */
export function toFHIRDiagnosticReport(labSummary: string) {
  return {
    resourceType: "DiagnosticReport",
    id: fhirId(),
    meta: {
      profile: ["http://hl7.org/fhir/StructureDefinition/DiagnosticReport"],
    },
    status: "final",
    category: [
      {
        coding: [
          {
            system: "http://terminology.hl7.org/CodeSystem/v2-0074",
            code: "LAB",
            display: "Laboratory",
          },
        ],
      },
    ],
    code: {
      coding: [
        {
          system: "http://loinc.org",
          code: "11502-2",
          display: "Laboratory report",
        },
      ],
    },
    effectiveDateTime: new Date().toISOString(),
    issued: new Date().toISOString(),
    conclusion: labSummary,
  };
}

/** FHIR R4 DocumentReference for general summaries / entities */
export function toFHIRDocumentReference(
  content: string,
  docType: "Summary" | "Key Entities"
) {
  const encoded = btoa(unescape(encodeURIComponent(content)));
  return {
    resourceType: "DocumentReference",
    id: fhirId(),
    status: "current",
    type: {
      coding: [
        { system: "http://loinc.org", code: "11488-4", display: "Consult note" },
      ],
      text: docType,
    },
    date: new Date().toISOString(),
    content: [
      {
        attachment: {
          contentType: "text/plain",
          data: encoded,
          title: docType,
        },
      },
    ],
  };
}

export function downloadFHIRJson(resourceType: string, data: object) {
  const blob = new Blob([JSON.stringify(data, null, 2)], {
    type: "application/fhir+json",
  });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = `fhir_${resourceType.toLowerCase()}_${Date.now()}.json`;
  a.click();
  URL.revokeObjectURL(url);
}
