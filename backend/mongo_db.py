
import os
import time
import uuid
import logging
from datetime import datetime, timedelta
import re
from pathlib import Path
from typing import Optional, Dict, List, Any
from dotenv import load_dotenv

# Ensure root .env is loaded regardless of working directory
_ENV_PATH = Path(__file__).resolve().parent.parent / ".env"
if _ENV_PATH.is_file():
    load_dotenv(_ENV_PATH)
else:
    load_dotenv()

log = logging.getLogger("mongo_db")

_client = None
_db = None
_is_connected = False
_last_failed_at = 0.0
_last_error = ""  # short reason for the last failed connect (never contains the URI)
RETRY_AFTER_SECONDS = 60  # after a failed connect, don't make every request wait on another attempt


def get_mongo_uri() -> str:
    """Retrieve MongoDB connection URI from environment."""
    return os.getenv("MONGODB_URI", "").strip()


def get_db_name() -> str:
    """Retrieve target MongoDB database name."""
    return os.getenv("MONGODB_DB_NAME", "therapy_notes").strip()


def is_connected() -> bool:
    """Returns True if connected to MongoDB Atlas."""
    global _is_connected, _client, _db
    if _is_connected and _db is not None:
        return True
    
    if not get_mongo_uri() or time.monotonic() - _last_failed_at < RETRY_AFTER_SECONDS:
        return False
    return init_mongo()


def _harden_dns() -> None:
    """`mongodb+srv://` needs a DNS SRV lookup. On some Windows networks dnspython reads an invalid
    nameserver (0.0.0.0) and gives up after ~11s when the router is slow, so the first connect fails
    and the API then serves empty lists. Skip invalid servers and wait longer. Optional extra servers:
    MONGODB_DNS_SERVERS=8.8.8.8,1.1.1.1 (comma separated)."""
    try:
        import dns.resolver
        r = dns.resolver.Resolver()
        servers = [n for n in r.nameservers if n not in ("0.0.0.0", "::", "::0")]
        servers += [x.strip() for x in os.getenv("MONGODB_DNS_SERVERS", "").split(",") if x.strip()]
        if servers:
            r.nameservers = servers
        r.timeout = 5.0
        r.lifetime = 30.0
        dns.resolver.default_resolver = r
    except Exception as e:  # dnspython missing or unreadable config: keep the defaults
        log.debug(f"[MongoDB Atlas] DNS tuning skipped: {e}")


def init_mongo() -> bool:
    """Initialize connection to MongoDB Atlas, create indexes and seed default clinical data."""
    global _client, _db, _is_connected, _last_failed_at, _last_error
    uri = get_mongo_uri()
    if not uri:
        _is_connected = False
        return False

    try:
        from pymongo import MongoClient
        _harden_dns()

        log.info("[MongoDB Atlas] Connecting to cluster...")
        _client = MongoClient(uri, serverSelectionTimeoutMS=15000, connectTimeoutMS=30000)
        
        # Verify connection
        _client.admin.command("ping")
        db_name = get_db_name()
        _db = _client[db_name]
        _is_connected = True
        log.info(f"[MongoDB Atlas] Connected successfully to database: '{db_name}'")

        _ensure_indexes()
        _seed_defaults_if_empty()
        return True
    except Exception as e:
        log.warning(f"[MongoDB Atlas] Connection failed ({e}). Retrying in {RETRY_AFTER_SECONDS}s.")
        _last_error = type(e).__name__
        _last_failed_at = time.monotonic()
        _is_connected = False
        _client = None
        _db = None
        return False


def get_db():
    if not is_connected():
        return None
    return _db


# -----------------------------------------------------------------------------
# Password Hashing & Verification
# -----------------------------------------------------------------------------
def hash_password(password: str) -> str:
    try:
        import bcrypt
        return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")
    except Exception:
        import hashlib
        salt = "tns_therapy_salt_2026"
        return hashlib.sha256((salt + password).encode("utf-8")).hexdigest()


def verify_password(plain_password: str, hashed_password: str) -> bool:
    try:
        import bcrypt
        if hashed_password.startswith("$2b$") or hashed_password.startswith("$2a$"):
            return bcrypt.checkpw(plain_password.encode("utf-8"), hashed_password.encode("utf-8"))
    except Exception:
        pass
    import hashlib
    salt = "tns_therapy_salt_2026"
    expected = hashlib.sha256((salt + plain_password).encode("utf-8")).hexdigest()
    return expected == hashed_password


# -----------------------------------------------------------------------------
# Indexing & Seeding
# -----------------------------------------------------------------------------
def _ensure_indexes():
    if _db is None:
        return
    try:
        _db.users.create_index("username", unique=True)
        _db.appointments.create_index("id", unique=True)
        _db.appointments.create_index("patient_username")
        _db.appointments.create_index("appointment_date")
        _db.patient_goals.create_index("username")
        _db.patient_checkins.create_index("username")
        _db.patient_medications.create_index("id", unique=True)
        _db.patient_medications.create_index("username")
        _db.direct_messages.create_index("patient_username")
        _db.direct_messages.create_index("created_at")
        _db.transactions.create_index("id", unique=True)
        _db.transactions.create_index("invoice_number", unique=True)
        _db.transactions.create_index("patient_username")
        _db.security_audit_logs.create_index("created_at")
        _db.patient_notes.create_index("patient_username")
        _db.patient_notes.create_index("id", unique=True)
        _db.patient_notes.create_index("created_at")
        _db.patient_documents.create_index("username")
        _db.patient_documents.create_index("id", unique=True)
    except Exception as e:
        log.warning(f"[MongoDB Atlas] Index creation error: {e}")


