import { useEffect, useState } from "react";
import { api } from "../api";
import { useSession } from "../session";
import Header from "../components/Header";

type Panel = "clinical_note" | "summary" | "entities";

function download(name: string, text: string) {
  const blob = new Blob([text], { type: "text/plain" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  a.click();
  URL.revokeObjectURL(url);
}

function parseEntities(text: string): [string, string][] {
  const rows: [string, string][] = [];
  for (const raw of text.split("\n")) {
    const line = raw.trim();
    if (!line) continue;
    if (line.includes(":")) {
      const i = line.indexOf(":");
      rows.push([line.slice(0, i).trim(), line.slice(i + 1).trim()]);
    } else if (line.includes(" - ")) {
      const [k, ...v] = line.split(" - ");
      rows.push([k.trim(), v.join(" - ").trim()]);
    } else {
      rows.push(["Note", line]);
    }
  }
  return rows;
}

const PANELS: { key: Panel; label: string }[] = [
  { key: "clinical_note", label: "📋 Clinical Session Note" },
  { key: "summary", label: "Overall Summary" },
  { key: "entities", label: "Key Entities" },
];

function sectionNamesFor(_panel: Panel): string[] {
  return [];
}

function parseSections(text: string, names: string[]): Record<string, string> {
  const result: Record<string, string> = Object.fromEntries(names.map((n) => [n, ""]));
  let current = "";
  for (const raw of text.split("\n")) {
    const line = raw;
    const heading = names.find((n) => line.trimStart().startsWith(n + ":"));
    if (heading) {
      current = heading;
      const rest = line.slice(line.indexOf(":") + 1).trim();
      result[heading] = rest ? rest + "\n" : "";
    } else if (current) {
      result[current] += line + "\n";
    }
  }
  for (const n of names) result[n] = result[n].trimEnd();
  return result;
}

function serializeSections(sections: Record<string, string>, names: string[]): string {
  return names.map((n) => `${n}:\n${sections[n] || ""}`).join("\n\n");
}

export default function Summary() {
  const session = useSession();
  const [panel, setPanel] = useState<Panel>("summary");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  // Section editor state (SOAP / BIRP)
  const [sections, setSections] = useState<Record<string, string>>({});
  const [suggestions, setSuggestions] = useState<Record<string, string>>({});
  const [suggestingFor, setSuggestingFor] = useState<string | null>(null);

  const { transcript } = session;
  const valueByPanel: Record<Panel, string> = {
    clinical_note: session.combinedNote,
    summary: session.summary,
    entities: session.entities,
  };
  const setByPanel: Record<Panel, (s: string) => void> = {
    clinical_note: session.setCombinedNote,
    summary: session.setSummary,
    entities: session.setEntities,
  };

  const current = valueByPanel[panel];
  const label = PANELS.find((p) => p.key === panel)!.label;
  const names = sectionNamesFor(panel);
  const isSectionPanel = names.length > 0;

  // Re-parse sections when the content or panel changes
  useEffect(() => {
    if (isSectionPanel && current) {
      setSections(parseSections(current, names));
      setSuggestions({});
    }
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [current, panel]);

  function updateSection(name: string, value: string) {
    const updated = { ...sections, [name]: value };
    setSections(updated);
    setByPanel[panel](serializeSections(updated, names));
  }

  async function suggestSection(sectionName: string) {
    if (!transcript) return;
    setSuggestingFor(sectionName);
    try {
      const res = await api.noteAssist({
        note_type: "soap",
        section: sectionName,
        current_text: sections[sectionName] || "",
        transcript,
      });
      setSuggestions((prev) => ({ ...prev, [sectionName]: res.suggestion }));
    } catch {
      setSuggestions((prev) => ({ ...prev, [sectionName]: "Suggestion failed — is the backend running?" }));
    } finally {
      setSuggestingFor(null);
    }
  }

  function acceptSuggestion(sectionName: string) {
    const s = suggestions[sectionName];
    if (!s) return;
    const existing = sections[sectionName] || "";
    updateSection(sectionName, existing ? existing + "\n" + s : s);
    dismissSuggestion(sectionName);
  }

  function dismissSuggestion(sectionName: string) {
    setSuggestions((prev) => {
      const next = { ...prev };
      delete next[sectionName];
      return next;
    });
  }

  async function generate() {
    let activeTranscript = transcript;
    if (!activeTranscript) {
      if (session.file) {
        setBusy(true);
        setError("");
        try {
          let text = "";
          let tId: string | null = null;
          if (session.file.name.toLowerCase().endsWith(".txt")) {
            text = await session.file.text();
            const ing = await api.ingestText(text);
            tId = ing.transcript_id;
          } else {
            const res = await api.transcribe(session.file);
            text = res.transcript;
            tId = res.transcript_id;
          }
          session.setTranscript(text);
          if (tId) session.setTranscriptId(tId);
          activeTranscript = text;
        } catch (e) {
          setError((e instanceof Error ? e.message : "Transcription failed") + ". Is the backend running?");
          setBusy(false);
          return;
        }
      } else {
        setError("No transcript yet. Upload an audio or text file from the sidebar first.");
        return;
      }
    }
    setBusy(true);
    setError("");
    try {
      let out = "";
      if (panel === "clinical_note") out = (await api.combinedNote(activeTranscript)).combined_note;
      else if (panel === "summary") out = (await api.summary(activeTranscript)).summary;
      else if (panel === "entities") out = (await api.entities(activeTranscript)).entities;
      setByPanel[panel](out);
    } catch (err) {
      setError((err instanceof Error ? err.message : "Failed") + ". Is the backend running?");
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <Header title="Summary" subtitle="Summaries, key entities, and clinical notes." />

      {!transcript && session.file && (
        <div
          className="alert alert-info"
          style={{
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            flexWrap: "wrap",
            gap: "0.75rem",
            marginBottom: "1rem",
            padding: "0.85rem 1.25rem",
            borderRadius: "var(--radius, 8px)",
          }}
        >
          <div>
            <strong>Audio File Ready:</strong> <span style={{ fontFamily: "monospace" }}>{session.file.name}</span>
            <div className="muted" style={{ fontSize: "0.82rem" }}>
              Click below to transcribe with Faster-Whisper and generate {label}.
            </div>
          </div>
          <button
            className="btn btn-primary"
            onClick={generate}
            disabled={busy}
            style={{
              background: "linear-gradient(135deg, #0284c7 0%, #0d9488 100%)",
              color: "#fff",
              fontWeight: 600,
            }}
          >
            {busy ? <span className="spinner" /> : "⚡ Transcribe & Generate"}
          </button>
        </div>
      )}

      <div className="segmented" style={{ marginBottom: "1rem" }} role="tablist">
        {PANELS.map((p) => (
          <button
            key={p.key}
            className={panel === p.key ? "active" : ""}
            onClick={() => { setPanel(p.key); setError(""); }}
          >
            {p.label}
          </button>
        ))}
      </div>

      {!transcript && <div className="alert alert-warn">Upload a session and generate a transcript first.</div>}
      {error && <div className="alert alert-error">{error}</div>}

      <div className="row" style={{ marginBottom: "1rem" }}>
        <button className="btn btn-primary" onClick={generate} disabled={busy || !transcript}>
          {busy ? <span className="spinner" /> : `Generate ${label}`}
        </button>
        {current && (
          <button className="btn btn-accent" onClick={() => download(`${panel}.txt`, current)}>
            ⤓ Download
          </button>
        )}
      </div>

      {current ? (
        panel === "entities" ? (
          <div className="card" style={{ padding: 0, overflow: "hidden" }}>
            <table className="kv-table">
              <tbody>
                {parseEntities(current).map(([k, v], i) => (
                  <tr key={i}>
                    <td className="key">{k}</td>
                    <td>{v}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : isSectionPanel ? (
          // ── Inline section editor for SOAP / BIRP ──────────────────
          <div className="stack">
            {names.map((sectionName) => (
              <div key={sectionName} className="section-editor card">
                <div className="section-editor-header">
                  <span className="section-editor-title">{sectionName}</span>
                  <button
                    className="btn btn-secondary btn-sm"
                    onClick={() => suggestSection(sectionName)}
                    disabled={!transcript || suggestingFor === sectionName}
                    title="Get AI suggestion to continue this section"
                  >
                    {suggestingFor === sectionName ? (
                      <span className="spinner-dark" />
                    ) : (
                      "✦ Suggest"
                    )}
                  </button>
                </div>
                <textarea
                  className="section-textarea"
                  value={sections[sectionName] || ""}
                  onChange={(e) => updateSection(sectionName, e.target.value)}
                  rows={5}
                  placeholder={`${sectionName} notes…`}
                />
                {suggestions[sectionName] && (
                  <div className="suggestion-box">
                    <div className="suggestion-label">✦ AI suggestion</div>
                    <div className="suggestion-text">{suggestions[sectionName]}</div>
                    <div className="suggestion-actions">
                      <button
                        className="btn btn-accent btn-sm"
                        onClick={() => acceptSuggestion(sectionName)}
                      >
                        ↵ Insert
                      </button>
                      <button
                        className="btn btn-secondary btn-sm"
                        onClick={() => dismissSuggestion(sectionName)}
                      >
                        Dismiss
                      </button>
                    </div>
                  </div>
                )}
              </div>
            ))}
          </div>
        ) : (
          <div className="transcript-view">{current}</div>
        )
      ) : (
        transcript && (
          <div className="alert alert-info">
            Click <strong>Generate {label}</strong> to create it.
          </div>
        )
      )}
    </>
  );
}
