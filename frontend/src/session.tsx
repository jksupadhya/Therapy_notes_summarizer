import { createContext, useContext, useState, type ReactNode } from "react";
import type { QnAResult, Appointment, RiskFlag, MedicationEntry } from "./api";

export interface QnAEntry {
  question: string;
  result: QnAResult;
}

interface SessionState {
  file: File | null;
  setFile: (f: File | null) => void;
  transcript: string;
  setTranscript: (t: string) => void;
  transcriptId: string | null;
  setTranscriptId: (id: string | null) => void;
  summary: string;
  setSummary: (s: string) => void;
  entities: string;
  setEntities: (s: string) => void;
  soap: string;
  setSoap: (s: string) => void;
  birp: string;
  setBirp: (s: string) => void;
  combinedNote: string;
  setCombinedNote: (s: string) => void;
  labReport: string;
  setLabReport: (s: string) => void;
  qnaHistory: QnAEntry[];
  addQnA: (e: QnAEntry) => void;
  clearQnA: () => void;
  linkedAppointment: Appointment | null;
  setLinkedAppointment: (a: Appointment | null) => void;
  // Clinical Intelligence
  riskFlags: RiskFlag[];
  setRiskFlags: (flags: RiskFlag[]) => void;
  medications: MedicationEntry[];
  setMedications: (meds: MedicationEntry[]) => void;
  addMedications: (meds: MedicationEntry[]) => void;
  selectedPatient: { username: string; name: string } | null;
  setSelectedPatient: (p: { username: string; name: string } | null) => void;
}

const SessionContext = createContext<SessionState | undefined>(undefined);

const T_KEY = "tns_transcript";
const TID_KEY = "tns_transcript_id";

export function SessionProvider({ children }: { children: ReactNode }) {
  const [file, setFile] = useState<File | null>(null);
  const [transcript, setTranscriptRaw] = useState<string>(() => localStorage.getItem(T_KEY) || "");
  const [transcriptId, setTranscriptIdRaw] = useState<string | null>(() => localStorage.getItem(TID_KEY));
  const [summary, setSummary] = useState("");
  const [entities, setEntities] = useState("");
  const [soap, setSoap] = useState("");
  const [birp, setBirp] = useState("");
  const [combinedNote, setCombinedNote] = useState("");
  const [labReport, setLabReport] = useState("");
  const [qnaHistory, setQnaHistory] = useState<QnAEntry[]>([]);
  const [linkedAppointment, setLinkedAppointment] = useState<Appointment | null>(null);
  const [riskFlags, setRiskFlags] = useState<RiskFlag[]>([]);
  const [medications, setMedications] = useState<MedicationEntry[]>([]);
  const [selectedPatient, setSelectedPatient] = useState<{ username: string; name: string } | null>(null);

  const setTranscript = (t: string) => {
    localStorage.setItem(T_KEY, t);
    setTranscriptRaw(t);
  };
  const setTranscriptId = (id: string | null) => {
    if (id) localStorage.setItem(TID_KEY, id);
    else localStorage.removeItem(TID_KEY);
    setTranscriptIdRaw(id);
  };

  const addQnA = (e: QnAEntry) => setQnaHistory((h) => [...h, e]);
  const clearQnA = () => setQnaHistory([]);
  const addMedications = (meds: MedicationEntry[]) =>
    setMedications((prev) => {
      const existing = new Set(prev.map((m) => m.name.toLowerCase()));
      const novel = meds.filter((m) => !existing.has(m.name.toLowerCase()));
      return [...prev, ...novel];
    });

  return (
    <SessionContext.Provider
      value={{
        file, setFile,
        transcript, setTranscript,
        transcriptId, setTranscriptId,
        summary, setSummary,
        entities, setEntities,
        soap, setSoap,
        birp, setBirp,
        combinedNote, setCombinedNote,
        labReport, setLabReport,
        qnaHistory, addQnA, clearQnA,
        linkedAppointment, setLinkedAppointment,
        riskFlags, setRiskFlags,
        medications, setMedications, addMedications, selectedPatient, setSelectedPatient,
      }}
    >
      {children}
    </SessionContext.Provider>
  );
}

export function useSession() {
  const ctx = useContext(SessionContext);
  if (!ctx) throw new Error("useSession must be used within SessionProvider");
  return ctx;
}