def _seed_defaults_if_empty():
    if _db is None:
        return
    try:
        now = datetime.utcnow().isoformat()
        if _db.users.count_documents({}) == 0:
            default_users = [
                {
                    "id": "user-1",
                    "username": "admin",
                    "password_hash": hash_password("admin123"),
                    "name": "Dr. Alex Admin",
                    "role": "therapist",
                    "email": "admin@clinic.com",
                    "created_at": now
                },
                {
                    "id": "user-2",
                    "username": "doctor",
                    "password_hash": hash_password("doctor123"),
                    "name": "Dr. Emily Smith",
                    "role": "therapist",
                    "email": "emily.smith@clinic.com",
                    "created_at": now
                },
                {
                    "id": "user-3",
                    "username": "patient_alex",
                    "password_hash": hash_password("password123"),
                    "name": "Alex Johnson",
                    "role": "patient",
                    "email": "alex.j@example.com",
                    "created_at": now
                },
                {
                    "id": "user-4",
                    "username": "sarah_m",
                    "password_hash": hash_password("password123"),
                    "name": "Sarah Miller",
                    "role": "patient",
                    "email": "sarah.m@example.com",
                    "created_at": now
                },
                {
                    "id": "user-5",
                    "username": "j k",
                    "password_hash": hash_password("password123"),
                    "name": "Srujan J K Upadhya",
                    "role": "patient",
                    "email": "srujanjk04@gmail.com",
                    "created_at": now
                }
            ]
            _db.users.insert_many(default_users)
            log.info("[MongoDB Atlas] Seeded default users.")

        if _db.appointments.count_documents({}) == 0:
            _db.appointments.insert_many([
                {
                    "id": "appt-1",
                    "patient_name": "Alex Johnson",
                    "patient_username": "patient_alex",
                    "appointment_date": "2026-10-10",
                    "appointment_time": "10:00",
                    "appointment_type": "Follow-up CBT Session",
                    "notes": "Focus on cognitive restructuring & anxiety triggers",
                    "status": "scheduled",
                    "session_id": None,
                    "created_at": now,
                    "updated_at": now
                },
                {
                    "id": "appt-2",
                    "patient_name": "Sarah Miller",
                    "patient_username": "sarah_m",
                    "appointment_date": "2026-10-12",
                    "appointment_time": "14:30",
                    "appointment_type": "Bi-weekly Mindfulness Session",
                    "notes": "Review sleep hygiene diary",
                    "status": "scheduled",
                    "session_id": None,
                    "created_at": now,
                    "updated_at": now
                }
            ])

        if _db.patient_goals.count_documents({}) == 0:
            _db.patient_goals.insert_many([
                {"id": "goal-1", "username": "patient_alex", "title": "Practice 4-7-8 breathing twice daily", "category": "Mindfulness", "status": "pending", "created_at": now},
                {"id": "goal-2", "username": "patient_alex", "title": "Maintain daily sleep hygiene log", "category": "Sleep", "status": "pending", "created_at": now},
                {"id": "goal-3", "username": "patient_alex", "title": "Record 3 daily positive reflections", "category": "CBT Exercise", "status": "pending", "created_at": now},
                {"id": "goal-4", "username": "sarah_m", "title": "20-minute morning mindfulness walk", "category": "Behavioral", "status": "completed", "created_at": now}
            ])

        if _db.patient_medications.count_documents({}) == 0:
            _db.patient_medications.insert_many([
                {
                    "id": "med-101",
                    "username": "patient_alex",
                    "medication_name": "Sertraline (Zoloft)",
                    "dosage": "50 mg",
                    "frequency": "Once daily in morning",
                    "instructions": "Take with breakfast. Do not skip doses.",
                    "prescribed_by": "Dr. Alex Admin",
                    "created_at": now
                },
                {
                    "id": "med-102",
                    "username": "patient_alex",
                    "medication_name": "Hydroxyzine (Vistaril)",
                    "dosage": "25 mg",
                    "frequency": "As needed for acute anxiety",
                    "instructions": "Max 2 tablets per 24 hours.",
                    "prescribed_by": "Dr. Alex Admin",
                    "created_at": now
                },
                {
                    "id": "med-103",
                    "username": "j k",
                    "medication_name": "Sertraline (Zoloft)",
                    "dosage": "50 mg",
                    "frequency": "Once daily in morning",
                    "instructions": "Take with food. Monitor for mild nausea and mood stabilization.",
                    "prescribed_by": "Dr. Alex Admin",
                    "created_at": now
                },
                {
                    "id": "med-104",
                    "username": "j k",
                    "medication_name": "Propranolol",
                    "dosage": "20 mg",
                    "frequency": "As needed (PRN) 1h before anxiety triggers",
                    "instructions": "Take 1 tablet before stressful presentations or acute anxiety triggers. Monitor heart rate.",
                    "prescribed_by": "Dr. Alex Admin",
                    "created_at": now
                },
                {
                    "id": "med-105",
                    "username": "j k",
                    "medication_name": "Dolo 650 (Paracetamol)",
                    "dosage": "650 mg",
                    "frequency": "Every 6-8 hours as needed",
                    "instructions": "For tension headache or fever. Max 3g daily.",
                    "prescribed_by": "Dr. Alex Admin",
                    "created_at": now
                }
            ])

        if _db.patient_checkins.count_documents({}) == 0:
            _db.patient_checkins.insert_one({
                "id": "chk-1",
                "username": "patient_alex",
                "patient_name": "Alex Johnson",
                "mood_score": 8,
                "sleep_quality": "good",
                "stress_level": "low",
                "notes": "Feeling much better after practicing breathing techniques.",
                "created_at": now
            })

        if _db.patient_notes.count_documents({}) == 0:
            _db.patient_notes.insert_many([
                {
                    "id": "note-101",
                    "note_id": "note-101",
                    "patient_username": "patient_alex",
                    "patient_name": "Alex Johnson",
                    "therapist_username": "doctor",
                    "title": "Intake and Anxiety Evaluation (SOAP)",
                    "note_type": "soap",
                    "soap": "### SUBJECTIVE\n- Patient reports persistent anxiety, work stress, and insomnia over the past 3 weeks.\n- Stated feeling overwhelmed during morning meetings.\n\n### OBJECTIVE\n- Alert and oriented x4. Speech clear, motor restlessness noted.\n- Vitals: BP 122/80 mmHg, HR 78 bpm.\n\n### ASSESSMENT\n- Presentation consistent with Generalized Anxiety Disorder (GAD).\n- Coping mechanisms under strain, good insight into stressors.\n\n### PLAN\n- Initiate CBT thought records.\n- Practice diaphragmatic breathing 10 mins twice daily.\n- Schedule follow-up visit in 2 weeks.",
                    "birp": "### BEHAVIOR\n- Patient engaged attentively, discussing anxiety symptoms.\n\n### INTERVENTION\n- Psychoeducation on cognitive distortions and breathing regulation.\n\n### RESPONSE\n- Receptive to mindfulness exercises; acknowledged catastrophizing tendencies.\n\n### PLAN\n- Complete weekly anxiety tracking worksheet.",
                    "summary": "Initial evaluation for Alex Johnson addressing work-related stress and sleep disruption. Diagnostic impression indicates Generalized Anxiety Disorder. CBT plan established.",
                    "transcript": "Doctor: Hello Alex, what brings you in today?\nPatient: I have had persistent anxiety and trouble sleeping for three weeks due to work stress.\nDoctor: BP is 122/80. Let us start CBT thought journaling and diaphragmatic breathing.",
                    "created_at": now,
                    "updated_at": now
                },
                {
                    "id": "note-102",
                    "note_id": "note-102",
                    "patient_username": "sarah_m",
                    "patient_name": "Sarah Miller",
                    "therapist_username": "doctor",
                    "title": "Follow-up Mood and Coping Session (BIRP)",
                    "note_type": "birp",
                    "soap": "### SUBJECTIVE\n- Sarah reports noticeable mood improvement following medication adjustment.\n- Sleeping 7 hours per night consistently.\n\n### OBJECTIVE\n- Affect bright, cooperative, calm posture.\n- Normal psychomotor tone, coherent thought flow.\n\n### ASSESSMENT\n- Major Depressive Disorder in partial remission with positive pharmacotherapy response.\n\n### PLAN\n- Maintain current Sertraline 50mg daily.\n- Continue behavioral activation and daily walking routine.\n- Next session in 3 weeks.",
                    "birp": "### BEHAVIOR\n- Sarah presented with calm affect, engaged posture, and coherent thought flow.\n\n### INTERVENTION\n- Clinician reviewed sleep hygiene logs and facilitated behavioral activation planning.\n\n### RESPONSE\n- Sarah expressed satisfaction with improved sleep and renewed interest in creative hobbies.\n\n### PLAN\n- Continue daily 20-minute walking routine and maintain current pharmacotherapy regimen.",
                    "summary": "Follow-up consultation for Sarah Miller showing sustained mood elevation, improved sleep duration, and positive response to behavioral activation.",
                    "transcript": "Doctor: How have things been since our last visit, Sarah?\nPatient: Much better, I am sleeping 7 hours a night and feeling more energetic.\nDoctor: Excellent progress. Continue current routine and follow up in three weeks.",
                    "created_at": now,
                    "updated_at": now
                }
            ])

        if _db.transactions.count_documents({}) == 0:
            _db.transactions.insert_many([
                {
                    "id": "tx-101",
                    "invoice_number": "INV-2026-001",
                    "patient_username": "patient_alex",
                    "patient_name": "Alex Johnson",
                    "doctor_name": "Dr. Alex Admin",
                    "service_description": "CBT Psychotherapy Session (50 min)",
                    "amount": 150.0,
                    "currency": "USD",
                    "payment_status": "paid",
                    "payment_method": "Credit Card",
                    "transaction_reference": "TXN-882194",
                    "notes": "Regular bi-weekly clinical consultation.",
                    "created_at": now,
                    "paid_at": now
                },
                {
                    "id": "tx-102",
                    "invoice_number": "INV-2026-002",
                    "patient_username": "sarah_m",
                    "patient_name": "Sarah Miller",
                    "doctor_name": "Dr. Emily Smith",
                    "service_description": "Comprehensive Psychiatric Assessment",
                    "amount": 200.0,
                    "currency": "USD",
                    "payment_status": "paid",
                    "payment_method": "Insurance Co-pay",
                    "transaction_reference": "TXN-773190",
                    "notes": "Diagnostic intake and safety plan.",
                    "created_at": now,
                    "paid_at": now
                },
                {
                    "id": "tx-103",
                    "invoice_number": "INV-2026-003",
                    "patient_username": "j k",
                    "patient_name": "Srujan J K Upadhya",
                    "doctor_name": "Dr. Alex Admin",
                    "service_description": "Clinical Therapy & Psychiatric Review",
                    "amount": 150.0,
                    "currency": "USD",
                    "payment_status": "paid",
                    "payment_method": "Online Banking",
                    "transaction_reference": "TXN-554219",
                    "notes": "Prescription review and mental wellness evaluation.",
                    "created_at": now,
                    "paid_at": now
                }
            ])
    except Exception as e:
        log.warning(f"[MongoDB Atlas] Error during seeding: {e}")


