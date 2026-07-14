import { useState } from "react";
import { api } from "../api";
import { useSession } from "../session";
import Header from "../components/Header";
import type { MedicationEntry } from "../api";

const STATUS_CONFIG = {
  current:      { bg: "#ecfdf5", text: "#065f46", border: "#86efac", label: "Current" },
  new:          { bg: "#eff6ff", text: "#1e3a8a", border: "#93c5fd", label: "New" },
  discontinued: { bg: "#f8fafc", text: "#64748b", border: "#cbd5e1", label: "Discontinued" },
  mentioned:    { bg: "#fefce8", text: "#713f12", border: "#fde047", label: "Mentioned" },
};

const CATEGORY_COLORS: Record<string, string> = {
  "Antidepressant (SSRI)":     "#818cf8",
  "Antidepressant (SNRI)":     "#6366f1",
  "Antidepressant (NDRI)":     "#a78bfa",
  "Antidepressant (NaSSA)":    "#c4b5fd",
  "Antidepressant (SARI)":     "#ddd6fe",
  "Antidepressant (TCA)":      "#ede9fe",
  "Anxiolytic (Benzodiazepine)":"#f97316",
  "Anxiolytic":                "#fb923c",
  "Anxiolytic (Antihistamine)":"#fdba74",
  "Antipsychotic":             "#e879f9",
  "Mood Stabilizer":           "#22d3ee",
  "Anticonvulsant/Anxiolytic": "#67e8f9",
  "Stimulant (ADHD)":          "#facc15",
  "Non-Stimulant (ADHD)":      "#fde047",
  "Sleep Aid":                 "#94a3b8",
  "Sleep Aid (Supplement)":    "#cbd5e1",
  "Opioid Agonist Therapy":    "#f43f5e",
  "Opioid Antagonist":         "#fb7185",
  "Beta-Blocker":              "#0ea5e9",
  "Alpha-Blocker (PTSD)":      "#38bdf8",
  "Alpha-Agonist":             "#7dd3fc",
  "Antidiabetic":              "#4ade80",
  "Thyroid Hormone":           "#86efac",
  "Corticosteroid":            "#a3e635",
  "Anticoagulant":             "#f87171",
  "Medication":                "#9ca3af",
};

function categoryColor(cat: string) {
  return CATEGORY_COLORS[cat] ?? CATEGORY_COLORS["Medication"];
}

function CategoryDot({ category }: { category: string }) {
  return (
    <span
      style={{
        display: "inline-block",
        width: 10,
        height: 10,
        borderRadius: "50%",
        background: categoryColor(category),
        flexShrink: 0,
        marginRight: "0.35rem",
        verticalAlign: "middle",
      }}
    />
  );
}

function StatusBadge({ status }: { status: MedicationEntry["status"] }) {
  const cfg = STATUS_CONFIG[status] ?? STATUS_CONFIG.mentioned;
  return (
    <span
      style={{
        background: cfg.bg,
        color: cfg.text,
        border: `1px solid ${cfg.border}`,
        borderRadius: "999px",
        padding: "0.18rem 0.55rem",
        fontSize: "0.78rem",
        fontWeight: 700,
        whiteSpace: "nowrap",
      }}
    >
      {cfg.label}
    </span>
  );
}

