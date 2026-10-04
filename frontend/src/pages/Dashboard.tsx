import { useState, useEffect } from "react";
import { useNavigate } from "react-router-dom";
import { useAuth } from "../auth";
import { useSession } from "../session";
import { api, type PatientSummary } from "../api";
import Header from "../components/Header";

function Metric({ label, value }: { label: string; value: string | number }) {
  return (
    <div className="metric">
      <div className="label">{label}</div>
      <div className="value">{value}</div>
    </div>
  );
}

const MOOD_EMOJIS: Record<number, string> = {
  1: "😭", 2: "😞", 3: "🙁", 4: "😐", 5: "🙂",
  6: "😊", 7: "😄", 8: "🌟", 9: "🔥", 10: "✨"
};

export default function Dashboard() {
  const { username } = useAuth();
  const { file, transcript, summary, entities, soap, birp, riskFlags, medications } = useSession();
  const navigate = useNavigate();

  // Patients state for Admin / Clinician
  const [patients, setPatients] = useState<PatientSummary[]>([]);
  const [loadingPatients, setLoadingPatients] = useState(true);
  const [search, setSearch] = useState("");
  const [selectedPatient, setSelectedPatient] = useState<PatientSummary | null>(null);

  useEffect(() => {
    async function loadPatients() {
      try {
        setLoadingPatients(true);
        const res = await api.getAdminPatients();
        setPatients(res.patients || []);
      } catch (e) {
        console.error("Failed to load patients", e);
      } finally {
        setLoadingPatients(false);
      }
    }
    loadPatients();
  }, []);

  const words = transcript ? transcript.trim().split(/\s+/).filter(Boolean).length : 0;
  const notesReady = [summary, entities, soap, birp].filter(Boolean).length;
  const fileName = file?.name ?? "None";

  const tools = [
    { name: "Transcript", to: "/transcript", desc: "Generate, view and edit the session transcript." },
    { name: "Summary", to: "/summary", desc: "Overall summary, key entities, and SOAP/BIRP clinical notes." },
    { name: "QnA", to: "/qna", desc: "Ask evidence-based questions answered from the session via RAG." },
  ];

  const criticalFlags = riskFlags.filter((f) => f.severity === "critical");
  const highFlags = riskFlags.filter((f) => f.severity === "high");

  // Filter patients by search term
  const filteredPatients = patients.filter((p) => {
    const term = search.toLowerCase();
    return (
      p.name.toLowerCase().includes(term) ||
      p.username.toLowerCase().includes(term) ||
      (p.email && p.email.toLowerCase().includes(term))
    );
  });

  return (
    <>
      <Header
        title="Clinical & Admin Dashboard"
        subtitle={`Welcome back, ${username || "clinician"} — your patient caseload & clinical intelligence.`}
      />

      {/* Top Level Caseload & System Metrics */}
      <div className="grid grid-4">
        <Metric label="Active Patients" value={patients.length} />
        <Metric label="Current Session" value={fileName !== "None" ? fileName : "No file"} />
        <Metric label="Transcript Words" value={words.toLocaleString()} />
        <Metric label="Notes Generated" value={`${notesReady}/4`} />
      </div>

      {/* ── PATIENT DETAILS & CASELOAD MANAGEMENT ── */}
      <div className="card" style={{ marginTop: "1.5rem", borderTop: "4px solid var(--primary)" }}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "1rem", marginBottom: "1rem" }}>
          <div>
            <span className="eyebrow" style={{ color: "var(--primary-dark)" }}>Patient Caseload Roster</span>
            <h3>Patient Profiles & Health Status</h3>
            <p className="muted" style={{ fontSize: "0.9rem" }}>
              Consolidated clinical view: upcoming appointments, self-reported mood check-ins, homework progress, and active medications.
            </p>
          </div>
          <div style={{ display: "flex", gap: "0.75rem", alignItems: "center" }}>
            <input
              type="text"
              placeholder="🔍 Search patient name or ID..."
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              style={{ width: "240px", padding: "0.45rem 0.75rem", fontSize: "0.9rem" }}
            />
            <button className="btn btn-secondary btn-sm" onClick={() => navigate("/appointments")}>
              📅 Manage Schedule
            </button>
          </div>
        </div>

        {loadingPatients ? (
          <div className="muted" style={{ padding: "1.5rem 0" }}>Loading patient records...</div>
        ) : filteredPatients.length === 0 ? (
          <div className="muted" style={{ padding: "1.5rem 0" }}>No matching patient profiles found.</div>
        ) : (
          <div style={{ overflowX: "auto" }}>
            <table style={{ width: "100%", borderCollapse: "collapse", textAlign: "left" }}>
              <thead>
                <tr style={{ borderBottom: "2px solid var(--border)", background: "#f8fafc" }}>
                  <th style={{ padding: "0.75rem 0.85rem", fontSize: "0.85rem" }}>Patient</th>
                  <th style={{ padding: "0.75rem 0.85rem", fontSize: "0.85rem" }}>Next Appointment</th>
                  <th style={{ padding: "0.75rem 0.85rem", fontSize: "0.85rem" }}>Latest Check-in</th>
                  <th style={{ padding: "0.75rem 0.85rem", fontSize: "0.85rem" }}>Therapy Goals</th>
                  <th style={{ padding: "0.75rem 0.85rem", fontSize: "0.85rem" }}>Active Prescriptions</th>
                  <th style={{ padding: "0.75rem 0.85rem", fontSize: "0.85rem", textAlign: "right" }}>Action</th>
                </tr>
              </thead>
              <tbody>
                {filteredPatients.map((p) => {
                  const chk = p.latest_checkin;
                  const appt = p.next_appointment;
                  return (
                    <tr key={p.id} style={{ borderBottom: "1px solid var(--border)" }}>
                      {/* Patient Name & User */}
                      <td style={{ padding: "0.85rem" }}>
                        <div style={{ fontWeight: 700, color: "var(--text)" }}>{p.name}</div>
                        <div className="muted" style={{ fontSize: "0.8rem" }}>
                          @{p.username} {p.email && `· ${p.email}`}
                        </div>
                      </td>

                      {/* Next Appointment */}
                      <td style={{ padding: "0.85rem" }}>
                        {appt ? (
                          <div>
                            <span className="pill pill-ok" style={{ fontSize: "0.8rem", padding: "0.2rem 0.5rem" }}>
                              {appt.appointment_date} at {appt.appointment_time}
                            </span>
                            <div className="muted" style={{ fontSize: "0.78rem", marginTop: "0.2rem" }}>
                              {appt.appointment_type}
                            </div>
                          </div>
                        ) : (
                          <span className="muted" style={{ fontSize: "0.85rem" }}>None scheduled</span>
                        )}
                      </td>

                      {/* Latest Check-in */}
                      <td style={{ padding: "0.85rem" }}>
                        {chk ? (
                          <div>
                            <span style={{ fontWeight: 700, fontSize: "0.9rem" }}>
                              {MOOD_EMOJIS[chk.mood_score] || "🙂"} Mood: {chk.mood_score}/10
                            </span>
                            <div className="muted" style={{ fontSize: "0.78rem" }}>
                              Sleep: <strong>{chk.sleep_quality}</strong> · Stress: <strong>{chk.stress_level}</strong>
                            </div>
                          </div>
                        ) : (
                          <span className="muted" style={{ fontSize: "0.85rem" }}>No check-in yet</span>
                        )}
                      </td>

                      {/* Therapy Goals */}
                      <td style={{ padding: "0.85rem" }}>
                        {p.goals.total > 0 ? (
                          <div>
                            <span style={{ fontWeight: 600, fontSize: "0.88rem" }}>
                              {p.goals.completed} of {p.goals.total} done
                            </span>
                            <div style={{ width: "100px", height: "6px", background: "#e2e8f0", borderRadius: "999px", marginTop: "0.3rem", overflow: "hidden" }}>
                              <div
                                style={{
                                  width: `${(p.goals.completed / p.goals.total) * 100}%`,
                                  height: "100%",
                                  background: "var(--accent)",
                                }}
                              />
                            </div>
                          </div>
                        ) : (
                          <span className="muted" style={{ fontSize: "0.85rem" }}>0 items</span>
                        )}
                      </td>

                      {/* Active Prescriptions */}
                      <td style={{ padding: "0.85rem" }}>
                        {p.medications.length > 0 ? (
                          <div style={{ display: "flex", gap: "0.35rem", flexWrap: "wrap" }}>
                            {p.medications.map((m, idx) => (
                              <span
                                key={idx}
                                style={{
                                  fontSize: "0.75rem",
                                  padding: "0.15rem 0.45rem",
                                  borderRadius: "6px",
                                  background: "#ecfeff",
                                  color: "var(--primary-dark)",
                                  fontWeight: 600,
                                }}
                              >
                                {m.medication_name} ({m.dosage})
                              </span>
                            ))}
                          </div>
                        ) : (
                          <span className="muted" style={{ fontSize: "0.85rem" }}>None</span>
                        )}
                      </td>

                      {/* Action */}
                      <td style={{ padding: "0.85rem", textAlign: "right" }}>
                        <button
                          className="btn btn-secondary btn-sm"
                          onClick={() => setSelectedPatient(p)}
                        >
                          View Chart →
                        </button>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* ── PATIENT CHART MODAL ── */}
      {selectedPatient && (
        <div
          style={{
            position: "fixed",
            top: 0,
            left: 0,
            right: 0,
            bottom: 0,
            background: "rgba(0, 0, 0, 0.5)",
            display: "flex",
            alignItems: "center",
            justifyContent: "center",
            zIndex: 1000,
            padding: "1rem",
          }}
          onClick={() => setSelectedPatient(null)}
        >
          <div
            className="card"
            style={{
              maxWidth: "680px",
              width: "100%",
              maxHeight: "90vh",
              overflowY: "auto",
              boxShadow: "0 20px 25px -5px rgba(0, 0, 0, 0.2)",
              borderTop: "5px solid var(--primary)",
            }}
            onClick={(e) => e.stopPropagation()}
          >
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", borderBottom: "1px solid var(--border)", paddingBottom: "0.75rem", marginBottom: "1rem" }}>
              <div>
                <span className="eyebrow" style={{ color: "var(--primary-dark)" }}>Clinical Chart</span>
                <h3>{selectedPatient.name}</h3>
                <div className="muted" style={{ fontSize: "0.85rem" }}>
                  Patient ID: @{selectedPatient.username} · Email: {selectedPatient.email || "Not specified"} · Registered: {new Date(selectedPatient.registered_at).toLocaleDateString()}
                </div>
              </div>
              <button className="btn btn-secondary btn-sm" onClick={() => setSelectedPatient(null)}>
                ✕ Close
              </button>
            </div>

            {/* Next Appointment Card */}
            <div className="card" style={{ marginBottom: "1rem", background: "#f8fafc" }}>
              <span className="eyebrow">Scheduled Appointment</span>
              {selectedPatient.next_appointment ? (
                <div style={{ marginTop: "0.4rem" }}>
                  <div style={{ fontWeight: 700, fontSize: "1.05rem" }}>
                    {selectedPatient.next_appointment.appointment_date} at {selectedPatient.next_appointment.appointment_time}
                  </div>
                  <div className="muted" style={{ fontSize: "0.9rem" }}>
                    {selectedPatient.next_appointment.appointment_type}
                  </div>
                  {selectedPatient.next_appointment.notes && (
                    <p style={{ marginTop: "0.3rem", fontSize: "0.88rem", fontStyle: "italic" }}>
                      "{selectedPatient.next_appointment.notes}"
                    </p>
                  )}
                </div>
              ) : (
                <p className="muted" style={{ marginTop: "0.25rem" }}>No upcoming appointments scheduled.</p>
              )}
            </div>

            {/* Latest Mood Check-in */}
            <div className="card" style={{ marginBottom: "1rem", background: "#f0fdf4", borderColor: "#bbf7d0" }}>
              <span className="eyebrow" style={{ color: "#059669" }}>Latest Patient Self-Report</span>
              {selectedPatient.latest_checkin ? (
                <div style={{ marginTop: "0.4rem" }}>
                  <div style={{ display: "flex", gap: "1rem", alignItems: "center" }}>
                    <span style={{ fontSize: "1.2rem", fontWeight: 800, color: "#065f46" }}>
                      {MOOD_EMOJIS[selectedPatient.latest_checkin.mood_score] || "🙂"} Mood {selectedPatient.latest_checkin.mood_score}/10
                    </span>
                    <span className="muted" style={{ fontSize: "0.85rem" }}>
                      Sleep: <strong>{selectedPatient.latest_checkin.sleep_quality}</strong> · Stress: <strong>{selectedPatient.latest_checkin.stress_level}</strong>
                    </span>
                  </div>
                  {selectedPatient.latest_checkin.notes && (
                    <div style={{ marginTop: "0.5rem", background: "#ffffff", padding: "0.6rem 0.85rem", borderRadius: "8px", border: "1px solid #bbf7d0" }}>
                      <strong>Patient Reflection:</strong>
                      <p style={{ margin: "0.2rem 0 0", color: "var(--text)", fontSize: "0.9rem" }}>
                        "{selectedPatient.latest_checkin.notes}"
                      </p>
                    </div>
                  )}
                </div>
              ) : (
                <p className="muted" style={{ marginTop: "0.25rem" }}>Patient has not submitted any check-ins yet.</p>
              )}
            </div>

            {/* Prescribed Medications */}
            <div className="card" style={{ marginBottom: "1rem" }}>
              <span className="eyebrow" style={{ color: "#0891b2" }}>Medications on File</span>
              {selectedPatient.medications.length > 0 ? (
                <ul style={{ paddingLeft: "1.2rem", margin: "0.5rem 0 0", fontSize: "0.9rem" }}>
                  {selectedPatient.medications.map((m, idx) => (
                    <li key={idx} style={{ marginBottom: "0.3rem" }}>
                      <strong>{m.medication_name}</strong> — {m.dosage}, {m.frequency}
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="muted" style={{ marginTop: "0.25rem" }}>No active medications listed.</p>
              )}
            </div>

            {/* Quick Actions */}
            <div style={{ display: "flex", gap: "0.75rem", justifyContent: "flex-end", marginTop: "1.25rem" }}>
              <button
                className="btn btn-secondary"
                onClick={() => {
                  setSelectedPatient(null);
                  navigate("/appointments");
                }}
              >
                📅 Schedule Appointment
              </button>
              <button
                className="btn btn-primary"
                onClick={() => {
                  setSelectedPatient(null);
                  navigate("/transcript");
                }}
              >
                ✎ Open Session Transcript
              </button>
            </div>
          </div>
        </div>
      )}

      {/* ── CLINICAL TOOLS & STATUS ── */}
      <h3 style={{ marginTop: "1.75rem" }}>Session Tools</h3>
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
      <h3 style={{ marginTop: "1.75rem" }}>Clinical Intelligence & Safety</h3>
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
