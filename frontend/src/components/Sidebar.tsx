import Avatar from "./Avatar";
import { useState } from "react";
import { NavLink, useNavigate } from "react-router-dom";
import { useAuth } from "../auth";
import { useSession } from "../session";
import { api } from "../api";

const THERAPIST_NAV = [
  { to: "/", label: "Dashboard", icon: "▣", end: true },
  { to: "/messages", label: "Patient Messages", icon: "💬", end: false },
  { to: "/live-chat", label: "Live Voice Chat", icon: "🎙️", end: false },
  { to: "/transcript", label: "Transcript", icon: "✎", end: false },
  { to: "/summary", label: "Summary", icon: "❑", end: false },
  { to: "/lab-report", label: "Lab Report", icon: "⊞", end: false },
  { to: "/qna", label: "QnA", icon: "❓", end: false },
  { to: "/appointments", label: "Appointments", icon: "📅", end: false },
  { to: "/medications", label: "Prescriptions & Meds", icon: "💊", end: false },
  { to: "/billing", label: "Billing & Receipts", icon: "🧾", end: false },
  { to: "/profile", label: "My Profile", icon: "👤", end: false },
];

const PATIENT_NAV = [
  { to: "/patient", label: "My Care Home", icon: "🏠", end: true },
  { to: "/patient/messages", label: "Chat with Doctor", icon: "💬", end: false },
  { to: "/patient/appointments", label: "My Appointments", icon: "📅", end: false },
  { to: "/patient/checkin", label: "Health Check-in", icon: "📝", end: false },
  { to: "/patient/goals", label: "Care Plan & Goals", icon: "🎯", end: false },
  { to: "/patient/medications", label: "My Prescriptions", icon: "💊", end: false },
  { to: "/patient/billing", label: "Billing & Receipts", icon: "🧾", end: false },
  { to: "/patient/profile", label: "My Profile", icon: "👤", end: false },
];

const ACCEPT = ".mp3,.wav,.m4a,.txt";

export default function Sidebar() {
  const { username, name, role, photo, logout } = useAuth();
  const { file, setFile, setTranscript, setTranscriptId, setSummary, setCombinedNote } = useSession();
  const navigate = useNavigate();
  const [transcribing, setTranscribing] = useState(false);
  const [transcribeMsg, setTranscribeMsg] = useState("");

  const isPatient = role === "patient";
  const navItems = isPatient ? PATIENT_NAV : THERAPIST_NAV;

  const handleQuickTranscribe = async () => {
    if (!file) return;
    setTranscribing(true);
    setTranscribeMsg("Transcribing audio...");
    try {
      let text = "";
      let tId: string | null = null;
      if (file.name.toLowerCase().endsWith(".txt")) {
        text = await file.text();
        const ing = await api.ingestText(text);
        tId = ing.transcript_id;
      } else {
        const res = await api.transcribe(file);
        text = res.transcript;
        tId = res.transcript_id;
      }
      setTranscript(text);
      if (tId) setTranscriptId(tId);

      setTranscribeMsg("Generating summary...");
      try {
        const sumRes = await api.summary(text);
        setSummary(sumRes.summary);
        const noteRes = await api.combinedNote(text);
        setCombinedNote(noteRes.combined_note);
      } catch {
        /* non-fatal */
      }

      setTranscribeMsg("");
      navigate("/summary");
    } catch (err) {
      alert((err instanceof Error ? err.message : "Failed to transcribe") + ". Is the backend running?");
    } finally {
      setTranscribing(false);
      setTranscribeMsg("");
    }
  };

  return (
    <aside className="sidebar">
      <div className="logo">
        <img src="/logo.svg" alt="TechOneSky" />
      </div>

      <div className="user-block">
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "0.2rem" }}>
          <span className="muted" style={{ fontSize: "0.75rem" }}>Signed in as</span>
          <span className={`role-badge ${isPatient ? "role-badge-patient" : "role-badge-therapist"}`}>
            {isPatient ? "🌱 Patient" : "🩺 Clinician"}
          </span>
        </div>
        <div style={{ display: "flex", alignItems: "center", gap: "0.6rem" }}>
          <Avatar name={name || username} photo={photo} size={36} />
          <div className="name">{name || username || "user"}</div>
        </div>
      </div>

      <div className="sidebar-section-title">Navigation</div>
      <nav className="nav">
        {navItems.map((item) => (
          <NavLink
            key={item.to}
            to={item.to}
            end={item.end}
            className={({ isActive }) => "nav-item" + (isActive ? " active" : "")}
          >
            <span className="nav-icon" aria-hidden="true">
              {item.icon}
            </span>
            {item.label}
          </NavLink>
        ))}
      </nav>

      {!isPatient && (
        <>
          <div className="sidebar-divider" />
          <div className="sidebar-section-title">Session file</div>
          <label className="upload-zone" style={{ cursor: "pointer" }}>
            <input
              type="file"
              accept={ACCEPT}
              style={{ display: "none" }}
              onChange={(e) => setFile(e.target.files?.[0] ?? null)}
            />
            <span className="muted" style={{ fontSize: "0.9rem" }}>
              {file ? "Replace file" : "Upload audio or .txt"}
            </span>
          </label>
          {file && (
            <div style={{ display: "flex", flexDirection: "column", gap: "0.4rem", marginTop: "0.5rem" }}>
              <div className="file-chip">
                <span style={{ overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                  {file.name}{" "}
                  <span className="muted" style={{ fontSize: "0.78rem" }}>
                    ({(file.size / (1024 * 1024)).toFixed(1)} MB)
                  </span>
                </span>
                <button className="icon-btn" onClick={() => setFile(null)} aria-label="Remove file" title="Remove file">
                  ✕
                </button>
              </div>

              <button
                className="btn btn-primary btn-block"
                style={{
                  fontSize: "0.82rem",
                  padding: "0.45rem",
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "center",
                  gap: "0.35rem",
                  background: "linear-gradient(135deg, #0284c7 0%, #0d9488 100%)",
                }}
                onClick={handleQuickTranscribe}
                disabled={transcribing}
                title="Transcribe with Faster-Whisper and generate Clinical Note & Summary"
              >
                {transcribing ? (
                  <>
                    <span className="spinner" style={{ width: "14px", height: "14px" }} />
                    <span>{transcribeMsg || "Processing..."}</span>
                  </>
                ) : (
                  <>
                    <span>⚡ Transcribe & Summarize</span>
                  </>
                )}
              </button>
            </div>
          )}
        </>
      )}

      <div className="sidebar-spacer" />
      <div className="sidebar-divider" />
      <button className="btn btn-secondary btn-block" onClick={logout}>
        ⎋ Sign out
      </button>
    </aside>
  );
}
