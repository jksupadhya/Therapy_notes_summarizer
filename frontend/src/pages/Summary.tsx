import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { api, type PatientSummary, type PatientNote } from "../api";
import { useSession } from "../session";
import Header from "../components/Header";

type Panel = "clinical_note" | "summary" | "entities";

function download(name: string, text: string) {
  const blob = new Blob([text], { type: "text/plain" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  a.click();
  URL.revokeObjectURL(url);
}

function parseEntities(text: string): [string, string][] {
  const rows: [string, string][] = [];
  for (const raw of text.split("\n")) {
    const line = raw.trim();
    if (!line) continue;
    if (line.includes(":")) {
      const i = line.indexOf(":");
      rows.push([line.slice(0, i).trim(), line.slice(i + 1).trim()]);
    } else if (line.includes(" - ")) {
      const [k, ...v] = line.split(" - ");
      rows.push([k.trim(), v.join(" - ").trim()]);
    } else {
      rows.push(["Note", line]);
    }
  }
  return rows;
}

const PANELS: { key: Panel; label: string }[] = [
  { key: "clinical_note", label: "📋 Combined Clinical Note (SOAP & BIRP)" },
  { key: "summary", label: "📝 Executive Summary" },
  { key: "entities", label: "🔍 Key Clinical Entities" },
];

const COMBINED_SECTIONS = [
  "1. Subjective & Patient Behavior",
  "2. Objective Observations & Clinical Presentation",
  "3. Therapeutic Interventions",
  "4. Clinical Assessment & Patient Response",
  "5. Treatment Plan & Action Items",
];

function sectionNamesFor(panel: Panel): string[] {
  if (panel === "clinical_note") return COMBINED_SECTIONS;
  return [];
}

function parseSections(text: string, names: string[]): Record<string, string> {
  const result: Record<string, string> = Object.fromEntries(names.map((n) => [n, ""]));
  if (!text) return result;

  let current = names[0];
  const lines = text.split("\n");

  for (let idx = 0; idx < lines.length; idx++) {
    const line = lines[idx];
    const cleanLine = line.trim();

    // Check for section headers like '### 1. SUBJECTIVE & PATIENT BEHAVIOR'
    if (cleanLine.startsWith("###") || (cleanLine.startsWith("==") && idx < 5)) {
      const headerText = cleanLine.replace(/^#+\s*/, "").trim().toLowerCase();
      const matched = names.find((n) => {
        const numPrefix = n.split(".")[0].trim() + ".";
        const keyword = n.split(".")[1]?.trim().split("&")[0].trim().toLowerCase() || "";
        return headerText.startsWith(numPrefix) || (keyword && headerText.includes(keyword));
      });
      if (matched) {
        current = matched;
        continue;
      }
    }

    if (current && cleanLine && !cleanLine.startsWith("==")) {
      result[current] += (result[current] ? "\n" : "") + cleanLine;
    }
  }

  for (const n of names) result[n] = result[n].trim();
  return result;
}

function serializeSections(sections: Record<string, string>, names: string[]): string {
  return (
    "============================================================\n" +
    "CLINICAL SESSION NOTE (SOAP & BIRP INTEGRATION)\n" +
    "============================================================\n\n" +
    names
      .map((n) => `### ${n.toUpperCase()}\n${sections[n] || "(Not documented)"}`)
      .join("\n\n")
  );
}

export default function Summary() {
  const session = useSession();
  const [searchParams] = useSearchParams();

  // Mode: "editor" for active generation | "archive" for saved patient notes
  const [viewMode, setViewMode] = useState<"editor" | "archive">(
    searchParams.get("view") === "archive" ? "archive" : "editor"
  );

  const [panel, setPanel] = useState<Panel>("clinical_note");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [saveMsg, setSaveMsg] = useState<{ type: "success" | "error"; text: string } | null>(null);

  // Patient assignment state
  const [patients, setPatients] = useState<PatientSummary[]>([]);
  const [selectedPatientUser, setSelectedPatientUser] = useState<string>(
    searchParams.get("patient") || session.selectedPatient?.username || ""
  );
  const [noteTitle, setNoteTitle] = useState<string>("");
  const [savingNote, setSavingNote] = useState<boolean>(false);

  // Patient notes archive state
  const [patientNotes, setPatientNotes] = useState<PatientNote[]>([]);
  const [loadingNotes, setLoadingNotes] = useState<boolean>(false);
  const [archiveFilterUser, setArchiveFilterUser] = useState<string>(
    searchParams.get("patient") || ""
  );
  const [archiveSearch, setArchiveSearch] = useState<string>("");

  // Section editor state (SOAP + BIRP Combined)
  const [sections, setSections] = useState<Record<string, string>>({});
  const [suggestions, setSuggestions] = useState<Record<string, string>>({});
  const [suggestingFor, setSuggestingFor] = useState<string | null>(null);

  const { transcript } = session;

  const valueByPanel: Record<Panel, string> = {
    clinical_note: session.combinedNote,
    summary: session.summary,
    entities: session.entities,
  };

  const setByPanel: Record<Panel, (s: string) => void> = {
    clinical_note: session.setCombinedNote,
    summary: session.setSummary,
    entities: session.setEntities,
  };

  const current = valueByPanel[panel];
  const label = PANELS.find((p) => p.key === panel)!.label;
  const names = sectionNamesFor(panel);
  const isSectionPanel = names.length > 0;

  // Load patients list on mount
  useEffect(() => {
    async function loadPatients() {
      try {
        const res = await api.getAdminPatients();
        setPatients(res.patients || []);
        if (!selectedPatientUser && res.patients && res.patients.length > 0) {
          const first = res.patients[0];
          setSelectedPatientUser(first.username);
          session.setSelectedPatient({ username: first.username, name: first.name });
        }
      } catch (e) {
        console.error("Failed to load patients", e);
      }
    }
    loadPatients();
  }, []);

  // Sync selected patient with session and default title
  useEffect(() => {
    if (selectedPatientUser && patients.length > 0) {
      const p = patients.find((item) => item.username === selectedPatientUser);
      if (p) {
        session.setSelectedPatient({ username: p.username, name: p.name });
        if (!noteTitle) {
          const today = new Date().toLocaleDateString(undefined, {
            month: "short",
            day: "numeric",
            year: "numeric",
          });
          setNoteTitle(`${p.name} - ${today} Combined Clinical Note`);
        }
      }
    }
  }, [selectedPatientUser, patients]);

  // Load patient notes archive
  async function loadArchiveNotes(usernameFilter?: string) {
    try {
      setLoadingNotes(true);
      const res = await api.getPatientNotes(usernameFilter || undefined);
      setPatientNotes(res.notes || []);
    } catch (e) {
      console.error("Failed to load patient notes archive", e);
    } finally {
      setLoadingNotes(false);
    }
  }

  useEffect(() => {
    if (viewMode === "archive") {
      loadArchiveNotes(archiveFilterUser);
    }
  }, [viewMode, archiveFilterUser]);

  // Re-parse sections when content or panel changes
  useEffect(() => {
    if (isSectionPanel && current) {
      setSections(parseSections(current, names));
      setSuggestions({});
    }
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [current, panel]);

  function updateSection(name: string, value: string) {
    const updated = { ...sections, [name]: value };
    setSections(updated);
    setByPanel[panel](serializeSections(updated, names));
  }

  async function suggestSection(sectionName: string) {
    if (!transcript) return;
    setSuggestingFor(sectionName);
    try {
      const rawHeading = sectionName.replace(/^[\d\.\s]+/, "").split("&")[0].trim().toLowerCase();
      const noteType = rawHeading.includes("intervention") || rawHeading.includes("behavior") ? "birp" : "soap";
      const cleanSection = rawHeading.includes("behavior") ? "Behavior" :
                           rawHeading.includes("intervention") ? "Intervention" :
                           rawHeading.includes("objective") ? "Objective" :
                           rawHeading.includes("assessment") ? "Assessment" :
                           rawHeading.includes("plan") ? "Plan" : "Subjective";

      const res = await api.noteAssist({
        note_type: noteType,
        section: cleanSection,
        current_text: sections[sectionName] || "",
        transcript,
      });
      setSuggestions((prev) => ({ ...prev, [sectionName]: res.suggestion }));
    } catch {
      setSuggestions((prev) => ({ ...prev, [sectionName]: "Suggestion unavailable." }));
    } finally {
      setSuggestingFor(null);
    }
  }

  function acceptSuggestion(sectionName: string) {
    const s = suggestions[sectionName];
    if (!s) return;
    const existing = sections[sectionName] || "";
    updateSection(sectionName, existing ? existing + "\n" + s : s);
    dismissSuggestion(sectionName);
  }

  function dismissSuggestion(sectionName: string) {
    setSuggestions((prev) => {
      const next = { ...prev };
      delete next[sectionName];
      return next;
    });
  }

  async function generate() {
    let activeTranscript = transcript;
    if (!activeTranscript) {
      if (session.file) {
        setBusy(true);
        setError("");
        try {
          let text = "";
          let tId: string | null = null;
          if (session.file.name.toLowerCase().endsWith(".txt")) {
            text = await session.file.text();
            const ing = await api.ingestText(text);
            tId = ing.transcript_id;
          } else {
            const res = await api.transcribe(session.file);
            text = res.transcript;
            tId = res.transcript_id;
          }
          session.setTranscript(text);
          if (tId) session.setTranscriptId(tId);
          activeTranscript = text;
        } catch (e) {
          setError((e instanceof Error ? e.message : "Transcription failed") + ". Is backend running?");
          setBusy(false);
          return;
        }
      } else {
        setError("No transcript available. Upload an audio or text file from the sidebar first.");
        return;
      }
    }

    setBusy(true);
    setError("");
    try {
      let out = "";
      if (panel === "clinical_note") {
        const res = await api.combinedNote(activeTranscript);
        out = res.combined_note;
      } else if (panel === "summary") {
        out = (await api.summary(activeTranscript)).summary;
      } else if (panel === "entities") {
        out = (await api.entities(activeTranscript)).entities;
      }
      setByPanel[panel](out);
    } catch (err) {
      setError((err instanceof Error ? err.message : "Failed to generate note") + ". Is backend running?");
    } finally {
      setBusy(false);
    }
  }

  // Save current note to the selected patient's record
  async function handleSaveNoteToPatient() {
    if (!selectedPatientUser) {
      setSaveMsg({ type: "error", text: "Please select a patient to assign this note to." });
      return;
    }
    const patientObj = patients.find((p) => p.username === selectedPatientUser);
    const pName = patientObj ? patientObj.name : selectedPatientUser;

    setSavingNote(true);
    setSaveMsg(null);
    try {
      await api.savePatientNote({
        patient_username: selectedPatientUser,
        patient_name: pName,
        title: noteTitle.trim() || `${pName} - Combined Clinical Session Note`,
        note_type: "combined",
        combined_note: session.combinedNote || (panel === "clinical_note" ? current : ""),
        summary: session.summary || (panel === "summary" ? current : ""),
        transcript: session.transcript || "",
      });

      setSaveMsg({
        type: "success",
        text: `✓ Combined Clinical Note saved successfully to ${pName}'s record!`,
      });
      loadArchiveNotes(selectedPatientUser);
    } catch (e) {
      setSaveMsg({
        type: "error",
        text: "Failed to save note: " + (e instanceof Error ? e.message : "Network error"),
      });
    } finally {
      setSavingNote(false);
    }
  }

  // Load a saved note from archive back into the session editor
  function handleLoadSavedNote(note: PatientNote) {
    const noteBody = note.combined_note || note.soap || note.birp || note.summary || "";
    session.setCombinedNote(noteBody);
    if (note.transcript) session.setTranscript(note.transcript);
    if (note.summary) session.setSummary(note.summary);

    if (note.patient_username) {
      setSelectedPatientUser(note.patient_username);
      session.setSelectedPatient({ username: note.patient_username, name: note.patient_name });
    }
    if (note.title) setNoteTitle(note.title);

    setPanel("clinical_note");
    setViewMode("editor");
    setSaveMsg({ type: "success", text: `Loaded note: "${note.title}" for ${note.patient_name}.` });
  }

  // Delete note from patient record
  async function handleDeleteSavedNote(noteId: string, title: string) {
    if (!window.confirm(`Are you sure you want to delete note "${title}"?`)) return;
    try {
      await api.deletePatientNote(noteId);
      setPatientNotes((prev) => prev.filter((n) => n.id !== noteId && n.note_id !== noteId));
    } catch (e) {
      alert("Failed to delete note: " + (e instanceof Error ? e.message : "Error"));
    }
  }

  // Filtered archive notes
  const filteredArchiveNotes = patientNotes.filter((n) => {
    if (archiveFilterUser && n.patient_username !== archiveFilterUser) return false;
    if (archiveSearch.trim()) {
      const q = archiveSearch.toLowerCase();
      const matchTitle = n.title?.toLowerCase().includes(q);
      const matchName = n.patient_name?.toLowerCase().includes(q);
      const matchContent =
        n.combined_note?.toLowerCase().includes(q) ||
        n.soap?.toLowerCase().includes(q) ||
        n.birp?.toLowerCase().includes(q) ||
        n.summary?.toLowerCase().includes(q);
      return matchTitle || matchName || matchContent;
    }
    return true;
  });

  const selectedPatientObj = patients.find((p) => p.username === selectedPatientUser);

  return (
    <>
      <Header
        title="Combined Clinical Notes"
        subtitle="Unified SOAP & BIRP clinical documentation organized for individual patients."
      />

      {/* TOP VIEW SWITCHER: Editor vs Archive */}
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "1.25rem", flexWrap: "wrap", gap: "0.75rem" }}>
        <div className="segmented">
          <button
            className={viewMode === "editor" ? "active" : ""}
            onClick={() => setViewMode("editor")}
          >
            ✍️ Combined Note Generator & Editor
          </button>
          <button
            className={viewMode === "archive" ? "active" : ""}
            onClick={() => setViewMode("archive")}
          >
            📂 Patient Notes Archive ({patientNotes.length})
          </button>
        </div>

        {/* Selected Patient Quick Badge */}
        {selectedPatientObj && (
          <div style={{ display: "flex", alignItems: "center", gap: "0.5rem", background: "var(--surface)", border: "1px solid var(--border)", padding: "0.4rem 0.8rem", borderRadius: "10px" }}>
            <span style={{ fontSize: "1.1rem" }}>👤</span>
            <div>
              <div style={{ fontSize: "0.85rem", fontWeight: 700, color: "var(--primary-dark)" }}>
                {selectedPatientObj.name}
              </div>
              <div className="muted" style={{ fontSize: "0.75rem" }}>
                @{selectedPatientObj.username}
              </div>
            </div>
          </div>
        )}
      </div>

      {saveMsg && (
        <div className={`alert ${saveMsg.type === "success" ? "alert-info" : "alert-error"}`} style={{ marginBottom: "1rem" }}>
          {saveMsg.text}
        </div>
      )}

      {/* =========================================================================
          VIEW 1: COMBINED NOTE GENERATOR & PATIENT ASSIGNMENT
          ========================================================================= */}
      {viewMode === "editor" && (
        <>
          {/* Patient Assignment Card */}
          <div
            className="card"
            style={{
              marginBottom: "1.25rem",
              background: "linear-gradient(to right, #f8fafc, #f0fdfa)",
              border: "1px solid #ccfbf1",
              borderLeft: "4px solid var(--accent)",
            }}
          >
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "0.75rem", marginBottom: "0.75rem" }}>
              <div>
                <span className="eyebrow" style={{ color: "var(--accent)" }}>Patient Record Assignment</span>
                <h4 style={{ margin: 0 }}>Assign Combined Clinical Note to Patient</h4>
              </div>
              <button
                className="btn btn-primary btn-sm"
                onClick={handleSaveNoteToPatient}
                disabled={savingNote || (!current && !session.transcript)}
                style={{
                  background: "linear-gradient(135deg, #059669 0%, #0d9488 100%)",
                  borderColor: "transparent",
                  fontWeight: 700,
                  boxShadow: "var(--shadow)",
                }}
              >
                {savingNote ? <span className="spinner" /> : "💾 Save Combined Note to Patient Record"}
              </button>
            </div>

            <div style={{ display: "grid", gridTemplateColumns: "1.2fr 2fr", gap: "1rem" }}>
              <div className="field" style={{ margin: 0 }}>
                <label style={{ fontSize: "0.85rem", color: "var(--muted)" }}>Select Patient:</label>
                <select
                  value={selectedPatientUser}
                  onChange={(e) => {
                    setSelectedPatientUser(e.target.value);
                    const found = patients.find((p) => p.username === e.target.value);
                    if (found) {
                      session.setSelectedPatient({ username: found.username, name: found.name });
                      const today = new Date().toLocaleDateString(undefined, { month: "short", day: "numeric", year: "numeric" });
                      setNoteTitle(`${found.name} - ${today} Combined Clinical Note`);
                    }
                  }}
                  style={{ fontWeight: 600 }}
                >
                  <option value="">-- Choose Patient --</option>
                  {patients.map((p) => (
                    <option key={p.username} value={p.username}>
                      {p.name} (@{p.username})
                    </option>
                  ))}
                </select>
              </div>

              <div className="field" style={{ margin: 0 }}>
                <label style={{ fontSize: "0.85rem", color: "var(--muted)" }}>Note Title / Session Focus:</label>
                <input
                  type="text"
                  placeholder="e.g., Weekly Consultation - Anxiety, Coping & Sleep"
                  value={noteTitle}
                  onChange={(e) => setNoteTitle(e.target.value)}
                />
              </div>
            </div>
          </div>

          {!transcript && session.file && (
            <div
              className="alert alert-info"
              style={{
                display: "flex",
                justifyContent: "space-between",
                alignItems: "center",
                flexWrap: "wrap",
                gap: "0.75rem",
                marginBottom: "1rem",
                padding: "0.85rem 1.25rem",
                borderRadius: "var(--radius, 8px)",
              }}
            >
              <div>
                <strong>Audio File Ready:</strong> <span style={{ fontFamily: "monospace" }}>{session.file.name}</span>
                <div className="muted" style={{ fontSize: "0.82rem" }}>
                  Click below to transcribe with Faster-Whisper and generate the Combined Clinical Note.
                </div>
              </div>
              <button
                className="btn btn-primary"
                onClick={generate}
                disabled={busy}
                style={{
                  background: "linear-gradient(135deg, #0284c7 0%, #0d9488 100%)",
                  color: "#fff",
                  fontWeight: 600,
                }}
              >
                {busy ? <span className="spinner" /> : "⚡ Transcribe & Generate Combined Note"}
              </button>
            </div>
          )}

          <div className="segmented" style={{ marginBottom: "1rem" }} role="tablist">
            {PANELS.map((p) => (
              <button
                key={p.key}
                className={panel === p.key ? "active" : ""}
                onClick={() => { setPanel(p.key); setError(""); }}
              >
                {p.label}
              </button>
            ))}
          </div>

          {!transcript && <div className="alert alert-warn">Upload a session audio/document or select a patient to generate notes.</div>}
          {error && <div className="alert alert-error">{error}</div>}

          <div className="row" style={{ marginBottom: "1rem" }}>
            <button className="btn btn-primary" onClick={generate} disabled={busy || !transcript}>
              {busy ? <span className="spinner" /> : `⚡ Generate ${label}`}
            </button>
            {current && (
              <button
                className="btn btn-accent"
                onClick={() => {
                  const pName = selectedPatientObj ? selectedPatientObj.name.replace(/\s+/g, "_") : "Patient";
                  download(`${pName}_Combined_Clinical_Note.txt`, current);
                }}
              >
                ⤓ Download Note (.txt)
              </button>
            )}
            <button
              className="btn btn-secondary"
              onClick={() => {
                setArchiveFilterUser(selectedPatientUser);
                setViewMode("archive");
              }}
            >
              📂 View Saved Notes for {selectedPatientObj ? selectedPatientObj.name : "Patient"}
            </button>
          </div>

          {current ? (
            panel === "entities" ? (
              <div className="card" style={{ padding: 0, overflow: "hidden" }}>
                <table className="kv-table">
                  <tbody>
                    {parseEntities(current).map(([k, v], i) => (
                      <tr key={i}>
                        <td className="key">{k}</td>
                        <td>{v}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : isSectionPanel ? (
              <div className="stack">
                <div style={{ background: "#f0fdfa", border: "1px solid #99f6e4", borderRadius: "10px", padding: "0.75rem 1rem", fontSize: "0.88rem", color: "#0f766e", display: "flex", alignItems: "center", gap: "0.5rem" }}>
                  <span style={{ fontSize: "1.1rem" }}>💡</span>
                  <span><strong>Integrated Clinical Note:</strong> This note seamlessly synthesizes all <strong>SOAP</strong> and <strong>BIRP</strong> components (Subjective, Objective, Assessment, Plan, Behavior, Intervention, Response) into 5 cohesive clinical sections.</span>
                </div>

                {names.map((sectionName) => (
                  <div key={sectionName} className="section-editor card">
                    <div className="section-editor-header">
                      <span className="section-editor-title">{sectionName}</span>
                      <button
                        className="btn btn-secondary btn-sm"
                        onClick={() => suggestSection(sectionName)}
                        disabled={!transcript || suggestingFor === sectionName}
                        title="Get AI suggestion to continue this section"
                      >
                        {suggestingFor === sectionName ? (
                          <span className="spinner-dark" />
                        ) : (
                          "✦ Suggest"
                        )}
                      </button>
                    </div>
                    <textarea
                      className="section-textarea"
                      value={sections[sectionName] || ""}
                      onChange={(e) => updateSection(sectionName, e.target.value)}
                      rows={4}
                      placeholder={`${sectionName} details…`}
                    />
                    {suggestions[sectionName] && (
                      <div className="suggestion-box">
                        <div className="suggestion-label">✦ AI suggestion</div>
                        <div className="suggestion-text">{suggestions[sectionName]}</div>
                        <div className="suggestion-actions">
                          <button
                            className="btn btn-accent btn-sm"
                            onClick={() => acceptSuggestion(sectionName)}
                          >
                            ↵ Insert
                          </button>
                          <button
                            className="btn btn-secondary btn-sm"
                            onClick={() => dismissSuggestion(sectionName)}
                          >
                            Dismiss
                          </button>
                        </div>
                      </div>
                    )}
                  </div>
                ))}
              </div>
            ) : (
              <div className="transcript-view">{current}</div>
            )
          ) : (
            transcript && (
              <div className="alert alert-info">
                Click <strong>⚡ Generate {label}</strong> to synthesize dialogue into the unified 5-section SOAP & BIRP note for {selectedPatientObj ? selectedPatientObj.name : "this patient"}.
              </div>
            )
          )}
        </>
      )}

      {/* =========================================================================
          VIEW 2: SEPARATE PATIENT NOTES ARCHIVE
          ========================================================================= */}
      {viewMode === "archive" && (
        <div className="stack">
          {/* Filter & Search Bar */}
          <div className="card" style={{ display: "flex", gap: "1rem", flexWrap: "wrap", alignItems: "center", justifyContent: "space-between" }}>
            <div style={{ display: "flex", gap: "1rem", flexWrap: "wrap", alignItems: "center", flex: 1 }}>
              <div style={{ minWidth: "220px" }}>
                <label style={{ fontSize: "0.85rem", fontWeight: 700, color: "var(--muted)", display: "block", marginBottom: "0.25rem" }}>
                  Filter by Patient:
                </label>
                <select
                  value={archiveFilterUser}
                  onChange={(e) => setArchiveFilterUser(e.target.value)}
                  style={{ width: "100%" }}
                >
                  <option value="">-- All Patients ({patientNotes.length} notes) --</option>
                  {patients.map((p) => (
                    <option key={p.username} value={p.username}>
                      {p.name} (@{p.username})
                    </option>
                  ))}
                </select>
              </div>

              <div style={{ flex: 1, minWidth: "220px" }}>
                <label style={{ fontSize: "0.85rem", fontWeight: 700, color: "var(--muted)", display: "block", marginBottom: "0.25rem" }}>
                  Search Clinical Notes:
                </label>
                <input
                  type="text"
                  placeholder="Search by keywords, diagnosis, medication…"
                  value={archiveSearch}
                  onChange={(e) => setArchiveSearch(e.target.value)}
                />
              </div>
            </div>

            <button
              className="btn btn-primary"
              onClick={() => {
                if (archiveFilterUser) {
                  setSelectedPatientUser(archiveFilterUser);
                }
                setViewMode("editor");
              }}
              style={{ alignSelf: "flex-end" }}
            >
              + Create New Note
            </button>
          </div>

          {/* Notes List */}
          {loadingNotes ? (
            <div className="card" style={{ textAlign: "center", padding: "2rem" }}>
              <span className="spinner-dark" style={{ width: 24, height: 24 }} />
              <div className="muted" style={{ marginTop: "0.5rem" }}>Loading patient notes…</div>
            </div>
          ) : filteredArchiveNotes.length === 0 ? (
            <div className="card" style={{ textAlign: "center", padding: "2.5rem 1rem" }}>
              <div style={{ fontSize: "2rem", marginBottom: "0.5rem" }}>📁</div>
              <h4>No Combined Clinical Notes Found</h4>
              <p className="muted" style={{ maxWidth: 450, margin: "0 auto 1rem" }}>
                {archiveFilterUser
                  ? `No saved clinical notes for this patient yet.`
                  : "No clinical notes have been saved to patient records yet."}
              </p>
              <button
                className="btn btn-primary"
                onClick={() => setViewMode("editor")}
              >
                Generate First Combined Note
              </button>
            </div>
          ) : (
            <div className="stack">
              {filteredArchiveNotes.map((note) => {
                const noteContent = note.combined_note || note.soap || note.birp || note.summary || "";
                const dateStr = new Date(note.created_at).toLocaleDateString(undefined, {
                  month: "short",
                  day: "numeric",
                  year: "numeric",
                });
                const timeStr = new Date(note.created_at).toLocaleTimeString(undefined, {
                  hour: "2-digit",
                  minute: "2-digit",
                });

                return (
                  <div
                    key={note.id || note.note_id}
                    className="card"
                    style={{
                      borderLeft: "4px solid var(--accent)",
                    }}
                  >
                    <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", flexWrap: "wrap", gap: "0.75rem", marginBottom: "0.5rem" }}>
                      <div>
                        <div style={{ display: "flex", alignItems: "center", gap: "0.5rem", marginBottom: "0.25rem" }}>
                          <span
                            className="pill"
                            style={{
                              background: "#ecfdf5",
                              color: "#065f46",
                              fontWeight: 700,
                              fontSize: "0.75rem",
                            }}
                          >
                            COMBINED NOTE (SOAP & BIRP)
                          </span>
                          <span style={{ fontWeight: 800, fontSize: "1.1rem", color: "var(--text)" }}>
                            {note.title}
                          </span>
                        </div>

                        <div className="muted" style={{ fontSize: "0.85rem" }}>
                          Patient: <strong>{note.patient_name}</strong> (@{note.patient_username}) · Recorded: {dateStr} at {timeStr}
                        </div>
                      </div>

                      <div style={{ display: "flex", gap: "0.5rem" }}>
                        <button
                          className="btn btn-primary btn-sm"
                          onClick={() => handleLoadSavedNote(note)}
                          title="Load this combined note into the editor"
                        >
                          📂 Load & Edit
                        </button>
                        <button
                          className="btn btn-secondary btn-sm"
                          onClick={() => download(`${note.patient_name}_Combined_Note_${dateStr}.txt`, noteContent)}
                          title="Export note to text file"
                        >
                          ⤓ Export
                        </button>
                        <button
                          className="btn btn-danger btn-sm"
                          onClick={() => handleDeleteSavedNote(note.id || note.note_id, note.title)}
                          title="Delete note"
                        >
                          🗑
                        </button>
                      </div>
                    </div>

                    {/* Content Preview */}
                    <div
                      style={{
                        background: "#f8fafc",
                        border: "1px solid var(--border)",
                        borderRadius: "8px",
                        padding: "0.85rem 1rem",
                        fontSize: "0.9rem",
                        lineHeight: "1.55",
                        whiteSpace: "pre-wrap",
                        maxHeight: "180px",
                        overflowY: "auto",
                        color: "var(--text)",
                      }}
                    >
                      {noteContent || "(No note content stored)"}
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>
      )}
    </>
  );
}
