import { useState, useEffect } from "react";
import { useSearchParams, useNavigate } from "react-router-dom";
import { api, type MedicationEntry, type Prescription, type PatientSummary } from "../api";
import { useSession } from "../session";
import { useAuth } from "../auth";
import Header from "../components/Header";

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
  "Analgesic / Antipyretic (Fever & Pain)": "#f59e0b",
  "Analgesic / Antipyretic":   "#f59e0b",
  "NSAID (Pain Relief)":       "#ea580c",
  "Antacid (Proton Pump Inhibitor)": "#10b981",
  "Antibiotic":                "#06b6d4",
  "Antiemetic (Nausea & Vomiting)": "#ec4899",
  "Antiemetic / Prokinetic":   "#f43f5e",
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

const COMMON_PSYCH_MEDS = [
  { name: "Sertraline (Zoloft)", dosage: "50 mg", freq: "Once daily in morning", instr: "Take with food. Monitor for mild nausea." },
  { name: "Escitalopram (Lexapro)", dosage: "10 mg", freq: "Once daily in morning", instr: "Take with water. Avoid sudden discontinuation." },
  { name: "Fluoxetine (Prozac)", dosage: "20 mg", freq: "Once daily in morning", instr: "Take consistently each morning." },
  { name: "Propranolol", dosage: "20 mg", freq: "As needed (PRN) 1h before anxiety triggers", instr: "Monitor heart rate and blood pressure." },
  { name: "Hydroxyzine (Vistaril)", dosage: "25 mg", freq: "PRN as needed for acute anxiety/insomnia", instr: "May cause drowsiness. Do not drive after taking." },
  { name: "Bupropion (Wellbutrin)", dosage: "150 mg", freq: "Once daily in morning", instr: "Do not take late in the day to avoid sleep disruption." },
  { name: "Dolo 650 (Paracetamol)", dosage: "650 mg", freq: "Every 6-8 hours as needed", instr: "For tension headache or fever. Max 3g daily." },
  { name: "Vomikind-MD 4 (Ondansetron)", dosage: "4 mg", freq: "Dissolve on tongue as needed", instr: "Take for acute nausea." },
];

const QUICK_DOSAGES = ["10 mg", "20 mg", "25 mg", "50 mg", "100 mg", "150 mg", "650 mg", "1 tablet", "2 tablets"];
const QUICK_FREQUENCIES = [
  "Once daily in morning",
  "At bedtime (night)",
  "Twice daily (morning & night)",
  "Three times daily with meals",
  "After lunch",
  "As needed (PRN)",
];

