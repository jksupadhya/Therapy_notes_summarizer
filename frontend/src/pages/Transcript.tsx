import { useEffect, useRef, useState } from "react";
import { api } from "../api";
import { useSession } from "../session";
import Header from "../components/Header";
import RiskFlagPanel from "../components/RiskFlagPanel";
import type { Appointment, RiskFlagsResult } from "../api";

function download(name: string, text: string) {
  const blob = new Blob([text], { type: "text/plain" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  a.click();
  URL.revokeObjectURL(url);
}

export default function Transcript() {
  const {
    file,
    transcript,
    setTranscript,
    transcriptId,
    setTranscriptId,
    linkedAppointment,
    setLinkedAppointment,
    riskFlags,
    setRiskFlags,
    addMedications,
  } = useSession();

  const [tab, setTab] = useState<"view" | "edit">("view");
  const [draft, setDraft] = useState(transcript);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<{ type: string; text: string } | null>(null);

  // ── Risk flag state ────────────────────────────────────────────────
  const [riskResult, setRiskResult] = useState<RiskFlagsResult | null>(null);
  const [riskBusy, setRiskBusy] = useState(false);
  const [riskDismissed, setRiskDismissed] = useState(false);

  // ── Live transcription ─────────────────────────────────────────────
  const [recording, setRecording] = useState(false);
  const [livePartial, setLivePartial] = useState("");
  const wsRef = useRef<WebSocket | null>(null);
  const audioCtxRef = useRef<AudioContext | null>(null);
  const processorRef = useRef<ScriptProcessorNode | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  // Accumulates text during live session without triggering re-renders on every PCM frame
  const accTextRef = useRef<string>(transcript);

  useEffect(() => {
    accTextRef.current = transcript;
  }, [transcript]);

  // ── Appointment auto-linking ───────────────────────────────────────
  const [matchedAppt, setMatchedAppt] = useState<Appointment | null>(null);
  const [linking, setLinking] = useState(false);

  const words = transcript ? transcript.trim().split(/\s+/).filter(Boolean).length : 0;
  const chars = transcript.length;

  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  const webSpeechRef = useRef<any>(null);

  // ── Live recording helpers ─────────────────────────────────────────
  function cleanup() {
    if (webSpeechRef.current) {
      try {
        webSpeechRef.current.stop();
      } catch { /* ignore */ }
      webSpeechRef.current = null;
    }
    processorRef.current?.disconnect();
    audioCtxRef.current?.close().catch(() => {});
    streamRef.current?.getTracks().forEach((t) => t.stop());
    wsRef.current?.close();
    processorRef.current = null;
    audioCtxRef.current = null;
    streamRef.current = null;
    wsRef.current = null;
    setRecording(false);
    setLivePartial("");
  }

  async function startLive() {
    setMsg(null);
    setMatchedAppt(null);

    // 1. Try Web Speech API (Fast, real-time, native browser engine)
    // eslint-disable-next-line @typescript-eslint/no-explicit-any
    const SpeechRecognition = (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition;
    if (SpeechRecognition) {
      try {
        const recognition = new SpeechRecognition();
        recognition.continuous = true;
        recognition.interimResults = true;
        recognition.lang = "en-US";

        // eslint-disable-next-line @typescript-eslint/no-explicit-any
        recognition.onresult = (event: any) => {
          let interim = "";
          for (let i = event.resultIndex; i < event.results.length; ++i) {
            const trans = event.results[i][0].transcript;
            if (event.results[i].isFinal) {
              const trimmed = trans.trim();
              if (trimmed) {
                accTextRef.current = accTextRef.current
                  ? accTextRef.current + " " + trimmed
                  : trimmed;
                setTranscript(accTextRef.current);
                setDraft(accTextRef.current);
                setLivePartial("");
              }
            } else {
              interim += trans;
            }
          }
          setLivePartial(interim);
        };

        // eslint-disable-next-line @typescript-eslint/no-explicit-any
        recognition.onerror = (event: any) => {
          if (event.error !== "no-speech") {
            setMsg({ type: "warn", text: `Voice recognition notice: ${event.error}` });
          }
        };

        recognition.onend = () => {
          if (recording) {
            try { recognition.start(); } catch { setRecording(false); }
          }
        };

        recognition.start();
        webSpeechRef.current = recognition;
        setRecording(true);
        setTab("view");
        return;
      } catch (err) {
        console.warn("Native speech recognition failed, trying microphone stream:", err);
      }
    }

    // 2. Fallback to microphone stream
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      streamRef.current = stream;
      setRecording(true);
      setTab("view");
    } catch {
      setMsg({ type: "error", text: "Microphone access denied or not available." });
      cleanup();
    }
  }

  async function stopLive() {
    cleanup();
    const text = accTextRef.current;
    if (text) {
      try {
        const res = await api.ingestText(text);
        setTranscriptId(res.transcript_id);
        await tryMatchAppointment();
      } catch { /* RAG ingest is optional */ }
    }
    setMsg({ type: "info", text: "Recording stopped. Transcript saved." });
  }

  // ── Appointment matching ───────────────────────────────────────────
  async function tryMatchAppointment() {
    try {
      const today = new Date().toISOString().split("T")[0];
      const res = await api.matchAppointment(today);
      if (res.match) setMatchedAppt(res.match);
    } catch { /* non-critical */ }
  }

  async function linkToAppointment() {
    if (!matchedAppt || !transcriptId) return;
    setLinking(true);
    try {
      await api.linkSession(matchedAppt.id, transcriptId);
      setLinkedAppointment(matchedAppt);
      setMatchedAppt(null);
      setMsg({
        type: "info",
        text: `Session linked to ${matchedAppt.patient_name}'s appointment on ${matchedAppt.appointment_date}.`,
      });
    } catch {
      setMsg({ type: "error", text: "Failed to link appointment." });
    } finally {
      setLinking(false);
    }
  }

  // ── File upload transcription ──────────────────────────────────────
  async function generate() {
    if (!file) {
      setMsg({ type: "warn", text: "Upload a file from the sidebar first." });
      return;
    }
    setBusy(true);
    setMsg(null);
    setMatchedAppt(null);
    try {
      if (file.name.toLowerCase().endsWith(".txt")) {
        const text = await file.text();
        setTranscript(text);
        setDraft(text);
        accTextRef.current = text;
        try {
          const ing = await api.ingestText(text);
          setTranscriptId(ing.transcript_id);
        } catch { /* indexing optional */ }
        setMsg({ type: "info", text: "Transcript loaded from text file." });
      } else {
        const res = await api.transcribe(file);
        setTranscript(res.transcript);
        setDraft(res.transcript);
        accTextRef.current = res.transcript;
        setTranscriptId(res.transcript_id);
        setMsg({ type: "info", text: "Transcript generated." });
      }
      setTab("view");
      await tryMatchAppointment();
    } catch (err) {
      setMsg({
        type: "error",
        text:
          (err instanceof Error ? err.message : "Failed") +
          ". Is the backend running (python backend/main.py)?",
      });
    } finally {
      setBusy(false);
    }
  }

  function save() {
    setTranscript(draft);
    setMsg({ type: "info", text: "Transcript saved." });
  }

  async function runRiskScan() {
    if (!transcript.trim()) return;
    setRiskBusy(true);
    setRiskDismissed(false);
    try {
      const result = await api.riskFlags(transcript);
      setRiskResult(result);
      setRiskFlags(result.flags);
      // Also extract medications while we're at it
      const medResult = await api.medications(transcript, "transcript");
      if (medResult.medications.length > 0) {
        const dated = medResult.medications.map((m) => ({
          ...m,
          extractedAt: new Date().toISOString(),
        }));
        addMedications(dated);
      }
    } catch {
      setMsg({ type: "error", text: "Risk scan failed. Is the backend running?" });
    } finally {
      setRiskBusy(false);
    }
  }

  return (
    <>
      <Header title="Transcript" subtitle="Generate, view and edit the session transcript." />

      <div className="row" style={{ justifyContent: "space-between", marginBottom: "1rem" }}>
        <div className="segmented" role="tablist">
          <button className={tab === "view" ? "active" : ""} onClick={() => setTab("view")}>
            View
          </button>
          <button
            className={tab === "edit" ? "active" : ""}
            onClick={() => { setDraft(transcript); setTab("edit"); }}
          >
            Edit
          </button>
        </div>

        <div className="row">
          {recording ? (
            <button className="btn btn-danger" onClick={stopLive}>
              <span className="rec-dot" /> Stop recording
            </button>
          ) : (
            <button className="btn btn-secondary" onClick={startLive} disabled={busy}>
              🎙 Live transcribe
            </button>
          )}
          <button className="btn btn-primary" onClick={generate} disabled={busy || recording}>
            {busy ? (
              <span className="spinner" />
            ) : file?.name.toLowerCase().endsWith(".txt") ? (
              "Load transcript"
            ) : (
              "Generate transcript"
            )}
          </button>
        </div>
      </div>

      {recording && (
        <div className="alert alert-info" style={{ display: "flex", alignItems: "center", gap: "0.6rem" }}>
          <span className="rec-dot" />
          Live transcription in progress — speak into your microphone.
        </div>
      )}

      {msg && (
        <div className={`alert alert-${msg.type === "error" ? "error" : msg.type === "warn" ? "warn" : "info"}`}>
          {msg.text}
        </div>
      )}

      {matchedAppt && !linkedAppointment && (
        <div className="alert alert-info appt-match-bar">
          <span>
            📅 Matching appointment: <strong>{matchedAppt.patient_name}</strong> —{" "}
            {matchedAppt.appointment_date} at {matchedAppt.appointment_time}
          </span>
          <button
            className="btn btn-primary"
            onClick={linkToAppointment}
            disabled={linking || !transcriptId}
          >
            {linking ? <span className="spinner" /> : "Link session"}
          </button>
        </div>
      )}

      {linkedAppointment && (
        <div className="alert alert-info">
          ✅ Linked to <strong>{linkedAppointment.patient_name}</strong>'s appointment on{" "}
          {linkedAppointment.appointment_date}.
        </div>
      )}

      {tab === "view" ? (
        transcript || livePartial ? (
          <div className="stack">
            {/* Risk flag panel — auto-shown when scan has run */}
            {riskResult && !riskDismissed && (
              <RiskFlagPanel
                flags={riskResult.flags}
                alertLevel={riskResult.alert_level}
                onDismiss={() => setRiskDismissed(true)}
              />
            )}
            <div className="transcript-view">
              {transcript}
              {livePartial && <span className="live-partial"> {livePartial}</span>}
            </div>
            <div className="grid grid-4">
              <div className="metric">
                <div className="label">Words</div>
                <div className="value">{words.toLocaleString()}</div>
              </div>
              <div className="metric">
                <div className="label">Characters</div>
                <div className="value">{chars.toLocaleString()}</div>
              </div>
            </div>
            <div className="row">
              <button className="btn btn-accent" onClick={() => download("transcript.txt", transcript)}>
                ⤓ Download
              </button>
              <button
                className="btn btn-secondary"
                onClick={runRiskScan}
                disabled={riskBusy || !transcript.trim()}
                title="Scan transcript for clinical risk indicators and medications"
              >
                {riskBusy ? <><span className="spinner" style={{ borderColor: "rgba(8,145,178,0.3)", borderTopColor: "var(--primary)" }} /> Scanning…</> : "🛡 Clinical Risk Scan"}
              </button>
              {riskFlags.length > 0 && !riskDismissed && (
                <span className="pill pill-wait" style={{ fontSize: "0.82rem" }}>
                  {riskFlags.length} flag{riskFlags.length !== 1 ? "s" : ""} detected
                </span>
              )}
            </div>
          </div>
        ) : (
          <div className="alert alert-info">
            No transcript yet. Upload a file and click <strong>Generate / Load transcript</strong>, or
            use <strong>🎙 Live transcribe</strong>.
          </div>
        )
      ) : (
        <div className="stack">
          <textarea
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
            placeholder="Transcript text…"
          />
          <div className="row">
            <button className="btn btn-primary" onClick={save}>
              Save changes
            </button>
            {draft !== transcript && <span className="muted">Unsaved changes</span>}
          </div>
        </div>
      )}
    </>
  );
}
