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
  extractedAt?: string;   // ISO date string
}

export interface MedicationsResult {
  medications: MedicationEntry[];
  count: number;
}

export interface Appointment {
  id: string;
  patient_name: string;
  patient_username?: string;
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
  patient_username?: string;
  appointment_date: string;
  appointment_time: string;
  appointment_type: string;
  notes?: string;
  status?: string;
}

export interface AppointmentUpdate {
  patient_name?: string;
  patient_username?: string;
  appointment_date?: string;
  appointment_time?: string;
  appointment_type?: string;
  notes?: string;
  status?: string;
}

/** Step 1 of sign-in / patient registration when e-mail OTP is on: a code was e-mailed. */
export interface OtpChallenge {
  otp_required: true;
  challenge_id: string;
  masked_email: string;
  expires_in: number;
  resend_in: number;
  code?: string; // only when the server runs with OTP_CODE_IN_RESPONSE=true (demo)
}

export interface ReminderItem {
  id: string;
  kind: "appointment" | "homework" | "checkin" | "medication" | "daily";
  level: "now" | "today" | "soon";
  title: string;
  detail: string;
  at: string;
}

export interface AuthResponse {
  token: string;
  username: string;
  name: string;
  role: "therapist" | "patient";
}

export interface PatientCheckin {
  id: string;
  username: string;
  patient_name: string;
  mood_score: number;
  sleep_quality: string;
  stress_level: string;
  notes: string;
  created_at: string;
}

export interface PatientGoal {
  id: string;
  username: string;
  title: string;
  description: string;
  due_date: string;
  status: "pending" | "completed";
  created_at: string;
  category?: string;
  assigned_by?: string;
  source?: "manual" | "session" | "sample";
}

export interface PatientMedication {
  id: string;
  username: string;
  medication_name: string;
  dosage: string;
  frequency: string;
  instructions: string;
  prescribed_by: string;
  created_at: string;
}

export interface PatientNote {
  id?: string;
  note_id: string;
  patient_username: string;
  patient_name: string;
  therapist_username?: string;
  title: string;
  note_type: 'soap' | 'birp' | 'combined' | 'summary';
  summary?: string;
  soap?: string;
  birp?: string;
  combined_note?: string;
  transcript?: string;
  created_at: string;
  updated_at?: string;
}

export interface Prescription {
  id: string;
  username: string;
  patient_name?: string;
  patient_email?: string;
  medication_name: string;
  dosage: string;
  frequency: string;
  instructions: string;
  prescribed_by: string;
  created_at: string;
}

export interface PrescriptionCreate {
  username: string;
  medication_name: string;
  dosage?: string;
  frequency?: string;
  instructions?: string;
  prescribed_by?: string;
}

export interface PrescriptionUpdate {
  medication_name?: string;
  dosage?: string;
  frequency?: string;
  instructions?: string;
  prescribed_by?: string;
}

export interface ChatMessage {
  id: string;
  sender_username: string;
  sender_name: string;
  sender_role: "therapist" | "patient";
  recipient_username: string;
  recipient_name: string;
  patient_username: string;
  message: string;
  is_read: number;
  created_at: string;
}

export interface ChatThread {
  patient_username?: string;
  patient_name?: string;
  patient_email?: string;
  doctor_username?: string;
  doctor_name?: string;
  doctor_email?: string;
  last_message: string;
  last_message_at: string | null;
  last_sender_name?: string;
  unread_count: number;
}

export interface Transaction {
  id: string;
  invoice_number: string;
  patient_username: string;
  patient_name: string;
  patient_email?: string;
  doctor_name: string;
  service_description: string;
  amount: number;
  currency: string;
  payment_status: "paid" | "pending" | "refunded";
  payment_method: string;
  transaction_reference?: string;
  notes?: string;
  created_at: string;
  paid_at?: string | null;
}

export interface TransactionCreate {
  patient_username: string;
  patient_name: string;
  doctor_name?: string;
  service_description: string;
  amount: number;
  currency?: string;
  payment_status?: "paid" | "pending";
  payment_method?: string;
  notes?: string;
}