export default function MedicationTracker() {
  const { name: docName } = useAuth();
  const [searchParams] = useSearchParams();
  const navigate = useNavigate();
  const { transcript, labReport, medications, setMedications, addMedications } = useSession();

  // Top level mode: 'prescriptions' (Assigned per patient) | 'extracted' (AI extraction)
  const [viewTab, setViewTab] = useState<"prescriptions" | "extracted">("prescriptions");

  // Prescriptions state
  const [prescriptions, setPrescriptions] = useState<Prescription[]>([]);
  const [patients, setPatients] = useState<PatientSummary[]>([]);
  const [selectedPatientUser, setSelectedPatientUser] = useState<string>("");
  const [loadingPrescriptions, setLoadingPrescriptions] = useState(true);
  const [showAssignModal, setShowAssignModal] = useState(false);
  const [prescribeSearch, setPrescribeSearch] = useState("");

  // Prescribe form state
  const [formPatient, setFormPatient] = useState("");
  const [formMedName, setFormMedName] = useState("");
  const [formDosage, setFormDosage] = useState("50 mg");
  const [formFrequency, setFormFrequency] = useState("Once daily in morning");
  const [formInstructions, setFormInstructions] = useState("Take with food. Monitor for side effects.");
  const [formPrescribedBy, setFormPrescribedBy] = useState(docName || "Dr. Alex Admin");
  const [savingPrescription, setSavingPrescription] = useState(false);

  // Extracted meds state
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<{ type: string; text: string } | null>(null);
  const [filterStatus, setFilterStatus] = useState<string>("all");
  const [filterSource, setFilterSource] = useState<string>("all");
  const [expandedIdx, setExpandedIdx] = useState<number | null>(null);
  const [searchQuery, setSearchQuery] = useState("");

  // Load patients and prescriptions
  async function loadData() {
    try {
      setLoadingPrescriptions(true);
      const [patRes, prescRes] = await Promise.all([
        api.getAdminPatients(),
        api.getPrescriptions(),
      ]);
      setPatients(patRes.patients || []);
      setPrescriptions(prescRes.prescriptions || []);

      const pParam = searchParams.get("patient");
      if (pParam) {
        setSelectedPatientUser(pParam);
        setFormPatient(pParam);
      } else if (patRes.patients?.length > 0) {
        setFormPatient(patRes.patients[0].username);
      }

      const tabParam = searchParams.get("tab");
      if (tabParam === "extracted") {
        setViewTab("extracted");
      }
    } catch (e) {
      console.error("Failed to load prescription data", e);
    } finally {
      setLoadingPrescriptions(false);
    }
  }

  function openAssignModalForExtracted(med: MedicationEntry) {
    setFormMedName(med.name);
    setFormDosage(med.dosage || "As directed");
    setFormFrequency(med.frequency || "Once daily");
    setFormInstructions(med.context ? `From session dialogue: ${med.context.slice(0, 140)}` : "Take as clinically directed.");
    setShowAssignModal(true);
    setViewTab("prescriptions");
  }

  useEffect(() => {
    loadData();
  }, []);

  async function handleAssignPrescription(e: React.FormEvent) {
    e.preventDefault();
    if (!formPatient || !formMedName.trim()) {
      alert("Please select a patient and provide medication name.");
      return;
    }
    setSavingPrescription(true);
    try {
      const created = await api.createPrescription({
        username: formPatient,
        medication_name: formMedName.trim(),
        dosage: formDosage.trim(),
        frequency: formFrequency.trim(),
        instructions: formInstructions.trim(),
        prescribed_by: formPrescribedBy.trim(),
      });

      setPrescriptions((prev) => [created, ...prev]);
      setShowAssignModal(false);
      setFormMedName("");
      setMsg({ type: "info", text: `Successfully prescribed ${created.medication_name} to patient.` });
    } catch (err) {
      alert("Failed to assign prescription: " + (err instanceof Error ? err.message : String(err)));
    } finally {
      setSavingPrescription(false);
    }
  }

  async function handleDeletePrescription(id: string) {
    if (!confirm("Are you sure you want to discontinue / remove this prescription?")) return;
    try {
      await api.deletePrescription(id);
      setPrescriptions((prev) => prev.filter((p) => p.id !== id));
      setMsg({ type: "info", text: "Prescription discontinued and removed." });
    } catch (err) {
      alert("Failed to delete prescription: " + (err instanceof Error ? err.message : String(err)));
    }
  }

  // Editing Prescription State & Handlers
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editDosage, setEditDosage] = useState<string>("");
  const [editFrequency, setEditFrequency] = useState<string>("");
  const [editInstructions, setEditInstructions] = useState<string>("");
  const [updatingPrescription, setUpdatingPrescription] = useState(false);

  function startEditingPrescription(p: Prescription) {
    setEditingId(p.id);
    setEditDosage(p.dosage || "");
    setEditFrequency(p.frequency || "");
    setEditInstructions(p.instructions || "");
  }

  function cancelEditingPrescription() {
    setEditingId(null);
    setEditDosage("");
    setEditFrequency("");
    setEditInstructions("");
  }

  async function handleSavePrescription(id: string) {
    if (!editDosage.trim() || !editFrequency.trim()) {
      alert("Please provide both dosage and time to consume / frequency.");
      return;
    }
    setUpdatingPrescription(true);
    try {
      const updated = await api.updatePrescription(id, {
        dosage: editDosage.trim(),
        frequency: editFrequency.trim(),
        instructions: editInstructions.trim(),
      });
      setPrescriptions((prev) => prev.map((p) => (p.id === id ? { ...p, ...updated } : p)));
      setEditingId(null);
      setMsg({
        type: "info",
        text: `Updated prescription for ${updated.medication_name}: ${updated.dosage} (${updated.frequency})`,
      });
    } catch (err) {
      alert("Failed to update prescription: " + (err instanceof Error ? err.message : String(err)));
    } finally {
      setUpdatingPrescription(false);
    }
  }

  // AI Extraction Handlers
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

  function clearAllExtracted() {
    setMedications([]);
    setMsg({ type: "info", text: "Extracted medication list cleared." });
  }

  // Filtered Prescriptions
  const filteredPrescriptions = prescriptions.filter((p) => {
    const matchPatient = !selectedPatientUser || p.username.toLowerCase() === selectedPatientUser.toLowerCase();
    const q = prescribeSearch.toLowerCase();
    const matchQuery =
      !q ||
      p.medication_name.toLowerCase().includes(q) ||
      (p.patient_name && p.patient_name.toLowerCase().includes(q)) ||
      p.username.toLowerCase().includes(q) ||
      (p.dosage && p.dosage.toLowerCase().includes(q));
    return matchPatient && matchQuery;
  });

  // Filtered Extracted Meds
  const filteredExtracted = medications.filter((m) => {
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
        title="Prescriptions & Medication Management"
        subtitle="Doctor prescription management per patient, dose scheduling, and AI-assisted extraction from session dialogues."
      />

      {/* Main Top Navigation Tabs */}
      <div style={{ display: "flex", gap: "0.5rem", marginBottom: "1.25rem", borderBottom: "2px solid var(--border)", paddingBottom: "0.5rem" }}>
        <button
          className={`btn ${viewTab === "prescriptions" ? "btn-primary" : "btn-secondary"}`}
          onClick={() => setViewTab("prescriptions")}
          style={{ display: "flex", alignItems: "center", gap: "0.5rem" }}
        >
          🩺 Assigned Patient Prescriptions ({prescriptions.length})
        </button>
        <button
          className={`btn ${viewTab === "extracted" ? "btn-primary" : "btn-secondary"}`}
          onClick={() => setViewTab("extracted")}
          style={{ display: "flex", alignItems: "center", gap: "0.5rem" }}
        >
          🔬 AI Session & Lab Extracted Meds ({medications.length})
        </button>
      </div>

      {msg && (
        <div className={`alert alert-${msg.type === "error" ? "error" : msg.type === "warn" ? "warn" : "info"}`} style={{ marginBottom: "1rem" }}>
          {msg.text}
        </div>
      )}

      {/* ─────────────────────────────────────────────────────────────
          TAB 1: ASSIGNED PATIENT PRESCRIPTIONS (Per person by Doctor)
         ───────────────────────────────────────────────────────────── */}
      {viewTab === "prescriptions" && (
        <div>
          {/* Controls Bar */}
          <div className="card" style={{ marginBottom: "1.25rem", padding: "1rem 1.25rem" }}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "1rem" }}>
              <div style={{ display: "flex", alignItems: "center", gap: "0.75rem", flexWrap: "wrap" }}>
                <div>
                  <span style={{ fontSize: "0.8rem", color: "var(--muted)", display: "block", marginBottom: "0.2rem" }}>
                    Filter by Patient:
                  </span>
                  <select
                    value={selectedPatientUser}
                    onChange={(e) => setSelectedPatientUser(e.target.value)}
                    style={{ padding: "0.45rem 0.75rem", fontSize: "0.9rem", minWidth: 200 }}
                  >
                    <option value="">All Patients ({patients.length})</option>
                    {patients.map((p) => (
                      <option key={p.username} value={p.username}>
                        {p.name} ({p.username})
                      </option>
                    ))}
                  </select>
                </div>

                <div>
                  <span style={{ fontSize: "0.8rem", color: "var(--muted)", display: "block", marginBottom: "0.2rem" }}>
                    Search Medication:
                  </span>
                  <input
                    type="text"
                    placeholder="🔍 Search drug name..."
                    value={prescribeSearch}
                    onChange={(e) => setPrescribeSearch(e.target.value)}
                    style={{ padding: "0.45rem 0.75rem", fontSize: "0.9rem", width: 200 }}
                  />
                </div>
              </div>

              <div style={{ display: "flex", gap: "0.5rem" }}>
                <button
                  className="btn btn-primary"
                  onClick={() => setShowAssignModal(true)}
                  style={{ display: "flex", alignItems: "center", gap: "0.4rem" }}
                >
                  ➕ Prescribe New Medication
                </button>
              </div>
            </div>
          </div>

          {/* Prescribe Modal / Dialog */}
          {showAssignModal && (
            <div
              className="card"
              style={{
                marginBottom: "1.5rem",
                border: "2px solid var(--primary, #0284c7)",
                background: "#f0fdf4",
                padding: "1.25rem 1.5rem",
              }}
            >
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "1rem" }}>
                <h4 style={{ margin: 0, color: "var(--primary-dark, #0284c7)", display: "flex", alignItems: "center", gap: "0.5rem" }}>
                  📋 Assign Prescription to Patient
                </h4>
                <button
                  className="btn btn-secondary btn-sm"
                  onClick={() => setShowAssignModal(false)}
                >
                  ✕ Close
                </button>
              </div>

              <form onSubmit={handleAssignPrescription}>
                <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(240px, 1fr))", gap: "1rem", marginBottom: "1rem" }}>
                  <div>
                    <label style={{ display: "block", fontSize: "0.85rem", fontWeight: 600, marginBottom: "0.25rem" }}>
                      Select Patient:
                    </label>
                    <select
                      value={formPatient}
                      onChange={(e) => setFormPatient(e.target.value)}
                      style={{ width: "100%", padding: "0.5rem", fontSize: "0.9rem" }}
                      required
                    >
                      {patients.map((p) => (
                        <option key={p.username} value={p.username}>
                          {p.name} ({p.username})
                        </option>
                      ))}
                    </select>
                  </div>

                  <div>
                    <label style={{ display: "block", fontSize: "0.85rem", fontWeight: 600, marginBottom: "0.25rem" }}>
                      Medication Name:
                    </label>
                    <input
                      type="text"
                      placeholder="e.g. Sertraline, Escitalopram, Propranolol"
                      value={formMedName}
                      onChange={(e) => setFormMedName(e.target.value)}
                      style={{ width: "100%", padding: "0.5rem", fontSize: "0.9rem" }}
                      required
                    />
                  </div>

                  <div>
                    <label style={{ display: "block", fontSize: "0.85rem", fontWeight: 600, marginBottom: "0.25rem" }}>
                      Dosage:
                    </label>
                    <input
                      type="text"
                      placeholder="e.g. 50 mg, 20 mg, 1 tablet"
                      value={formDosage}
                      onChange={(e) => setFormDosage(e.target.value)}
                      style={{ width: "100%", padding: "0.5rem", fontSize: "0.9rem" }}
                      required
                    />
                  </div>

                  <div>
                    <label style={{ display: "block", fontSize: "0.85rem", fontWeight: 600, marginBottom: "0.25rem" }}>
                      Frequency / Schedule:
                    </label>
                    <input
                      type="text"
                      placeholder="e.g. Once daily in morning, PRN as needed"
                      value={formFrequency}
                      onChange={(e) => setFormFrequency(e.target.value)}
                      style={{ width: "100%", padding: "0.5rem", fontSize: "0.9rem" }}
                      required
                    />
                  </div>
                </div>

                {/* Quick medication badges */}
                <div style={{ marginBottom: "1rem" }}>
                  <span style={{ fontSize: "0.78rem", color: "var(--muted)", marginRight: "0.4rem" }}>
                    Quick Select Common Meds:
                  </span>
                  <div style={{ display: "flex", flexWrap: "wrap", gap: "0.4rem", marginTop: "0.3rem" }}>
                    {COMMON_PSYCH_MEDS.map((m, idx) => (
                      <button
                        key={idx}
                        type="button"
                        onClick={() => {
                          setFormMedName(m.name);
                          setFormDosage(m.dosage);
                          setFormFrequency(m.freq);
                          setFormInstructions(m.instr);
                        }}
                        style={{
                          background: "#ffffff",
                          border: "1px solid #cbd5e1",
                          borderRadius: "999px",
                          padding: "0.2rem 0.6rem",
                          fontSize: "0.75rem",
                          color: "#1e293b",
                          cursor: "pointer",
                        }}
                      >
                        + {m.name} ({m.dosage})
                      </button>
                    ))}
                  </div>
                </div>

                <div style={{ marginBottom: "1rem" }}>
                  <label style={{ display: "block", fontSize: "0.85rem", fontWeight: 600, marginBottom: "0.25rem" }}>
                    Instructions & Clinical Warnings:
                  </label>
                  <textarea
                    rows={2}
                    value={formInstructions}
                    onChange={(e) => setFormInstructions(e.target.value)}
                    style={{ width: "100%", padding: "0.5rem", fontSize: "0.9rem" }}
                    placeholder="e.g. Take with food. Do not abruptly discontinue."
                  />
                </div>

                <div style={{ marginBottom: "1.25rem" }}>
                  <label style={{ display: "block", fontSize: "0.85rem", fontWeight: 600, marginBottom: "0.25rem" }}>
                    Prescribing Provider / Clinician:
                  </label>
                  <input
                    type="text"
                    value={formPrescribedBy}
                    onChange={(e) => setFormPrescribedBy(e.target.value)}
                    style={{ width: "100%", maxWidth: 360, padding: "0.5rem", fontSize: "0.9rem" }}
                    placeholder="e.g. Dr. Alex Admin"
                    required
                  />
                </div>

                <div style={{ display: "flex", justifyContent: "flex-end", gap: "0.75rem" }}>
                  <button
                    type="button"
                    className="btn btn-secondary"
                    onClick={() => setShowAssignModal(false)}
                  >
                    Cancel
                  </button>
                  <button
                    type="submit"
                    className="btn btn-primary"
                    disabled={savingPrescription}
                  >
                    {savingPrescription ? "Assigning..." : "✓ Assign Prescription to Patient"}
                  </button>
                </div>
              </form>
            </div>
          )}

          {/* Prescriptions List */}
          {loadingPrescriptions ? (
            <div className="card muted" style={{ textAlign: "center", padding: "2rem" }}>
              Loading patient prescriptions...
            </div>
          ) : filteredPrescriptions.length === 0 ? (
            <div className="card" style={{ textAlign: "center", padding: "3rem" }}>
              <div style={{ fontSize: "2.5rem", marginBottom: "0.5rem" }}>💊</div>
              <h4>No prescriptions found for this selection</h4>
              <p className="muted" style={{ maxWidth: 400, margin: "0.5rem auto 1rem" }}>
                Click <strong>"➕ Prescribe New Medication"</strong> to assign an individual prescription to this patient.
              </p>
              <button className="btn btn-primary" onClick={() => setShowAssignModal(true)}>
                ➕ Prescribe Now
              </button>
            </div>
          ) : (
            <div className="grid grid-2">
              {filteredPrescriptions.map((p) => (
                <div
                  key={p.id}
                  className="card"
                  style={{
                    borderTop: "4px solid var(--primary, #0284c7)",
                    display: "flex",
                    flexDirection: "column",
                    justifyContent: "space-between",
                  }}
                >
                  <div>
                    <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", marginBottom: "0.4rem" }}>
                      <span className="badge" style={{ background: "#e0f2fe", color: "#0369a1", fontWeight: 700 }}>
                        👤 {p.patient_name || p.username}
                      </span>
                      <span style={{ fontSize: "0.75rem", color: "var(--muted)" }}>
                        {new Date(p.created_at).toLocaleDateString()}
                      </span>
                    </div>

                    <h4 style={{ margin: "0.4rem 0 0.6rem 0", color: "var(--text)" }}>
                      {p.medication_name}
                    </h4>

                    {editingId === p.id ? (
                      /* Inline Editor for Dosage & Time to Consume */
                      <div
                        style={{
                          background: "#f0fdf4",
                          border: "1px solid #86efac",
                          borderRadius: "8px",
                          padding: "0.85rem 1rem",
                          marginBottom: "0.75rem",
                        }}
                      >
                        <div style={{ fontWeight: 700, fontSize: "0.82rem", color: "#166534", marginBottom: "0.6rem", display: "flex", alignItems: "center", gap: "0.4rem" }}>
                          ✏️ Edit Dosage & Time to Consume
                        </div>

                        {/* Dosage Field */}
                        <div style={{ marginBottom: "0.65rem" }}>
                          <label style={{ display: "block", fontSize: "0.76rem", fontWeight: 600, color: "#374151", marginBottom: "0.2rem" }}>
                            Dosage:
                          </label>
                          <input
                            type="text"
                            value={editDosage}
                            onChange={(e) => setEditDosage(e.target.value)}
                            placeholder="e.g. 50 mg, 20 mg"
                            style={{ width: "100%", padding: "0.35rem 0.55rem", fontSize: "0.85rem", borderRadius: "4px", border: "1px solid #cbd5e1" }}
                          />
                          <div style={{ display: "flex", flexWrap: "wrap", gap: "0.25rem", marginTop: "0.3rem" }}>
                            {QUICK_DOSAGES.map((d) => (
                              <button
                                key={d}
                                type="button"
                                onClick={() => setEditDosage(d)}
                                style={{
                                  background: editDosage === d ? "#dcfce7" : "#ffffff",
                                  border: `1px solid ${editDosage === d ? "#22c55e" : "#cbd5e1"}`,
                                  borderRadius: "999px",
                                  padding: "0.12rem 0.45rem",
                                  fontSize: "0.7rem",
                                  cursor: "pointer",
                                  color: editDosage === d ? "#15803d" : "#334155",
                                }}
                              >
                                {d}
                              </button>
                            ))}
                          </div>
                        </div>

                        {/* Time to Consume / Frequency Field */}
                        <div style={{ marginBottom: "0.65rem" }}>
                          <label style={{ display: "block", fontSize: "0.76rem", fontWeight: 600, color: "#374151", marginBottom: "0.2rem" }}>
                            Time to Consume / Frequency:
                          </label>
                          <input
                            type="text"
                            value={editFrequency}
                            onChange={(e) => setEditFrequency(e.target.value)}
                            placeholder="e.g. Once daily in morning, At bedtime"
                            style={{ width: "100%", padding: "0.35rem 0.55rem", fontSize: "0.85rem", borderRadius: "4px", border: "1px solid #cbd5e1" }}
                          />
                          <div style={{ display: "flex", flexWrap: "wrap", gap: "0.25rem", marginTop: "0.3rem" }}>
                            {QUICK_FREQUENCIES.map((f) => (
                              <button
                                key={f}
                                type="button"
                                onClick={() => setEditFrequency(f)}
                                style={{
                                  background: editFrequency === f ? "#fef3c7" : "#ffffff",
                                  border: `1px solid ${editFrequency === f ? "#f59e0b" : "#cbd5e1"}`,
                                  borderRadius: "999px",
                                  padding: "0.12rem 0.45rem",
                                  fontSize: "0.7rem",
                                  cursor: "pointer",
                                  color: editFrequency === f ? "#92400e" : "#334155",
                                }}
                              >
                                {f}
                              </button>
                            ))}
                          </div>
                        </div>

                        {/* Instructions Field */}
                        <div style={{ marginBottom: "0.65rem" }}>
                          <label style={{ display: "block", fontSize: "0.76rem", fontWeight: 600, color: "#374151", marginBottom: "0.2rem" }}>
                            Instructions / Special Notes:
                          </label>
                          <textarea
                            rows={2}
                            value={editInstructions}
                            onChange={(e) => setEditInstructions(e.target.value)}
                            placeholder="e.g. Take with food. Do not skip doses."
                            style={{ width: "100%", padding: "0.35rem 0.55rem", fontSize: "0.85rem", borderRadius: "4px", border: "1px solid #cbd5e1" }}
                          />
                        </div>

                        {/* Save / Cancel buttons */}
                        <div style={{ display: "flex", justifyContent: "flex-end", gap: "0.5rem" }}>
                          <button
                            type="button"
                            className="btn btn-secondary btn-sm"
                            onClick={cancelEditingPrescription}
                            disabled={updatingPrescription}
                          >
                            ✕ Cancel
                          </button>
                          <button
                            type="button"
                            className="btn btn-primary btn-sm"
                            onClick={() => handleSavePrescription(p.id)}
                            disabled={updatingPrescription}
                            style={{ background: "#16a34a", borderColor: "#16a34a" }}
                          >
                            {updatingPrescription ? "Saving..." : "💾 Save Changes"}
                          </button>
                        </div>
                      </div>
                    ) : (
                      <>
                        <div style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap", marginBottom: "0.75rem" }}>
                          <span
                            className="pill pill-ok"
                            onClick={() => startEditingPrescription(p)}
                            style={{ cursor: "pointer" }}
                            title="Click to edit dosage"
                          >
                            Dosage: {p.dosage} ✏️
                          </span>
                          <span
                            className="pill"
                            onClick={() => startEditingPrescription(p)}
                            style={{ background: "#fef3c7", color: "#92400e", cursor: "pointer" }}
                            title="Click to edit time to consume"
                          >
                            🕒 {p.frequency} ✏️
                          </span>
                        </div>

                        <div style={{ fontSize: "0.85rem", color: "var(--text)", marginBottom: "0.75rem", lineHeight: "1.4" }}>
                          <strong>Instructions:</strong> {p.instructions || "Take as clinically directed."}
                        </div>

                        <div style={{ fontSize: "0.78rem", color: "var(--muted)" }}>
                          Prescribed by: <strong>{p.prescribed_by || "Clinical Staff"}</strong>
                        </div>
                      </>
                    )}
                  </div>

                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginTop: "1rem", paddingTop: "0.75rem", borderTop: "1px solid var(--border)", gap: "0.5rem", flexWrap: "wrap" }}>
                    <button
                      className="btn btn-secondary btn-sm"
                      onClick={() => navigate(`/messages?patient=${p.username}`)}
                      title={`Open direct 1-on-1 chat with ${p.patient_name || p.username}`}
                    >
                      💬 Chat with Patient
                    </button>
                    <div style={{ display: "flex", gap: "0.4rem" }}>
                      {editingId !== p.id && (
                        <button
                          className="btn btn-secondary btn-sm"
                          onClick={() => startEditingPrescription(p)}
                          title="Edit dosage, frequency, or instructions"
                        >
                          ✏️ Edit
                        </button>
                      )}
                      <button
                        className="btn btn-danger btn-sm"
                        onClick={() => handleDeletePrescription(p.id)}
                        title="Discontinue this medication"
                      >
                        🗑️ Discontinue
                      </button>
                    </div>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {/* ─────────────────────────────────────────────────────────────
          TAB 2: AI EXTRACTED FROM SESSION & LAB REPORTS
         ───────────────────────────────────────────────────────────── */}
      {viewTab === "extracted" && (
        <div>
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
              <button className="btn btn-danger btn-sm" onClick={clearAllExtracted} style={{ marginLeft: "auto" }}>
                Clear all extracted
              </button>
            )}
          </div>

          {medications.length === 0 ? (
            <div className="card" style={{ textAlign: "center", padding: "2.5rem" }}>
              <div style={{ fontSize: "2.5rem", marginBottom: "0.75rem" }}>💊</div>
              <h4>No AI-extracted medications yet</h4>
              <p style={{ marginTop: "0.4rem" }}>
                Load a session audio/transcript or lab report, then click <strong>Extract</strong> to detect medication mentions.
              </p>
            </div>
          ) : (
            <>
              {/* Category legend */}
              {topCategories.length > 0 && (
                <div style={{ display: "flex", flexWrap: "wrap", gap: "0.5rem", marginBottom: "1rem" }}>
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
                  {filteredExtracted.length} of {medications.length}
                </span>
              </div>

              {/* Medication cards */}
              {filteredExtracted.length === 0 ? (
                <div className="alert alert-info">No medications match your filters.</div>
              ) : (
                <div className="stack">
                  {filteredExtracted.map((med, idx) => {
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
                        <div
                          style={{
                            display: "flex",
                            alignItems: "center",
                            justifyContent: "space-between",
                            padding: "0.85rem 1.25rem",
                            flexWrap: "wrap",
                            gap: "0.5rem",
                          }}
                        >
                          <div style={{ display: "flex", alignItems: "center", gap: "0.6rem" }}>
                            <CategoryDot category={med.category} />
                            <div>
                              <strong style={{ fontSize: "0.98rem" }}>{med.name}</strong>
                              {med.dosage && (
                                <span style={{ marginLeft: "0.5rem", color: "#374151", fontSize: "0.88rem" }}>
                                  {med.dosage}
                                </span>
                              )}
                              {med.frequency && (
                                <span className="muted" style={{ marginLeft: "0.4rem", fontSize: "0.82rem" }}>
                                  ({med.frequency})
                                </span>
                              )}
                            </div>
                          </div>
                          <div style={{ display: "flex", alignItems: "center", gap: "0.6rem" }}>
                            <button
                              type="button"
                              className="btn btn-primary btn-sm"
                              onClick={(e) => {
                                e.stopPropagation();
                                openAssignModalForExtracted(med);
                              }}
                              title="Assign this extracted medication as an official prescription for a patient"
                              style={{ fontSize: "0.78rem", padding: "0.22rem 0.6rem", display: "inline-flex", alignItems: "center", gap: "0.3rem" }}
                            >
                              ➕ Prescribe to Patient
                            </button>
                            <StatusBadge status={med.status} />
                            <span style={{ fontSize: "0.75rem", color: "var(--muted)" }}>
                              {isExpanded ? "▲" : "▼"}
                            </span>
                          </div>
                        </div>

                        {isExpanded && (
                          <div
                            style={{
                              borderTop: "1px solid var(--border)",
                              padding: "0.85rem 1.25rem",
                              background: "#f9fafb",
                              fontSize: "0.87rem",
                              display: "grid",
                              gridTemplateColumns: "repeat(auto-fit, minmax(200px, 1fr))",
                              gap: "0.6rem",
                            }}
                          >
                            <div><strong>Category:</strong> {med.category}</div>
                            <div><strong>Route:</strong> {med.route ?? "Not specified"}</div>
                            <div><strong>Source:</strong> {med.source === "transcript" ? "Session Transcript" : "Lab Report"}</div>
                            {med.context && (
                              <div style={{ gridColumn: "1 / -1" }}>
                                <strong>Excerpt:</strong> <em>"{med.context}"</em>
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
        </div>
      )}
    </>
  );
}
