// Thin client for the FastAPI backend. In dev, Vite proxies /api and /health
// to the backend, so relative URLs keep us on a single origin.

export interface Source {
  index?: number;
  chunk?: string;
  [k: string]: unknown;
}

export interface QnAResult {
  answer: string;
  sources: Source[];
  warnings?: string[];
  cache_hit?: boolean;
}

export interface RiskFlag {
  category: string;
  severity: "critical" | "high" | "moderate";
  text: string;
  context: string;
  recommendation: string;
  start_idx: number;
  end_idx: number;
}

export interface RiskFlagsResult {
  flags: RiskFlag[];
  count: number;
  has_critical: boolean;
  has_high: boolean;
  alert_level: "critical" | "high" | "moderate" | "none";
}

export interface MedicationEntry {
  name: string;
  dosage: string | null;
  frequency: string | null;
  route: string | null;
  category: string;
  status: "current" | "discontinued" | "new" | "mentioned";
  context: string;
  notes: string | null;
  source: string;
  // enriched client-side:
  extractedAt?: string;   // ISO date string
}

export interface MedicationsResult {
  medications: MedicationEntry[];
  count: number;
}

export interface Appointment {
  id: string;
  patient_name: string;
  appointment_date: string;   // YYYY-MM-DD
  appointment_time: string;   // HH:MM
  appointment_type: string;
  notes: string;
  status: "scheduled" | "completed" | "cancelled" | "no-show";
  session_id: string | null;
  created_at: string;
  updated_at: string;
}

export interface AppointmentCreate {
  patient_name: string;
  appointment_date: string;
  appointment_time: string;
  appointment_type: string;
  notes?: string;
  status?: string;
}

export interface AppointmentUpdate {
  patient_name?: string;
  appointment_date?: string;
  appointment_time?: string;
  appointment_type?: string;
  notes?: string;
  status?: string;
}

async function postJSON<T>(url: string, body: unknown): Promise<T> {
  const res = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const data = await res.json();
      if (data?.detail) detail = data.detail;
    } catch {
      /* ignore */
    }
    throw new Error(detail);
  }
  return res.json() as Promise<T>;
}

export const api = {
  login(username: string, password: string) {
    return postJSON<{ token: string; username: string }>("/api/login", { username, password });
  },

  async transcribe(file: File) {
    const form = new FormData();
    form.append("file", file);
    const res = await fetch("/api/transcribe", { method: "POST", body: form });
    if (!res.ok) throw new Error(`Transcription failed (${res.status})`);
    return res.json() as Promise<{ transcript: string; filename: string; transcript_id: string | null }>;
  },

  async ingestText(text: string) {
    const form = new FormData();
    form.append("text", text);
    const res = await fetch("/api/ingest", { method: "POST", body: form });
    if (!res.ok) throw new Error(`Ingest failed (${res.status})`);
    return res.json() as Promise<{ transcript_id: string | null }>;
  },

  summary(transcript: string, summary_type = "comprehensive") {
    return postJSON<{ summary: string }>("/api/summary", { transcript, summary_type });
  },
  entities(transcript: string) {
    return postJSON<{ entities: string }>("/api/entities", { transcript });
  },
  soap(transcript: string) {
    return postJSON<{ soap: string }>("/api/soap", { transcript });
  },
  birp(transcript: string) {
    return postJSON<{ birp: string }>("/api/birp", { transcript });
  },
  labReport(report_text: string) {
    return postJSON<{ lab_report_summary: string }>("/api/lab-report", { report_text });
  },
  qna(question: string, transcript_id: string, use_cache = true) {
    return postJSON<QnAResult>("/api/qna", { question, transcript_id, use_cache });
  },

  // ── Appointment Scheduler ──────────────────────────────────────────
  listAppointments() {
    return fetch("/api/appointments").then((r) => {
      if (!r.ok) throw new Error(`Failed to load appointments (${r.status})`);
      return r.json() as Promise<{ appointments: Appointment[] }>;
    });
  },
  createAppointment(data: AppointmentCreate) {
    return postJSON<Appointment>("/api/appointments", data);
  },
  updateAppointment(id: string, data: AppointmentUpdate) {
    return fetch(`/api/appointments/${id}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(data),
    }).then((r) => {
      if (!r.ok) throw new Error(`Update failed (${r.status})`);
      return r.json() as Promise<Appointment>;
    });
  },
  deleteAppointment(id: string) {
    return fetch(`/api/appointments/${id}`, { method: "DELETE" }).then((r) => {
      if (!r.ok) throw new Error(`Delete failed (${r.status})`);
      return r.json() as Promise<{ deleted: string }>;
    });
  },

  matchAppointment(session_date: string) {
    return fetch(`/api/appointments/match?session_date=${encodeURIComponent(session_date)}`).then((r) => {
      if (!r.ok) throw new Error(`Match failed (${r.status})`);
      return r.json() as Promise<{ matches: Appointment[]; match: Appointment | null }>;
    });
  },

  linkSession(appt_id: string, session_id: string) {
    return postJSON<Appointment>(`/api/appointments/${appt_id}/link`, { session_id });
  },

  noteAssist(data: { note_type: string; section: string; current_text: string; transcript: string }) {
    return postJSON<{ suggestion: string }>("/api/note-assist", data);
  },

  riskFlags(transcript: string) {
    return postJSON<RiskFlagsResult>("/api/risk-flags", { transcript });
  },

  medications(text: string, source: "transcript" | "lab_report" = "transcript") {
    return postJSON<MedicationsResult>("/api/medications", { text, source });
  },
};