/** Bearer header for staff-only endpoints (the token is stored by auth.tsx). */
function staffAuthHeader(): Record<string, string> {
  const token = localStorage.getItem("tns_token");
  return token ? { Authorization: `Bearer ${token}` } : {};
}

async function postJSON<T>(url: string, body: unknown): Promise<T> {
  const res = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  await throwIfFailed(res, "Request failed");
  return res.json() as Promise<T>;
}

/** Throw the server's own explanation (FastAPI `detail`) when a request fails. */
async function throwIfFailed(res: Response, what: string) {
  if (res.ok) return;
  let detail = `${what} (${res.status})`;
  // A 5xx with no JSON body comes from the dev proxy (backend down or still starting), not the API.
  if (res.status >= 500) {
    detail = `${what} (${res.status}). The server may be starting or unreachable - wait a few seconds and try again.`;
  }
  try {
    const data = await res.json();
    if (typeof data?.detail === "string") detail = data.detail;
  } catch {
    /* body was not JSON */
  }
  throw new Error(detail);
}

export interface DoctorProfile {
  title?: string;
  specialty?: string;
  qualifications?: string;
  license_number?: string;
  experience_years?: number;
  clinic_name?: string;
  phone?: string;
  languages?: string;
  working_hours?: string;
  bio?: string;
}

export interface PatientDocument {
  uploaded_by?: string;
  id: string;
  title: string;
  filename: string;
  content_type: string;
  size: number;
  category: string;
  uploaded_at: string;
}

export interface PatientProfile {
  age?: number;
  date_of_birth?: string;
  gender?: string;
  phone?: string;
  address?: string;
  occupation?: string;
  marital_status?: string;
  blood_group?: string;
  allergies?: string;
  medical_conditions?: string;
  emergency_contact_name?: string;
  emergency_contact_phone?: string;
  profile_note?: string;
}

export interface PatientSummary {
  id: string;
  username: string;
  name: string;
  email: string;
  registered_at: string;
  profile?: PatientProfile;
  photo?: string;
  latest_checkin?: {
    mood_score: number;
    sleep_quality: string;
    stress_level: string;
    notes: string;
    created_at: string;
  } | null;
  next_appointment?: {
    id: string;
    appointment_date: string;
    appointment_time: string;
    appointment_type: string;
    notes: string;
    status: string;
  } | null;
  goals: {
    pending: number;
    completed: number;
    total: number;
  };
  medications: Array<{
    medication_name: string;
    dosage: string;
    frequency: string;
  }>;
}

