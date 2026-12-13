from fastapi import HTTPException, Header, Response, UploadFile, File, Form, WebSocket, WebSocketDisconnect
from pydantic import BaseModel, Field
from typing import Optional, List, Dict
import asyncio
import shutil
import os
import logging
import sys
import importlib.util
from pathlib import Path
import hashlib
import hmac
import secrets
import json
import uuid
import re
from datetime import datetime

log = logging.getLogger(__name__)

# Import the root-level utils/ai_integration.py directly by file path so the
# backend always uses the single shared helper module under utils/.
ai_integration_path = Path(__file__).resolve().parent.parent / 'utils' / 'ai_integration.py'
spec = importlib.util.spec_from_file_location("root_ai_integration", ai_integration_path)
ai_integration = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ai_integration)

# Import database module for persistent users, appointments, and patient features
try:
    from backend import database as db
except ImportError:
    try:
        import database as db
    except ImportError:
        db = None
        log.warning("Database module not available")

# Import security module for JWT signing, verification, and brute-force protection
try:
    from backend import security
except ImportError:
    try:
        import security
    except ImportError:
        security = None
        log.warning("Security module not available")

try:
    from backend import reminders
except ImportError:
    import reminders

# One-time passcodes e-mailed at sign-in and patient registration
try:
    from backend import otp
except ImportError:
    import otp

# Import RAG module for QnA
try:
    from backend import rag
except ImportError:
    try:
        import rag
    except ImportError:
        rag = None
        log.warning("RAG module not available; QnA endpoint will not work")

# Patient demographic profiles (validation, RAG documents, QnA answer formatting)
try:
    from backend import patient_profiles as pp
except ImportError:
    import patient_profiles as pp

# Clinician professional profile validation
try:
    from backend import doctor_profiles as dr
except ImportError:
    import doctor_profiles as dr

# QnA cache (in-memory; stores {question_hash: {answer, sources, warnings}})
qna_cache = {}


class SummaryRequest(BaseModel):
    transcript: str
    summary_type: Optional[str] = "comprehensive"


class EntitiesRequest(BaseModel):
    transcript: str


class QnARequest(BaseModel):
    question: str
    transcript_id: str
    use_cache: bool = True


class LabReportRequest(BaseModel):
    report_text: str


class LoginRequest(BaseModel):
    username: str
    password: str
    portal: Optional[str] = None  # "admin" | "therapist" | "client" | "patient"


class OtpVerifyRequest(BaseModel):
    challenge_id: str
    code: str


class OtpResendRequest(BaseModel):
    challenge_id: str


class ForgotPasswordRequest(BaseModel):
    identifier: str


class ResetPasswordRequest(BaseModel):
    identifier: str
    code: str
    new_password: str


class PatientProfile(BaseModel):
    """Demographic / clinical intake details captured at patient sign-up."""
    age: Optional[int] = None                 # years; derived from date_of_birth when given
    date_of_birth: Optional[str] = None       # YYYY-MM-DD
    gender: Optional[str] = None
    phone: Optional[str] = None
    address: Optional[str] = None
    occupation: Optional[str] = None
    marital_status: Optional[str] = None
    blood_group: Optional[str] = None
    allergies: Optional[str] = None
    medical_conditions: Optional[str] = None
    emergency_contact_name: Optional[str] = None
    emergency_contact_phone: Optional[str] = None
    profile_note: Optional[str] = None        # e.g. "sample data - verify with patient"


class RegisterRequest(BaseModel):
    username: str
    password: str
    name: str
    role: Optional[str] = "therapist"  # "therapist" | "patient"
    email: Optional[str] = ""
    profile: Optional[PatientProfile] = None


class PatientCheckinRequest(BaseModel):
    username: str
    patient_name: str
    mood_score: int = Field(..., ge=1, le=10)  # 1 (low) - 10 (high)
    sleep_quality: Optional[str] = "good"
    stress_level: Optional[str] = "moderate"
    notes: Optional[str] = ""


class AppointmentCreate(BaseModel):
    patient_name: str
    patient_username: Optional[str] = None
    appointment_date: str          # ISO date string: YYYY-MM-DD
    appointment_time: str          # HH:MM (24-hour)
    appointment_type: str          # e.g. "Therapy Session"
    notes: Optional[str] = ""
    status: Optional[str] = "scheduled"   # scheduled | completed | cancelled | no-show
    session_id: Optional[str] = None


class AppointmentUpdate(BaseModel):
    patient_name: Optional[str] = None
    patient_username: Optional[str] = None
    appointment_date: Optional[str] = None
    appointment_time: Optional[str] = None
    appointment_type: Optional[str] = None
    notes: Optional[str] = None
    status: Optional[str] = None


class NoteAssistRequest(BaseModel):
    note_type: str                  # "soap" | "birp"
    section: str                    # e.g. "Subjective", "Behavior"
    current_text: str               # what the clinician has typed so far
    transcript: str                 # full session transcript for context


class SessionLinkRequest(BaseModel):
    session_id: str


class RiskFlagsRequest(BaseModel):
    transcript: str


class MedicationsRequest(BaseModel):
    text: str
    source: Optional[str] = "transcript"  # "transcript" | "lab_report"


class RealtimeFeedbackRequest(BaseModel):
    text: str
    label: str
    trees_to_add: Optional[int] = 2


class GoalCreateRequest(BaseModel):
    username: str
    title: str
    description: Optional[str] = ""
    category: Optional[str] = None
    due_date: Optional[str] = ""
    assigned_by: Optional[str] = ""


class HomeworkAutoAssignRequest(BaseModel):
    transcript: str
    patient_username: str
    therapist_name: Optional[str] = ""


class SpeakerLabelRequest(BaseModel):
    text: str


class SpeakerFeedbackRequest(BaseModel):
    text: str
    role: str  # "therapist" | "client" (aliases: doctor / patient)


class RealtimeStreamRequest(BaseModel):
    model: Optional[str] = 'rf'            # 'rf' (Random Forest) or 'sgd'
    epochs: Optional[int] = 3
    batch_size: Optional[int] = 256
    max_batches: Optional[int] = None      # None = whole dataset every epoch
    delay_seconds: Optional[float] = 0.0
    trees: Optional[int] = 300             # Random Forest size after the last batch
    make_live: Optional[bool] = False      # True = use it even if it scores lower


class PrescriptionCreate(BaseModel):
    username: str
    medication_name: str
    dosage: Optional[str] = "As directed"
    frequency: Optional[str] = "Once daily"
    instructions: Optional[str] = "Take as directed"
    prescribed_by: Optional[str] = "Clinical Staff"


class PatientNoteRequest(BaseModel):
    note_id: Optional[str] = None
    patient_username: str
    patient_name: Optional[str] = None
    therapist_username: Optional[str] = None
    title: Optional[str] = "Session Clinical Summary"
    note_type: Optional[str] = "soap"  # "soap" | "birp" | "combined" | "summary"
    summary: Optional[str] = ""
    soap: Optional[str] = ""
    birp: Optional[str] = ""
    combined_note: Optional[str] = ""
    transcript: Optional[str] = ""


class PrescriptionUpdate(BaseModel):
    dosage: Optional[str] = None
    frequency: Optional[str] = None
    instructions: Optional[str] = None


class AutoAssignPrescriptionsRequest(BaseModel):
    transcript: str
    patient_username: str
    doctor_name: Optional[str] = "Dr. Alex Admin"


class PrescriptionUpdate(BaseModel):
    medication_name: Optional[str] = None
    dosage: Optional[str] = None
    frequency: Optional[str] = None
    instructions: Optional[str] = None
    prescribed_by: Optional[str] = None


class ChatMessageCreate(BaseModel):
    sender_username: str
    sender_name: str
    sender_role: str  # 'therapist' | 'patient'
    recipient_username: str
    recipient_name: str
    patient_username: str
    message: str


class ChatReadRequest(BaseModel):
    patient_username: str
    reader_role: str  # 'therapist' | 'patient'


class TransactionCreate(BaseModel):
    patient_username: str
    patient_name: str
    doctor_name: Optional[str] = "Dr. Alex Admin"
    service_description: str
    amount: float = Field(..., ge=0)  # an invoice can be $0 (waived) but never negative
    currency: Optional[str] = "USD"
    payment_status: Optional[str] = "paid"
    payment_method: Optional[str] = "Credit Card"
    notes: Optional[str] = ""


class TransactionUpdate(BaseModel):
    payment_status: Optional[str] = None
    payment_method: Optional[str] = None
    notes: Optional[str] = None


def _require_staff(authorization: Optional[str]) -> dict:
    """Verify the Bearer JWT and that it belongs to clinical staff (not a patient).
    401 = no/invalid token, 403 = signed in as a patient."""
    payload = security.get_current_user_from_header(authorization) if security else None
    if not payload:
        raise HTTPException(status_code=401, detail="Sign in required")
    if payload.get('role') == 'patient':
        raise HTTPException(status_code=403, detail="Clinical staff access only")
    return payload


def _check_login(username: str, password: str) -> Optional[dict]:
    # First check database
    if db and db.is_connected():
        user = db.authenticate_user(username, password)
        if user:
            return user

    # Fallback to .env APP_USERNAME / APP_PASSWORD (default role: therapist)
    exp_user = os.getenv("APP_USERNAME", "admin")
    exp_pass = os.getenv("APP_PASSWORD", "admin123")
    user_ok = hmac.compare_digest(username or "", exp_user)
    pass_ok = hmac.compare_digest(password or "", exp_pass)
    if user_ok and pass_ok:
        return {
            "id": "env-admin",
            "username": exp_user,
            "name": "Clinical Administrator",
            "role": "therapist",
            "email": "admin@clinic.com"
        }
    return None



def _resolve_patient_from_query(question: str) -> Optional[Dict]:
    """
    Search database for a patient whose name, username, or alias is mentioned in the question.
    """
    if db is None:
        return None
    try:
        patients = []
        if hasattr(db, 'get_all_patients_summary'):
            try:
                patients = db.get_all_patients_summary() or []
            except Exception:
                pass
        if not patients and hasattr(db, 'get_db'):
            try:
                mongo_db = db.get_db()
                if mongo_db is not None:
                    patients = list(mongo_db.users.find({"role": "patient"}, {"password_hash": 0, "password": 0}))
            except Exception:
                pass

        q_lower = question.lower()
        
        # 1. Check exact full name match (longest names first)
        for p in sorted(patients, key=lambda x: len(x.get('name') or ''), reverse=True):
            p_name = (p.get('name') or '').strip().lower()
            if p_name and p_name in q_lower:
                return p
        
        # 2. Check individual distinctive name tokens (length >= 4)
        for p in patients:
            p_name = (p.get('name') or '').strip().lower()
            tokens = [t for t in re.split(r'[\s_.-]+', p_name) if len(t) >= 4]
            for token in tokens:
                pattern = r'\b' + re.escape(token) + r'\b'
                if re.search(pattern, q_lower):
                    return p
                    
        # 3. Check username match
        for p in patients:
            u_name = (p.get('username') or '').strip().lower()
            if u_name:
                pattern = r'\b' + re.escape(u_name) + r'\b'
                if re.search(pattern, q_lower):
                    return p

    except Exception as e:
        log.warning(f"Error resolving patient from query: {e}")
    return None


def _all_patients() -> List[Dict]:
    if db is None or not hasattr(db, 'get_all_patients_summary'):
        return []
    try:
        return db.get_all_patients_summary() or []
    except Exception as e:
        log.warning(f"Could not load patients: {e}")
        return []


def _sync_patient_index(patients: Optional[List[Dict]] = None) -> List[Dict]:
    """Keep the RAG patient-profile index in step with the database (only changed
    profiles are re-embedded). Returns the patient list it synced."""
    patients = _all_patients() if patients is None else patients
    if rag is not None and patients:
        try:
            rag.sync_patient_profiles({p['username']: pp.profile_document(p) for p in patients if p.get('username')})
        except Exception as e:
            log.warning(f"Patient index sync failed: {e}")
    return patients


_PROFILE_STOP = set("""a an the of for to in on at is are was were be what which who whom whose how
any all list show tell me give find get patient patients client clients do does did has have with
and or details detail profile info information record records about age aged old years year their
his her its this that there please someone anyone one ones
ages names everyone every each everybody full complete
allergic allergy allergies work works working job occupation profession phone number mobile contact
blood group type condition conditions medical history emergency lives living address married
marital status gender sex registered name named called""".split())

# Vector similarity is only a ranking signal here: short questions score low against a long
# profile document, so acceptance also requires a distinctive query word in the record.
_PROFILE_MIN_SIM = 0.05


