import { useNavigate } from "react-router-dom";
import { useAuth } from "../auth";
import { useSession } from "../session";
import Header from "../components/Header";

function Metric({ label, value }: { label: string; value: string | number }) {
  return (
    <div className="metric">
      <div className="label">{label}</div>
      <div className="value">{value}</div>
    </div>
  );
}

export default function Dashboard() {
  const { username } = useAuth();
  const { file, transcript, summary, entities, soap, birp, qnaHistory, riskFlags, medications } = useSession();
  const navigate = useNavigate();

  const words = transcript ? transcript.trim().split(/\s+/).filter(Boolean).length : 0;
  const notesReady = [summary, entities, soap, birp].filter(Boolean).length;
  const fileName = file?.name ?? "None";
  const ready = Boolean(file) || Boolean(transcript);

  const tools = [
    { name: "Transcript", to: "/transcript", desc: "Generate, view and edit the session transcript." },
    { name: "Summary", to: "/summary", desc: "Overall summary, key entities, and SOAP/BIRP clinical notes." },
    { name: "QnA", to: "/qna", desc: "Ask evidence-based questions answered from the session via RAG." },
  ];

  const criticalFlags = riskFlags.filter((f) => f.severity === "critical");
  const highFlags = riskFlags.filter((f) => f.severity === "high");

  return (
    <>
      <Header title="Dashboard" subtitle={`Welcome back, ${username || "clinician"} — your session at a glance.`} />

      <div className="grid grid-4">
        <Metric label="Session file" value={fileName} />
        <Metric label="Transcript words" value={words.toLocaleString()} />
        <Metric label="Notes generated" value={`${notesReady}/4`} />
        <Metric label="Questions asked" value={qnaHistory.length} />
      </div>

      <div className="grid grid-2" style={{ marginTop: "1.25rem" }}>
        <div className="card">
          <span className="eyebrow">Getting started</span>
          <h4>Three steps to your notes</h4>
          <p style={{ marginTop: "0.5rem" }}>
            1. Upload a session recording or transcript from the sidebar.
            <br />
            2. Open <strong>Transcript</strong> to generate or edit the text.
            <br />
            3. Use <strong>Summary</strong> for SOAP/BIRP notes, or <strong>QnA</strong> to ask questions.
          </p>
        </div>
        <div className="card">
          <span className="eyebrow">Status</span>
          <h4>Current session</h4>
          <p style={{ marginTop: "0.5rem" }}>
            File: <strong>{fileName}</strong>
          </p>
          <div style={{ marginTop: "0.75rem" }}>
            <span className={"pill " + (ready ? "pill-ok" : "pill-wait")}>
              {ready ? "Ready to process" : "Waiting for a session file"}
            </span>
          </div>
        </div>
      </div>

      <h3 style={{ marginTop: "1.5rem" }}>Tools</h3>
      <div className="grid grid-3">
        {tools.map((t) => (
          <div className="card" key={t.name} style={{ display: "flex", flexDirection: "column", gap: "0.75rem" }}>
            <div>
              <h4>{t.name}</h4>
              <p style={{ marginTop: "0.4rem" }}>{t.desc}</p>
            </div>
            <button className="btn btn-secondary btn-block" onClick={() => navigate(t.to)}>
              Open {t.name}
            </button>
          </div>
        ))}
      </div>

      {/* Clinical Intelligence summary */}
      <h3 style={{ marginTop: "1.75rem" }}>Clinical Intelligence</h3>
      <div className="grid grid-2" style={{ marginTop: "0.5rem" }}>
        {/* Risk Flags */}
        <div
          className="card"
          style={{
            borderLeft: `4px solid ${criticalFlags.length > 0 ? "#dc2626" : highFlags.length > 0 ? "#ea580c" : riskFlags.length > 0 ? "#ca8a04" : "#059669"}`,
            display: "flex",
            flexDirection: "column",
            gap: "0.5rem",
          }}
        >
          <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between" }}>
            <span className="eyebrow">Risk Flag Detection</span>
            <span style={{ fontSize: "1.3rem" }}>
              {criticalFlags.length > 0 ? "🚨" : highFlags.length > 0 ? "⚠️" : riskFlags.length > 0 ? "⚑" : "✓"}
            </span>
          </div>
          {riskFlags.length === 0 ? (
            <p>No risk scan run yet. Open <strong>Transcript</strong> and click <strong>🛡 Clinical Risk Scan</strong>.</p>
          ) : (
            <>
              <div style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap" }}>
                {criticalFlags.length > 0 && (
                  <span className="pill" style={{ background: "#fef2f2", color: "#7f1d1d" }}>
                    🚨 {criticalFlags.length} Critical
                  </span>
                )}
                {highFlags.length > 0 && (
                  <span className="pill" style={{ background: "#fff7ed", color: "#7c2d12" }}>
                    ⚠️ {highFlags.length} High
                  </span>
                )}
                {riskFlags.filter((f) => f.severity === "moderate").length > 0 && (
                  <span className="pill" style={{ background: "#fefce8", color: "#713f12" }}>
                    ⚑ {riskFlags.filter((f) => f.severity === "moderate").length} Moderate
                  </span>
                )}
              </div>
              <p style={{ fontSize: "0.85rem" }}>
                {riskFlags.map((f) => f.category).filter((c, i, a) => a.indexOf(c) === i).join(" · ")}
              </p>
            </>
          )}
          <button className="btn btn-secondary btn-sm" onClick={() => navigate("/transcript")} style={{ alignSelf: "flex-start" }}>
            {riskFlags.length > 0 ? "Review flags →" : "Run scan →"}
          </button>
        </div>

        {/* Medication Tracker */}
        <div
          className="card"
          style={{
            borderLeft: "4px solid var(--primary)",
            display: "flex",
            flexDirection: "column",
            gap: "0.5rem",
          }}
        >
          <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between" }}>
            <span className="eyebrow">Medication Tracker</span>
            <span style={{ fontSize: "1.3rem" }}>💊</span>
          </div>
          {medications.length === 0 ? (
            <p>No medications tracked. Open <strong>Medications</strong> and extract from a transcript or lab report.</p>
          ) : (
            <>
              <div style={{ fontSize: "1.4rem", fontWeight: 800, color: "var(--primary-dark)" }}>
                {medications.length}
                <span style={{ fontSize: "0.9rem", fontWeight: 500, color: "var(--muted)", marginLeft: "0.4rem" }}>
                  medication{medications.length !== 1 ? "s" : ""} tracked
                </span>
              </div>
              <p style={{ fontSize: "0.85rem" }}>
                {medications
                  .filter((m) => m.status === "current" || m.status === "new")
                  .map((m) => m.name)
                  .slice(0, 4)
                  .join(", ")}
                {medications.filter((m) => m.status === "current" || m.status === "new").length > 4 && "…"}
              </p>
            </>
          )}
          <button className="btn btn-secondary btn-sm" onClick={() => navigate("/medications")} style={{ alignSelf: "flex-start" }}>
            {medications.length > 0 ? "View tracker →" : "Open tracker →"}
          </button>
        </div>
      </div>
    </>
  );
}
