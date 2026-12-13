import { useState } from "react";
import { api } from "../api";
import { useSession } from "../session";
import Header from "../components/Header";
import AnswerText from "../components/AnswerText";

export default function QnA() {
  const { transcript, transcriptId, qnaHistory, addQnA, clearQnA } = useSession();
  const [question, setQuestion] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function ask() {
    if (!question.trim()) return;
    setBusy(true);
    setError("");
    try {
      const result = await api.qna(question.trim(), transcriptId || "fallback", true);
      addQnA({ question: question.trim(), result });
      setQuestion("");
    } catch (err) {
      setError((err instanceof Error ? err.message : "Failed") + ". Is the backend running?");
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <Header
        title="QnA"
        subtitle="Ask evidence-based questions about transcripts or patient clinical records (medications, appointments, EHR)."
      />

      {!transcript ? (
        <div className="alert alert-info" style={{ marginBottom: "1rem" }}>
          💡 <strong>Patient EHR Mode Active:</strong> You can query any patient's details, age, medications, appointments, or check-ins by name (e.g., <em>"What is the age of Sarah Miller?"</em>, <em>"Show details of Alex Johnson"</em>, <em>"Patients older than 30"</em>, <em>"Which patient is allergic to penicillin?"</em>). To ask questions about a specific audio dialogue, generate a transcript on the <strong>Transcript</strong> page.
        </div>
      ) : (
        <div className="alert alert-success" style={{ marginBottom: "1rem" }}>
          ✓ <strong>Active Session Transcript Loaded:</strong> You can ask questions grounded in this therapy session or query patient clinical records.
        </div>
      )}

      <div className="card" style={{ marginBottom: "1rem" }}>
        <span className="eyebrow">Ask a question</span>
        <p className="muted" style={{ marginBottom: "0.75rem" }}>
          The system retrieves evidence from patient EHR database records (prescriptions, medications, appointments) or active therapy transcripts to generate grounded answers.
        </p>
        <div className="field">
          <label htmlFor="q">Your question</label>
          <input
            id="q"
            type="text"
            value={question}
            placeholder="e.g., What is the medicines of Srujan J K Upadhya? or What are the patient's main concerns?"
            onChange={(e) => setQuestion(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && ask()}
            disabled={busy}
          />
        </div>
        <div className="row">
          <button className="btn btn-primary" onClick={ask} disabled={busy || !question.trim()}>
            {busy ? <span className="spinner" /> : "Get answer"}
          </button>
          {qnaHistory.length > 0 && (
            <button className="btn btn-secondary" onClick={clearQnA}>
              Clear history
            </button>
          )}
        </div>
        {error && <div className="alert alert-error" style={{ marginTop: "0.75rem" }}>{error}</div>}
      </div>

      {qnaHistory.length > 0 && (
        <div className="stack">
          <h3>Conversation</h3>
          {[...qnaHistory].reverse().map((entry, idx) => (
            <div className="card" key={idx}>
              <div style={{ fontWeight: 700, fontSize: "1.05rem" }}>Q: {entry.question}</div>
              <AnswerText text={entry.result.answer} />
              {entry.result.cache_hit && (
                <div className="muted" style={{ fontSize: "0.82rem", marginTop: "0.4rem" }}>
                  📌 Cached result
                </div>
              )}
              {entry.result.sources?.length > 0 && (
                <div style={{ marginTop: "0.75rem", borderTop: "1px solid var(--border)", paddingTop: "0.5rem" }}>
                  <div className="muted" style={{ fontSize: "0.82rem", fontWeight: 600, marginBottom: "0.35rem" }}>
                    Verified Evidence / Citations ({entry.result.sources.length}):
                  </div>
                  <ul style={{ margin: 0, paddingLeft: "1.2rem", fontSize: "0.83rem", color: "var(--muted)" }}>
                    {entry.result.sources.map((s, i) => (
                      <li key={i} style={{ marginBottom: "0.25rem" }}>
                        {s.chunk || `Section ${s.index ?? i + 1}`}
                      </li>
                    ))}
                  </ul>
                </div>
              )}
            </div>
          ))}
        </div>
      )}
    </>
  );
}
