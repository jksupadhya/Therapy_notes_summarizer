import { useState, useEffect, useRef } from "react";
import { useAuth } from "../auth";
import { api, type ChatMessage, type ChatThread } from "../api";
import Header from "../components/Header";
import { useNavigate, useSearchParams } from "react-router-dom";

export default function DoctorMessages() {
  const { username, name } = useAuth();
  const [searchParams] = useSearchParams();
  const navigate = useNavigate();

  const [threads, setThreads] = useState<ChatThread[]>([]);
  const [selectedPatient, setSelectedPatient] = useState<string>("");
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [inputText, setInputText] = useState("");
  const [loadingThreads, setLoadingThreads] = useState(true);
  const [loadingMessages, setLoadingMessages] = useState(false);
  const [sending, setSending] = useState(false);
  const [filterQuery, setFilterQuery] = useState("");

  const messagesEndRef = useRef<HTMLDivElement | null>(null);

  const initialPatientParam = searchParams.get("patient");

  // Load patient conversation threads
  async function loadThreads(selectFirst = false) {
    try {
      const res = await api.getChatThreads("therapist", username);
      const list = res.threads || [];
      setThreads(list);

      if (selectFirst && list.length > 0 && !selectedPatient) {
        const toSelect = initialPatientParam && list.some(t => t.patient_username === initialPatientParam)
          ? initialPatientParam
          : list[0].patient_username || "";
        setSelectedPatient(toSelect);
      }
    } catch (e) {
      console.error("Failed to load chat threads", e);
    } finally {
      setLoadingThreads(false);
    }
  }

  // Load messages for the currently selected patient
  async function loadMessages(patientUser: string) {
    if (!patientUser) return;
    try {
      const res = await api.getChatMessages(patientUser);
      setMessages(res.messages || []);
      // Mark read
      api.markChatRead(patientUser, "therapist").catch(() => {});
    } catch (e) {
      console.error("Failed to load chat messages", e);
    }
  }

  useEffect(() => {
    loadThreads(true);
  }, []);

  // When patient selection changes, fetch messages
  useEffect(() => {
    if (selectedPatient) {
      setLoadingMessages(true);
      loadMessages(selectedPatient).finally(() => setLoadingMessages(false));
    }
  }, [selectedPatient]);

  // Polling for live chat updates every 3.5 seconds
  useEffect(() => {
    const interval = setInterval(() => {
      if (selectedPatient) {
        loadMessages(selectedPatient);
      }
      loadThreads(false);
    }, 3500);
    return () => clearInterval(interval);
  }, [selectedPatient]);

  // Auto-scroll to bottom of chat
  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  async function handleSendMessage(e?: React.FormEvent) {
    if (e) e.preventDefault();
    const text = inputText.trim();
    if (!text || !selectedPatient || sending) return;

    const currentThread = threads.find((t) => t.patient_username === selectedPatient);
    const patientDisplayName = currentThread?.patient_name || selectedPatient;

    setSending(true);
    try {
      const newMsg = await api.sendChatMessage({
        sender_username: username,
        sender_name: name || "Dr. " + username,
        sender_role: "therapist",
        recipient_username: selectedPatient,
        recipient_name: patientDisplayName,
        patient_username: selectedPatient,
        message: text,
      });

      setMessages((prev) => [...prev, newMsg]);
      setInputText("");
      loadThreads(false);
    } catch (err) {
      alert("Failed to send message: " + (err instanceof Error ? err.message : String(err)));
    } finally {
      setSending(false);
    }
  }

  const activeThread = threads.find((t) => t.patient_username === selectedPatient);

  const filteredThreads = threads.filter((t) => {
    const q = filterQuery.toLowerCase();
    return (
      (t.patient_name && t.patient_name.toLowerCase().includes(q)) ||
      (t.patient_username && t.patient_username.toLowerCase().includes(q)) ||
      (t.last_message && t.last_message.toLowerCase().includes(q))
    );
  });

  const QUICK_PROMPTS = [
    "How are you tolerating your prescribed medication?",
    "Please remember to log your daily check-in this evening.",
    "Let's schedule a follow-up consultation this week.",
    "If you experience any adverse side effects, let me know right away.",
  ];

  return (
    <>
      <Header
        title="Direct Patient Messaging"
        subtitle="1-on-1 private messaging with individual patients for care follow-up, symptom check-ins, and prescription guidance."
      />

      <div
        className="card"
        style={{
          display: "grid",
          gridTemplateColumns: "320px minmax(0, 1fr)",
          height: "calc(100vh - 190px)",
          minHeight: "600px",
          padding: 0,
          overflow: "hidden",
          border: "1px solid var(--border)",
        }}
      >
        {/* Left Column: Patient Thread List */}
        <div
          style={{
            borderRight: "1px solid var(--border)",
            display: "flex",
            flexDirection: "column",
            background: "#f8fafc",
            minWidth: 0,
            overflow: "hidden",
          }}
        >
          <div style={{ padding: "0.85rem 1rem", borderBottom: "1px solid var(--border)" }}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "0.5rem" }}>
              <span style={{ fontWeight: 700, fontSize: "0.9rem", color: "var(--text)" }}>Patient Conversations</span>
              <span className="badge" style={{ background: "var(--primary-light, #e0f2fe)", color: "var(--primary-dark, #0369a1)" }}>
                {threads.length} Patients
              </span>
            </div>
            <input
              type="text"
              placeholder="🔍 Search patient..."
              value={filterQuery}
              onChange={(e) => setFilterQuery(e.target.value)}
              style={{ width: "100%", padding: "0.45rem 0.65rem", fontSize: "0.85rem" }}
            />
          </div>

          <div style={{ flex: 1, overflowY: "auto" }}>
            {loadingThreads ? (
              <div style={{ padding: "1.5rem", color: "var(--muted)", textAlign: "center", fontSize: "0.85rem" }}>
                Loading conversations...
              </div>
            ) : filteredThreads.length === 0 ? (
              <div style={{ padding: "1.5rem", color: "var(--muted)", textAlign: "center", fontSize: "0.85rem" }}>
                No patient threads found.
              </div>
            ) : (
              filteredThreads.map((t) => {
                const isSelected = t.patient_username === selectedPatient;
                const hasUnread = (t.unread_count || 0) > 0;
                return (
                  <div
                    key={t.patient_username}
                    onClick={() => setSelectedPatient(t.patient_username || "")}
                    style={{
                      padding: "0.85rem 1rem",
                      borderBottom: "1px solid #f1f5f9",
                      cursor: "pointer",
                      background: isSelected ? "#ffffff" : "transparent",
                      borderLeft: isSelected ? "4px solid var(--primary, #0284c7)" : "4px solid transparent",
                      transition: "all 0.15s ease",
                    }}
                  >
                    <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start" }}>
                      <div style={{ fontWeight: 600, fontSize: "0.9rem", color: isSelected ? "var(--primary, #0284c7)" : "var(--text)" }}>
                        {t.patient_name || t.patient_username}
                      </div>
                      {hasUnread && (
                        <span
                          style={{
                            background: "#ef4444",
                            color: "#ffffff",
                            fontSize: "0.7rem",
                            fontWeight: 700,
                            borderRadius: "999px",
                            padding: "0.1rem 0.45rem",
                          }}
                        >
                          {t.unread_count} new
                        </span>
                      )}
                    </div>
                    <div
                      style={{
                        fontSize: "0.78rem",
                        color: hasUnread ? "#0f172a" : "var(--muted)",
                        fontWeight: hasUnread ? 600 : 400,
                        marginTop: "0.25rem",
                        overflow: "hidden",
                        textOverflow: "ellipsis",
                        whiteSpace: "nowrap",
                      }}
                    >
                      {t.last_message || "No messages yet"}
                    </div>
                    {t.last_message_at && (
                      <div style={{ fontSize: "0.7rem", color: "#94a3b8", marginTop: "0.2rem", textAlign: "right" }}>
                        {new Date(t.last_message_at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}
                      </div>
                    )}
                  </div>
                );
              })
            )}
          </div>
        </div>

        {/* Right Column: Active Conversation */}
        <div style={{ display: "flex", flexDirection: "column", height: "100%", background: "#ffffff", minWidth: 0, overflow: "hidden" }}>
          {selectedPatient && activeThread ? (
            <>
              {/* Conversation Top Header */}
              <div
                style={{
                  padding: "0.85rem 1.25rem",
                  borderBottom: "1px solid var(--border)",
                  display: "flex",
                  justifyContent: "space-between",
                  alignItems: "center",
                  background: "#ffffff",
                }}
              >
                <div style={{ display: "flex", alignItems: "center", gap: "0.75rem" }}>
                  <div
                    style={{
                      width: 40,
                      height: 40,
                      borderRadius: "50%",
                      background: "linear-gradient(135deg, #0284c7, #0369a1)",
                      color: "#ffffff",
                      display: "flex",
                      alignItems: "center",
                      justifyContent: "center",
                      fontWeight: 700,
                      fontSize: "1.1rem",
                    }}
                  >
                    {(activeThread.patient_name || activeThread.patient_username || "P")[0].toUpperCase()}
                  </div>
                  <div>
                    <h4 style={{ margin: 0, fontSize: "1rem" }}>{activeThread.patient_name || activeThread.patient_username}</h4>
                    <div style={{ fontSize: "0.78rem", color: "var(--muted)" }}>
                      Patient ID: <code>{activeThread.patient_username}</code> • {activeThread.patient_email || "Direct Care"}
                    </div>
                  </div>
                </div>

                <div style={{ display: "flex", gap: "0.5rem" }}>
                  <button
                    className="btn btn-secondary btn-sm"
                    onClick={() => navigate(`/medications?patient=${activeThread.patient_username}`)}
                    title="View and prescribe medications for this patient"
                  >
                    💊 Prescriptions
                  </button>
                  <button
                    className="btn btn-secondary btn-sm"
                    onClick={() => navigate("/appointments")}
                    title="Schedule appointment"
                  >
                    📅 Schedule
                  </button>
                </div>
              </div>

              {/* Chat Messages Body */}
              <div
                style={{
                  flex: 1,
                  overflowY: "auto",
                  overflowX: "hidden",
                  padding: "1.25rem 1.75rem",
                  display: "flex",
                  flexDirection: "column",
                  gap: "0.85rem",
                  background: "#f8fafc",
                }}
              >
                {loadingMessages ? (
                  <div style={{ textAlign: "center", color: "var(--muted)", margin: "auto" }}>
                    Loading message history...
                  </div>
                ) : messages.length === 0 ? (
                  <div
                    style={{
                      textAlign: "center",
                      color: "var(--muted)",
                      margin: "auto",
                      maxWidth: "350px",
                      padding: "2rem",
                      background: "#ffffff",
                      borderRadius: "8px",
                      border: "1px dashed var(--border)",
                    }}
                  >
                    <div style={{ fontSize: "2rem", marginBottom: "0.5rem" }}>💬</div>
                    <div style={{ fontWeight: 600, color: "var(--text)" }}>No messages yet with {activeThread.patient_name}</div>
                    <p style={{ fontSize: "0.85rem", marginTop: "0.3rem" }}>
                      Send an initial message to inquire about their treatment, medication adherence, or session homework.
                    </p>
                  </div>
                ) : (
                  messages.map((m) => {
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
                            fontSize: "0.72rem",
                            color: "var(--muted)",
                            marginBottom: "0.2rem",
                            paddingLeft: isDoctor ? 0 : "0.3rem",
                            paddingRight: isDoctor ? "0.3rem" : 0,
                          }}
                        >
                          {m.sender_name} • {new Date(m.created_at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}
                        </div>
                        <div
                          style={{
                            maxWidth: "70%",
                            padding: "0.75rem 1rem",
                            borderRadius: isDoctor ? "14px 14px 2px 14px" : "14px 14px 14px 2px",
                            background: isDoctor ? "var(--primary, #0284c7)" : "#ffffff",
                            color: isDoctor ? "#ffffff" : "var(--text)",
                            boxShadow: "0 1px 2px rgba(0,0,0,0.06)",
                            border: isDoctor ? "none" : "1px solid var(--border)",
                            fontSize: "0.9rem",
                            lineHeight: "1.45",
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
                <div ref={messagesEndRef} />
              </div>

              {/* Quick Clinical Prompts */}
              <div
                style={{
                  padding: "0.4rem 1rem",
                  background: "#f1f5f9",
                  borderTop: "1px solid var(--border)",
                  display: "flex",
                  gap: "0.4rem",
                  overflowX: "auto",
                  whiteSpace: "nowrap",
                }}
              >
                <span style={{ fontSize: "0.75rem", color: "var(--muted)", alignSelf: "center", marginRight: "0.2rem" }}>
                  💡 Quick:
                </span>
                {QUICK_PROMPTS.map((prompt, idx) => (
                  <button
                    key={idx}
                    type="button"
                    onClick={() => setInputText(prompt)}
                    style={{
                      background: "#ffffff",
                      border: "1px solid #cbd5e1",
                      borderRadius: "999px",
                      padding: "0.2rem 0.6rem",
                      fontSize: "0.74rem",
                      color: "#334155",
                      cursor: "pointer",
                      flexShrink: 0,
                    }}
                  >
                    {prompt}
                  </button>
                ))}
              </div>

              {/* Message Input Box */}
              <form
                onSubmit={handleSendMessage}
                style={{
                  padding: "0.85rem 1.25rem",
                  borderTop: "1px solid var(--border)",
                  background: "#ffffff",
                  display: "flex",
                  gap: "0.75rem",
                }}
              >
                <input
                  type="text"
                  placeholder={`Send clinical message to ${activeThread.patient_name}...`}
                  value={inputText}
                  onChange={(e) => setInputText(e.target.value)}
                  style={{
                    flex: 1,
                    padding: "0.6rem 0.85rem",
                    fontSize: "0.9rem",
                    borderRadius: "6px",
                    border: "1px solid var(--border)",
                  }}
                  disabled={sending}
                />
                <button
                  type="submit"
                  className="btn btn-primary"
                  disabled={sending || !inputText.trim()}
                  style={{ display: "flex", alignItems: "center", gap: "0.4rem", padding: "0.6rem 1.2rem" }}
                >
                  {sending ? "Sending..." : "➤ Send"}
                </button>
              </form>
            </>
          ) : (
            <div style={{ display: "flex", alignItems: "center", justifyContent: "center", height: "100%", color: "var(--muted)" }}>
              Select a patient from the roster on the left to start chatting.
            </div>
          )}
        </div>
      </div>
    </>
  );
}