export default function MedicationTracker() {
  const { transcript, labReport, medications, setMedications, addMedications } = useSession();
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<{ type: string; text: string } | null>(null);
  const [filterStatus, setFilterStatus] = useState<string>("all");
  const [filterSource, setFilterSource] = useState<string>("all");
  const [expandedIdx, setExpandedIdx] = useState<number | null>(null);
  const [searchQuery, setSearchQuery] = useState("");

  async function extractFromTranscript() {
    if (!transcript.trim()) {
      setMsg({ type: "warn", text: "No transcript available. Generate or load a transcript first." });
      return;
    }
    setBusy(true);
    setMsg(null);
    try {
      const result = await api.medications(transcript, "transcript");
      if (result.count === 0) {
        setMsg({ type: "info", text: "No medications detected in the transcript." });
      } else {
        const dated = result.medications.map((m) => ({
          ...m,
          extractedAt: new Date().toISOString(),
        }));
        addMedications(dated);
        setMsg({ type: "info", text: `${result.count} medication${result.count !== 1 ? "s" : ""} extracted from transcript.` });
      }
    } catch {
      setMsg({ type: "error", text: "Extraction failed. Is the backend running?" });
    } finally {
      setBusy(false);
    }
  }

  async function extractFromLabReport() {
    if (!labReport.trim()) {
      setMsg({ type: "warn", text: "No lab report available. Generate a lab report summary first." });
      return;
    }
    setBusy(true);
    setMsg(null);
    try {
      const result = await api.medications(labReport, "lab_report");
      if (result.count === 0) {
        setMsg({ type: "info", text: "No medications detected in the lab report." });
      } else {
        const dated = result.medications.map((m) => ({
          ...m,
          extractedAt: new Date().toISOString(),
        }));
        addMedications(dated);
        setMsg({ type: "info", text: `${result.count} medication${result.count !== 1 ? "s" : ""} extracted from lab report.` });
      }
    } catch {
      setMsg({ type: "error", text: "Extraction failed. Is the backend running?" });
    } finally {
      setBusy(false);
    }
  }

  function clearAll() {
    setMedications([]);
    setMsg({ type: "info", text: "Medication list cleared." });
  }

  // Filter + search
  const filtered = medications.filter((m) => {
    const matchStatus = filterStatus === "all" || m.status === filterStatus;
    const matchSource = filterSource === "all" || m.source === filterSource;
    const q = searchQuery.toLowerCase();
    const matchSearch =
      !q ||
      m.name.toLowerCase().includes(q) ||
      m.category.toLowerCase().includes(q) ||
      (m.dosage ?? "").toLowerCase().includes(q);
    return matchStatus && matchSource && matchSearch;
  });

  // Summary counts
  const currentCount = medications.filter((m) => m.status === "current" || m.status === "new").length;
  const discontinuedCount = medications.filter((m) => m.status === "discontinued").length;
  const categoryCounts = medications.reduce<Record<string, number>>((acc, m) => {
    acc[m.category] = (acc[m.category] ?? 0) + 1;
    return acc;
  }, {});
  const topCategories = Object.entries(categoryCounts)
    .sort((a, b) => b[1] - a[1])
    .slice(0, 5);

  return (
    <>
      <Header
        title="Medication Tracker"
        subtitle="Extract and track medication mentions across transcripts and lab reports."
      />

      {/* Summary metrics */}
      <div className="grid grid-4" style={{ marginBottom: "1.25rem" }}>
        <div className="metric">
          <div className="label">Total Medications</div>
          <div className="value">{medications.length}</div>
        </div>
        <div className="metric">
          <div className="label">Active / New</div>
          <div className="value" style={{ color: "#059669" }}>{currentCount}</div>
        </div>
        <div className="metric">
          <div className="label">Discontinued</div>
          <div className="value" style={{ color: "#64748b" }}>{discontinuedCount}</div>
        </div>
        <div className="metric">
          <div className="label">Drug Categories</div>
          <div className="value">{Object.keys(categoryCounts).length}</div>
        </div>
      </div>

      {/* Actions row */}
      <div className="row" style={{ marginBottom: "1rem", flexWrap: "wrap" }}>
        <button
          className="btn btn-primary"
          onClick={extractFromTranscript}
          disabled={busy || !transcript.trim()}
          title={!transcript.trim() ? "Load a transcript first" : "Extract medications from session transcript"}
        >
          {busy ? <><span className="spinner" /> Extracting…</> : "⚕ Extract from Transcript"}
        </button>
        <button
          className="btn btn-secondary"
          onClick={extractFromLabReport}
          disabled={busy || !labReport.trim()}
          title={!labReport.trim() ? "Generate a lab report summary first" : "Extract medications from lab report"}
        >
          {busy ? <><span className="spinner" style={{ borderColor: "rgba(8,145,178,0.3)", borderTopColor: "var(--primary)" }} /> Extracting…</> : "🧪 Extract from Lab Report"}
        </button>
        {medications.length > 0 && (
          <button className="btn btn-danger btn-sm" onClick={clearAll} style={{ marginLeft: "auto" }}>
            Clear all
          </button>
        )}
      </div>

      {msg && (
        <div className={`alert alert-${msg.type === "error" ? "error" : msg.type === "warn" ? "warn" : "info"}`} style={{ marginBottom: "1rem" }}>
          {msg.text}
        </div>
      )}

      {medications.length === 0 ? (
        <div className="card" style={{ textAlign: "center", padding: "2.5rem" }}>
          <div style={{ fontSize: "2.5rem", marginBottom: "0.75rem" }}>💊</div>
          <h4>No medications tracked yet</h4>
          <p style={{ marginTop: "0.4rem" }}>
            Load a transcript or lab report, then click <strong>Extract</strong> to detect medication mentions.
          </p>
        </div>
      ) : (
        <>
          {/* Category legend */}
          {topCategories.length > 0 && (
            <div
              style={{
                display: "flex",
                flexWrap: "wrap",
                gap: "0.5rem",
                marginBottom: "1rem",
              }}
            >
              {topCategories.map(([cat, count]) => (
                <span
                  key={cat}
                  style={{
                    display: "inline-flex",
                    alignItems: "center",
                    gap: "0.3rem",
                    background: "#f8fafc",
                    border: "1px solid #e2e8f0",
                    borderRadius: "999px",
                    padding: "0.25rem 0.65rem",
                    fontSize: "0.82rem",
                    color: "#374151",
                  }}
                >
                  <CategoryDot category={cat} />
                  {cat}
                  <span
                    style={{
                      background: categoryColor(cat),
                      color: "#fff",
                      borderRadius: "999px",
                      padding: "0 0.35rem",
                      fontSize: "0.72rem",
                      fontWeight: 700,
                    }}
                  >
                    {count}
                  </span>
                </span>
              ))}
            </div>
          )}

          {/* Filters */}
          <div className="row" style={{ marginBottom: "0.75rem", flexWrap: "wrap", gap: "0.5rem" }}>
            <input
              type="text"
              placeholder="Search medications…"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              style={{ maxWidth: 220, minHeight: 36, padding: "0.35rem 0.7rem", fontSize: "0.9rem" }}
            />
            <div className="segmented" role="group" aria-label="Filter by status">
              {["all", "current", "new", "discontinued", "mentioned"].map((s) => (
                <button
                  key={s}
                  className={filterStatus === s ? "active" : ""}
                  onClick={() => setFilterStatus(s)}
                  style={{ fontSize: "0.82rem" }}
                >
                  {s === "all" ? "All" : STATUS_CONFIG[s as keyof typeof STATUS_CONFIG]?.label ?? s}
                </button>
              ))}
            </div>
            <div className="segmented" role="group" aria-label="Filter by source">
              {["all", "transcript", "lab_report"].map((src) => (
                <button
                  key={src}
                  className={filterSource === src ? "active" : ""}
                  onClick={() => setFilterSource(src)}
                  style={{ fontSize: "0.82rem" }}
                >
                  {src === "all" ? "All Sources" : src === "transcript" ? "Transcript" : "Lab Report"}
                </button>
              ))}
            </div>
            <span className="muted" style={{ fontSize: "0.85rem", marginLeft: "0.25rem" }}>
              {filtered.length} of {medications.length}
            </span>
          </div>

          {/* Medication cards */}
          {filtered.length === 0 ? (
            <div className="alert alert-info">No medications match your filters.</div>
          ) : (
            <div className="stack">
              {filtered.map((med, idx) => {
                const isExpanded = expandedIdx === idx;
                return (
                  <div
                    key={idx}
                    className="card"
                    style={{ padding: "0", overflow: "hidden", cursor: "pointer" }}
                    onClick={() => setExpandedIdx(isExpanded ? null : idx)}
                    role="button"
                    aria-expanded={isExpanded}
                  >
                    {/* Card header */}
                    <div
                      style={{
                        display: "flex",
                        alignItems: "center",
                        gap: "0.75rem",
                        padding: "0.85rem 1.1rem",
                        flexWrap: "wrap",
                      }}
                    >
                      {/* Left: name + category */}
                      <div style={{ flex: "1 1 160px", minWidth: 0 }}>
                        <div
                          style={{
                            display: "flex",
                            alignItems: "center",
                            gap: "0.3rem",
                            fontWeight: 700,
                            fontSize: "1rem",
                            color: "var(--text)",
                          }}
                        >
                          <CategoryDot category={med.category} />
                          {med.name}
                        </div>
                        <div style={{ fontSize: "0.82rem", color: "var(--muted)", marginTop: "0.1rem" }}>
                          {med.category}
                        </div>
                      </div>

                      {/* Middle: dosage + frequency */}
                      <div style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap", flex: "1 1 160px" }}>
                        {med.dosage && (
                          <span
                            style={{
                              background: "#f0f9ff",
                              color: "#0369a1",
                              border: "1px solid #bae6fd",
                              borderRadius: "6px",
                              padding: "0.18rem 0.55rem",
                              fontSize: "0.82rem",
                              fontWeight: 600,
                            }}
                          >
                            {med.dosage}
                          </span>
                        )}
                        {med.frequency && (
                          <span
                            style={{
                              background: "#fdf4ff",
                              color: "#7e22ce",
                              border: "1px solid #e9d5ff",
                              borderRadius: "6px",
                              padding: "0.18rem 0.55rem",
                              fontSize: "0.82rem",
                            }}
                          >
                            {med.frequency}
                          </span>
                        )}
                        {med.route && (
                          <span
                            style={{
                              background: "#f0fdf4",
                              color: "#166534",
                              border: "1px solid #bbf7d0",
                              borderRadius: "6px",
                              padding: "0.18rem 0.55rem",
                              fontSize: "0.82rem",
                            }}
                          >
                            {med.route}
                          </span>
                        )}
                      </div>

                      {/* Right: status + source + expand */}
                      <div style={{ display: "flex", alignItems: "center", gap: "0.5rem" }}>
                        <StatusBadge status={med.status} />
                        <span
                          style={{
                            background: med.source === "lab_report" ? "#fdf4ff" : "#f0f9ff",
                            color: med.source === "lab_report" ? "#7e22ce" : "#0369a1",
                            border: `1px solid ${med.source === "lab_report" ? "#e9d5ff" : "#bae6fd"}`,
                            borderRadius: "6px",
                            padding: "0.18rem 0.5rem",
                            fontSize: "0.75rem",
                            fontWeight: 600,
                          }}
                        >
                          {med.source === "lab_report" ? "Lab" : "Transcript"}
                        </span>
                        <span style={{ color: "var(--muted)", fontSize: "0.8rem" }}>
                          {isExpanded ? "▲" : "▼"}
                        </span>
                      </div>
                    </div>

                    {/* Expanded details */}
                    {isExpanded && (
                      <div
                        style={{
                          borderTop: "1px solid var(--border)",
                          padding: "0.85rem 1.1rem",
                          background: "#fbfeff",
                          display: "flex",
                          flexDirection: "column",
                          gap: "0.5rem",
                        }}
                        onClick={(e) => e.stopPropagation()}
                      >
                        {med.context && (
                          <div>
                            <span style={{ fontSize: "0.8rem", fontWeight: 700, color: "var(--muted)", textTransform: "uppercase", letterSpacing: "0.06em" }}>
                              Context
                            </span>
                            <div
                              style={{
                                marginTop: "0.3rem",
                                background: "#f1f5f9",
                                borderRadius: "8px",
                                padding: "0.5rem 0.75rem",
                                fontSize: "0.88rem",
                                color: "var(--text)",
                                fontStyle: "italic",
                                lineHeight: 1.55,
                              }}
                            >
                              "…{med.context}…"
                            </div>
                          </div>
                        )}
                        {med.notes && (
                          <div>
                            <span style={{ fontSize: "0.8rem", fontWeight: 700, color: "var(--muted)", textTransform: "uppercase", letterSpacing: "0.06em" }}>
                              Clinical Notes
                            </span>
                            <div style={{ marginTop: "0.3rem", fontSize: "0.9rem", color: "var(--text)" }}>
                              {med.notes}
                            </div>
                          </div>
                        )}
                        {med.extractedAt && (
                          <div style={{ fontSize: "0.78rem", color: "var(--muted)" }}>
                            Extracted: {new Date(med.extractedAt).toLocaleString()}
                          </div>
                        )}
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          )}
        </>
      )}
    </>
  );
}
