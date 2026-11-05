import { useState, useEffect, useRef } from "react";
import { useAuth } from "../../auth";
import { api, type ChatMessage, type ChatThread } from "../../api";
import Header from "../../components/Header";

export default function PatientChat() {
  const { username, name } = useAuth();
  const [threads, setThreads] = useState<ChatThread[]>([]);
  const [selectedDoctor, setSelectedDoctor] = useState<string>("");
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [inputText, setInputText] = useState("");
  const [loading, setLoading] = useState(true);
  const [sending, setSending] = useState(false);

  const messagesEndRef = useRef<HTMLDivElement | null>(null);

  async function loadData() {
    try {
      const res = await api.getChatThreads("patient", username);
      const list = res.threads || [];
      setThreads(list);
      if (list.length > 0 && !selectedDoctor) {
        setSelectedDoctor(list[0].doctor_username || "");
      }
    } catch (e) {
      console.error("Failed to load care team", e);
    } finally {
      setLoading(false);
    }
  }

  async function loadMessages() {
    if (!username) return;
    try {
      const res = await api.getChatMessages(username);
      setMessages(res.messages || []);
      // Mark read
      api.markChatRead(username, "patient").catch(() => {});
    } catch (e) {
      console.error("Failed to load messages", e);
    }
  }

  useEffect(() => {
    loadData();
  }, [username]);

  useEffect(() => {
    loadMessages();
  }, [username, selectedDoctor]);

  // Polling for live updates every 3.5 seconds
  useEffect(() => {
    const interval = setInterval(() => {
      loadMessages();
    }, 3500);
    return () => clearInterval(interval);
  }, [username, selectedDoctor]);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  async function handleSendMessage(e?: React.FormEvent) {
    if (e) e.preventDefault();
    const text = inputText.trim();
    if (!text || sending) return;

    const currentDoc = threads.find((t) => t.doctor_username === selectedDoctor);
    const docUser = currentDoc?.doctor_username || "admin";
    const docName = currentDoc?.doctor_name || "Care Team Provider";

    setSending(true);
    try {
      const newMsg = await api.sendChatMessage({
        sender_username: username,
        sender_name: name || username,
        sender_role: "patient",
        recipient_username: docUser,
        recipient_name: docName,
        patient_username: username,
        message: text,
      });

      setMessages((prev) => [...prev, newMsg]);
      setInputText("");
    } catch (err) {
      alert("Failed to send message: " + (err instanceof Error ? err.message : String(err)));
    } finally {
      setSending(false);
    }
  }

  const activeDoc = threads.find((t) => t.doctor_username === selectedDoctor) || threads[0];

  const QUICK_QUESTIONS = [
    "I have a quick question regarding my medication dosage schedule.",
    "I completed my assigned therapy homework goal for this week.",
    "Can we review my upcoming appointment date and time?",
    "I experienced a slight headache and wanted to verify if it's normal.",
  ];

  return (
    <>
      <Header
        title="Chat with Your Healthcare Provider"
        subtitle="Direct communication channel with your therapist and prescribing physician for ongoing support."
      />

      <div
        className="card"
        style={{
          display: "flex",
          flexDirection: "column",
          height: "calc(100vh - 200px)",
          minHeight: "560px",
          padding: 0,
          overflow: "hidden",
          border: "1px solid var(--border)",
        }}
      >
        {/* Top Header: Provider Info */}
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
                width: 42,
                height: 42,
                borderRadius: "50%",
                background: "linear-gradient(135deg, #059669, #047857)",
                color: "#ffffff",
                display: "flex",
                alignItems: "center",
                justifyContent: "center",
                fontWeight: 700,
                fontSize: "1.2rem",
              }}
            >
              🩺
            </div>
            <div>
              <div style={{ fontWeight: 700, fontSize: "1rem", color: "var(--text)" }}>
                {activeDoc?.doctor_name || "Clinical Care Team"}
              </div>
              <div style={{ fontSize: "0.78rem", color: "var(--muted)" }}>
                Licensed Clinician & Healthcare Provider • <span style={{ color: "#059669" }}>● Online</span>
              </div>
            </div>
          </div>

          {threads.length > 1 && (
            <div style={{ display: "flex", alignItems: "center", gap: "0.5rem" }}>
              <span style={{ fontSize: "0.8rem", color: "var(--muted)" }}>Provider:</span>
              <select
                value={selectedDoctor}
                onChange={(e) => setSelectedDoctor(e.target.value)}
                style={{ padding: "0.3rem 0.5rem", fontSize: "0.85rem" }}
              >
                {threads.map((d) => (
                  <option key={d.doctor_username} value={d.doctor_username}>
                    {d.doctor_name || d.doctor_username}
                  </option>
                ))}
              </select>
            </div>
          )}
        </div>

        {/* Message Thread Body */}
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
          {loading ? (
            <div style={{ textAlign: "center", color: "var(--muted)", margin: "auto" }}>
              Loading messages...
            </div>
          ) : messages.length === 0 ? (
            <div
              style={{
                textAlign: "center",
                color: "var(--muted)",
                margin: "auto",
                maxWidth: "380px",
                padding: "2rem",
                background: "#ffffff",
                borderRadius: "8px",
                border: "1px dashed var(--border)",
              }}
            >
              <div style={{ fontSize: "2rem", marginBottom: "0.5rem" }}>💬</div>
              <div style={{ fontWeight: 600, color: "var(--text)" }}>Welcome to Direct Provider Messaging</div>
              <p style={{ fontSize: "0.85rem", marginTop: "0.3rem" }}>
                Send a message to your clinician about your symptoms, medication questions, or session follow-ups.
              </p>
            </div>
          ) : (
            messages.map((m) => {
              const isMe = m.sender_role === "patient";
              return (
                <div
                  key={m.id}
                  style={{
                    display: "flex",
                    flexDirection: "column",
                    alignItems: isMe ? "flex-end" : "flex-start",
                    width: "100%",
                    boxSizing: "border-box",
                  }}
                >
                  <div
                    style={{
                      fontSize: "0.72rem",
                      color: "var(--muted)",
                      marginBottom: "0.2rem",
                      paddingLeft: isMe ? 0 : "0.3rem",
                      paddingRight: isMe ? "0.3rem" : 0,
                    }}
                  >
                    {isMe ? "You" : m.sender_name} • {new Date(m.created_at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}
                  </div>
                  <div
                    style={{
                      maxWidth: "70%",
                      padding: "0.75rem 1rem",
                      borderRadius: isMe ? "14px 14px 2px 14px" : "14px 14px 14px 2px",
                      background: isMe ? "var(--primary, #0284c7)" : "#ffffff",
                      color: isMe ? "#ffffff" : "var(--text)",
                      boxShadow: "0 1px 2px rgba(0,0,0,0.06)",
                      border: isMe ? "none" : "1px solid var(--border)",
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

        {/* Quick Suggestion Chips */}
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
            💡 Quick Question:
          </span>
          {QUICK_QUESTIONS.map((q, idx) => (
            <button
              key={idx}
              type="button"
              onClick={() => setInputText(q)}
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
              {q}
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
            placeholder="Type your message to your doctor..."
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
      </div>

      <div className="alert alert-info" style={{ marginTop: "1rem", fontSize: "0.82rem" }}>
        ℹ️ <strong>Emergency Notice:</strong> If you are experiencing a life-threatening psychiatric or medical emergency, please call 911 or your local emergency hospital immediately.
      </div>
    </>
  );
}