# -----------------------------------------------------------------------------
# User & Authentication Functions
# -----------------------------------------------------------------------------
def create_user(username: str, password: str, name: str, role: str, email: Optional[str] = None,
                profile: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    if _db is None:
        raise RuntimeError("MongoDB Atlas not connected")
    clean_username = username.lower().strip()
    if _db.users.find_one({"username": clean_username}):
        raise ValueError("Username already taken")

    user_id = str(uuid.uuid4())
    now = datetime.utcnow().isoformat()
    clean_role = "patient" if role.lower() == "patient" else "therapist"

    doc = {
        "id": user_id,
        "username": clean_username,
        "password_hash": hash_password(password),
        "name": name.strip(),
        "role": clean_role,
        "email": email or "",
        "created_at": now
    }
    if profile:
        doc["profile"] = profile
    _db.users.insert_one(doc)
    return {
        "id": user_id,
        "username": clean_username,
        "name": name.strip(),
        "role": clean_role,
        "email": email or ""
    }


def authenticate_user(username: str, password: str) -> Optional[Dict[str, Any]]:
    if _db is None:
        return None
    clean_username = username.lower().strip()
    user = _db.users.find_one({"$or": [{"username": clean_username}, {"email": clean_username}]})
    if user and verify_password(password, user.get("password_hash", "")):
        if not user.get("password_hash", "").startswith(("$2a$", "$2b$")):
            try:  # upgrade a legacy SHA-256 hash to bcrypt now that we know the password
                import bcrypt  # noqa: F401
                _db.users.update_one({"_id": user["_id"]}, {"$set": {"password_hash": hash_password(password)}})
            except Exception:
                pass
        return {
            "id": user["id"],
            "username": user["username"],
            "name": user["name"],
            "role": user["role"],
            "email": user.get("email", "")
        }
    return None




def find_user_by_identifier(identifier: str) -> Optional[Dict[str, Any]]:
    if _db is None:
        return None
    ident = (identifier or '').lower().strip()
    if not ident:
        return None
    user = _db.users.find_one({'$or': [
        {'username': ident},
        {'email': {'$regex': f'^{re.escape(ident)}$', '$options': 'i'}}
    ]})
    if user:
        return {
            'id': user.get('id'),
            'username': user.get('username'),
            'name': user.get('name'),
            'role': user.get('role'),
            'email': user.get('email', '')
        }
    return None


def store_reset_code(username: str, code: str, expiry_minutes: int = 15) -> None:
    if _db is None:
        return
    now = datetime.utcnow()
    expires_at = (now + timedelta(minutes=expiry_minutes)).isoformat()
    _db.password_resets.delete_many({'username': username.lower().strip()})
    _db.password_resets.insert_one({
        'username': username.lower().strip(),
        'code': str(code).strip(),
        'expires_at': expires_at,
        'created_at': now.isoformat()
    })


def verify_and_clear_reset_code(username: str, code: str) -> bool:
    if _db is None:
        return False
    now = datetime.utcnow().isoformat()
    record = _db.password_resets.find_one({
        'username': username.lower().strip(),
        'code': str(code).strip(),
        'expires_at': {'$gte': now}
    })
    if record:
        _db.password_resets.delete_many({'username': username.lower().strip()})
        return True
    return False


def reset_user_password(username: str, new_password: str) -> bool:
    if _db is None:
        return False
    clean_username = username.lower().strip()
    new_hash = hash_password(new_password)
    res = _db.users.update_one(
        {'username': clean_username},
        {'$set': {'password_hash': new_hash}}
    )
    return res.matched_count > 0


def update_patient_profile(username: str, profile: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Merge validated profile fields into a patient's record. Returns the new profile or None."""
    if _db is None:
        return None
    clean_username = (username or "").lower().strip()
    user = _db.users.find_one({"username": clean_username, "role": "patient"}, {"profile": 1})
    if not user:
        return None
    merged = {**(user.get("profile") or {}), **profile}
    _db.users.update_one({"username": clean_username}, {"$set": {"profile": merged}})
    return merged


def set_user_photo(username: str, photo: str) -> bool:
    """Store (or clear, with "") a user's profile picture as a small data URL."""
    if _db is None:
        return False
    clean_username = (username or "").lower().strip()
    op = {"$set": {"photo": photo}} if photo else {"$unset": {"photo": ""}}
    return _db.users.update_one({"username": clean_username}, op).matched_count > 0


def get_doctor_profile(username: str) -> Optional[Dict[str, Any]]:
    """A clinician's own record: name, email, photo and professional profile. None if not found."""
    if _db is None:
        return None
    clean_username = (username or "").lower().strip()
    u = _db.users.find_one({"username": clean_username, "role": {"$ne": "patient"}},
                           {"_id": 0, "name": 1, "email": 1, "photo": 1, "doctor_profile": 1, "username": 1})
    if not u:
        return None
    return {"username": u["username"], "name": u.get("name", ""), "email": u.get("email", ""),
            "photo": u.get("photo", ""), "profile": u.get("doctor_profile") or {}}


def update_doctor_profile(username: str, profile: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Merge validated fields into a clinician's professional profile. Returns the merged profile."""
    if _db is None:
        return None
    clean_username = (username or "").lower().strip()
    u = _db.users.find_one({"username": clean_username, "role": {"$ne": "patient"}}, {"doctor_profile": 1})
    if not u:
        return None
    merged = {**(u.get("doctor_profile") or {}), **profile}
    _db.users.update_one({"username": clean_username}, {"$set": {"doctor_profile": merged}})
    return merged


def get_all_patients_summary() -> List[Dict[str, Any]]:
    if _db is None:
        return []
    patients = list(_db.users.find({"role": "patient"}, {"_id": 0, "password_hash": 0}).sort("name", 1))
    res = []
    for p in patients:
        u = p["username"]
        chk = _db.patient_checkins.find_one({"username": u}, {"_id": 0}, sort=[("created_at", -1)])
        appt = _db.appointments.find_one(
            {"$or": [{"patient_username": u}, {"patient_name": p.get("name")}], "status": "scheduled"},
            {"_id": 0},
            sort=[("appointment_date", 1), ("appointment_time", 1)]
        )
        p_goals = _db.patient_goals.count_documents({"username": u, "status": "pending"})
        c_goals = _db.patient_goals.count_documents({"username": u, "status": "completed"})
        meds = list(_db.patient_medications.find({"username": u}, {"_id": 0, "id": 0, "username": 0}))

        res.append({
            "id": p.get("id"),
            "username": u,
            "name": p.get("name"),
            "email": p.get("email"),
            "registered_at": p.get("created_at"),
            "profile": p.get("profile") or {},
            "photo": p.get("photo") or "",
            "latest_checkin": chk,
            "next_appointment": appt,
            "goals": {
                "pending": p_goals,
                "completed": c_goals,
                "total": p_goals + c_goals
            },
            "medications": meds
        })
    return res


# -----------------------------------------------------------------------------
# Security Audit Logs
# -----------------------------------------------------------------------------
def log_security_event(event_type: str, username: Optional[str] = None, role: Optional[str] = None, ip_address: Optional[str] = None, details: Optional[str] = None) -> None:
    if _db is None:
        return
    try:
        _db.security_audit_logs.insert_one({
            "id": str(uuid.uuid4()),
            "event_type": event_type,
            "username": username or "anonymous",
            "role": role or "unknown",
            "ip_address": ip_address or "127.0.0.1",
            "details": details or "",
            "created_at": datetime.utcnow().isoformat()
        })
    except Exception:
        pass


def get_security_audit_logs(limit: int = 50) -> List[Dict[str, Any]]:
    if _db is None:
        return []
    return list(_db.security_audit_logs.find({}, {"_id": 0}).sort("created_at", -1).limit(limit))


# -----------------------------------------------------------------------------
# Patient Check-ins & Goals
# -----------------------------------------------------------------------------
def add_patient_checkin(username: str, patient_name: str, mood_score: int, sleep_quality: str, stress_level: str, notes: str) -> Dict[str, Any]:
    if _db is None:
        raise RuntimeError("MongoDB Atlas not connected")
    chk_id = str(uuid.uuid4())
    now = datetime.utcnow().isoformat()
    doc = {
        "id": chk_id,
        "username": username,
        "patient_name": patient_name,
        "mood_score": mood_score,
        "sleep_quality": sleep_quality,
        "stress_level": stress_level,
        "notes": notes,
        "created_at": now
    }
    _db.patient_checkins.insert_one(doc)
    doc.pop("_id", None)
    return doc


def get_patient_checkins(username: Optional[str] = None) -> List[Dict[str, Any]]:
    if _db is None:
        return []
    q = {"username": username} if username else {}
    return list(_db.patient_checkins.find(q, {"_id": 0}).sort("created_at", -1))


def get_patient_goals(username: str) -> List[Dict[str, Any]]:
    if _db is None:
        return []
    return list(_db.patient_goals.find({"username": username}, {"_id": 0}).sort("created_at", -1))


def add_patient_goal(username: str, title: str, description: str = "", category: str = "General",
                     due_date: str = "", assigned_by: str = "", source: str = "manual") -> Dict[str, Any]:
    """Therapist assigns a homework / care-plan item (shown in the patient's 'My Therapy Homework')."""
    if _db is None:
        raise RuntimeError("MongoDB Atlas not connected")
    doc = {
        "id": f"goal-{uuid.uuid4().hex[:8]}",
        "username": username.strip(),
        "title": title.strip(),
        "description": (description or "").strip(),
        "category": category or "General",
        "due_date": due_date or "",
        "status": "pending",
        "assigned_by": assigned_by or "",
        "source": source,  # "manual" | "session"
        "created_at": datetime.utcnow().isoformat(),
    }
    _db.patient_goals.insert_one(doc)
    doc.pop("_id", None)
    return doc


def delete_patient_goal(goal_id: str) -> bool:
    if _db is None:
        return False
    return _db.patient_goals.delete_one({"id": goal_id}).deleted_count > 0


def toggle_patient_goal(goal_id: str, username: str) -> Optional[Dict[str, Any]]:
    if _db is None:
        return None
    goal = _db.patient_goals.find_one({"id": goal_id, "username": username})
    if not goal:
        return None
    new_status = "completed" if goal.get("status") == "pending" else "pending"
    _db.patient_goals.update_one({"id": goal_id}, {"$set": {"status": new_status}})
    return _db.patient_goals.find_one({"id": goal_id}, {"_id": 0})


# -----------------------------------------------------------------------------
# Prescriptions & Medications
# -----------------------------------------------------------------------------
def get_patient_medications(username: str) -> List[Dict[str, Any]]:
    if _db is None:
        return []
    return list(_db.patient_medications.find({"username": username}, {"_id": 0}).sort("created_at", -1))


def add_patient_medication(username: str, medication_name: str, dosage: str, frequency: str, instructions: str, prescribed_by: str) -> Dict[str, Any]:
    if _db is None:
        raise RuntimeError("MongoDB Atlas not connected")
    med_id = f"med-{uuid.uuid4().hex[:8]}"
    now = datetime.utcnow().isoformat()
    doc = {
        "id": med_id,
        "username": username,
        "medication_name": medication_name,
        "dosage": dosage,
        "frequency": frequency,
        "instructions": instructions,
        "prescribed_by": prescribed_by,
        "created_at": now
    }
    _db.patient_medications.insert_one(doc)
    doc.pop("_id", None)
    return doc


def delete_patient_medication(med_id: str) -> bool:
    if _db is None:
        return False
    res = _db.patient_medications.delete_one({"id": med_id})
    return res.deleted_count > 0


def update_patient_medication(med_id: str, data: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    if _db is None:
        return None
    fields = {}
    for k in ["medication_name", "dosage", "frequency", "instructions", "prescribed_by"]:
        if k in data and data[k] is not None:
            fields[k] = str(data[k]).strip()
    if fields:
        _db.patient_medications.update_one({"id": med_id}, {"$set": fields})

    med = _db.patient_medications.find_one({"id": med_id}, {"_id": 0})
    if med:
        u = _db.users.find_one({"username": med.get("username")}, {"name": 1})
        med["patient_name"] = u.get("name") if u else None
    return med


def get_all_patient_prescriptions() -> List[Dict[str, Any]]:
    if _db is None:
        return []
    meds = list(_db.patient_medications.find({}, {"_id": 0}).sort("created_at", -1))
    for m in meds:
        u = _db.users.find_one({"username": m.get("username")}, {"name": 1, "email": 1})
        if u:
            m["patient_name"] = u.get("name")
            m["patient_email"] = u.get("email")
    return meds


# -----------------------------------------------------------------------------
# Direct Doctor-Patient Chat
# -----------------------------------------------------------------------------
def send_direct_message(sender_username: str, sender_name: str, sender_role: str, recipient_username: str, recipient_name: str, patient_username: str, message: str) -> Dict[str, Any]:
    if _db is None:
        raise RuntimeError("MongoDB Atlas not connected")
    msg_id = f"msg-{uuid.uuid4().hex[:8]}"
    now = datetime.utcnow().isoformat()
    doc = {
        "id": msg_id,
        "sender_username": sender_username.lower().strip(),
        "sender_name": sender_name.strip(),
        "sender_role": sender_role.strip(),
        "recipient_username": recipient_username.lower().strip(),
        "recipient_name": recipient_name.strip(),
        "patient_username": patient_username.lower().strip(),
        "message": message.strip(),
        "is_read": 0,
        "created_at": now
    }
    _db.direct_messages.insert_one(doc)
    doc.pop("_id", None)
    return doc


def get_conversation_messages(patient_username: str, doctor_username: Optional[str] = None) -> List[Dict[str, Any]]:
    if _db is None:
        return []
    p_user = patient_username.lower().strip()
    return list(_db.direct_messages.find({"patient_username": p_user}, {"_id": 0}).sort("created_at", 1))


def get_doctor_chat_threads(doctor_username: Optional[str] = None) -> List[Dict[str, Any]]:
    if _db is None:
        return []
    patients = list(_db.users.find({"role": "patient"}, {"_id": 0, "username": 1, "name": 1, "email": 1}).sort("name", 1))
    threads = []
    for p in patients:
        u = p["username"]
        last_msg = _db.direct_messages.find_one({"patient_username": u}, {"_id": 0}, sort=[("created_at", -1)])
        unread = _db.direct_messages.count_documents({"patient_username": u, "sender_role": "patient", "is_read": 0})
        threads.append({
            "patient_username": u,
            "patient_name": p["name"],
            "patient_email": p.get("email"),
            "last_message": last_msg["message"] if last_msg else "No messages yet",
            "last_message_at": last_msg["created_at"] if last_msg else None,
            "last_sender_name": last_msg.get("sender_name") if last_msg else None,
            "unread_count": unread
        })
    threads.sort(key=lambda t: t["last_message_at"] or "", reverse=True)
    return threads


def get_patient_chat_threads(patient_username: str) -> List[Dict[str, Any]]:
    if _db is None:
        return []
    doctors = list(_db.users.find({"role": "therapist"}, {"_id": 0, "username": 1, "name": 1, "email": 1}).sort("name", 1))
    threads = []
    p_user = patient_username.lower().strip()
    for d in doctors:
        d_user = d["username"]
        last_msg = _db.direct_messages.find_one({"patient_username": p_user}, {"_id": 0}, sort=[("created_at", -1)])
        unread = _db.direct_messages.count_documents({"patient_username": p_user, "sender_role": "therapist", "is_read": 0})
        threads.append({
            "doctor_username": d_user,
            "doctor_name": d["name"],
            "doctor_email": d.get("email"),
            "last_message": last_msg["message"] if last_msg else "Start a conversation with your provider",
            "last_message_at": last_msg["created_at"] if last_msg else None,
            "unread_count": unread
        })
    return threads


def mark_messages_read(patient_username: str, reader_role: str) -> int:
    if _db is None:
        return 0
    p_user = patient_username.lower().strip()
    sender_role = "patient" if reader_role == "therapist" else "therapist"
    res = _db.direct_messages.update_many(
        {"patient_username": p_user, "sender_role": sender_role, "is_read": 0},
        {"$set": {"is_read": 1}}
    )
    return res.modified_count


# -----------------------------------------------------------------------------
# Appointments & Scheduling
# -----------------------------------------------------------------------------
def db_list_appointments(patient_username: Optional[str] = None) -> List[Dict[str, Any]]:
    if _db is None:
        return []
    q: Dict[str, Any] = {}
    if patient_username:
        q["$or"] = [{"patient_username": patient_username}, {"patient_name": patient_username}]
    return list(_db.appointments.find(q, {"_id": 0}).sort([("appointment_date", -1), ("appointment_time", 1)]))


def db_get_booked_slots(date: str) -> List[str]:
    if _db is None:
        return []
    appts = _db.appointments.find({"appointment_date": date, "status": {"$ne": "cancelled"}}, {"appointment_time": 1})
    return [a["appointment_time"] for a in appts if "appointment_time" in a]


def db_check_slot_available(date: str, time: str, exclude_id: Optional[str] = None) -> bool:
    if _db is None:
        return True
    q: Dict[str, Any] = {
        "appointment_date": date,
        "appointment_time": time,
        "status": {"$ne": "cancelled"}
    }
    if exclude_id:
        q["id"] = {"$ne": exclude_id}
    return _db.appointments.count_documents(q) == 0


def db_create_appointment(data: Dict[str, Any]) -> Dict[str, Any]:
    if _db is None:
        raise RuntimeError("MongoDB Atlas not connected")
    if not db_check_slot_available(data.get("appointment_date"), data.get("appointment_time")):
        raise ValueError(f"Time slot {data.get('appointment_time')} on {data.get('appointment_date')} is already booked.")

    appt_id = data.get("id") or str(uuid.uuid4())
    now = datetime.utcnow().isoformat()
    doc = {
        "id": appt_id,
        "patient_name": data.get("patient_name", "").strip(),
        "patient_username": data.get("patient_username"),
        "appointment_date": data.get("appointment_date"),
        "appointment_time": data.get("appointment_time"),
        "appointment_type": data.get("appointment_type", "Therapy Session"),
        "notes": data.get("notes", ""),
        "status": data.get("status", "scheduled"),
        "session_id": data.get("session_id"),
        "created_at": now,
        "updated_at": now
    }
    _db.appointments.insert_one(doc)
    doc.pop("_id", None)
    return doc


def db_update_appointment(appt_id: str, data: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    if _db is None:
        return None
    current = _db.appointments.find_one({"id": appt_id})
    if not current:
        return None

    new_date = data.get("appointment_date", current["appointment_date"])
    new_time = data.get("appointment_time", current["appointment_time"])
    new_status = data.get("status", current["status"])

    if new_status != "cancelled" and (new_date != current["appointment_date"] or new_time != current["appointment_time"]):
        if not db_check_slot_available(new_date, new_time, exclude_id=appt_id):
            raise ValueError(f"Time slot {new_time} on {new_date} is already booked.")

    fields = dict(data)
    fields["updated_at"] = datetime.utcnow().isoformat()
    _db.appointments.update_one({"id": appt_id}, {"$set": fields})
    return _db.appointments.find_one({"id": appt_id}, {"_id": 0})


def db_delete_appointment(appt_id: str) -> bool:
    if _db is None:
        return False
    res = _db.appointments.delete_one({"id": appt_id})
    return res.deleted_count > 0


# -----------------------------------------------------------------------------
# Billing & Transactions
# -----------------------------------------------------------------------------
def create_transaction(data: Dict[str, Any]) -> Dict[str, Any]:
    if _db is None:
        raise RuntimeError("MongoDB Atlas not connected")
    tx_id = data.get("id") or f"tx-{uuid.uuid4().hex[:8]}"
    invoice_num = data.get("invoice_number") or f"INV-2026-{uuid.uuid4().hex[:6].upper()}"
    now = datetime.utcnow().isoformat()
    paid_at = now if data.get("payment_status") == "paid" else data.get("paid_at")

    doc = {
        "id": tx_id,
        "invoice_number": invoice_num,
        "patient_username": data.get("patient_username"),
        "patient_name": data.get("patient_name", "").strip(),
        "doctor_name": data.get("doctor_name", "Dr. Alex Admin").strip(),
        "service_description": data.get("service_description", "Clinical Therapy Session").strip(),
        "amount": float(data.get("amount", 150.0)),
        "currency": data.get("currency", "USD"),
        "payment_status": data.get("payment_status", "paid"),
        "payment_method": data.get("payment_method", "Credit Card"),
        "transaction_reference": data.get("transaction_reference") or f"TXN-{uuid.uuid4().hex[:8].upper()}",
        "notes": data.get("notes", ""),
        "created_at": now,
        "paid_at": paid_at
    }
    _db.transactions.insert_one(doc)
    doc.pop("_id", None)
    return doc


def get_transactions(patient_username: Optional[str] = None) -> List[Dict[str, Any]]:
    if _db is None:
        return []
    q = {"patient_username": patient_username} if patient_username else {}
    txs = list(_db.transactions.find(q, {"_id": 0}).sort("created_at", -1))
    for tx in txs:
        if not tx.get("patient_email") and tx.get("patient_username"):
            u = _db.users.find_one({"username": tx["patient_username"]}, {"email": 1})
            if u:
                tx["patient_email"] = u.get("email")
    return txs


def get_transaction_by_id(tx_id: str) -> Optional[Dict[str, Any]]:
    if _db is None:
        return None
    tx = _db.transactions.find_one({"id": tx_id}, {"_id": 0})
    if tx and not tx.get("patient_email") and tx.get("patient_username"):
        u = _db.users.find_one({"username": tx["patient_username"]}, {"email": 1})
        if u:
            tx["patient_email"] = u.get("email")
    return tx


def update_transaction_status(tx_id: str, payment_status: str, payment_method: Optional[str] = None) -> Optional[Dict[str, Any]]:
    if _db is None:
        return None
    now = datetime.utcnow().isoformat()
    fields: Dict[str, Any] = {"payment_status": payment_status}
    if payment_status == "paid":
        fields["paid_at"] = now
    if payment_method:
        fields["payment_method"] = payment_method

    _db.transactions.update_one({"id": tx_id}, {"$set": fields})
    return get_transaction_by_id(tx_id)


def delete_transaction(tx_id: str) -> bool:
    if _db is None:
        return False
    res = _db.transactions.delete_one({"id": tx_id})
    return res.deleted_count > 0


# -----------------------------------------------------------------------------
# Patient Summarized Clinical Notes (Per-Patient SOAP / BIRP / Summaries)
# -----------------------------------------------------------------------------
def save_patient_note(data: Dict[str, Any]) -> Dict[str, Any]:
    """Saves or updates a separate clinical summarized note for a specific patient."""
    if _db is None:
        raise RuntimeError("MongoDB Atlas not connected")
    note_id = data.get("note_id") or data.get("id") or str(uuid.uuid4())
    now = datetime.utcnow().isoformat()

    p_username = str(data.get("patient_username", "")).strip()
    p_name = str(data.get("patient_name", "")).strip()
    if not p_name and p_username:
        u = _db.users.find_one({"username": p_username}, {"name": 1})
        if u and u.get("name"):
            p_name = u["name"]

    doc = {
        "id": note_id,
        "note_id": note_id,
        "patient_username": p_username,
        "patient_name": p_name or p_username,
        "therapist_username": str(data.get("therapist_username", "")).strip(),
        "title": str(data.get("title") or "Session Clinical Summary").strip(),
        "note_type": str(data.get("note_type", "soap")).lower(),
        "summary": data.get("summary", ""),
        "soap": data.get("soap", ""),
        "birp": data.get("birp", ""),
        "combined_note": data.get("combined_note", ""),
        "transcript": data.get("transcript", ""),
        "created_at": data.get("created_at") or now,
        "updated_at": now
    }
    _db.patient_notes.update_one({"id": note_id}, {"$set": doc}, upsert=True)
    saved = _db.patient_notes.find_one({"id": note_id}, {"_id": 0})
    return saved or doc


def get_patient_notes(patient_username: Optional[str] = None, therapist_username: Optional[str] = None) -> List[Dict[str, Any]]:
    """Retrieves all clinical summarized notes, optionally filtered by patient or therapist."""
    if _db is None:
        return []
    q = {}
    if patient_username:
        q["patient_username"] = patient_username
    if therapist_username:
        q["therapist_username"] = therapist_username
    return list(_db.patient_notes.find(q, {"_id": 0}).sort("created_at", -1))


def get_patient_note_by_id(note_id: str) -> Optional[Dict[str, Any]]:
    """Fetches a single clinical summarized note by its unique ID."""
    if _db is None:
        return None
    return _db.patient_notes.find_one({"$or": [{"id": note_id}, {"note_id": note_id}]}, {"_id": 0})


def update_patient_note(note_id: str, data: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Updates fields on an existing clinical note."""
    if _db is None:
        return None
    now = datetime.utcnow().isoformat()
    fields = {k: v for k, v in data.items() if k not in ("_id", "id", "note_id")}
    fields["updated_at"] = now
    _db.patient_notes.update_one({"$or": [{"id": note_id}, {"note_id": note_id}]}, {"$set": fields})
    return get_patient_note_by_id(note_id)


def delete_patient_note(note_id: str) -> bool:
    """Deletes a clinical summarized note."""
    if _db is None:
        return False
    res = _db.patient_notes.delete_one({"$or": [{"id": note_id}, {"note_id": note_id}]})
    return res.deleted_count > 0


# -----------------------------------------------------------------------------
# Patient documents (lab reports etc. uploaded from the patient's profile)
# -----------------------------------------------------------------------------
def add_patient_document(username: str, filename: str, content_type: str, data: bytes,
                         title: str = "", category: str = "Lab report", uploaded_by: str = "") -> Dict[str, Any]:
    if _db is None:
        raise RuntimeError("MongoDB Atlas not connected")
    from bson.binary import Binary
    doc = {
        "id": f"doc-{uuid.uuid4().hex[:10]}",
        "username": username.lower().strip(),
        "filename": filename,
        "title": (title or filename).strip()[:120],
        "category": category,
        "content_type": content_type,
        "size": len(data),
        "data": Binary(data),
        "uploaded_by": uploaded_by,
        "uploaded_at": datetime.utcnow().isoformat(),
    }
    _db.patient_documents.insert_one(doc)
    return {k: v for k, v in doc.items() if k not in ("_id", "data")}


def list_patient_documents(username: str) -> List[Dict[str, Any]]:
    if _db is None:
        return []
    return list(_db.patient_documents.find({"username": username.lower().strip()},
                                           {"_id": 0, "data": 0}).sort("uploaded_at", -1))


def get_patient_document(doc_id: str) -> Optional[Dict[str, Any]]:
    """Full document including its bytes (`data`)."""
    if _db is None:
        return None
    doc = _db.patient_documents.find_one({"id": doc_id}, {"_id": 0})
    if doc and doc.get("data") is not None:
        doc["data"] = bytes(doc["data"])
    return doc


def delete_patient_document(doc_id: str, username: str) -> bool:
    if _db is None:
        return False
    return _db.patient_documents.delete_one({"id": doc_id, "username": username.lower().strip()}).deleted_count > 0


def status() -> dict:
    """Safe connection diagnostics for /health: no URI, host or credentials."""
    return {"uri_configured": bool(get_mongo_uri()), "last_error": _last_error or None}