export const api = {
  login(username: string, password: string, portal?: "admin" | "therapist" | "client" | "patient") {
    return postJSON<AuthResponse | OtpChallenge>("/api/login", { username, password, portal });
  },
  verifyLoginOtp(challenge_id: string, code: string) {
    return postJSON<AuthResponse>("/api/login/verify-otp", { challenge_id, code });
  },
  resendLoginOtp(challenge_id: string) {
    return postJSON<OtpChallenge>("/api/login/resend-otp", { challenge_id });
  },
  verifyRegisterOtp(challenge_id: string, code: string) {
    return postJSON<AuthResponse>("/api/register/verify-otp", { challenge_id, code });
  },
  resendRegisterOtp(challenge_id: string) {
    return postJSON<OtpChallenge>("/api/register/resend-otp", { challenge_id });
  },

  async getNotifications() {
    const res = await fetch("/api/notifications", { headers: staffAuthHeader() });
    if (!res.ok) throw new Error(`Failed to load reminders (${res.status})`);
    return (await res.json()) as { notifications: ReminderItem[]; count: number };
  },

  getSecurityLogs() {
    return fetch("/api/security/audit-logs", { headers: staffAuthHeader() }).then((r) => {
      if (!r.ok) throw new Error(`Failed to load security logs (${r.status})`);
      return r.json() as Promise<{ logs: Array<{ id: string; event_type: string; username: string; role: string; details: string; created_at: string }> }>;
    });
  },

  getAdminPatients() {
    return fetch("/api/admin/patients", { headers: staffAuthHeader() }).then((r) => {
      if (!r.ok) throw new Error(`Failed to load patients (${r.status})`);
      return r.json() as Promise<{ patients: PatientSummary[] }>;
    });
  },

  register(data: { username: string; password: string; name: string; role: "therapist" | "patient"; email?: string; profile?: PatientProfile }) {
    return postJSON<AuthResponse | OtpChallenge>("/api/register", data);
  },

  async updatePatientProfile(username: string, profile: PatientProfile) {
    const res = await fetch(`/api/patients/${encodeURIComponent(username)}/profile`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(profile),
    });
    await throwIfFailed(res, "Failed to update patient profile");
    return res.json() as Promise<{ username: string; profile: PatientProfile; age: number | null }>;
  },

  /** The signed-in patient's own profile (identified by their token, not a username). */
  async getMyProfile(token: string) {
    const res = await fetch("/api/patient/profile", { headers: { Authorization: `Bearer ${token}` } });
    await throwIfFailed(res, "Failed to load your profile");
    return res.json() as Promise<{ username: string; name: string; email: string; profile: PatientProfile; photo?: string; age: number | null }>;
  },

  async getMyDocuments(token: string) {
    const res = await fetch("/api/patient/documents", { headers: { Authorization: `Bearer ${token}` } });
    await throwIfFailed(res, "Failed to load your documents");
    return (await res.json()).documents as PatientDocument[];
  },

  /** Clinician: lab reports a patient has uploaded. */
  async getPatientDocuments(token: string, username: string) {
    const res = await fetch(`/api/patients/${encodeURIComponent(username)}/documents`, {
      headers: { Authorization: `Bearer ${token}` },
    });
    await throwIfFailed(res, "Failed to load documents");
    return (await res.json()).documents as PatientDocument[];
  },

  /** Clinician: upload a lab report to a patient's profile. */
  async uploadPatientDocument(token: string, username: string, file: File, title: string) {
    const form = new FormData();
    form.append("file", file);
    form.append("title", title);
    const res = await fetch(`/api/patients/${encodeURIComponent(username)}/documents`, {
      method: "POST",
      headers: { Authorization: `Bearer ${token}` },
      body: form,
    });
    await throwIfFailed(res, "Failed to upload the document");
    return res.json() as Promise<PatientDocument>;
  },

  async deletePatientDocument(token: string, username: string, id: string) {
    const res = await fetch(`/api/patients/${encodeURIComponent(username)}/documents/${encodeURIComponent(id)}`, {
      method: "DELETE",
      headers: { Authorization: `Bearer ${token}` },
    });
    await throwIfFailed(res, "Failed to delete the document");
  },

  /** Fetch a document's bytes (auth header required, so it can't be a plain link). */
  async fetchDocumentBlob(token: string, url: string) {
    const res = await fetch(url, { headers: { Authorization: `Bearer ${token}` } });
    await throwIfFailed(res, "Failed to open the document");
    return res.blob();
  },

  async updateMyPhoto(token: string, photo: string) {
    const res = await fetch("/api/me/photo", {
      method: "PUT",
      headers: { "Content-Type": "application/json", Authorization: `Bearer ${token}` },
      body: JSON.stringify({ photo }),
    });
    await throwIfFailed(res, "Failed to save your photo");
    return res.json() as Promise<{ username: string; photo: string }>;
  },

  async updateMyProfile(token: string, profile: PatientProfile) {
    const res = await fetch("/api/patient/profile", {
      method: "PUT",
      headers: { "Content-Type": "application/json", Authorization: `Bearer ${token}` },
      body: JSON.stringify(profile),
    });
    await throwIfFailed(res, "Failed to save your profile");
    return res.json() as Promise<{ username: string; profile: PatientProfile; age: number | null }>;
  },

  async getMyDoctorProfile(token: string) {
    const res = await fetch("/api/doctor/profile", { headers: { Authorization: `Bearer ${token}` } });
    await throwIfFailed(res, "Failed to load your profile");
    return res.json() as Promise<{ username: string; name: string; email: string; photo: string; profile: DoctorProfile }>;
  },

  async updateMyDoctorProfile(token: string, profile: DoctorProfile) {
    const res = await fetch("/api/doctor/profile", {
      method: "PUT",
      headers: { "Content-Type": "application/json", Authorization: `Bearer ${token}` },
      body: JSON.stringify(profile),
    });
    await throwIfFailed(res, "Failed to save your profile");
    return res.json() as Promise<{ username: string; profile: DoctorProfile }>;
  },

  forgotPassword(identifier: string) {
    return postJSON<{ success: boolean; username: string; masked_email: string; code?: string; message: string }>("/api/auth/forgot-password", { identifier });
  },

  resetPassword(identifier: string, code: string, new_password: string) {
    return postJSON<{ success: boolean; message: string }>("/api/auth/reset-password", {
      identifier,
      code,
      new_password,
    });
  },

  async transcribe(file: File) {
    const form = new FormData();
    form.append("file", file);
    const res = await fetch("/api/transcribe", { method: "POST", body: form });
    await throwIfFailed(res, "Transcription failed");
    return res.json() as Promise<{ transcript: string; filename: string; transcript_id: string | null }>;
  },

  async ingestText(text: string) {
    const form = new FormData();
    form.append("text", text);
    const res = await fetch("/api/ingest", { method: "POST", body: form });
    await throwIfFailed(res, "Ingest failed");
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
  combinedNote(transcript: string) {
    return postJSON<{ combined_note: string }>("/api/combined-note", { transcript });
  },
  labReport(report_text: string) {
    return postJSON<{ lab_report_summary: string }>("/api/lab-report", { report_text });
  },
  qna(question: string, transcript_id: string, use_cache = true) {
    return postJSON<QnAResult>("/api/qna", { question, transcript_id, use_cache });
  },

  // ── Appointment Scheduler ──────────────────────────────────────────
  listAppointments(patient_username?: string) {
    const url = patient_username
      ? `/api/appointments?patient_username=${encodeURIComponent(patient_username)}`
      : "/api/appointments";
    return fetch(url).then((r) => {
      if (!r.ok) throw new Error(`Failed to load appointments (${r.status})`);
      return r.json() as Promise<{ appointments: Appointment[] }>;
    });
  },
  getBookedSlots(date: string) {
    return fetch(`/api/appointments/booked-slots?date=${encodeURIComponent(date)}`).then((r) => {
      if (!r.ok) throw new Error(`Failed to check booked slots (${r.status})`);
      return r.json() as Promise<{ date: string; booked_slots: string[] }>;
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

  /** Clinician corrected who spoke a line; backend saves it and retrains the speaker-role model. */
  speakerRoleFeedback(text: string, role: "therapist" | "client") {
    return postJSON<{ status: string }>("/api/ml/speaker-roles/feedback", { text, role });
  },

  riskFlags(transcript: string) {
    return postJSON<RiskFlagsResult>("/api/risk-flags", { transcript });
  },

  medications(text: string, source: "transcript" | "lab_report" = "transcript") {
    return postJSON<MedicationsResult>("/api/medications", { text, source });
  },

  // ── Patient Portal ────────────────────────────────────────────────
  getPatientAppointments(username: string) {
    return fetch(`/api/patient/appointments?username=${encodeURIComponent(username)}`).then((r) => {
      if (!r.ok) throw new Error(`Failed to load patient appointments (${r.status})`);
      return r.json() as Promise<{ appointments: Appointment[] }>;
    });
  },

  patientRequestAppointment(data: AppointmentCreate) {
    return postJSON<Appointment>("/api/patient/appointments", data);
  },

  getPatientCheckins(username: string) {
    return fetch(`/api/patient/checkins?username=${encodeURIComponent(username)}`).then((r) => {
      if (!r.ok) throw new Error(`Failed to load check-ins (${r.status})`);
      return r.json() as Promise<{ checkins: PatientCheckin[] }>;
    });
  },

  submitPatientCheckin(data: {
    username: string;
    patient_name: string;
    mood_score: number;
    sleep_quality?: string;
    stress_level?: string;
    notes?: string;
  }) {
    return postJSON<PatientCheckin>("/api/patient/checkins", data);
  },

  getPatientGoals(username: string) {
    return fetch(`/api/patient/goals?username=${encodeURIComponent(username)}`).then((r) => {
      if (!r.ok) throw new Error(`Failed to load care goals (${r.status})`);
      return r.json() as Promise<{ goals: PatientGoal[] }>;
    });
  },

  togglePatientGoal(goalId: string, username: string) {
    return postJSON<PatientGoal>(`/api/patient/goals/${goalId}/toggle?username=${encodeURIComponent(username)}`, {});
  },

  /** Who is speaking on each line: written labels are kept, unlabelled lines come from the role model. */
  labelSpeakers(text: string) {
    return postJSON<{
      lines: { offset: string | null; role: "Therapist" | "Client"; text: string; source: "label" | "model" }[];
      model_labelled: number;
    }>("/api/ml/speaker-roles/label", { text });
  },

  /** Therapist assigns a homework item to a patient. */
  addPatientGoal(data: { username: string; title: string; description?: string; due_date?: string; assigned_by?: string }) {
    return postJSON<PatientGoal>("/api/patient/goals", data);
  },

  async deletePatientGoal(goalId: string) {
    const res = await fetch(`/api/patient/goals/${encodeURIComponent(goalId)}`, { method: "DELETE" });
    await throwIfFailed(res, "Failed to remove homework");
    return res.json() as Promise<{ deleted: string }>;
  },

  /** Add homework the therapist gave in a session transcript to the patient's list. */
  autoAssignHomework(transcript: string, patient_username: string, therapist_name?: string) {
    return postJSON<{ assigned: PatientGoal[]; count: number }>("/api/homework/auto-assign", {
      transcript,
      patient_username,
      therapist_name,
    });
  },

  getPatientMedications(username: string) {
    return fetch(`/api/patient/medications?username=${encodeURIComponent(username)}`).then((r) => {
      if (!r.ok) throw new Error(`Failed to load patient medications (${r.status})`);
      return r.json() as Promise<{ medications: PatientMedication[] }>;
    });
  },

  getTherapistCheckins() {
    return fetch("/api/therapist/checkins").then((r) => {
      if (!r.ok) throw new Error(`Failed to load patient check-ins (${r.status})`);
      return r.json() as Promise<{ checkins: PatientCheckin[] }>;
    });
  },

  getPrescriptions(username?: string) {
    const q = username ? `?username=${encodeURIComponent(username)}` : "";
    return fetch(`/api/prescriptions${q}`).then((r) => {
      if (!r.ok) throw new Error(`Failed to load prescriptions (${r.status})`);
      return r.json() as Promise<{ prescriptions: Prescription[] }>;
    });
  },

  createPrescription(data: PrescriptionCreate) {
    return postJSON<Prescription>("/api/prescriptions", data);
  },

  autoAssignPrescriptions(transcript: string, patient_username: string, doctor_name?: string) {
    return postJSON<{ assigned: Prescription[]; count: number; all_detected: MedicationEntry[] }>("/api/prescriptions/auto-assign", {
      transcript,
      patient_username,
      doctor_name,
    });
  },

  deletePrescription(medId: string) {
    return fetch(`/api/prescriptions/${encodeURIComponent(medId)}`, { method: "DELETE" }).then((r) => {
      if (!r.ok) throw new Error(`Failed to delete prescription (${r.status})`);
      return r.json() as Promise<{ deleted: string }>;
    });
  },

  updatePrescription(medId: string, data: PrescriptionUpdate) {
    return fetch(`/api/prescriptions/${encodeURIComponent(medId)}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(data),
    }).then(async (r) => {
      if (!r.ok) {
        let detail = `Failed to update prescription (${r.status})`;
        try {
          const err = await r.json();
          if (err?.detail) detail = err.detail;
        } catch {
          /* ignore */
        }
        throw new Error(detail);
      }
      return r.json() as Promise<Prescription>;
    });
  },

  getChatThreads(role?: string, username?: string) {
    const params = new URLSearchParams();
    if (role) params.set("role", role);
    if (username) params.set("username", username);
    const qs = params.toString() ? `?${params.toString()}` : "";
    return fetch(`/api/chat/threads${qs}`).then((r) => {
      if (!r.ok) throw new Error(`Failed to load conversation threads (${r.status})`);
      return r.json() as Promise<{ threads: ChatThread[] }>;
    });
  },

  getChatMessages(patientUsername: string, doctorUsername?: string) {
    const params = new URLSearchParams({ patient_username: patientUsername });
    if (doctorUsername) params.set("doctor_username", doctorUsername);
    return fetch(`/api/chat/messages?${params.toString()}`).then((r) => {
      if (!r.ok) throw new Error(`Failed to load messages (${r.status})`);
      return r.json() as Promise<{ messages: ChatMessage[] }>;
    });
  },

  sendChatMessage(data: {
    sender_username: string;
    sender_name: string;
    sender_role: "therapist" | "patient";
    recipient_username: string;
    recipient_name: string;
    patient_username: string;
    message: string;
  }) {
    return postJSON<ChatMessage>("/api/chat/message", data);
  },

  markChatRead(patientUsername: string, readerRole: "therapist" | "patient") {
    return postJSON<{ marked_read: number }>("/api/chat/read", {
      patient_username: patientUsername,
      reader_role: readerRole,
    });
  },

  getTransactions(patientUsername?: string) {
    const q = patientUsername ? `?patient_username=${encodeURIComponent(patientUsername)}` : "";
    return fetch(`/api/transactions${q}`).then((r) => {
      if (!r.ok) throw new Error(`Failed to load transactions (${r.status})`);
      return r.json() as Promise<{ transactions: Transaction[] }>;
    });
  },

  getTransaction(txId: string) {
    return fetch(`/api/transactions/${encodeURIComponent(txId)}`).then((r) => {
      if (!r.ok) throw new Error(`Failed to load receipt (${r.status})`);
      return r.json() as Promise<Transaction>;
    });
  },

  createTransaction(data: TransactionCreate) {
    return postJSON<Transaction>("/api/transactions", data);
  },

  updateTransaction(txId: string, data: { payment_status?: string; payment_method?: string }) {
    return fetch(`/api/transactions/${encodeURIComponent(txId)}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(data),
    }).then(async (r) => {
      if (!r.ok) {
        let detail = `Failed to update transaction (${r.status})`;
        try {
          const err = await r.json();
          if (err?.detail) detail = err.detail;
        } catch {
          /* ignore */
        }
        throw new Error(detail);
      }
      return r.json() as Promise<Transaction>;
    });
  },

  getPatientNotes(patientUsername?: string) {
    const q = patientUsername ? `?patient_username=${encodeURIComponent(patientUsername)}` : "";
    return fetch(`/api/patient-notes${q}`).then((r) => {
      if (!r.ok) throw new Error(`Failed to load patient notes (${r.status})`);
      return r.json() as Promise<{ notes: PatientNote[] }>;
    });
  },

  getPatientNote(noteId: string) {
    return fetch(`/api/patient-notes/${encodeURIComponent(noteId)}`).then((r) => {
      if (!r.ok) throw new Error(`Failed to load note (${r.status})`);
      return r.json() as Promise<{ note: PatientNote }>;
    });
  },

  savePatientNote(data: Partial<PatientNote> & { patient_username: string }) {
    return postJSON<{ status: string; note: PatientNote }>("/api/patient-notes", data);
  },

  updatePatientNote(noteId: string, data: Partial<PatientNote>) {
    return fetch(`/api/patient-notes/${encodeURIComponent(noteId)}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(data),
    }).then((r) => {
      if (!r.ok) throw new Error(`Failed to update note (${r.status})`);
      return r.json() as Promise<{ status: string; note: PatientNote }>;
    });
  },

  deletePatientNote(noteId: string) {
    return fetch(`/api/patient-notes/${encodeURIComponent(noteId)}`, {
      method: "DELETE",
    }).then((r) => {
      if (!r.ok) throw new Error(`Failed to delete note (${r.status})`);
      return r.json() as Promise<{ status: string; note_id: string }>;
    });
  },

  deleteTransaction(txId: string) {
    return fetch(`/api/transactions/${encodeURIComponent(txId)}`, { method: "DELETE" }).then((r) => {
      if (!r.ok) throw new Error(`Failed to delete transaction (${r.status})`);
      return r.json() as Promise<{ deleted: string }>;
    });
  },
};
