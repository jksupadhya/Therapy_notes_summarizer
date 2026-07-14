import { useState } from "react";
import { api } from "../api";
import { useSession } from "../session";
import Header from "../components/Header";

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
      <Header title="QnA" subtitle="Ask evidence-based questions about the session." />

      {!transcript && (
        <div className="alert alert-warn">
          No transcript available. Generate one on the <strong>Transcript</strong> page first.
        </div>
      )}

      <div className="card" style={{ marginBottom: "1rem" }}>
        <span className="eyebrow">Ask a question</span>
        <p className="muted" style={{ marginBottom: "0.75rem" }}>
          The system retrieves the most relevant parts of the transcript and generates a grounded answer.
        </p>
        <div className="field">
          <label htmlFor="q">Your question</label>
          <input
            id="q"
            type="text"
            value={question}
            placeholder="e.g., What are the patient's main concerns?"
            onChange={(e) => setQuestion(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && ask()}
            disabled={!transcript}
          />
        </div>
        <div className="row">
          <button className="btn btn-primary" onClick={ask} disabled={busy || !transcript || !question.trim()}>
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
              <div style={{ fontWeight: 700 }}>Q: {entry.question}</div>
              <p style={{ marginTop: "0.5rem", color: "var(--text)" }}>{entry.result.answer}</p>
              {entry.result.cache_hit && <div className="muted" style={{ fontSize: "0.82rem", marginTop: "0.4rem" }}>📌 Cached result</div>}
              {entry.result.sources?.length > 0 && (
                <div className="muted" style={{ fontSize: "0.85rem", marginTop: "0.5rem" }}>
                  {entry.result.sources.length} source section(s):{" "}
                  {entry.result.sources.map((s, i) => `page ${s.index ?? i + 1}`).join(", ")}
                </div>
              )}
            </div>
          ))}
        </div>
      )}
    </>
  );
}
