import { NavLink } from "react-router-dom";
import { useAuth } from "../auth";
import { useSession } from "../session";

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
];

const PATIENT_NAV = [
  { to: "/patient", label: "My Care Home", icon: "🏠", end: true },
  { to: "/patient/messages", label: "Chat with Doctor", icon: "💬", end: false },
  { to: "/patient/appointments", label: "My Appointments", icon: "📅", end: false },
  { to: "/patient/checkin", label: "Health Check-in", icon: "📝", end: false },
  { to: "/patient/goals", label: "Care Plan & Goals", icon: "🎯", end: false },
  { to: "/patient/medications", label: "My Prescriptions", icon: "💊", end: false },
];

const ACCEPT = ".mp3,.wav,.m4a,.txt";

export default function Sidebar() {
  const { username, name, role, logout } = useAuth();
  const { file, setFile } = useSession();

  const isPatient = role === "patient";
  const navItems = isPatient ? PATIENT_NAV : THERAPIST_NAV;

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
        <div className="name">{name || username || "user"}</div>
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
            <div className="file-chip">
              <span>
                {file.name}{" "}
                <span className="muted" style={{ fontSize: "0.78rem" }}>
                  ({(file.size / (1024 * 1024)).toFixed(1)} MB)
                </span>
              </span>
              <button className="icon-btn" onClick={() => setFile(null)} aria-label="Remove file" title="Remove file">
                ✕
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