def _profile_answer(cleaned_q: str, matched_patient: Optional[Dict]) -> Optional[Dict]:
    """Answer demographic / 'patient details' questions from the patient-profile RAG index.
    Returns None when the question isn't about patient profiles (falls through to transcript RAG)."""
    q = cleaned_q
    wants_profile = pp.is_profile_question(q) or bool(re.search(r"\b(tell me about|who is)\b", q, re.I))
    # "which patients have asthma" - searching patients by anything on their record
    patient_search = bool(re.search(r"\b(which|who|any)\b.*\bpatients?\b|\bpatients?\s+(with|who|that)\b", q, re.I))
    age_filter = pp.parse_age_filter(q)
    if not (wants_profile or age_filter or patient_search or matched_patient and pp.asked_fields(q)):
        return None
    if matched_patient and not (wants_profile or pp.asked_fields(q)):
        return None  # e.g. "what did Sarah say about sleep" -> transcript

    patients = _sync_patient_index()
    by_user = {p['username']: p for p in patients}

    def result(answer, sources, warnings=None):
        return {'answer': answer, 'raw_answer': answer, 'sources': sources,
                'warnings': warnings or [], 'cache_hit': False}

    def profile_source(i, p, conf=1.0):
        return {'index': i, 'chunk': pp.profile_document(p), 'confidence': conf}

    # 1. A named patient: direct answer to the field asked + every detail on file
    if matched_patient:
        p = by_user.get(matched_patient.get('username')) or matched_patient
        fields = pp.asked_fields(q)
        head = pp.field_sentence(p, fields)
        answer = (head + "\n\n" if head else "") + pp.details_card(p)
        return result(answer, [profile_source(1, p)])

    # 2. Age filters ("patients older than 30", "between 20 and 40") - numeric, so done exactly
    if age_filter:
        hits = [p for p in patients if pp.age_matches(pp.current_age(p.get('profile')), age_filter)]
        missing = sum(1 for p in patients if pp.current_age(p.get('profile')) is None)
        desc = pp.describe_filter(age_filter)
        if hits:
            answer = f"**{len(hits)} patient(s) {desc}:**\n\n" + pp.patients_table(hits)
        else:
            answer = f"No registered patients are {desc}."
        warn = [f"{missing} patient(s) have no age on file and were not included."] if missing else []
        return result(answer, [profile_source(i, p) for i, p in enumerate(hits, 1)], warn)

    # 3. Semantic search over profiles ("which patient is allergic to penicillin",
    #    "who works as a teacher") - only when the question has a distinctive term to find.
    terms = [w for w in re.findall(r"[a-z0-9+\-]{3,}", q.lower()) if w not in _PROFILE_STOP]
    if rag is not None and terms and (patient_search or re.search(r"\b(which|who|any|someone|anyone)\b", q, re.I)):
        scored = []
        for doc, sim, user in rag.query_patient_profiles(q, top_k=8):
            low = doc.lower()
            matched = sum(1 for t in terms if re.search(r"(?<![a-z0-9])" + re.escape(t) + r"(?![a-z0-9])", low))
            if matched and sim >= _PROFILE_MIN_SIM and user in by_user:
                scored.append((matched, sim, by_user[user]))
        if scored:
            best = max(m for m, _, _ in scored)
            hits = sorted([(s, p) for m, s, p in scored if m == best], key=lambda x: -x[0])[:5]
            answer = "\n\n---\n\n".join(pp.details_card(p) for _, p in hits)
            return result(answer, [profile_source(i, p, round(s, 2)) for i, (s, p) in enumerate(hits, 1)])
        if wants_profile:  # clearly a record search ("allergic to peanuts") with no match
            return result(f"No registered patient's record mentions **{', '.join(terms)}**.", [],
                          ["Searched all patient profiles; patients without details on file can't match."])
        return None  # e.g. "which patient said they feel anxious" -> transcript RAG

    # 4. All patients ("list all patients with their ages") - nothing specific to search for
    if pp.is_all_patients_question(q):
        if not patients:
            return result("No patients are registered yet.", [])
        return result(f"**All registered patients ({len(patients)}):**\n\n" + pp.patients_table(patients),
                      [profile_source(i, p) for i, p in enumerate(patients, 1)])
    return None


def _detect_clinical_intent(question: str) -> str:
    """
    Detect whether the question is asking for:
    - 'medications'
    - 'appointments'
    - 'checkins'
    - 'goals'
    - 'notes'
    - 'general'
    """
    q_lower = question.lower()
    if re.search(r'\b(medicine|medicines|medication|medications|meds|prescription|prescriptions|prescribed|drug|drugs|pill|pills|tablet|tablets|dose|dosage)\b', q_lower):
        return 'medications'
    if re.search(r'\b(appointment|appointments|visit|visits|schedule|scheduled|session date|timing|slot|booking)\b', q_lower):
        return 'appointments'
    if re.search(r'\b(checkin|check-in|checkins|mood|sleep quality|stress level)\b', q_lower):
        return 'checkins'
    if re.search(r'\b(goal|goals|objective|target|targets)\b', q_lower):
        return 'goals'
    if re.search(r'\b(clinical note|notes|assessment|diagnosis)\b', q_lower):
        return 'notes'
    return 'general'


