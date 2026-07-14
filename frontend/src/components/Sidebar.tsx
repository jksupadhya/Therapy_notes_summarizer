import { NavLink } from "react-router-dom";
import { useAuth } from "../auth";
import { useSession } from "../session";

const NAV = [
  { to: "/", label: "Dashboard", icon: "▣", end: true },
  { to: "/transcript", label: "Transcript", icon: "✎", end: false },
  { to: "/summary", label: "Summary", icon: "❑", end: false },
  { to: "/lab-report", label: "Lab Report", icon: "⊞", end: false },
  { to: "/qna", label: "QnA", icon: "❓", end: false },
  { to: "/appointments", label: "Appointments", icon: "📅", end: false },
  { to: "/medications", label: "Medications", icon: "💊", end: false },
];

const ACCEPT = ".mp3,.wav,.m4a,.txt";

export default function Sidebar() {
  const { username, logout } = useAuth();
  const { file, setFile } = useSession();

  return (
    <aside className="sidebar">
      <div className="logo">
        <img src="/logo.svg" alt="TechOneSky" />
      </div>

      <div className="user-block">
        <div className="muted" style={{ fontSize: "0.8rem" }}>
          Signed in as
        </div>
        <div className="name">{username || "user"}</div>
      </div>

      <div className="sidebar-section-title">Navigation</div>
      <nav className="nav">
        {NAV.map((item) => (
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

      <div className="sidebar-spacer" />
      <div className="sidebar-divider" />
      <button className="btn btn-secondary btn-block" onClick={logout}>
        ⎋ Sign out
      </button>
    </aside>
  );
}
