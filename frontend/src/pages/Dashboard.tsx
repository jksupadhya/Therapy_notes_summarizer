import { useState, useEffect, useRef } from "react";
import { useNavigate } from "react-router-dom";
import { useAuth } from "../auth";
import { useSession } from "../session";
import { api, type PatientSummary, type ChatThread, type ChatMessage } from "../api";
import Header from "../components/Header";
import Avatar from "../components/Avatar";
import LabDocuments from "../components/LabDocuments";
import PatientProfileCard,{ profileAge } from "../components/PatientProfileCard";
import HomeworkCard from "../components/HomeworkCard";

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

const QUICK_CHAT_PROMPTS = [
  "How are you feeling today?",
  "Please remember to take your medication as scheduled.",
  "Looking forward to our upcoming therapy session.",
  "Did you have a chance to complete your therapy homework?",
  "Please let me know if you experience any side effects.",
];

export default function Dashboard() {
  const { username, name: doctorName, token } = useAuth();
  const { file, transcript, summary, entities, soap, birp, riskFlags, medications } = useSession();
  const navigate = useNavigate();

  // Patients state for Admin / Clinician
  const [patients, setPatients] = useState<PatientSummary[]>([]);
  const [loadingPatients, setLoadingPatients] = useState(true);
  const [search, setSearch] = useState("");
  const [selectedPatient, setSelectedPatient] = useState<PatientSummary | null>(null);

  // Dedicated Doctor-Patient Chat Section State
  const [chatThreads, setChatThreads] = useState<ChatThread[]>([]);
  const [activeChatUser, setActiveChatUser] = useState<string>("");
  const [chatMessages, setChatMessages] = useState<ChatMessage[]>([]);
  const [chatInput, setChatInput] = useState<string>("");
  const [sendingChat, setSendingChat] = useState<boolean>(false);
  const [loadingChat, setLoadingChat] = useState<boolean>(false);
  const chatContainerRef = useRef<HTMLDivElement>(null);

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

  async function loadChatThreads(silent = false) {
    try {
      const res = await api.getChatThreads("therapist", username);
      setChatThreads(res.threads || []);
      if (!silent) {
        setActiveChatUser((prev) => {
          if (prev) return prev;
          if (res.threads && res.threads.length > 0 && res.threads[0].patient_username) {
            return res.threads[0].patient_username;
          }
          return "";
        });
      }
    } catch (e) {
      console.error("Failed to load chat threads", e);
    }
  }

  async function loadChatMessages(patientUser: string) {
    if (!patientUser) return;
    try {
      const res = await api.getChatMessages(patientUser);
      setChatMessages(res.messages || []);
      api.markChatRead(patientUser, "therapist").catch(() => {});
    } catch (e) {
      console.error("Failed to load dashboard chat messages", e);
    }
  }

  useEffect(() => {
    loadChatThreads();
  }, []);

  useEffect(() => {
    if (activeChatUser) {
      setLoadingChat(true);
      loadChatMessages(activeChatUser).finally(() => setLoadingChat(false));
    }
  }, [activeChatUser]);

  useEffect(() => {
    const timer = setInterval(() => {
      if (activeChatUser) {
        loadChatMessages(activeChatUser);
      }
      loadChatThreads(true);
    }, 4000);
    return () => clearInterval(timer);
  }, [activeChatUser]);

  useEffect(() => {
    if (chatContainerRef.current) {
      chatContainerRef.current.scrollTop = chatContainerRef.current.scrollHeight;
    }
  }, [chatMessages]);

  async function handleSendDashboardChat(e?: React.FormEvent) {
    if (e) e.preventDefault();
    const text = chatInput.trim();
    if (!text || !activeChatUser || sendingChat) return;

    const patientObj = patients.find((p) => p.username === activeChatUser);
    const patientDisplayName = patientObj?.name || activeChatUser;

    setSendingChat(true);
    try {
      const newMsg = await api.sendChatMessage({
        sender_username: username,
        sender_name: doctorName || "Dr. " + username,
        sender_role: "therapist",
        recipient_username: activeChatUser,
        recipient_name: patientDisplayName,
        patient_username: activeChatUser,
        message: text,
      });

      setChatMessages((prev) => [...prev, newMsg]);
      setChatInput("");
      loadChatThreads(true);
    } catch (err) {
      alert("Failed to send message: " + (err instanceof Error ? err.message : String(err)));
    } finally {
      setSendingChat(false);
    }
  }

  function handleStartChatWithPatient(patientUser: string) {
    setActiveChatUser(patientUser);
    setTimeout(() => {
      const el = document.getElementById("doctor-dashboard-chat");
      if (el) {
        el.scrollIntoView({ behavior: "smooth" });
      }
    }, 100);
  }

  const totalUnread = chatThreads.reduce((sum, t) => sum + (t.unread_count || 0), 0);
  const activePatientObj = patients.find((p) => p.username === activeChatUser);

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
    const prof = p.profile || {};
    const age = profileAge(prof);
    return (
      p.name.toLowerCase().includes(term) ||
      p.username.toLowerCase().includes(term) ||
      (p.email && p.email.toLowerCase().includes(term)) ||
      (age != null && String(age) === term.trim()) ||
      [prof.phone, prof.gender, prof.medical_conditions, prof.allergies, prof.occupation].some(
        (v) => v && v.toLowerCase().includes(term)
      )
    );
  });

  return (
    <>
      <Header
        title="Clinical & Admin Dashboard"
        subtitle={`Welcome back, ${username || "clinician"} — your patient caseload & clinical intelligence.`}
      />

      {/* Top Level Caseload & System Metrics */}
      <div className="grid grid-4" style={{ gridTemplateColumns: "repeat(auto-fit, minmax(200px, 1fr))" }}>
        <Metric label="Active Patients" value={patients.length} />
        <Metric label="Unread Messages" value={totalUnread > 0 ? `💬 ${totalUnread} new` : "0 unread"} />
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
                        <div style={{ display: "flex", alignItems: "center", gap: "0.6rem" }}>
                          <Avatar name={p.name} photo={p.photo} size={36} />
                          <div style={{ fontWeight: 700, color: "var(--text)" }}>{p.name}</div>
                        </div>
                        <div className="muted" style={{ fontSize: "0.8rem" }}>
                          {[
                            profileAge(p.profile) != null ? `${profileAge(p.profile)} yrs` : null,
                            p.profile?.gender,
                            p.profile?.phone,
                          ]
                            .filter(Boolean)
                            .join(" · ") || "No personal details yet"}
                        </div>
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
                        <div style={{ display: "flex", gap: "0.4rem", justifyContent: "flex-end" }}>
                          <button
                            className="btn btn-primary btn-sm"
                            onClick={() => handleStartChatWithPatient(p.username)}
                            title={`Chat with ${p.name} directly on dashboard`}
                            style={{ fontSize: "0.78rem", padding: "0.25rem 0.55rem" }}
                          >
                            💬 Chat
                          </button>
                          <button
                            className="btn btn-secondary btn-sm"
                            onClick={() => setSelectedPatient(p)}
                            style={{ fontSize: "0.78rem", padding: "0.25rem 0.55rem" }}
                          >
                            Chart →
                          </button>
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* ── 💬 DEDICATED DOCTOR-PATIENT CHAT SECTION IN DASHBOARD ── */}
      <div id="doctor-dashboard-chat" className="card" style={{ marginTop: "1.75rem", borderTop: "4px solid #0284c7", padding: "1.25rem 1.5rem" }}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "1rem", marginBottom: "1rem" }}>
          <div>
            <span className="eyebrow" style={{ color: "#0284c7" }}>Care Team Direct Messaging</span>
            <h3 style={{ margin: "0.2rem 0" }}>💬 Patient Consultation Chat</h3>
            <p className="muted" style={{ fontSize: "0.85rem", margin: 0 }}>
              Chat 1-on-1 with individual patients directly from your dashboard.
            </p>
          </div>
          <div style={{ display: "flex", alignItems: "center", gap: "0.5rem" }}>
            <span style={{ fontSize: "0.85rem", fontWeight: 600 }}>Select Patient:</span>
            <select
              value={activeChatUser}
              onChange={(e) => setActiveChatUser(e.target.value)}
              style={{ padding: "0.4rem 0.75rem", fontSize: "0.85rem", minWidth: 200 }}
            >
              {patients.map((p) => {
                const thread = chatThreads.find((t) => t.patient_username === p.username);
                const unread = thread?.unread_count || 0;
                return (
                  <option key={p.username} value={p.username}>
                    {p.name} ({p.username}) {unread > 0 ? `[${unread} unread]` : ""}
                  </option>
                );
              })}
            </select>
            <button
              className="btn btn-secondary btn-sm"
              onClick={() => navigate(`/messages?patient=${activeChatUser}`)}
              title="Open full-page chat view"
            >
              ↗ Full Page
            </button>
          </div>
        </div>

        {/* Patient Selection Tabs / Chips */}
        <div style={{ display: "flex", gap: "0.4rem", overflowX: "auto", paddingBottom: "0.5rem", marginBottom: "0.75rem" }}>
          {patients.map((p) => {
            const isSelected = p.username === activeChatUser;
            const thread = chatThreads.find((t) => t.patient_username === p.username);
            const unread = thread?.unread_count || 0;
            return (
              <button
                key={p.username}
                type="button"
                onClick={() => setActiveChatUser(p.username)}
                style={{
                  display: "inline-flex",
                  alignItems: "center",
                  gap: "0.4rem",
                  padding: "0.3rem 0.7rem",
                  borderRadius: "999px",
                  fontSize: "0.8rem",
                  fontWeight: isSelected ? 700 : 500,
                  border: isSelected ? "2px solid #0284c7" : "1px solid #cbd5e1",
                  background: isSelected ? "#e0f2fe" : "#ffffff",
                  color: isSelected ? "#0369a1" : "var(--text)",
                  cursor: "pointer",
                  whiteSpace: "nowrap",
                  flexShrink: 0,
                }}
              >
                <span>👤 {p.name}</span>
                {unread > 0 && (
                  <span style={{ background: "#ef4444", color: "#fff", borderRadius: "999px", padding: "0.05rem 0.4rem", fontSize: "0.7rem", fontWeight: 700 }}>
                    {unread}
                  </span>
                )}
              </button>
            );
          })}
        </div>

        {/* Chat Conversation Box */}
        <div
          style={{
            border: "1px solid var(--border)",
            borderRadius: "8px",
            background: "#ffffff",
            display: "flex",
            flexDirection: "column",
            height: "450px",
            overflow: "hidden",
          }}
        >
          {/* Active Chat Header */}
          <div
            style={{
              padding: "0.65rem 1rem",
              background: "#f8fafc",
              borderBottom: "1px solid var(--border)",
              display: "flex",
              justifyContent: "space-between",
              alignItems: "center",
            }}
          >
            <div style={{ display: "flex", alignItems: "center", gap: "0.5rem" }}>
              <span style={{ fontSize: "1.2rem" }}>🩺</span>
              <div>
                <strong style={{ fontSize: "0.92rem", color: "var(--text)" }}>
                  {activePatientObj?.name || activeChatUser}
                </strong>
                <span className="muted" style={{ fontSize: "0.75rem", marginLeft: "0.5rem" }}>
                  @{activeChatUser} • Direct 1-on-1 Consultation
                </span>
              </div>
            </div>
            <div style={{ display: "flex", alignItems: "center", gap: "0.5rem" }}>
              <button
                className="btn btn-secondary btn-sm"
                onClick={() => navigate(`/medications?patient=${activeChatUser}`)}
                style={{ fontSize: "0.75rem", padding: "0.2rem 0.5rem" }}
              >
                💊 Prescriptions
              </button>
              <span style={{ fontSize: "0.75rem", color: "#059669", fontWeight: 600 }}>
                ● Active Thread
              </span>
            </div>
          </div>

          {/* Chat Messages Body */}
          <div
            ref={chatContainerRef}
            style={{
              flex: 1,
              overflowY: "auto",
              overflowX: "hidden",
              padding: "1rem 1.25rem",
              display: "flex",
              flexDirection: "column",
              gap: "0.75rem",
              background: "#f8fafc",
            }}
          >
            {loadingChat ? (
              <div style={{ margin: "auto", color: "var(--muted)", fontSize: "0.85rem" }}>
                Loading messages...
              </div>
            ) : chatMessages.length === 0 ? (
              <div style={{ margin: "auto", textAlign: "center", color: "var(--muted)", padding: "1.5rem" }}>
                <div style={{ fontSize: "2.2rem", marginBottom: "0.3rem" }}>💬</div>
                <div style={{ fontWeight: 600, color: "var(--text)" }}>No messages yet with {activePatientObj?.name || activeChatUser}</div>
                <p style={{ fontSize: "0.82rem", margin: "0.3rem 0 0" }}>
                  Send an initial check-in message or answer clinical questions directly here.
                </p>
              </div>
            ) : (
              chatMessages.map((m) => {
                const isDoctor = m.sender_role === "therapist";
                return (
                  <div
                    key={m.id}
                    style={{
                      display: "flex",
                      flexDirection: "column",
                      alignItems: isDoctor ? "flex-end" : "flex-start",
                      width: "100%",
                      boxSizing: "border-box",
                    }}
                  >
                    <div
                      style={{
                        fontSize: "0.7rem",
                        color: "var(--muted)",
                        marginBottom: "0.15rem",
                        paddingLeft: isDoctor ? 0 : "0.3rem",
                        paddingRight: isDoctor ? "0.3rem" : 0,
                      }}
                    >
                      {m.sender_name} • {new Date(m.created_at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}
                    </div>
                    <div
                      style={{
                        maxWidth: "70%",
                        padding: "0.6rem 0.95rem",
                        borderRadius: isDoctor ? "14px 14px 2px 14px" : "14px 14px 14px 2px",
                        background: isDoctor ? "#0284c7" : "#ffffff",
                        color: isDoctor ? "#ffffff" : "var(--text)",
                        boxShadow: "0 1px 2px rgba(0,0,0,0.06)",
                        border: isDoctor ? "none" : "1px solid var(--border)",
                        fontSize: "0.88rem",
                        lineHeight: "1.4",
                        wordBreak: "break-word",
                        overflowWrap: "anywhere",
                      }}
                    >
                      {m.message}
                    </div>
                  </div>
                );
              })
            )}
          </div>

          {/* Quick Prompts Bar */}
          <div
            style={{
              padding: "0.35rem 0.75rem",
              background: "#f1f5f9",
              borderTop: "1px solid var(--border)",
              display: "flex",
              gap: "0.35rem",
              overflowX: "auto",
              whiteSpace: "nowrap",
            }}
          >
            <span style={{ fontSize: "0.72rem", color: "var(--muted)", alignSelf: "center", marginRight: "0.2rem" }}>
              💡 Quick:
            </span>
            {QUICK_CHAT_PROMPTS.map((prompt, idx) => (
              <button
                key={idx}
                type="button"
                onClick={() => setChatInput(prompt)}
                style={{
                  background: "#ffffff",
                  border: "1px solid #cbd5e1",
                  borderRadius: "999px",
                  padding: "0.15rem 0.55rem",
                  fontSize: "0.72rem",
                  color: "#334155",
                  cursor: "pointer",
                  flexShrink: 0,
                }}
              >
                {prompt}
              </button>
            ))}
          </div>

          {/* Chat Input Bar */}
          <form
            onSubmit={handleSendDashboardChat}
            style={{
              padding: "0.6rem 0.85rem",
              background: "#ffffff",
              borderTop: "1px solid var(--border)",
              display: "flex",
              gap: "0.5rem",
            }}
          >
            <input
              type="text"
              placeholder={`Message ${activePatientObj?.name || activeChatUser}...`}
              value={chatInput}
              onChange={(e) => setChatInput(e.target.value)}
              disabled={sendingChat || !activeChatUser}
              style={{ flex: 1, padding: "0.5rem 0.75rem", fontSize: "0.88rem", borderRadius: "6px", border: "1px solid var(--border)" }}
            />
            <button
              type="submit"
              className="btn btn-primary"
              disabled={sendingChat || !chatInput.trim() || !activeChatUser}
              style={{ padding: "0.5rem 1.1rem", fontSize: "0.88rem", display: "flex", alignItems: "center", gap: "0.3rem" }}
            >
              {sendingChat ? "Sending..." : "➤ Send"}
            </button>
          </form>
        </div>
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
              <Avatar name={selectedPatient.name} photo={selectedPatient.photo} size={56} />
              <div style={{ flex: 1, marginLeft: "0.85rem" }}>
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

            <PatientProfileCard
              username={selectedPatient.username}
              profile={selectedPatient.profile}
              onSaved={(profile) => {
                setSelectedPatient({ ...selectedPatient, profile });
                setPatients((list) => list.map((x) => (x.username === selectedPatient.username ? { ...x, profile } : x)));
              }}
            />

            <LabDocuments token={token || ""} username={selectedPatient.username} viewer="staff" />

            <HomeworkCard username={selectedPatient.username} therapistName={doctorName || username} />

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

            {/* Summarized Clinical Notes for this Patient */}
            <div className="card" style={{ marginBottom: "1rem", background: "linear-gradient(to right, #f8fafc, #f0fdfa)", border: "1px solid #ccfbf1" }}>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "0.5rem" }}>
                <div>
                  <span className="eyebrow" style={{ color: "var(--accent)" }}>Clinical Summaries</span>
                  <h4 style={{ margin: 0 }}>Separate Notes for {selectedPatient.name}</h4>
                </div>
                <div style={{ display: "flex", gap: "0.5rem" }}>
                  <button
                    className="btn btn-secondary btn-sm"
                    onClick={() => {
                      const u = selectedPatient.username;
                      setSelectedPatient(null);
                      navigate(`/summary?patient=${encodeURIComponent(u)}&view=archive`);
                    }}
                  >
                    📂 View Patient's Notes
                  </button>
                  <button
                    className="btn btn-primary btn-sm"
                    onClick={() => {
                      const u = selectedPatient.username;
                      setSelectedPatient(null);
                      navigate(`/summary?patient=${encodeURIComponent(u)}`);
                    }}
                  >
                    ✍️ + New Note
                  </button>
                </div>
              </div>
            </div>

            {/* Quick Actions */}
            <div style={{ display: "flex", gap: "0.75rem", justifyContent: "flex-end", marginTop: "1.25rem", flexWrap: "wrap" }}>
              <button
                className="btn btn-primary"
                onClick={() => {
                  const u = selectedPatient.username;
                  setSelectedPatient(null);
                  handleStartChatWithPatient(u);
                }}
              >
                💬 Chat with {selectedPatient.name}
              </button>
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
                className="btn btn-secondary"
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