def generate_qna_answer(question: str, transcript_id: str, use_cache: bool = True) -> Dict:
    """
    Generate QnA answer with hybrid intelligence:
    - Direct clinical EHR database lookup (medications, prescriptions, appointments, check-ins)
    - ChromaDB Vector RAG over session transcripts with guardrails and confidence threshold.
    """
    cleaned_q = (question or "").strip()
    cache_key = hashlib.md5(f"{cleaned_q.lower()}:{transcript_id}".encode()).hexdigest()

    # Check cache if enabled
    if use_cache and cache_key in qna_cache:
        result = qna_cache[cache_key].copy()
        result['cache_hit'] = True
        return result

    # Check clinical query intent & patient resolution
    intent = _detect_clinical_intent(cleaned_q)
    matched_patient = _resolve_patient_from_query(cleaned_q)

    # 1. Handle patient medications inquiry
    if intent == 'medications' and matched_patient:
        p_user = matched_patient.get('username')
        p_name = matched_patient.get('name') or p_user
        meds = []
        if db is not None:
            try:
                meds = db.get_patient_medications(p_user)
            except Exception as e:
                log.warning(f"Error fetching meds for {p_user}: {e}")

        if meds:
            lines = [f"Prescribed Medications for **{p_name}** (Patient ID: `{p_user}`):\n"]
            sources = []
            for i, m in enumerate(meds, 1):
                m_name = m.get('medication_name') or m.get('name', 'Medication')
                dosage = m.get('dosage', 'Standard dose')
                freq = m.get('frequency', 'As directed')
                instr = m.get('instructions', 'Take as prescribed.')
                doctor = m.get('prescribed_by', 'Treating Clinician')
                lines.append(f"{i}. **{m_name}** — `{dosage}`\n   • **Frequency:** {freq}\n   • **Instructions:** {instr}\n   • **Prescribed by:** {doctor}")
                sources.append({
                    "index": i,
                    "chunk": f"EHR Prescription Record [{m_name}]: Dosage: {dosage}, Frequency: {freq}, Instructions: {instr}, Prescribed by: {doctor}",
                    "confidence": 1.0
                })
            answer_text = "\n\n".join(lines)
            res = {
                'answer': answer_text,
                'raw_answer': answer_text,
                'sources': sources,
                'warnings': [],
                'cache_hit': False
            }
            qna_cache[cache_key] = res.copy()
            return res
        else:
            answer_text = f"Patient **{p_name}** (Patient ID: `{p_user}`) is registered in the system, but currently has **no active prescriptions or medications recorded** in the Prescriptions & Meds database.\n\nClinicians can prescribe or assign medications for this patient via the **Prescriptions & Meds** section in the navigation sidebar."
            res = {
                'answer': answer_text,
                'raw_answer': answer_text,
                'sources': [{
                    "index": 1,
                    "chunk": f"EHR Clinical Database: Verified patient {p_name} ({p_user}) has no active prescriptions on file.",
                    "confidence": 0.95
                }],
                'warnings': [],
                'cache_hit': False
            }
            qna_cache[cache_key] = res.copy()
            return res

    # 2. Handle patient appointments inquiry
    if intent == 'appointments' and matched_patient:
        p_user = matched_patient.get('username')
        p_name = matched_patient.get('name') or p_user
        appts = []
        if db is not None:
            try:
                appts = db.db_list_appointments(p_user)
            except Exception as e:
                log.warning(f"Error fetching appts: {e}")

        if appts:
            lines = [f"Scheduled Appointments for **{p_name}** (Patient ID: `{p_user}`):\n"]
            sources = []
            for i, a in enumerate(appts, 1):
                dt = a.get('appointment_date', 'N/A')
                tm = a.get('appointment_time', 'N/A')
                atype = a.get('appointment_type', 'Clinical Session')
                status = a.get('status', 'scheduled')
                notes = a.get('notes', '')
                notes_str = f"\n   • **Notes:** {notes}" if notes else ""
                lines.append(f"{i}. **{atype}** on **{dt} at {tm}**\n   • **Status:** {status.capitalize()}{notes_str}")
                sources.append({
                    "index": i,
                    "chunk": f"Appointment Registry: {atype} on {dt} at {tm} for {p_name}. Status: {status}. Notes: {notes}",
                    "confidence": 1.0
                })
            answer_text = "\n\n".join(lines)
            res = {
                'answer': answer_text,
                'raw_answer': answer_text,
                'sources': sources,
                'warnings': [],
                'cache_hit': False
            }
            qna_cache[cache_key] = res.copy()
            return res
        else:
            answer_text = f"Patient **{p_name}** (Patient ID: `{p_user}`) currently has no scheduled appointments in the calendar system.\n\nYou can book a new appointment on the **Appointments** page."
            res = {
                'answer': answer_text,
                'raw_answer': answer_text,
                'sources': [{
                    "index": 1,
                    "chunk": f"Appointment Registry: No appointments on file for {p_name} ({p_user}).",
                    "confidence": 0.95
                }],
                'warnings': [],
                'cache_hit': False
            }
            qna_cache[cache_key] = res.copy()
            return res

    # 3. Handle patient check-ins inquiry
    if intent == 'checkins' and matched_patient:
        p_user = matched_patient.get('username')
        p_name = matched_patient.get('name') or p_user
        checkins = []
        if db is not None:
            try:
                checkins = db.get_patient_checkins(p_user)
            except Exception as e:
                log.warning(f"Error fetching checkins: {e}")

        if checkins:
            lines = [f"Recent Check-ins for **{p_name}** (Patient ID: `{p_user}`):\n"]
            sources = []
            for i, c in enumerate(checkins[:5], 1):
                mood = c.get('mood_score', 'N/A')
                sleep = c.get('sleep_quality', 'N/A')
                stress = c.get('stress_level', 'N/A')
                c_notes = c.get('notes', '')
                c_date = c.get('created_at', '')
                if 'T' in c_date:
                    c_date = c_date.split('T')[0]
                lines.append(f"{i}. Date: **{c_date}** — Mood: {mood}/10, Sleep: {sleep}, Stress: {stress}\n   • **Notes:** {c_notes or 'None'}")
                sources.append({
                    "index": i,
                    "chunk": f"Patient Check-in on {c_date}: Mood {mood}/10, Sleep: {sleep}, Stress: {stress}. Notes: {c_notes}",
                    "confidence": 1.0
                })
            answer_text = "\n\n".join(lines)
            res = {
                'answer': answer_text,
                'raw_answer': answer_text,
                'sources': sources,
                'warnings': [],
                'cache_hit': False
            }
            qna_cache[cache_key] = res.copy()
            return res

    # 4. Handle patient goals inquiry
    if intent == 'goals' and matched_patient:
        p_user = matched_patient.get('username')
        p_name = matched_patient.get('name') or p_user
        goals = []
        if db is not None:
            try:
                goals = db.get_patient_goals(p_user)
            except Exception as e:
                log.warning(f"Error fetching goals: {e}")

        if goals:
            lines = [f"Therapy Goals for **{p_name}** (Patient ID: `{p_user}`):\n"]
            sources = []
            for i, g in enumerate(goals, 1):
                title = g.get('title', 'Goal')
                cat = g.get('category', 'General')
                status = g.get('status', 'pending')
                lines.append(f"{i}. **{title}** ({cat}) — Status: **{status.capitalize()}**")
                sources.append({
                    "index": i,
                    "chunk": f"Patient Goal: {title} [{cat}] - Status: {status}",
                    "confidence": 1.0
                })
            answer_text = "\n\n".join(lines)
            res = {
                'answer': answer_text,
                'raw_answer': answer_text,
                'sources': sources,
                'warnings': [],
                'cache_hit': False
            }
            qna_cache[cache_key] = res.copy()
            return res

    # 5. Patient demographics / full patient details (patient-profile RAG index).
    #    Not cached: profiles can change between questions.
    try:
        profile_res = _profile_answer(cleaned_q, matched_patient)
        if profile_res is not None:
            return profile_res
    except Exception as e:
        log.warning(f"Profile QnA failed, falling back to transcript RAG: {e}")

    if rag is None:
        return {
            'answer': 'RAG module not available.',
            'sources': [],
            'warnings': ['RAG system not initialized.'],
            'cache_hit': False
        }
    
    try:
        # 1. Retrieve relevant chunks from ChromaDB
        chunks_with_scores = rag.query_chromadb(cleaned_q, transcript_id, top_k=3)
        
        if not chunks_with_scores:
            # If user asked about medications without naming a patient, provide clinical database options
            if intent == 'medications':
                all_pts = []
                if db and hasattr(db, 'get_all_patients_summary'):
                    try:
                        all_pts = db.get_all_patients_summary() or []
                    except Exception:
                        pass
                pts_with_meds = [p for p in all_pts if p.get('medications') and len(p.get('medications')) > 0]
                if pts_with_meds:
                    patient_list_str = "\n".join([f"• **{p.get('name')}** ({len(p.get('medications'))} medication(s))" for p in pts_with_meds])
                    ans = f"I couldn't find medications mentioned in the active session transcript. However, the following patients have prescribed medications on file:\n\n{patient_list_str}\n\nPlease ask with a specific patient name (e.g., 'What is the medicines of Srujan J K Upadhya?')."
                    return {
                        'answer': ans,
                        'sources': [{
                            'index': 1,
                            'chunk': 'Clinical Database: Active prescription registry lookup.',
                            'confidence': 0.95
                        }],
                        'warnings': ['No transcript mentions found; clinical database queried.'],
                        'cache_hit': False
                    }

            return {
                'answer': "I couldn't find relevant information in the therapy session transcript. Please ensure a transcript is loaded on the Transcript page, or ask about a registered patient's records (e.g., 'What is the medicines of Srujan J K Upadhya?').",
                'sources': [],
                'warnings': ['No relevant chunks found in transcript.'],
                'cache_hit': False
            }

                # 2. Rerank retrieved chunks to improve precision (lightweight lexical reranker)
        warnings = []
        try:
            try:
                # Use reranker if available
                chunks_with_scores = rag.rerank_chunks(question, chunks_with_scores)
            except Exception:
                # If reranker isn't present or fails, fall back to original ordering
                pass

            best_confidence = chunks_with_scores[0][1] if chunks_with_scores else 0.0
            if best_confidence < rag.CONFIDENCE_THRESHOLD:
                # Short questions score low against a whole chunk, so check single sentences too.
                _, weak_sources = rag.build_context_prompt(chunks_with_scores)
                sentence_answer = rag.answer_from_chunks(question, chunks_with_scores, min_score=0.35)
                if sentence_answer:
                    res = {'answer': sentence_answer, 'raw_answer': sentence_answer, 'sources': weak_sources,
                           'warnings': ['Answered from the best-matching sentence in the session (local model).'],
                           'cache_hit': False}
                    qna_cache[cache_key] = res.copy()
                    return res
                # Nothing in the session is close to the question: say so instead of pasting unrelated text.
                return {
                    'answer': 'This information is not mentioned in the session transcript.',
                    'sources': weak_sources,
                    'warnings': [f'Low confidence ({best_confidence:.0%}): no part of the session matches this question.'],
                    'cache_hit': False,
                }

            # 3. Build context prompt from (possibly reranked) chunks
            context_prompt, sources = rag.build_context_prompt(chunks_with_scores)
        except Exception as e:
            log.warning(f"Rerank/build context failed: {e}")
            context_prompt, sources = rag.build_context_prompt(chunks_with_scores)
        
        # 4. Prepare system prompt with guardrails
        system_prompt = """You are a healthcare AI assistant specialized in analyzing therapy session transcripts.

IMPORTANT GUARDRAILS:
1. Only answer questions based on the provided therapy session context.
2. Do NOT provide medical diagnoses or prescriptions.
3. Do NOT reveal or request personally identifiable information (PII).
4. If asked about information not in the session, clearly state: "This information is not mentioned in the session."
5. Be empathetic, concise, and professional.
6. Always cite which part of the session your answer comes from.

Remember: You are assisting licensed therapists, not replacing clinical judgment."""
        
        # 5. Call Azure OpenAI GPT to generate answer
        user_message = f"Based on this therapy session:\n\n{context_prompt}\n\nQuestion: {question}\n\nProvide a concise, evidence-based answer that cites the session."
        
        # Try Azure OpenAI SDK first, otherwise fall back to openai package, otherwise offline fallback
        answer = None
        try:
            if not ai_integration.cloud_llm_enabled():
                # cloud LLM is off, so answer from the retrieved text
                raise RuntimeError("cloud LLM disabled (USE_CLOUD_LLM is not true)")
            # Prefer azure.ai.openai if available; import dynamically to avoid static import errors
            try:
                azure_openai_mod = importlib.import_module("azure.ai.openai")
                # Try to find a client class under common names used in different SDK versions
                AzureClientClass = getattr(azure_openai_mod, "AzureOpenAI", None) or getattr(azure_openai_mod, "OpenAI", None) or getattr(azure_openai_mod, "OpenAIClient", None)
                if AzureClientClass is None:
                    raise ImportError("Azure OpenAI client class not found in azure.ai.openai")

                client = AzureClientClass(
                    api_key=os.getenv("AZURE_OPENAI_KEY"),
                    api_version=os.getenv("AZURE_OPENAI_API_VERSION", "2024-02-15-preview"),
                    azure_endpoint=os.getenv("AZURE_OPENAI_ENDPOINT")
                )
                deployment_name = os.getenv("AZURE_OPENAI_DEPLOYMENT_GPT", "gpt-4")

                # Try common calling patterns for different SDK variants
                try:
                    response = client.chat.completions.create(
                        model=deployment_name,
                        messages=[
                            {"role": "system", "content": system_prompt},
                            {"role": "user", "content": user_message}
                        ],
                        temperature=0.7,
                        max_tokens=512,
                        top_p=0.95
                    )
                    # new-style response
                    answer = response.choices[0].message.content
                except Exception:
                    # alternative client method shape
                    resp = client.chat.create(
                        deployment_name=deployment_name,
                        messages=[
                            {"role": "system", "content": system_prompt},
                            {"role": "user", "content": user_message}
                        ],
                        temperature=0.7,
                        max_tokens=512,
                        top_p=0.95
                    )
                    try:
                        answer = resp.choices[0].message.content
                    except Exception:
                        answer = resp.choices[0].text if getattr(resp, "choices", None) else ''

            except Exception:
                # Try the openai package (non-Azure) with support for both openai >= 1.0.0 and < 1.0.0
                import openai
                api_key = os.getenv('OPENAI_API_KEY')
                model_name = os.getenv('OPENAI_MODEL', 'gpt-4')
                if hasattr(openai, "OpenAI"):
                    client = openai.OpenAI(api_key=api_key)
                    resp = client.chat.completions.create(
                        model=model_name,
                        messages=[
                            {"role": "system", "content": system_prompt},
                            {"role": "user", "content": user_message}
                        ],
                        temperature=0.7,
                        max_tokens=512,
                    )
                    answer = resp.choices[0].message.content
                else:
                    if api_key:
                        openai.api_key = api_key
                    resp = openai.ChatCompletion.create(
                        model=model_name,
                        messages=[
                            {"role": "system", "content": system_prompt},
                            {"role": "user", "content": user_message}
                        ],
                        temperature=0.7,
                        max_tokens=512,
                        top_p=0.95
                    )
                    try:
                        answer = resp.choices[0].message.content
                    except Exception:
                        answer = resp.choices[0].text if resp.choices else ''

        except Exception as e:
            if ai_integration.cloud_llm_enabled():
                log.warning(f"OpenAI call failed; using offline fallback: {e}")
            # answer with the best-matching sentences
            answer = rag.answer_from_chunks(question, chunks_with_scores) or (
                f"Based on the session context: {sources[0]['chunk'][:300]}... Please review the full session for complete details.")
        
        # 6. Apply guardrails to check for hallucinations/PII
        raw_answer, guardrail_warnings = rag.apply_guardrails(question, answer)
        warnings.extend(guardrail_warnings)

        # 7. Post-process to create a paragraph-style answer from sources
        try:
            paragraph_answer = rag.stitch_paragraph_from_sources(sources)
            # Also strip timestamps/labels from the raw LLM answer if present
            try:
                cleaned_raw = rag.strip_timestamps_and_labels(raw_answer)
            except Exception:
                cleaned_raw = raw_answer

            # Prefer the cleaned raw answer when it is concise and meaningful; otherwise prefer the stitched paragraph
            if cleaned_raw and len(cleaned_raw) > 40 and not any(t in cleaned_raw for t in ['[00:', '[0', 'Therapist:', 'Client:']):
                final_answer = cleaned_raw
            else:
                final_answer = paragraph_answer or cleaned_raw or raw_answer
        except Exception:
            final_answer = raw_answer

        result = {
            'answer': final_answer,
            'raw_answer': raw_answer,
            'sources': sources,
            'warnings': warnings,
            'cache_hit': False
        }
        
        # Cache the result
        qna_cache[cache_key] = result.copy()
        result['cache_hit'] = False
        
        return result
    
    except Exception as e:
        log.exception("Error generating QnA answer")
        return {
            'answer': f'Error generating answer: {str(e)}',
            'sources': [],
            'warnings': [f'Backend error: {str(e)}'],
            'cache_hit': False
        }


# In-memory dictionary of issued demo tokens -> user details
_issued_tokens = {}


def register_routes(app):
    try:
        from pymongo.errors import PyMongoError
        from fastapi.responses import JSONResponse

        @app.exception_handler(PyMongoError)
        async def _mongo_unreachable(request, exc):
            """A dropped MongoDB connection should read as 'try again', not as a bare 500."""
            log.warning("MongoDB error on %s: %s", request.url.path, exc)
            return JSONResponse(status_code=503, content={
                'detail': 'The database is temporarily unreachable. Please try again in a moment.'})
    except ImportError:
        pass

    @app.middleware('http')
    async def ensure_db_connection(request, call_next):
        """Reconnect to MongoDB if the startup attempt failed. Many endpoints only check
        `if not db` and the mongo helpers return [] while disconnected, so without this a
        failed first connect makes every patient/message list look empty until restart.
        is_connected() is instant when connected and retries at most once per minute."""
        if db and request.url.path.startswith('/api'):
            from starlette.concurrency import run_in_threadpool
            await run_in_threadpool(db.is_connected)
        return await call_next(request)

    @app.get('/health')
    def health():
        """Health check endpoint"""
        connected = bool(db and db.is_connected())
        diag = {} if connected else (db.status() if db and hasattr(db, 'status') else {})
        return {'status': 'healthy', 'database': 'connected' if connected else 'disconnected', 'database_diagnostics': diag, 'otp': {'enabled': otp.otp_enabled(), 'smtp_configured': otp.smtp_configured(), 'admin_email_set': bool(os.getenv('APP_EMAIL', '').strip()), 'last_send': otp.last_send}, 'available_endpoints': ['/api/login', '/api/register', '/api/summary', '/api/entities', '/api/soap', '/api/birp', '/api/transcribe', '/api/upload', '/api/ingest', '/api/qna', '/api/lab-report', '/api/appointments', '/api/appointments/match', '/api/appointments/{id}/link', '/api/note-assist', '/api/risk-flags', '/api/medications', '/api/patient/appointments', '/api/patient/checkins', '/api/patient/goals', '/api/patient/medications', '/api/therapist/checkins', '/ws/transcribe']}

    @app.post('/api/login')
    def api_login(req: LoginRequest):
        """Validate credentials, check lockout, verify portal role, and issue a cryptographic JWT."""
        # 1. Check brute-force lockout
        if security:
            security.check_account_lockout(req.username)

        # 2. Check credentials
        user = _check_login(req.username, req.password)
        if not user:
            attempts = security.record_failed_login(req.username) if security else 1
            if db and db.is_connected():
                db.log_security_event("LOGIN_FAILED", username=req.username, details=f"Failed password. Consecutive attempts: {attempts}")
            remaining = max(0, 5 - attempts)
            detail = "Invalid username or password."
            if remaining > 0 and remaining < 4:
                detail += f" ({remaining} attempts remaining before temporary lockout)"
            raise HTTPException(status_code=401, detail=detail)

        # 3. Enforce strict portal separation
        if req.portal in ["admin", "therapist"] and user.get("role") == "patient":
            if db and db.is_connected():
                db.log_security_event("UNAUTHORIZED_PORTAL_ATTEMPT", username=user["username"], role="patient", details="Patient tried to sign in to Admin/Clinical Portal")
            raise HTTPException(
                status_code=403,
                detail="Access Denied: This portal is restricted to authorized clinical staff and therapists. Please switch to the Client Portal."
            )
        if req.portal in ["patient", "client"] and user.get("role") == "therapist":
            if db and db.is_connected():
                db.log_security_event("UNAUTHORIZED_PORTAL_ATTEMPT", username=user["username"], role="therapist", details="Clinician tried to sign in to Client Portal")
            raise HTTPException(
                status_code=403,
                detail="Notice: Clinical staff must sign in via the Staff & Clinical Portal."
            )

        # 4. Second factor: e-mail a one-time code (patients and staff) unless OTP is off.
        if otp.otp_enabled():
            email = os.getenv("APP_EMAIL", "").strip() if user.get("id") == "env-admin" else (user.get("email") or "")
            if not otp.is_valid_email(email):
                raise HTTPException(
                    status_code=400,
                    detail="This account has no email address on file for the verification code. "
                           "Ask the clinic administrator to add one." if user.get("id") != "env-admin"
                           else "Set APP_EMAIL on the server so the administrator can receive verification codes.")
            try:
                ch = otp.start("login", email, subject=user["username"], data={"user": user})
            except otp.OtpError as e:
                raise HTTPException(status_code=e.status, detail=e.message)
            return {'otp_required': True, **ch}

        return _complete_login(user)

    def _complete_login(user: dict) -> dict:
        """Reset the lockout counter, audit, and issue the signed session token."""
        if security:
            security.reset_failed_login(user['username'])
        if db and db.is_connected():
            db.log_security_event("LOGIN_SUCCESS", username=user["username"], role=user.get("role", "therapist"), details="Authorized sign-in")

        # Create cryptographically signed JWT token (24h expiry)
        token_payload = {
            'sub': user.get('id', user['username']),
            'username': user['username'],
            'name': user.get('name', user['username']),
            'role': user.get('role', 'therapist')
        }
        token = security.create_jwt_token(token_payload) if security else secrets.token_hex(16)
        _issued_tokens[token] = user
        return {
            'token': token,
            'username': user['username'],
            'name': user.get('name', user['username']),
            'role': user.get('role', 'therapist')
        }

    @app.post('/api/login/verify-otp')
    def api_login_verify_otp(req: OtpVerifyRequest):
        """Second step of sign-in: exchange the e-mailed code for the session token."""
        try:
            done = otp.verify(req.challenge_id, req.code, "login")
        except otp.OtpError as e:
            raise HTTPException(status_code=e.status, detail=e.message)
        user = done["data"]["user"]
        if db and db.is_connected():
            db.log_security_event("OTP_VERIFIED", username=user["username"], role=user.get("role", "therapist"), details="Login code accepted")
        return _complete_login(user)

    @app.post('/api/login/resend-otp')
    def api_login_resend_otp(req: OtpResendRequest):
        try:
            return otp.resend(req.challenge_id)
        except otp.OtpError as e:
            raise HTTPException(status_code=e.status, detail=e.message)

    @app.get('/api/security/audit-logs')
    def api_security_audit_logs(authorization: Optional[str] = Header(None)):
        """Return security audit logs for administrators and clinical staff."""
        _require_staff(authorization)
        if not db:
            return {'logs': []}
        return {'logs': db.get_security_audit_logs(limit=50)}

    @app.get('/api/admin/patients')
    def api_admin_patients(authorization: Optional[str] = Header(None)):
        """Return all registered patients with their clinical summaries for the Admin/Clinician Dashboard."""
        _require_staff(authorization)
        if not db:
            return {'patients': []}
        return {'patients': db.get_all_patients_summary()}


    @app.put('/api/patients/{username}/profile')
    def api_update_patient_profile(username: str, req: PatientProfile):
        """Clinician adds / corrects a patient's demographic details (e.g. for patients who
        registered before profiles existed). Only provided fields change."""
        if not db or not db.is_connected():
            raise HTTPException(status_code=503, detail='Database service not available')
        try:
            clean = pp.normalize_profile({k: v for k, v in req.dict().items() if v not in (None, "")})
        except ValueError as ve:
            raise HTTPException(status_code=400, detail=str(ve))
        updated = db.update_patient_profile(username, clean)
        if updated is None:
            raise HTTPException(status_code=404, detail='Patient not found')
        db.log_security_event("PATIENT_PROFILE_UPDATED", username=username, role="therapist",
                              details=f"Updated profile fields: {', '.join(sorted(clean)) or 'none'}")
        _sync_patient_index()
        return {'username': username, 'profile': updated, 'age': pp.current_age(updated)}

    def _patient_username_from_token(authorization: Optional[str]) -> str:
        """The signed-in patient's username, taken from the Bearer token (never from the URL)."""
        payload = security.get_current_user_from_header(authorization) if security else None
        if not payload or not payload.get('username'):
            raise HTTPException(status_code=401, detail='Please sign in again.')
        if payload.get('role') != 'patient':
            raise HTTPException(status_code=403, detail='Only patients can edit their own profile here.')
        return str(payload['username']).lower().strip()

    @app.get('/api/patient/profile')
    def api_get_my_profile(authorization: Optional[str] = Header(None)):
        """A signed-in patient reads their own profile."""
        username = _patient_username_from_token(authorization)
        if not db or not db.is_connected():
            raise HTTPException(status_code=503, detail='Database service not available')
        user = db.get_db().users.find_one({'username': username, 'role': 'patient'}, {'profile': 1, 'name': 1, 'email': 1, 'photo': 1})
        if not user:
            raise HTTPException(status_code=404, detail='Patient not found')
        profile = user.get('profile') or {}
        return {'username': username, 'name': user.get('name', ''), 'email': user.get('email', ''),
                'profile': profile, 'photo': user.get('photo', ''), 'age': pp.current_age(profile)}

    @app.put('/api/patient/profile')
    def api_update_my_profile(req: PatientProfile, authorization: Optional[str] = Header(None)):
        """A signed-in patient adds or updates their own details. Only provided fields change."""
        username = _patient_username_from_token(authorization)
        if not db or not db.is_connected():
            raise HTTPException(status_code=503, detail='Database service not available')
        try:
            clean = pp.normalize_profile({k: v for k, v in req.dict().items() if v not in (None, "")})
        except ValueError as ve:
            raise HTTPException(status_code=400, detail=str(ve))
        updated = db.update_patient_profile(username, clean)
        if updated is None:
            raise HTTPException(status_code=404, detail='Patient not found')
        db.log_security_event("PATIENT_PROFILE_UPDATED", username=username, role="patient",
                              details=f"Patient updated own profile fields: {', '.join(sorted(clean)) or 'none'}")
        _sync_patient_index()
        return {'username': username, 'profile': updated, 'age': pp.current_age(updated)}

    class PhotoRequest(BaseModel):
        photo: str = ""   # data:image/jpeg|png|webp;base64,...  (empty string removes the picture)

    def _user_from_token(authorization: Optional[str]) -> Dict:
        payload = security.get_current_user_from_header(authorization) if security else None
        if not payload or not payload.get('username'):
            raise HTTPException(status_code=401, detail='Please sign in again.')
        return payload

    @app.put('/api/me/photo')
    def api_update_my_photo(req: PhotoRequest, authorization: Optional[str] = Header(None)):
        """Any signed-in user (patient or clinician) sets or removes their own profile picture."""
        username = str(_user_from_token(authorization)['username']).lower().strip()
        if not db or not db.is_connected():
            raise HTTPException(status_code=503, detail='Database service not available')
        photo = (req.photo or "").strip()
        if photo:
            m = re.fullmatch(r"data:image/(jpeg|png|webp);base64,([A-Za-z0-9+/=]+)", photo)
            if not m:
                raise HTTPException(status_code=400, detail='Photo must be a JPEG, PNG or WebP image.')
            if len(photo) > 400_000:
                raise HTTPException(status_code=413, detail='Photo is too large. Please choose a smaller image.')
            try:
                import base64 as _b64
                _b64.b64decode(m.group(2), validate=True)
            except Exception:
                raise HTTPException(status_code=400, detail='Photo data is not valid.')
        if not db.set_user_photo(username, photo):
            raise HTTPException(status_code=404, detail='Account not found')
        db.log_security_event("PROFILE_PHOTO_UPDATED", username=username,
                              details="Profile picture removed" if not photo else "Profile picture updated")
        return {'username': username, 'photo': photo}

    class DoctorProfile(BaseModel):
        title: Optional[str] = None
        specialty: Optional[str] = None
        qualifications: Optional[str] = None
        license_number: Optional[str] = None
        experience_years: Optional[int] = None
        clinic_name: Optional[str] = None
        phone: Optional[str] = None
        languages: Optional[str] = None
        working_hours: Optional[str] = None
        bio: Optional[str] = None

    @app.get('/api/doctor/profile')
    def api_get_doctor_profile(authorization: Optional[str] = Header(None)):
        """A signed-in clinician reads their own professional profile."""
        payload = _user_from_token(authorization)
        if payload.get('role') == 'patient':
            raise HTTPException(status_code=403, detail='Clinical staff only.')
        if not db or not db.is_connected():
            raise HTTPException(status_code=503, detail='Database service not available')
        rec = db.get_doctor_profile(payload['username'])
        if not rec:
            raise HTTPException(status_code=404, detail='Your clinician account was not found in the database.')
        return rec

    @app.put('/api/doctor/profile')
    def api_update_doctor_profile(req: DoctorProfile, authorization: Optional[str] = Header(None)):
        """A signed-in clinician updates their own professional profile. Only provided fields change."""
        payload = _user_from_token(authorization)
        if payload.get('role') == 'patient':
            raise HTTPException(status_code=403, detail='Clinical staff only.')
        if not db or not db.is_connected():
            raise HTTPException(status_code=503, detail='Database service not available')
        try:
            clean = dr.normalize_doctor_profile({k: v for k, v in req.dict().items() if v not in (None, "")})
        except ValueError as ve:
            raise HTTPException(status_code=400, detail=str(ve))
        merged = db.update_doctor_profile(payload['username'], clean)
        if merged is None:
            raise HTTPException(status_code=404, detail='Your clinician account was not found in the database.')
        db.log_security_event("DOCTOR_PROFILE_UPDATED", username=payload['username'], role="therapist",
                              details=f"Updated profile fields: {', '.join(sorted(clean)) or 'none'}")
        return {'username': payload['username'], 'profile': merged}

    # ── Patient documents (lab reports etc.) ────────────────────────────────
    MAX_DOC_BYTES = 5 * 1024 * 1024

    def _sniff_document_type(data: bytes):
        """(mime, extension) from the file's own bytes; None if not an accepted type."""
        if data[:5] == b'%PDF-':
            return 'application/pdf', 'pdf'
        if data[:8] == b'\x89PNG\r\n\x1a\n':
            return 'image/png', 'png'
        if data[:3] == b'\xff\xd8\xff':
            return 'image/jpeg', 'jpg'
        if data[:4] == b'RIFF' and data[8:12] == b'WEBP':
            return 'image/webp', 'webp'
        try:
            data.decode('utf-8')
            if b'\x00' not in data:
                return 'text/plain; charset=utf-8', 'txt'
        except UnicodeDecodeError:
            pass
        return None

    def _staff_from_token(authorization: Optional[str]) -> str:
        payload = security.get_current_user_from_header(authorization) if security else None
        if not payload or not payload.get('username'):
            raise HTTPException(status_code=401, detail='Please sign in again.')
        if payload.get('role') == 'patient':
            raise HTTPException(status_code=403, detail='Clinical staff only.')
        return str(payload['username'])

    def _document_response(doc: Dict, download: bool = False) -> Response:
        name = re.sub(r'[^A-Za-z0-9._ -]', '_', doc.get('filename') or 'document')[:100]
        return Response(content=doc['data'], media_type=doc.get('content_type') or 'application/octet-stream',
                        headers={'Content-Disposition': f'{"attachment" if download else "inline"}; filename="{name}"',
                                 'X-Content-Type-Options': 'nosniff',
                                 'Content-Security-Policy': "default-src 'none'; style-src 'unsafe-inline'; img-src data:"})

    def _require_db():
        if not db or not db.is_connected():
            raise HTTPException(status_code=503, detail='Database service not available')

    @app.get('/api/patient/documents')
    def api_list_my_documents(authorization: Optional[str] = Header(None)):
        username = _patient_username_from_token(authorization)
        _require_db()
        return {'documents': db.list_patient_documents(username)}

    @app.get('/api/patient/documents/{doc_id}/file')
    def api_download_my_document(doc_id: str, authorization: Optional[str] = Header(None)):
        username = _patient_username_from_token(authorization)
        _require_db()
        doc = db.get_patient_document(doc_id)
        if not doc or doc.get('username') != username:
            raise HTTPException(status_code=404, detail='Document not found')
        return _document_response(doc, download=True)

    @app.get('/api/patients/{username}/documents')
    def api_staff_list_documents(username: str, authorization: Optional[str] = Header(None)):
        """Clinician views the lab reports a patient has uploaded."""
        _staff_from_token(authorization)
        _require_db()
        return {'documents': db.list_patient_documents(username)}

    @app.get('/api/patients/{username}/documents/{doc_id}/file')
    def api_staff_download_document(username: str, doc_id: str, authorization: Optional[str] = Header(None)):
        staff = _staff_from_token(authorization)
        _require_db()
        doc = db.get_patient_document(doc_id)
        if not doc or doc.get('username') != username.lower().strip():
            raise HTTPException(status_code=404, detail='Document not found')
        db.log_security_event("PATIENT_DOCUMENT_VIEWED", username=staff, role="therapist",
                              details=f"Viewed {doc_id} of {username}")
        return _document_response(doc)

    @app.post('/api/patients/{username}/documents')
    def api_staff_upload_document(username: str, file: UploadFile = File(...), title: str = Form(""),
                                  authorization: Optional[str] = Header(None)):
        """A clinician uploads a lab report (PDF, image or text, up to 5 MB) to a patient's profile."""
        staff = _staff_from_token(authorization)
        _require_db()
        patient = username.lower().strip()
        if not db.get_db().users.find_one({'username': patient, 'role': 'patient'}, {'_id': 1}):
            raise HTTPException(status_code=404, detail='Patient not found')
        data = file.file.read(MAX_DOC_BYTES + 1)
        if not data:
            raise HTTPException(status_code=400, detail='That file is empty.')
        if len(data) > MAX_DOC_BYTES:
            raise HTTPException(status_code=413, detail='File is too large. The limit is 5 MB.')
        kind = _sniff_document_type(data)
        if not kind:
            raise HTTPException(status_code=400, detail='Please upload a PDF, JPEG, PNG, WebP or plain-text file.')
        mime, ext = kind
        base = os.path.splitext(os.path.basename(file.filename or 'lab-report'))[0] or 'lab-report'
        doc = db.add_patient_document(patient, f"{base}.{ext}", mime, data, title=title, uploaded_by=staff)
        db.log_security_event("PATIENT_DOCUMENT_UPLOADED", username=staff, role="therapist",
                              details=f"Uploaded {doc['filename']} ({doc['size']} bytes) for {patient}")
        return doc

    @app.delete('/api/patients/{username}/documents/{doc_id}')
    def api_staff_delete_document(username: str, doc_id: str, authorization: Optional[str] = Header(None)):
        staff = _staff_from_token(authorization)
        _require_db()
        if not db.delete_patient_document(doc_id, username):
            raise HTTPException(status_code=404, detail='Document not found')
        db.log_security_event("PATIENT_DOCUMENT_DELETED", username=staff, role="therapist",
                              details=f"Deleted {doc_id} of {username}")
        return {'deleted': doc_id}

    @app.post('/api/auth/forgot-password')
    def api_forgot_password(req: ForgotPasswordRequest):
        """Initiate password recovery for a patient or clinical staff member."""
        if not db or not db.is_connected():
            raise HTTPException(status_code=503, detail='Database service not available')

        clean_ident = (req.identifier or '').strip()
        if not clean_ident:
            raise HTTPException(status_code=400, detail='Username or email is required')

        user = db.find_user_by_identifier(clean_ident)
        if not user:
            exp_user = os.getenv('APP_USERNAME', 'admin')
            if clean_ident.lower() == exp_user.lower():
                user = {
                    'username': exp_user,
                    'name': 'Clinical Administrator',
                    'role': 'therapist',
                    'email': 'admin@clinic.com'
                }

        if not user:
            raise HTTPException(
                status_code=404,
                detail='No registered account found matching that username or email address.'
            )

        import random
        code = f'{random.randint(100000, 999999)}'
        username = user['username']
        db.store_reset_code(username, code, expiry_minutes=15)

        raw_email = user.get('email') or ''
        if '@' in raw_email:
            parts = raw_email.split('@')
            p = parts[0]
            masked_p = p[0] + '***' + p[-1] if len(p) > 2 else '***'
            masked_email = f'{masked_p}@{parts[1]}'
        else:
            masked_email = 'your registered email'

        # No e-mail/SMS provider is wired up yet, so the code is delivered through the server log.
        # It is only echoed back to the caller when RESET_CODE_IN_RESPONSE=true (local demos).
        log.warning("Password reset code for %s: %s (valid 15 minutes)", username, code)

        if db and db.is_connected():
            db.log_security_event(
                'PASSWORD_RESET_REQUESTED',
                username=username,
                role=user.get('role', 'patient'),
                details=f'Password reset verification code generated for {username}'
            )

        response = {
            'success': True,
            'username': username,
            'masked_email': masked_email,
            'message': f'Verification code sent to {masked_email}.'
        }
        if os.getenv('RESET_CODE_IN_RESPONSE', 'false').lower() == 'true':
            response['code'] = code  # demo only: never enable in production
        return response

    @app.post('/api/auth/reset-password')
    def api_reset_password(req: ResetPasswordRequest):
        """Verify 6-digit recovery code and update user password."""
        if not db or not db.is_connected():
            raise HTTPException(status_code=503, detail='Database service not available')

        clean_ident = (req.identifier or '').strip()
        clean_code = (req.code or '').strip()
        new_pass = (req.new_password or '').strip()

        if not clean_ident or not clean_code or not new_pass:
            raise HTTPException(status_code=400, detail='Username/email, code, and new password are required')

        if len(new_pass) < 6:
            raise HTTPException(status_code=400, detail='New password must be at least 6 characters long')

        user = db.find_user_by_identifier(clean_ident)
        username = user['username'] if user else clean_ident.lower()

        valid = db.verify_and_clear_reset_code(username, clean_code)
        if not valid:
            raise HTTPException(status_code=400, detail='Invalid or expired verification code. Please request a new code.')

        success = db.reset_user_password(username, new_pass)
        if not success:
            raise HTTPException(status_code=500, detail='Failed to update password in database')

        if security:
            security.reset_failed_login(username)

        if db and db.is_connected():
            db.log_security_event(
                'PASSWORD_RESET_SUCCESS',
                username=username,
                role=user.get('role', 'patient') if user else 'user',
                details=f'Password successfully reset for {username}'
            )

        return {
            'success': True,
            'message': 'Password updated successfully! You can now sign in with your new password.'
        }

    def _validate_registration(req: RegisterRequest) -> dict:
        """Everything that can be checked before an account exists. Raises HTTPException."""
        if not db or not db.is_connected():
            raise HTTPException(status_code=503, detail="Database is unavailable right now, so new accounts can't be created. Please try again shortly.")
        clean_user = (req.username or "").strip()
        clean_pass = (req.password or "").strip()
        clean_name = (req.name or "").strip()
        if not clean_user or not clean_pass or not clean_name:
            raise HTTPException(status_code=400, detail="Full name, username, and password are required")

        # Security Policy: Only patients can self-register. Doctors and clinical staff accounts MUST be provisioned by Clinic Administration.
        requested_role = (req.role or "").lower().strip()
        if requested_role in ["therapist", "admin", "doctor", "clinician", "provider"]:
            db.log_security_event("UNAUTHORIZED_REGISTRATION_ATTEMPT", username=clean_user, details="Attempted public registration as clinical staff/doctor")
            raise HTTPException(
                status_code=403,
                detail="Security Violation: Doctor and Clinical staff accounts cannot be self-registered publicly. Accounts must be provisioned by Clinic Administration."
            )
        try:
            # Age (or date of birth), gender and phone are required for patients.
            profile = pp.normalize_profile(req.profile.dict() if req.profile else {}, require_core=True)
        except ValueError as ve:
            raise HTTPException(status_code=400, detail=str(ve))
        return {"username": clean_user, "password": clean_pass, "name": clean_name,
                "email": (req.email or "").strip(), "profile": profile}

    def _create_patient(data: dict) -> dict:
        try:
            user = db.create_user(
                username=data["username"],
                password=data["password"],
                name=data["name"],
                role="patient",  # forced: public sign-up is patients only
                email=data["email"],
                profile=data["profile"],
            )
            db.log_security_event("REGISTRATION", username=data["username"], role="patient", details="Patient self-registered via Client Gateway")
            _sync_patient_index()  # make the new patient searchable in QnA right away
            token_payload = {'sub': user['id'], 'username': user['username'], 'name': user['name'], 'role': 'patient'}
            token = security.create_jwt_token(token_payload) if security else secrets.token_hex(16)
            _issued_tokens[token] = user
            return {'token': token, 'username': user['username'], 'name': user['name'], 'role': 'patient'}
        except ValueError as ve:
            raise HTTPException(status_code=400, detail=str(ve))
        except Exception:
            log.exception("Registration error")
            raise HTTPException(status_code=500, detail="Failed to register user")

    @app.post('/api/register')
    def api_register(req: RegisterRequest):
        """Register a new patient account (patients only). With OTP on, this e-mails a code and
        the account is created by /api/register/verify-otp once the code is entered."""
        data = _validate_registration(req)
        if not otp.otp_enabled():
            return _create_patient(data)

        if not otp.is_valid_email(data["email"]):
            raise HTTPException(status_code=400, detail="A valid email address is required to receive your verification code.")
        # Fail early (before sending a code) if the name or email is already taken.
        if db.find_user_by_identifier(data["username"]) or db.find_user_by_identifier(data["email"]):
            raise HTTPException(status_code=400, detail="Username or email already registered")
        try:
            ch = otp.start("register", data["email"], subject=data["username"], data=data)
        except otp.OtpError as e:
            raise HTTPException(status_code=e.status, detail=e.message)
        return {'otp_required': True, **ch}

    @app.post('/api/register/verify-otp')
    def api_register_verify_otp(req: OtpVerifyRequest):
        """Create the patient account once the e-mailed code is correct."""
        try:
            done = otp.verify(req.challenge_id, req.code, "register")
        except otp.OtpError as e:
            raise HTTPException(status_code=e.status, detail=e.message)
        return _create_patient(done["data"])

    @app.post('/api/register/resend-otp')
    def api_register_resend_otp(req: OtpResendRequest):
        try:
            return otp.resend(req.challenge_id)
        except otp.OtpError as e:
            raise HTTPException(status_code=e.status, detail=e.message)

    @app.get('/api/notifications')
    def api_notifications(authorization: Optional[str] = Header(None)):
        """Reminders for the signed-in user (appointments and daily work), most urgent first."""
        payload = security.get_current_user_from_header(authorization) if security else None
        if not payload:
            raise HTTPException(status_code=401, detail="Sign in required")
        if not db or not db.is_connected():
            return {'notifications': [], 'count': 0}
        role, username = payload.get('role', 'therapist'), payload.get('username', '')
        try:
            if role == 'patient':
                items = reminders.build_reminders(
                    role, username, db.db_list_appointments(patient_username=username),
                    db.get_patient_goals(username), db.get_patient_checkins(username),
                    db.get_patient_medications(username))
            else:
                items = reminders.build_reminders(role, username, db.db_list_appointments(), [], [], [])
        except Exception:
            log.exception("Building notifications failed")
            raise HTTPException(status_code=500, detail="Could not load reminders")
        return {'notifications': items, 'count': len(items)}

    reminders.start_email_loop(db)  # no-op unless SMTP is configured

    @app.get('/api/me')
    def api_me(token: Optional[str] = None):
        """Return user profile for an active token."""
        if token and token in _issued_tokens:
            return _issued_tokens[token]
        return {'username': 'guest', 'role': 'guest'}

    @app.post('/api/summary')
    def api_summary(req: SummaryRequest):
        try:
            result = ai_integration.generate_summary(req.transcript, summary_type=req.summary_type)
            return {'summary': result}
        except Exception as e:
            log.exception("Error in /api/summary")
            raise HTTPException(status_code=500, detail=str(e))

    @app.post('/api/entities')
    def api_entities(req: EntitiesRequest):
        try:
            result = ai_integration.extract_key_entities(req.transcript)
            return {'entities': result}
        except Exception as e:
            log.exception("Error in /api/entities")
            raise HTTPException(status_code=500, detail=str(e))

    @app.post('/api/soap')
    def api_soap(req: EntitiesRequest):
        try:
            result = ai_integration.summarize_soap(req.transcript)
            return {'soap': result}
        except Exception as e:
            log.exception("Error in /api/soap")
            raise HTTPException(status_code=500, detail=str(e))

    @app.post('/api/birp')
    def api_birp(req: EntitiesRequest):
        try:
            result = ai_integration.summarize_birp(req.transcript)
            return {'birp': result}
        except Exception as e:
            log.exception("Error in /api/birp")
            raise HTTPException(status_code=500, detail=str(e))

    @app.post('/api/combined-note')
    def api_combined_note(req: EntitiesRequest):
        """Generate a single unified note containing BOTH SOAP and BIRP clinical documentation."""
        try:
            result = ai_integration.summarize_combined_soap_birp(req.transcript)
            return {'combined_note': result}
        except Exception as e:
            log.exception("Error in /api/combined-note")
            raise HTTPException(status_code=500, detail=str(e))

    @app.post('/api/lab-report')
    def api_lab_report(req: LabReportRequest):
        try:
            result = ai_integration.summarize_lab_report(req.report_text)
            return {'lab_report_summary': result}
        except Exception as e:
            log.exception("Error in /api/lab-report")
            raise HTTPException(status_code=500, detail=str(e))

    @app.post('/api/qna')
    def api_qna(req: QnARequest):
        """QnA endpoint: retrieve relevant context and generate answer using Azure OpenAI"""
        try:
            result = generate_qna_answer(req.question, req.transcript_id, req.use_cache)
            return result
        except Exception as e:
            log.exception("Error in /api/qna")
            raise HTTPException(status_code=500, detail=str(e))

    @app.post('/api/transcribe')
    def api_transcribe(file: UploadFile = File(...)):
        try:
            # Save uploaded file temporarily
            save_dir = os.path.join(os.getcwd(), 'uploads')
            os.makedirs(save_dir, exist_ok=True)
            dest = os.path.join(save_dir, os.path.basename(file.filename or 'upload'))
            with open(dest, 'wb') as f:
                shutil.copyfileobj(file.file, f)
            
            try:
                transcript = ai_integration.transcribe_audio(dest)
            except ai_integration.TranscriptionError as e:
                raise HTTPException(status_code=422, detail=str(e))
            finally:
                try:
                    os.remove(dest)  # never keep session audio on disk
                except OSError:
                    pass

            # Embed and store transcript in ChromaDB for RAG
            transcript_id = None
            if rag and transcript:
                try:
                    transcript_id = rag.embed_and_store_transcript(transcript, transcript_id=None)
                    log.info(f"Stored transcript embeddings with id: {transcript_id}")
                except Exception as rag_error:
                    log.warning(f"Failed to embed transcript: {rag_error}")

            return {'transcript': transcript, 'filename': file.filename, 'transcript_id': transcript_id}
        except HTTPException:
            raise
        except Exception as e:
            log.exception("Error in /api/transcribe")
            raise HTTPException(status_code=500, detail=str(e))

    @app.post('/api/upload')
    def api_upload(file: UploadFile = File(...)):
        try:
            save_dir = os.path.join(os.getcwd(), 'uploads')
            os.makedirs(save_dir, exist_ok=True)
            dest = os.path.join(save_dir, os.path.basename(file.filename or 'upload'))
            with open(dest, 'wb') as f:
                shutil.copyfileobj(file.file, f)
            return {'filename': file.filename, 'path': dest}
        except Exception as e:
            log.exception("Error in /api/upload")
            raise HTTPException(status_code=500, detail=str(e))

    @app.post('/api/ingest')
    def api_ingest(file: UploadFile = File(None), text: Optional[str] = Form(None)):
        """Ingest raw text or uploaded TXT/MD file directly into the RAG index (skips transcription).

        Accepts either a text file (.txt, .md) upload or a JSON/form field `text` containing the transcript.
        Returns a `transcript_id` that can be used by /api/qna.
        """
        try:
            content = None

            # If a file was uploaded, prefer that
            if file is not None:
                # read file bytes and decode
                raw = file.file.read()
                try:
                    content = raw.decode('utf-8')
                except Exception:
                    try:
                        content = raw.decode('latin-1')
                    except Exception:
                        content = None

            # If no file, check `text` field
            if not content and text:
                content = text

            if not content:
                raise HTTPException(status_code=400, detail='No text provided for ingest. Upload a .txt/.md file or provide `text`.')

            transcript_id = None
            if rag:
                try:
                    transcript_id = rag.embed_and_store_transcript(content, transcript_id=None)
                    log.info(f"Ingested content and stored transcript embeddings with id: {transcript_id}")
                except Exception as rag_error:
                    log.exception(f"Failed to embed ingested content: {rag_error}")
                    raise HTTPException(status_code=500, detail=f"Failed to embed content: {rag_error}")

            return {'transcript_id': transcript_id}
        except HTTPException:
            raise
        except Exception as e:
            log.exception("Error in /api/ingest")
            raise HTTPException(status_code=500, detail=str(e))

    # â”€â”€ Appointment Scheduler endpoints (persistent with database) â”€â”€â”€â”€â”€â”€â”€

    @app.get('/api/appointments/booked-slots')
    def api_get_booked_slots(date: str):
        """Return all active booked time slots for a date so users can see which are blocked."""
        if not db:
            raise HTTPException(status_code=500, detail="Database not ready")
        if not date:
            raise HTTPException(status_code=400, detail="Date parameter is required")
        try:
            datetime.strptime(date, "%Y-%m-%d")
        except ValueError:
            raise HTTPException(status_code=400, detail="Date must be YYYY-MM-DD")
        booked = db.db_get_booked_slots(date)
        return {'date': date, 'booked_slots': booked}

    @app.get('/api/appointments')
    def api_list_appointments(patient_username: Optional[str] = None):
        """Return all appointments sorted by date and time (optionally filtered by patient)."""
        if not db:
            raise HTTPException(status_code=500, detail="Database not ready")
        return {'appointments': db.db_list_appointments(patient_username)}

    @app.post('/api/appointments')
    def api_create_appointment(req: AppointmentCreate):
        """Create a new appointment with slot collision protection."""
        if not db:
            raise HTTPException(status_code=500, detail="Database not ready")
        try:
            if not db.db_check_slot_available(req.appointment_date, req.appointment_time):
                raise HTTPException(
                    status_code=409,
                    detail=f"The time slot at {req.appointment_time} on {req.appointment_date} is already booked. Please choose an available slot."
                )

            appt_data = {
                'id': str(uuid.uuid4()),
                'patient_name': req.patient_name.strip(),
                'patient_username': req.patient_username,
                'appointment_date': req.appointment_date,
                'appointment_time': req.appointment_time,
                'appointment_type': req.appointment_type,
                'notes': req.notes or '',
                'status': req.status or 'scheduled',
                'session_id': req.session_id,
            }
            return db.db_create_appointment(appt_data)
        except HTTPException:
            raise
        except ValueError as ve:
            raise HTTPException(status_code=409, detail=str(ve))
        except Exception as e:
            log.exception("Error in POST /api/appointments")
            raise HTTPException(status_code=500, detail=str(e))

    @app.put('/api/appointments/{appt_id}')
    def api_update_appointment(appt_id: str, req: AppointmentUpdate):
        """Update an existing appointment with slot collision protection."""
        if not db:
            raise HTTPException(status_code=500, detail="Database not ready")
        try:
            update_data = req.dict(exclude_none=True)
            updated = db.db_update_appointment(appt_id, update_data)
            if not updated:
                raise HTTPException(status_code=404, detail='Appointment not found')
            return updated
        except ValueError as ve:
            raise HTTPException(status_code=409, detail=str(ve))

    @app.delete('/api/appointments/{appt_id}')
    def api_delete_appointment(appt_id: str):
        """Delete an appointment."""
        if not db:
            raise HTTPException(status_code=500, detail="Database not ready")
        success = db.db_delete_appointment(appt_id)
        if not success:
            raise HTTPException(status_code=404, detail='Appointment not found')
        return {'deleted': appt_id}

    @app.get('/api/appointments/match')
    def api_match_appointment(session_date: str):
        """Return scheduled appointments for a given date (exact match first, then ±1 day)."""
        if not db:
            raise HTTPException(status_code=500, detail="Database not ready")
        from datetime import date as dt_date, timedelta
        all_appts = db.db_list_appointments()
        candidates = [
            a for a in all_appts
            if a['appointment_date'] == session_date and a['status'] == 'scheduled'
        ]
        if not candidates:
            try:
                d = dt_date.fromisoformat(session_date)
                window = {str(d - timedelta(days=1)), str(d + timedelta(days=1))}
                candidates = [
                    a for a in all_appts
                    if a['appointment_date'] in window and a['status'] == 'scheduled'
                ]
            except ValueError:
                pass
        candidates.sort(key=lambda a: (a['appointment_date'], a['appointment_time']))
        return {'matches': candidates, 'match': candidates[0] if candidates else None}

    @app.post('/api/appointments/{appt_id}/link')
    def api_link_session(appt_id: str, req: SessionLinkRequest):
        """Link a transcript session to an appointment and mark it completed."""
        if not db:
            raise HTTPException(status_code=500, detail="Database not ready")
        updated = db.db_update_appointment(appt_id, {'session_id': req.session_id, 'status': 'completed'})
        if not updated:
            raise HTTPException(status_code=404, detail='Appointment not found')
        return updated

    # â”€â”€ Patient Portal endpoints â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

    @app.get('/api/patient/appointments')
    def api_patient_appointments(username: str):
        """Get appointments specific to a patient."""
        if not db:
            return {'appointments': []}
        return {'appointments': db.db_list_appointments(patient_username=username)}

    @app.post('/api/patient/appointments')
    def api_patient_create_appointment(req: AppointmentCreate):
        """Patient requests or books a new therapy session with slot collision protection."""
        if not db:
            raise HTTPException(status_code=500, detail="Database not ready")
        if not db.db_check_slot_available(req.appointment_date, req.appointment_time):
            raise HTTPException(
                status_code=409,
                detail=f"The time slot at {req.appointment_time} on {req.appointment_date} is already booked by another patient. Please choose an available time slot."
            )
        data = {
            'patient_name': req.patient_name,
            'patient_username': req.patient_username,
            'appointment_date': req.appointment_date,
            'appointment_time': req.appointment_time,
            'appointment_type': req.appointment_type or "Therapy Session",
            'notes': req.notes or "Booked by patient via portal",
            'status': "scheduled"
        }
        try:
            return db.db_create_appointment(data)
        except ValueError as ve:
            raise HTTPException(status_code=409, detail=str(ve))

    @app.get('/api/patient/checkins')
    def api_get_patient_checkins(username: str):
        """Get check-in history for a patient."""
        if not db:
            return {'checkins': []}
        return {'checkins': db.get_patient_checkins(username=username)}

    @app.post('/api/patient/checkins')
    def api_submit_patient_checkin(req: PatientCheckinRequest):
        """Patient submits mood, sleep, stress check-in."""
        if not db:
            raise HTTPException(status_code=500, detail="Database not ready")
        return db.add_patient_checkin(
            username=req.username,
            patient_name=req.patient_name,
            mood_score=req.mood_score,
            sleep_quality=req.sleep_quality or "good",
            stress_level=req.stress_level or "moderate",
            notes=req.notes or ""
        )

    @app.get('/api/patient/goals')
    def api_get_patient_goals(username: str):
        """Get assigned homework and therapy action items."""
        if not db:
            return {'goals': []}
        return {'goals': db.get_patient_goals(username)}

    @app.post('/api/patient/goals/{goal_id}/toggle')
    def api_toggle_patient_goal(goal_id: str, username: str):
        """Toggle homework task completion."""
        if not db:
            raise HTTPException(status_code=500, detail="Database not ready")
        updated = db.toggle_patient_goal(goal_id, username)
        if not updated:
            raise HTTPException(status_code=404, detail="Goal not found")
        return updated

    def _patient_exists(username: str) -> bool:
        return bool(db.get_db().users.find_one({"username": username, "role": "patient"}, {"_id": 1}))

    @app.post('/api/patient/goals')
    def api_create_patient_goal(req: GoalCreateRequest):
        """Therapist assigns a homework item; it appears in the patient's 'My Therapy Homework'."""
        if not db or not db.is_connected():
            raise HTTPException(status_code=503, detail="Database not ready")
        title = (req.title or "").strip()
        if len(title) < 3:
            raise HTTPException(status_code=400, detail="Homework title is required")
        if req.due_date and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", req.due_date):
            raise HTTPException(status_code=400, detail="Due date must be YYYY-MM-DD")
        if not _patient_exists(req.username):
            raise HTTPException(status_code=404, detail="Patient not found")
        goal = db.add_patient_goal(req.username, title[:200], req.description or "",
                                   req.category or ai_integration._hw_category(title), req.due_date or "",
                                   req.assigned_by or "", source="manual")
        db.log_security_event("HOMEWORK_ASSIGNED", username=req.username, role="therapist", details=f"Assigned: {title[:120]}")
        return goal

    @app.delete('/api/patient/goals/{goal_id}')
    def api_delete_patient_goal(goal_id: str):
        if not db or not db.is_connected():
            raise HTTPException(status_code=503, detail="Database not ready")
        if not db.delete_patient_goal(goal_id):
            raise HTTPException(status_code=404, detail="Goal not found")
        return {'deleted': goal_id}

    @app.post('/api/homework/auto-assign')
    def api_auto_assign_homework(req: HomeworkAutoAssignRequest):
        """Add the homework given in a session to the patient's list, skipping ones they already have."""
        if not db or not db.is_connected():
            raise HTTPException(status_code=503, detail="Database not ready")
        if not req.patient_username or not _patient_exists(req.patient_username):
            raise HTTPException(status_code=404, detail="Patient not found")
        detected = ai_integration.extract_homework(req.transcript or "")
        existing = [ai_integration._hw_norm_tokens(g.get('title', '')) for g in db.get_patient_goals(req.patient_username)]
        assigned = []
        for hw in detected:
            tk = ai_integration._hw_norm_tokens(hw['title'])
            if any(tk and ek and len(tk & ek) / min(len(tk), len(ek)) >= 0.6 for ek in existing):
                continue
            goal = db.add_patient_goal(req.patient_username, hw['title'], hw.get('description') or "",
                                       hw['category'], "", req.therapist_name or "", source="session")
            assigned.append(goal)
            existing.append(tk)
            db.log_security_event("HOMEWORK_ASSIGNED", username=req.patient_username, role="therapist",
                                  details=f"From session: {hw['title'][:120]}")
        return {'assigned': assigned, 'count': len(assigned), 'detected': detected}

    @app.get('/api/patient/medications')
    def api_get_patient_medications(username: str):
        """Get prescribed medications and instructions for patient."""
        if not db:
            return {'medications': []}
        return {'medications': db.get_patient_medications(username)}

    # â”€â”€ Separate Patient Prescriptions assigned by Doctor â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
    @app.get('/api/prescriptions')
    def api_get_prescriptions(username: Optional[str] = None):
        """Get prescriptions for a specific patient, or all prescriptions if clinician."""
        if not db:
            return {'prescriptions': []}
        if username:
            return {'prescriptions': db.get_patient_medications(username)}
        return {'prescriptions': db.get_all_patient_prescriptions()}

    @app.post('/api/prescriptions')
    def api_create_prescription(req: PrescriptionCreate):
        """Doctor assigns a new separate prescription to a specific patient."""
        if not db:
            raise HTTPException(status_code=500, detail="Database not ready")
        if not req.username or not req.medication_name:
            raise HTTPException(status_code=400, detail="Patient username and medication name are required")
        if not _patient_exists(req.username):
            raise HTTPException(status_code=404, detail="Patient not found")
        try:
            created = db.add_patient_medication(
                username=req.username,
                medication_name=req.medication_name,
                dosage=req.dosage or "As directed",
                frequency=req.frequency or "Once daily",
                instructions=req.instructions or "Take as directed",
                prescribed_by=req.prescribed_by or "Clinical Staff"
            )
            db.log_security_event("PRESCRIPTION_ASSIGNED", username=req.username, role="therapist", details=f"Assigned {req.medication_name} {req.dosage} by {req.prescribed_by}")
            return created
        except Exception as e:
            log.exception("Error in POST /api/prescriptions")
            raise HTTPException(status_code=500, detail=str(e))

    @app.post('/api/prescriptions/auto-assign')
    def api_auto_assign_prescriptions(req: AutoAssignPrescriptionsRequest):
        """Automatically extracts all prescribed medications (e.g. Dolo 650, Vomikind-MD, etc.)
        from the spoken session dialogue and assigns them as active prescriptions to the patient in MongoDB.
        Avoids duplicate entries.
        """
        if not db:
            raise HTTPException(status_code=500, detail="Database not ready")
        if not req.patient_username:
            raise HTTPException(status_code=400, detail="patient_username is required")
        if not req.transcript.strip():
            return {'assigned': [], 'count': 0, 'all_detected': []}

        try:
            medications = ai_integration.extract_medications(req.transcript, source='transcript')
            assigned = []
            
            existing_meds = db.get_patient_medications(req.patient_username)
            # De-duplicate by generic drug, not by name text: "Vomikind-MD" and
            # "Vomikind-MD 4 (Ondansetron)" are the same prescription.
            existing_keys = {ai_integration.canonical_med_key(m.get('medication_name', '')) for m in existing_meds}

            for med in medications:
                med_name = med.get('name', '').strip()
                if not med_name:
                    continue
                # Only what the clinician prescribed: not a drug the client says they took,
                # one that was stopped, or a passing mention.
                if med.get('status') != 'new' or med.get('speaker') == 'client':
                    continue
                key = med.get('key') or ai_integration.canonical_med_key(med_name)
                if key in existing_keys:
                    continue

                # Never invent a dose/frequency the clinician didn't say.
                dosage = med.get('dosage') or "Not stated in session - confirm"
                frequency = med.get('frequency') or "Not stated in session - confirm"
                instructions = med.get('context') or "Spoken by doctor during voice consultation session."
                if len(instructions) > 300:
                    instructions = instructions[:instructions.rfind(' ', 0, 297)] + "..."
                doctor = req.doctor_name or "Dr. Alex Admin"

                created = db.add_patient_medication(
                    username=req.patient_username,
                    medication_name=med_name,
                    dosage=dosage,
                    frequency=frequency,
                    instructions=instructions,
                    prescribed_by=doctor
                )
                assigned.append(created)
                existing_keys.add(key)

                db.log_security_event(
                    "AUTO_PRESCRIPTION_ASSIGNED",
                    username=req.patient_username,
                    role="therapist",
                    details=f"Auto-prescribed {med_name} ({dosage}, {frequency}) from voice dialogue."
                )

            return {
                'assigned': assigned,
                'count': len(assigned),
                'all_detected': medications
            }
        except Exception as e:
            log.exception("Error in /api/prescriptions/auto-assign")
            raise HTTPException(status_code=500, detail=str(e))

    @app.put('/api/prescriptions/{med_id}')
    def api_update_prescription(med_id: str, req: PrescriptionUpdate):
        """Doctor updates dosage, frequency/time to consume, or instructions for a prescription."""
        if not db:
            raise HTTPException(status_code=500, detail="Database not ready")
        payload = {k: v for k, v in req.dict(exclude_none=True).items() if v is not None}
        updated = db.update_patient_medication(med_id, payload)
        if not updated:
            raise HTTPException(status_code=404, detail="Prescription not found")
        db.log_security_event("PRESCRIPTION_UPDATED", username=updated.get("username", "patient"), role="therapist", details=f"Updated medication {updated.get('medication_name')}: dosage={updated.get('dosage')}, freq={updated.get('frequency')}")
        return updated

    @app.delete('/api/prescriptions/{med_id}')
    def api_delete_prescription(med_id: str):
        """Doctor discontinues/removes a prescription."""
        if not db:
            raise HTTPException(status_code=500, detail="Database not ready")
        success = db.delete_patient_medication(med_id)
        if not success:
            raise HTTPException(status_code=404, detail="Prescription not found")
        return {'deleted': med_id}

    # =========================================================================
    # SEPARATE SUMMARIZED CLINICAL NOTES FOR SEPARATE PATIENTS
    # =========================================================================

    @app.get('/api/patient-notes')
    def api_get_patient_notes(patient_username: Optional[str] = None, username: Optional[str] = None):
        """Get clinical summarized notes, optionally filtered by patient username."""
        if not db:
            return {'notes': []}
        target_user = patient_username or username
        return {'notes': db.get_patient_notes(patient_username=target_user)}

    @app.post('/api/patient-notes')
    def api_create_patient_note(req: PatientNoteRequest):
        """Doctor saves a separate summarized clinical note for a specific patient."""
        if not db:
            raise HTTPException(status_code=500, detail="Database not ready")
        if not req.patient_username:
            raise HTTPException(status_code=400, detail="patient_username is required")
        doc = db.save_patient_note(req.dict())
        db.log_security_event(
            "PATIENT_NOTE_SAVED",
            username=req.patient_username,
            role="therapist",
            details=f"Saved {req.note_type.upper()} clinical note '{req.title}' for {doc.get('patient_name')}"
        )
        return {'status': 'success', 'note': doc}

    @app.get('/api/patient-notes/{note_id}')
    def api_get_patient_note_by_id(note_id: str):
        """Retrieve a specific summarized clinical note by its ID."""
        if not db:
            raise HTTPException(status_code=500, detail="Database not ready")
        note = db.get_patient_note_by_id(note_id)
        if not note:
            raise HTTPException(status_code=404, detail="Note not found")
        return {'note': note}

    @app.put('/api/patient-notes/{note_id}')
    def api_update_patient_note(note_id: str, req: dict):
        """Update an existing clinical summarized note."""
        if not db:
            raise HTTPException(status_code=500, detail="Database not ready")
        updated = db.update_patient_note(note_id, req)
        if not updated:
            raise HTTPException(status_code=404, detail="Note not found")
        return {'status': 'success', 'note': updated}

    @app.delete('/api/patient-notes/{note_id}')
    def api_delete_patient_note(note_id: str):
        """Delete a clinical summarized note."""
        if not db:
            raise HTTPException(status_code=500, detail="Database not ready")
        success = db.delete_patient_note(note_id)
        if not success:
            raise HTTPException(status_code=404, detail="Note not found")
        return {'status': 'deleted', 'note_id': note_id}

    # â”€â”€ Doctor-Patient 1-on-1 Direct Messaging / Chat â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
    @app.get('/api/chat/threads')
    def api_get_chat_threads(role: Optional[str] = None, username: Optional[str] = None):
        """Get all conversation threads. Clinician sees all patients; Patient sees care team doctors."""
        if not db:
            return {'threads': []}
        if role == 'patient' and username:
            return {'threads': db.get_patient_chat_threads(username)}
        return {'threads': db.get_doctor_chat_threads(username)}

    @app.get('/api/chat/messages')
    def api_get_chat_messages(patient_username: str, doctor_username: Optional[str] = None):
        """Get message history for a 1-on-1 thread between doctor and patient."""
        if not db:
            return {'messages': []}
        if not patient_username:
            raise HTTPException(status_code=400, detail="patient_username is required")
        return {'messages': db.get_conversation_messages(patient_username, doctor_username)}

    @app.post('/api/chat/message')
    def api_send_chat_message(req: ChatMessageCreate):
        """Send a direct message between doctor and an individual patient."""
        if not db:
            raise HTTPException(status_code=500, detail="Database not ready")
        if not req.message.strip():
            raise HTTPException(status_code=400, detail="Message content cannot be empty")
        try:
            msg = db.send_direct_message(
                sender_username=req.sender_username,
                sender_name=req.sender_name,
                sender_role=req.sender_role,
                recipient_username=req.recipient_username,
                recipient_name=req.recipient_name,
                patient_username=req.patient_username,
                message=req.message
            )
            return msg
        except Exception as e:
            log.exception("Error in POST /api/chat/messages")
            raise HTTPException(status_code=500, detail=str(e))

    @app.post('/api/chat/read')
    def api_mark_chat_read(req: ChatReadRequest):
        """Mark conversation messages as read."""
        if not db:
            return {'marked_read': 0}
        count = db.mark_messages_read(req.patient_username, req.reader_role)
        return {'marked_read': count}

    @app.get('/api/therapist/checkins')
    def api_therapist_checkins():
        """Clinician endpoint to review all recent patient check-ins."""
        if not db:
            return {'checkins': []}
        return {'checkins': db.get_patient_checkins()}

    # â”€â”€ Billing Transactions & Receipts â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
    @app.get('/api/transactions')
    def api_get_transactions(patient_username: Optional[str] = None):
        """List billing transactions. If patient_username provided, filter to that patient."""
        if not db:
            return {'transactions': []}
        return {'transactions': db.get_transactions(patient_username)}

    @app.get('/api/transactions/{tx_id}')
    def api_get_transaction(tx_id: str):
        """Get single transaction receipt details."""
        if not db:
            raise HTTPException(status_code=500, detail="Database not ready")
        tx = db.get_transaction_by_id(tx_id)
        if not tx:
            raise HTTPException(status_code=404, detail="Transaction not found")
        return tx

    @app.post('/api/transactions')
    def api_create_transaction(req: TransactionCreate):
        """Doctor/Clinic generates a new invoice or billing charge."""
        if not db:
            raise HTTPException(status_code=500, detail="Database not ready")
        try:
            tx = db.create_transaction(req.dict())
            db.log_security_event("BILLING_INVOICE_CREATED", username=req.patient_username, role="therapist", details=f"Created invoice {tx.get('invoice_number')} for {req.service_description}: ${req.amount}")
            return tx
        except Exception as e:
            log.exception("Error in POST /api/transactions")
            raise HTTPException(status_code=500, detail=str(e))

    @app.put('/api/transactions/{tx_id}')
    def api_update_transaction(tx_id: str, req: TransactionUpdate):
        """Update transaction payment status (e.g. mark as paid, change method)."""
        if not db:
            raise HTTPException(status_code=500, detail="Database not ready")
        updated = db.update_transaction_status(
            tx_id, 
            payment_status=req.payment_status or "paid", 
            payment_method=req.payment_method
        )
        if not updated:
            raise HTTPException(status_code=404, detail="Transaction not found")
        return updated

    @app.delete('/api/transactions/{tx_id}')
    def api_delete_transaction(tx_id: str):
        """Delete / void a transaction."""
        if not db:
            raise HTTPException(status_code=500, detail="Database not ready")
        success = db.delete_transaction(tx_id)
        if not success:
            raise HTTPException(status_code=404, detail="Transaction not found")
        return {'deleted': tx_id}

    @app.post('/api/note-assist')
    def api_note_assist(req: NoteAssistRequest):
        """Return a short AI continuation suggestion for a SOAP/BIRP note section."""
        try:
            system = (
                "You are a clinical documentation assistant. "
                "Continue the clinician's note for the given section. "
                "Return ONLY the continuation text (15-50 words). "
                "No headings, no bullet prefixes, no preamble. "
                "Be clinically precise and professional. Do not repeat what was already written."
            )
            context = req.transcript[:2000] if req.transcript else ''
            user_msg = (
                f"Transcript excerpt:\n{context}\n\n"
                f"Note type: {req.note_type.upper()}\n"
                f"Section: {req.section}\n"
                f"Text written so far:\n{req.current_text}\n\n"
                "Continue:"
            )
            suggestion = ai_integration._call_llm(system, user_msg, max_tokens=100)
            if not suggestion and req.transcript:
                # Use local trained ML model to provide section-specific continuation
                try:
                    from ml.inference import get_summarizer
                    summarizer = get_summarizer()
                    if summarizer.is_ready():
                        res = summarizer.summarize_to_soap(req.transcript)
                        sec_key = req.section.lower().strip()
                        if "subj" in sec_key or "behavior" in sec_key:
                            suggestion = res.get("subjective", "").replace("- ", "").replace("\n", " ")
                        elif "obj" in sec_key:
                            suggestion = res.get("objective", "").replace("- ", "").replace("\n", " ")
                        elif "assess" in sec_key or "response" in sec_key:
                            suggestion = res.get("assessment", "").replace("- ", "").replace("\n", " ")
                        elif "plan" in sec_key:
                            suggestion = res.get("plan", "").replace("- ", "").replace("\n", " ")
                except Exception as ml_err:
                    log.warning(f"ML Note Assist fallback error: {ml_err}")

            return {'suggestion': suggestion or 'Document relevant session findings, clinical observations, and follow-up interventions.'}
        except Exception as e:
            log.exception('Error in /api/note-assist')
            raise HTTPException(status_code=500, detail=str(e))

    @app.post('/api/risk-flags')
    def api_risk_flags(req: RiskFlagsRequest):
        """Detect clinical risk/crisis indicators in a transcript."""
        try:
            flags = ai_integration.detect_risk_flags(req.transcript)
            has_critical = any(f.get('severity') == 'critical' for f in flags)
            has_high = any(f.get('severity') == 'high' for f in flags)
            return {
                'flags': flags,
                'count': len(flags),
                'has_critical': has_critical,
                'has_high': has_high,
                'alert_level': 'critical' if has_critical else ('high' if has_high else ('moderate' if flags else 'none')),
            }
        except Exception as e:
            log.exception('Error in /api/risk-flags')
            raise HTTPException(status_code=500, detail=str(e))

    @app.post('/api/medications')
    def api_medications(req: MedicationsRequest):
        """Extract medication mentions from a transcript or lab report."""
        try:
            medications = ai_integration.extract_medications(req.text, source=req.source or 'transcript')
            return {
                'medications': medications,
                'count': len(medications),
            }
        except Exception as e:
            log.exception('Error in /api/medications')
            raise HTTPException(status_code=500, detail=str(e))

    @app.websocket('/ws/transcribe')
    async def ws_transcribe(websocket: WebSocket):
        """Real-time audio transcription: client streams raw PCM-16 (16 kHz mono) â†’ Azure Speech â†’ partial/final text back."""
        await websocket.accept()
        speechsdk_mod = getattr(ai_integration, 'speechsdk', None)
        speech_key = os.getenv('AZURE_SPEECH_KEY')
        speech_region = os.getenv('AZURE_SPEECH_REGION')

        if not speechsdk_mod or not speech_key or not speech_region:
            await websocket.send_json({
                'type': 'error',
                'text': 'Azure Speech not configured. Set AZURE_SPEECH_KEY and AZURE_SPEECH_REGION in your .env file.'
            })
            await websocket.close()
            return

        try:
            speech_config = speechsdk_mod.SpeechConfig(subscription=speech_key, region=speech_region)
            audio_format = speechsdk_mod.audio.AudioStreamFormat(
                samples_per_second=16000, bits_per_sample=16, channels=1
            )
            push_stream = speechsdk_mod.audio.PushAudioInputStream(audio_format)
            audio_config = speechsdk_mod.audio.AudioConfig(stream=push_stream)
            recognizer = speechsdk_mod.SpeechRecognizer(
                speech_config=speech_config, audio_config=audio_config
            )

            loop = asyncio.get_event_loop()

            def on_recognized(evt):
                if evt.result.text:
                    asyncio.run_coroutine_threadsafe(
                        websocket.send_json({'type': 'final', 'text': evt.result.text}), loop
                    )

            def on_recognizing(evt):
                if evt.result.text:
                    asyncio.run_coroutine_threadsafe(
                        websocket.send_json({'type': 'partial', 'text': evt.result.text}), loop
                    )

            recognizer.recognized.connect(on_recognized)
            recognizer.recognizing.connect(on_recognizing)
            recognizer.start_continuous_recognition_async().get()

            try:
                while True:
                    data = await websocket.receive_bytes()
                    push_stream.write(data)
            except WebSocketDisconnect:
                pass
            finally:
                recognizer.stop_continuous_recognition_async().get()
                push_stream.close()

        except Exception as e:
            log.exception('WebSocket transcription error')
            try:
                await websocket.send_json({'type': 'error', 'text': str(e)})
            except Exception:
                pass

    # =========================================================================
    # REAL-TIME RANDOM FOREST TRAINING & ACTIVE FEEDBACK ENDPOINTS
    # =========================================================================

    @app.post('/api/ml/speaker-roles/label')
    def speaker_role_label(req: SpeakerLabelRequest):
        """Work out who is speaking on each line of a text transcript."""
        try:
            from ml import speaker_roles
            lines = speaker_roles.get_role_labeler().label_lines(req.text or "")
        except Exception as e:
            log.exception('speaker-role labelling failed')
            raise HTTPException(status_code=500, detail=str(e))
        return {'lines': lines, 'model_labelled': sum(1 for l in lines if l['source'] == 'model')}

    @app.post('/api/ml/speaker-roles/feedback')
    def speaker_role_feedback(req: SpeakerFeedbackRequest):
        """Clinician corrected who said a line: save it and retrain the role model in the background."""
        try:
            from ml import speaker_roles
            row = speaker_roles.record_feedback(req.text, req.role)
            return {'status': 'success', 'saved': {'role': row['role']}, 'retrain': speaker_roles.retrain_async()}
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))
        except Exception as e:
            log.exception('speaker-role feedback failed')
            raise HTTPException(status_code=500, detail=str(e))

    @app.get('/api/ml/speaker-roles/status')
    def speaker_role_status():
        try:
            from ml import speaker_roles
            return speaker_roles.status()
        except Exception as e:
            raise HTTPException(status_code=500, detail=str(e))

    @app.get('/api/ml/realtime/status')
    def get_realtime_ml_status():
        """Retrieve live status of the real-time Random Forest model."""
        try:
            from ml.realtime_trainer import RealtimeRandomForestTrainer
            trainer = RealtimeRandomForestTrainer.get_instance()
            return trainer.get_status()
        except Exception as e:
            raise HTTPException(status_code=500, detail=str(e))

    @app.post('/api/ml/realtime/feedback')
    def realtime_ml_feedback(req: RealtimeFeedbackRequest):
        """Immediately train the Random Forest on a single clinician correction (latency < 50ms)."""
        valid_labels = {'Subjective', 'Objective', 'Assessment', 'Plan'}
        label_clean = req.label.strip().capitalize()
        if label_clean not in valid_labels:
            raise HTTPException(status_code=400, detail=f'Invalid label. Must be one of: {list(valid_labels)}')
        try:
            from ml.realtime_trainer import RealtimeRandomForestTrainer
            trainer = RealtimeRandomForestTrainer.get_instance()
            res = trainer.learn_one(req.text, label_clean)
            return {'status': 'success', 'event': res}
        except Exception as e:
            raise HTTPException(status_code=500, detail=str(e))

    @app.post('/api/ml/realtime/start-stream')
    def start_realtime_stream(req: RealtimeStreamRequest):
        """Launches live dataset streaming training in a background thread."""
        try:
            from ml.realtime_trainer import RealtimeRandomForestTrainer
            import threading
            trainer = RealtimeRandomForestTrainer.get_instance()
            if trainer.is_streaming:
                return {'status': 'already_streaming', 'message': 'Streaming trainer is already active.'}
            
            thread = threading.Thread(
                target=trainer.stream_train_dataset,
                kwargs={
                    'model': req.model or 'rf',
                    'epochs': req.epochs or 3,
                    'batch_size': req.batch_size or 256,
                    'max_batches': req.max_batches,
                    'delay_seconds': req.delay_seconds or 0.0,
                    'trees': req.trees or 300,
                    'make_live': bool(req.make_live),
                    'verbose': False,
                },
                daemon=True
            )
            thread.start()
            return {'status': 'started', 'message': f"Streaming a {(req.model or 'rf').upper()} model in the background. Watch progress at /api/ml/realtime/status."}
        except Exception as e:
            raise HTTPException(status_code=500, detail=str(e))

    @app.post('/api/ml/realtime/stop-stream')
    def stop_realtime_stream():
        """Stops the real-time dataset stream training."""
        try:
            from ml.realtime_trainer import RealtimeRandomForestTrainer
            trainer = RealtimeRandomForestTrainer.get_instance()
            trainer.stop_streaming()
            return {'status': 'stopped', 'message': 'Streaming stopped successfully.'}
        except Exception as e:
            raise HTTPException(status_code=500, detail=str(e))

    @app.post('/api/ml/realtime/predict')
    def realtime_ml_predict(req: dict):
        text = req.get('text', '').strip()
        if not text:
            raise HTTPException(status_code=400, detail='Text field cannot be empty.')
        try:
            from ml.inference import get_summarizer
            summarizer = get_summarizer()
            return summarizer.predict_utterance_category(text)
        except Exception as e:
            raise HTTPException(status_code=500, detail=str(e))
