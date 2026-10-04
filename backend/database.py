import sqlite3
import hashlib
import os
import uuid
from datetime import datetime
from pathlib import Path
from typing import Optional, Dict, List, Any

DB_DIR = Path(__file__).resolve().parent.parent / "data"
DB_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH = DB_DIR / "therapy_notes.db"

def get_db():
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    return conn

def hash_password(password: str) -> str:
    """Hash password using salted bcrypt, with fallback to sha256."""
    try:
        import bcrypt
        return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")
    except Exception:
        salt = "tns_therapy_salt_2026"
        return hashlib.sha256((salt + password).encode("utf-8")).hexdigest()

def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify password against bcrypt hash or legacy sha256 hash."""
    try:
        import bcrypt
        if hashed_password.startswith("$2b$") or hashed_password.startswith("$2a$"):
            return bcrypt.checkpw(plain_password.encode("utf-8"), hashed_password.encode("utf-8"))
    except Exception:
        pass
    # Fallback to deterministic SHA-256
    salt = "tns_therapy_salt_2026"
    expected = hashlib.sha256((salt + plain_password).encode("utf-8")).hexdigest()
    return expected == hashed_password

def init_db():
    """Initialize database tables and seed default users."""
    conn = get_db()
    cursor = conn.cursor()

    # Users table
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS users (
        id TEXT PRIMARY KEY,
        username TEXT UNIQUE NOT NULL,
        password_hash TEXT NOT NULL,
        name TEXT NOT NULL,
        role TEXT NOT NULL, -- 'therapist' | 'patient'
        email TEXT,
        created_at TEXT NOT NULL
    );
    """)

    # Security Audit Logs table
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS security_audit_logs (
        id TEXT PRIMARY KEY,
        event_type TEXT NOT NULL,  -- 'LOGIN_SUCCESS' | 'LOGIN_FAILED' | 'ACCOUNT_LOCKED' | 'REGISTRATION' | 'UNAUTHORIZED_ACCESS'
        username TEXT,
        role TEXT,
        ip_address TEXT,
        details TEXT,
        created_at TEXT NOT NULL
    );
    """)

    # Patient Check-ins table (daily/pre-session check-in)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS patient_checkins (
        id TEXT PRIMARY KEY,
        username TEXT NOT NULL,
        patient_name TEXT NOT NULL,
        mood_score INTEGER NOT NULL, -- 1 to 10
        sleep_quality TEXT,          -- 'poor' | 'fair' | 'good' | 'great'
        stress_level TEXT,           -- 'low' | 'moderate' | 'high' | 'severe'
        notes TEXT,
        created_at TEXT NOT NULL
    );
    """)

    # Patient Goals / Homework table
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS patient_goals (
        id TEXT PRIMARY KEY,
        username TEXT NOT NULL,
        title TEXT NOT NULL,
        description TEXT,
        due_date TEXT,
        status TEXT NOT NULL DEFAULT 'pending', -- 'pending' | 'completed'
        created_at TEXT NOT NULL
    );
    """)

    # Patient Prescribed Medications view
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS patient_medications (
        id TEXT PRIMARY KEY,
        username TEXT NOT NULL,
        medication_name TEXT NOT NULL,
        dosage TEXT,
        frequency TEXT,
        instructions TEXT,
        prescribed_by TEXT,
        created_at TEXT NOT NULL
    );
    """)

    # Appointments table
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS appointments (
        id TEXT PRIMARY KEY,
        patient_name TEXT NOT NULL,
        patient_username TEXT,
        appointment_date TEXT NOT NULL,
        appointment_time TEXT NOT NULL,
        appointment_type TEXT NOT NULL,
        notes TEXT,
        status TEXT NOT NULL DEFAULT 'scheduled',
        session_id TEXT,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    );
    """)

    # Direct Doctor-Patient Messages table
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS direct_messages (
        id TEXT PRIMARY KEY,
        sender_username TEXT NOT NULL,
        sender_name TEXT NOT NULL,
        sender_role TEXT NOT NULL,  -- 'therapist' | 'patient'
        recipient_username TEXT NOT NULL,
        recipient_name TEXT NOT NULL,
        patient_username TEXT NOT NULL,  -- patient thread identifier
        message TEXT NOT NULL,
        is_read INTEGER DEFAULT 0,
        created_at TEXT NOT NULL
    );
    """)

    conn.commit()

    # Seed default users if users table is empty
    cursor.execute("SELECT COUNT(*) FROM users")
    count = cursor.fetchone()[0]
    if count == 0:
        now = datetime.utcnow().isoformat()
        default_users = [
            ("user-1", "admin", hash_password("admin123"), "Dr. Alex Admin", "therapist", "admin@clinic.com", now),
            ("user-2", "dr_smith", hash_password("therapist123"), "Dr. Emily Smith, PsyD", "therapist", "esmith@clinic.com", now),
            ("user-3", "patient_alex", hash_password("patient123"), "Alex Johnson", "patient", "alex.j@example.com", now),
            ("user-4", "sarah_m", hash_password("patient123"), "Sarah Miller", "patient", "sarah.m@example.com", now),
        ]
        cursor.executemany(
            "INSERT INTO users (id, username, password_hash, name, role, email, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
            default_users
        )

        # Seed sample appointments for Alex Johnson
        sample_appts = [
            ("appt-1", "Alex Johnson", "patient_alex", "2026-10-02", "10:00", "Follow-up CBT Session", "Focus on anxiety reduction techniques", "scheduled", None, now, now),
            ("appt-2", "Sarah Miller", "sarah_m", "2026-10-03", "14:30", "Bi-weekly Therapy", "Review sleep hygiene diary", "scheduled", None, now, now),
            ("appt-3", "Alex Johnson", "patient_alex", "2026-09-20", "11:00", "Initial Evaluation", "Session completed and transcript processed", "completed", "session-demo-1", now, now),
        ]
        cursor.executemany(
            "INSERT INTO appointments (id, patient_name, patient_username, appointment_date, appointment_time, appointment_type, notes, status, session_id, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            sample_appts
        )

        # Seed sample goals/homework for Alex Johnson
        sample_goals = [
            ("goal-1", "patient_alex", "Daily 5-minute Box Breathing", "Practice box breathing before going to sleep or during high stress moments.", "Daily", "completed", now),
            ("goal-2", "patient_alex", "Thought Tracking Journal", "Write down 2 automatic negative thoughts and challenge them with balanced thoughts.", "2026-10-01", "pending", now),
            ("goal-3", "patient_alex", "Outdoor Walk & Screen Break", "Take a 20-minute walk outside without phone notifications.", "Weekly", "pending", now),
            ("goal-4", "sarah_m", "Sleep Routine Consistency", "Turn off electronic screens 45 minutes before bedtime.", "Daily", "pending", now),
        ]
        cursor.executemany(
            "INSERT INTO patient_goals (id, username, title, description, due_date, status, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
            sample_goals
        )

        # Seed sample medications for Alex Johnson
        sample_meds = [
            ("med-1", "patient_alex", "Sertraline (Zoloft)", "50 mg", "Once daily in morning", "Take with food. Monitor for mild nausea.", "Dr. Emily Smith", now),
            ("med-2", "patient_alex", "Hydroxyzine (Vistaril)", "25 mg", "As needed for acute anxiety", "Take 1 tablet up to twice daily PRN for panic or sleep.", "Dr. Emily Smith", now),
        ]
        cursor.executemany(
            "INSERT INTO patient_medications (id, username, medication_name, dosage, frequency, instructions, prescribed_by, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            sample_meds
        )

        # Seed initial checkin
        sample_checkins = [
            ("chk-1", "patient_alex", "Alex Johnson", 7, "fair", "moderate", "Feeling more grounded today after practicing breathing exercises. Sleep was a bit restless.", now)
        ]
        cursor.executemany(
            "INSERT INTO patient_checkins (id, username, patient_name, mood_score, sleep_quality, stress_level, notes, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            sample_checkins
        )

        conn.commit()

    # Seed initial direct messages if table is empty
    cursor.execute("SELECT COUNT(*) FROM direct_messages")
    msg_count = cursor.fetchone()[0]
    if msg_count == 0:
        now = datetime.utcnow().isoformat()
        sample_messages = [
            ("msg-1", "admin", "Dr. Alex Admin", "therapist", "patient_alex", "Alex Johnson", "patient_alex", "Hello Alex, welcome to our clinical care portal. Please let me know how you are feeling with your prescribed medication dosage.", 1, now),
            ("msg-2", "patient_alex", "Alex Johnson", "patient", "admin", "Dr. Alex Admin", "patient_alex", "Hi Dr. Alex, the morning Sertraline has helped stabilize my mood. I had a slight headache earlier in the week but it passed.", 1, now),
            ("msg-3", "admin", "Dr. Alex Admin", "therapist", "patient_alex", "Alex Johnson", "patient_alex", "That is great to hear, Alex. If you ever experience persistent headaches or anxiety spikes, feel free to message me here.", 0, now),
            ("msg-4", "sarah_m", "Sarah Miller", "patient", "admin", "Dr. Alex Admin", "sarah_m", "Hello Doctor, I wanted to ask about adjusting my evening routine for better sleep.", 0, now),
        ]
        cursor.executemany(
            "INSERT INTO direct_messages (id, sender_username, sender_name, sender_role, recipient_username, recipient_name, patient_username, message, is_read, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            sample_messages
        )
        conn.commit()

    conn.close()

# Initialize upon import
init_db()

# User helpers
def create_user(username: str, password: str, name: str, role: str, email: Optional[str] = None) -> Dict[str, Any]:
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("SELECT id FROM users WHERE username = ?", (username.lower().strip(),))
    if cursor.fetchone():
        conn.close()
        raise ValueError("Username already taken")

    user_id = str(uuid.uuid4())
    now = datetime.utcnow().isoformat()
    p_hash = hash_password(password)
    clean_username = username.lower().strip()
    clean_role = "patient" if role.lower() == "patient" else "therapist"

    cursor.execute(
        "INSERT INTO users (id, username, password_hash, name, role, email, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
        (user_id, clean_username, p_hash, name.strip(), clean_role, email or "", now)
    )
    conn.commit()
    conn.close()
    return {
        "id": user_id,
        "username": clean_username,
        "name": name.strip(),
        "role": clean_role,
        "email": email or ""
    }

def authenticate_user(username: str, password: str) -> Optional[Dict[str, Any]]:
    clean_username = username.lower().strip()
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM users WHERE username = ?", (clean_username,))
    row = cursor.fetchone()
    conn.close()

    if row:
        if verify_password(password, row["password_hash"]):
            return {
                "id": row["id"],
                "username": row["username"],
                "name": row["name"],
                "role": row["role"],
                "email": row["email"]
            }
    return None

def log_security_event(event_type: str, username: Optional[str] = None, role: Optional[str] = None, ip_address: Optional[str] = None, details: Optional[str] = None) -> None:
    try:
        conn = get_db()
        cursor = conn.cursor()
        now = datetime.utcnow().isoformat()
        cursor.execute(
            "INSERT INTO security_audit_logs (id, event_type, username, role, ip_address, details, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (str(uuid.uuid4()), event_type, username or "anonymous", role or "unknown", ip_address or "127.0.0.1", details or "", now)
        )
        conn.commit()
        conn.close()
    except Exception as e:
        print(f"Failed to log security event: {e}")

def get_security_audit_logs(limit: int = 50) -> List[Dict[str, Any]]:
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM security_audit_logs ORDER BY created_at DESC LIMIT ?", (limit,))
    rows = cursor.fetchall()
    conn.close()
    return [dict(r) for r in rows]

# Patient Checkin Helpers
def add_patient_checkin(username: str, patient_name: str, mood_score: int, sleep_quality: str, stress_level: str, notes: str) -> Dict[str, Any]:
    conn = get_db()
    cursor = conn.cursor()
    chk_id = str(uuid.uuid4())
    now = datetime.utcnow().isoformat()
    cursor.execute(
        "INSERT INTO patient_checkins (id, username, patient_name, mood_score, sleep_quality, stress_level, notes, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (chk_id, username, patient_name, mood_score, sleep_quality, stress_level, notes, now)
    )
    conn.commit()
    conn.close()
    return {
        "id": chk_id,
        "username": username,
        "patient_name": patient_name,
        "mood_score": mood_score,
        "sleep_quality": sleep_quality,
        "stress_level": stress_level,
        "notes": notes,
        "created_at": now
    }

def get_patient_checkins(username: Optional[str] = None) -> List[Dict[str, Any]]:
    conn = get_db()
    cursor = conn.cursor()
    if username:
        cursor.execute("SELECT * FROM patient_checkins WHERE username = ? ORDER BY created_at DESC", (username,))
    else:
        cursor.execute("SELECT * FROM patient_checkins ORDER BY created_at DESC")
    rows = cursor.fetchall()
    conn.close()
    return [dict(r) for r in rows]

# Patient Goals Helpers
def get_patient_goals(username: str) -> List[Dict[str, Any]]:
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM patient_goals WHERE username = ? ORDER BY created_at DESC", (username,))
    rows = cursor.fetchall()
    conn.close()
    return [dict(r) for r in rows]

def toggle_patient_goal(goal_id: str, username: str) -> Optional[Dict[str, Any]]:
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM patient_goals WHERE id = ? AND username = ?", (goal_id, username))
    row = cursor.fetchone()
    if not row:
        conn.close()
        return None
    new_status = "completed" if row["status"] == "pending" else "pending"
    cursor.execute("UPDATE patient_goals SET status = ? WHERE id = ?", (new_status, goal_id))
    conn.commit()
    cursor.execute("SELECT * FROM patient_goals WHERE id = ?", (goal_id,))
    updated = cursor.fetchone()
    conn.close()
    return dict(updated)

# Patient Medications & Prescriptions Helpers
def get_patient_medications(username: str) -> List[Dict[str, Any]]:
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT pm.*, u.name as patient_name 
        FROM patient_medications pm
        LEFT JOIN users u ON pm.username = u.username
        WHERE pm.username = ? 
        ORDER BY pm.created_at DESC
    """, (username.lower().strip(),))
    rows = cursor.fetchall()
    conn.close()
    return [dict(r) for r in rows]

def add_patient_medication(username: str, medication_name: str, dosage: str, frequency: str, instructions: str, prescribed_by: str) -> Dict[str, Any]:
    conn = get_db()
    cursor = conn.cursor()
    med_id = f"med-{uuid.uuid4().hex[:8]}"
    now = datetime.utcnow().isoformat()
    clean_user = username.lower().strip()
    cursor.execute("""
        INSERT INTO patient_medications (id, username, medication_name, dosage, frequency, instructions, prescribed_by, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        med_id,
        clean_user,
        medication_name.strip(),
        dosage.strip() if dosage else "As directed",
        frequency.strip() if frequency else "Once daily",
        instructions.strip() if instructions else "Take as directed",
        prescribed_by.strip() if prescribed_by else "Clinical Staff",
        now
    ))
    conn.commit()
    cursor.execute("""
        SELECT pm.*, u.name as patient_name 
        FROM patient_medications pm
        LEFT JOIN users u ON pm.username = u.username
        WHERE pm.id = ?
    """, (med_id,))
    row = cursor.fetchone()
    conn.close()
    return dict(row)

def delete_patient_medication(med_id: str) -> bool:
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM patient_medications WHERE id = ?", (med_id,))
    deleted = cursor.rowcount > 0
    conn.commit()
    conn.close()
    return deleted

def update_patient_medication(med_id: str, data: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM patient_medications WHERE id = ?", (med_id,))
    row = cursor.fetchone()
    if not row:
        conn.close()
        return None

    fields = []
    values = []
    for k in ["medication_name", "dosage", "frequency", "instructions", "prescribed_by"]:
        if k in data and data[k] is not None:
            fields.append(f"{k} = ?")
            values.append(str(data[k]).strip())

    if fields:
        values.append(med_id)
        cursor.execute(f"UPDATE patient_medications SET {', '.join(fields)} WHERE id = ?", values)
        conn.commit()

    cursor.execute("""
        SELECT pm.*, u.name as patient_name 
        FROM patient_medications pm
        LEFT JOIN users u ON pm.username = u.username
        WHERE pm.id = ?
    """, (med_id,))
    updated = cursor.fetchone()
    conn.close()
    return dict(updated) if updated else None

def get_all_patient_prescriptions() -> List[Dict[str, Any]]:
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT pm.*, u.name as patient_name, u.email as patient_email
        FROM patient_medications pm
        LEFT JOIN users u ON pm.username = u.username
        ORDER BY pm.created_at DESC
    """)
    rows = cursor.fetchall()
    conn.close()
    return [dict(r) for r in rows]

# Direct Doctor-Patient Messaging Helpers
def send_direct_message(sender_username: str, sender_name: str, sender_role: str, recipient_username: str, recipient_name: str, patient_username: str, message: str) -> Dict[str, Any]:
    conn = get_db()
    cursor = conn.cursor()
    msg_id = f"msg-{uuid.uuid4().hex[:8]}"
    now = datetime.utcnow().isoformat()
    cursor.execute("""
        INSERT INTO direct_messages (id, sender_username, sender_name, sender_role, recipient_username, recipient_name, patient_username, message, is_read, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0, ?)
    """, (
        msg_id,
        sender_username.lower().strip(),
        sender_name.strip(),
        sender_role.strip(),
        recipient_username.lower().strip(),
        recipient_name.strip(),
        patient_username.lower().strip(),
        message.strip(),
        now
    ))
    conn.commit()
    cursor.execute("SELECT * FROM direct_messages WHERE id = ?", (msg_id,))
    row = cursor.fetchone()
    conn.close()
    return dict(row)

def get_conversation_messages(patient_username: str, doctor_username: Optional[str] = None) -> List[Dict[str, Any]]:
    conn = get_db()
    cursor = conn.cursor()
    p_user = patient_username.lower().strip()
    cursor.execute("""
        SELECT * FROM direct_messages 
        WHERE patient_username = ?
        ORDER BY created_at ASC
    """, (p_user,))
    rows = cursor.fetchall()
    conn.close()
    return [dict(r) for r in rows]

def get_doctor_chat_threads(doctor_username: Optional[str] = None) -> List[Dict[str, Any]]:
    """Return all patient conversation threads for the clinician with unread counts and last message."""
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("SELECT username, name, email FROM users WHERE role = 'patient' ORDER BY name ASC")
    patients = cursor.fetchall()
    threads = []
    for p in patients:
        u = p["username"]
        cursor.execute("SELECT * FROM direct_messages WHERE patient_username = ? ORDER BY created_at DESC LIMIT 1", (u,))
        last_msg = cursor.fetchone()
        cursor.execute("SELECT COUNT(*) FROM direct_messages WHERE patient_username = ? AND sender_role = 'patient' AND is_read = 0", (u,))
        unread = cursor.fetchone()[0]
        threads.append({
            "patient_username": u,
            "patient_name": p["name"],
            "patient_email": p["email"],
            "last_message": last_msg["message"] if last_msg else "No messages yet",
            "last_message_at": last_msg["created_at"] if last_msg else None,
            "last_sender_name": last_msg["sender_name"] if last_msg else None,
            "unread_count": unread
        })
    conn.close()
    threads.sort(key=lambda t: t["last_message_at"] or "", reverse=True)
    return threads

def get_patient_chat_threads(patient_username: str) -> List[Dict[str, Any]]:
    """Return care team providers for this patient."""
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("SELECT username, name, email FROM users WHERE role = 'therapist' ORDER BY name ASC")
    doctors = cursor.fetchall()
    threads = []
    p_user = patient_username.lower().strip()
    for d in doctors:
        d_user = d["username"]
        cursor.execute("SELECT * FROM direct_messages WHERE patient_username = ? ORDER BY created_at DESC LIMIT 1", (p_user,))
        last_msg = cursor.fetchone()
        cursor.execute("SELECT COUNT(*) FROM direct_messages WHERE patient_username = ? AND sender_role = 'therapist' AND is_read = 0", (p_user,))
        unread = cursor.fetchone()[0]
        threads.append({
            "doctor_username": d_user,
            "doctor_name": d["name"],
            "doctor_email": d["email"],
            "last_message": last_msg["message"] if last_msg else "Start a conversation with your provider",
            "last_message_at": last_msg["created_at"] if last_msg else None,
            "unread_count": unread
        })
    conn.close()
    return threads

def mark_messages_read(patient_username: str, reader_role: str) -> int:
    conn = get_db()
    cursor = conn.cursor()
    p_user = patient_username.lower().strip()
    if reader_role == "therapist":
        cursor.execute("UPDATE direct_messages SET is_read = 1 WHERE patient_username = ? AND sender_role = 'patient'", (p_user,))
    else:
        cursor.execute("UPDATE direct_messages SET is_read = 1 WHERE patient_username = ? AND sender_role = 'therapist'", (p_user,))
    affected = cursor.rowcount
    conn.commit()
    conn.close()
    return affected

def get_all_patients_summary() -> List[Dict[str, Any]]:
    """Return consolidated clinical details for all patients for the Admin/Clinician dashboard."""
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("SELECT id, username, name, email, created_at FROM users WHERE role = 'patient' ORDER BY name ASC")
    patient_rows = cursor.fetchall()

    results = []
    for p in patient_rows:
        uname = p["username"]
        p_name = p["name"]

        # Latest checkin
        cursor.execute("SELECT * FROM patient_checkins WHERE username = ? ORDER BY created_at DESC LIMIT 1", (uname,))
        latest_chk = cursor.fetchone()

        # Next upcoming appointment
        cursor.execute(
            "SELECT * FROM appointments WHERE (patient_username = ? OR patient_name LIKE ?) AND status = 'scheduled' ORDER BY appointment_date, appointment_time LIMIT 1",
            (uname, f"%{p_name}%")
        )
        next_appt = cursor.fetchone()

        # Goals counts
        cursor.execute("SELECT status, COUNT(*) as cnt FROM patient_goals WHERE username = ? GROUP BY status", (uname,))
        goal_rows = cursor.fetchall()
        goals_summary = {"pending": 0, "completed": 0, "total": 0}
        for g in goal_rows:
            goals_summary[g["status"]] = g["cnt"]
            goals_summary["total"] += g["cnt"]

        # Medications list
        cursor.execute("SELECT medication_name, dosage, frequency FROM patient_medications WHERE username = ?", (uname,))
        med_rows = cursor.fetchall()
        meds = [dict(m) for m in med_rows]

        results.append({
            "id": p["id"],
            "username": uname,
            "name": p_name,
            "email": p["email"],
            "registered_at": p["created_at"],
            "latest_checkin": dict(latest_chk) if latest_chk else None,
            "next_appointment": dict(next_appt) if next_appt else None,
            "goals": goals_summary,
            "medications": meds,
        })

    conn.close()
    return results

# Appointments DB Helpers
def db_list_appointments(patient_username: Optional[str] = None) -> List[Dict[str, Any]]:
    conn = get_db()
    cursor = conn.cursor()
    if patient_username:
        cursor.execute(
            "SELECT * FROM appointments WHERE patient_username = ? OR patient_name LIKE ? ORDER BY appointment_date, appointment_time",
            (patient_username, f"%{patient_username}%")
        )
    else:
        cursor.execute("SELECT * FROM appointments ORDER BY appointment_date, appointment_time")
    rows = cursor.fetchall()
    conn.close()
    return [dict(r) for r in rows]

def db_get_booked_slots(date: str) -> List[str]:
    """Return all active (non-cancelled) booked times for a specific date."""
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute(
        "SELECT appointment_time FROM appointments WHERE appointment_date = ? AND status != 'cancelled'",
        (date,)
    )
    rows = cursor.fetchall()
    conn.close()
    return [r["appointment_time"] for r in rows]

def db_check_slot_available(date: str, time: str, exclude_id: Optional[str] = None) -> bool:
    """Check if a time slot is available on the given date (excluding cancelled appointments)."""
    conn = get_db()
    cursor = conn.cursor()
    if exclude_id:
        cursor.execute(
            "SELECT COUNT(*) FROM appointments WHERE appointment_date = ? AND appointment_time = ? AND status != 'cancelled' AND id != ?",
            (date, time, exclude_id)
        )
    else:
        cursor.execute(
            "SELECT COUNT(*) FROM appointments WHERE appointment_date = ? AND appointment_time = ? AND status != 'cancelled'",
            (date, time)
        )
    count = cursor.fetchone()[0]
    conn.close()
    return count == 0

def db_create_appointment(data: Dict[str, Any]) -> Dict[str, Any]:
    appt_date = data.get("appointment_date")
    appt_time = data.get("appointment_time")
    
    if not db_check_slot_available(appt_date, appt_time):
        raise ValueError(f"The appointment slot at {appt_time} on {appt_date} is already booked by another patient.")

    conn = get_db()
    cursor = conn.cursor()
    appt_id = data.get("id") or str(uuid.uuid4())
    now = datetime.utcnow().isoformat()
    cursor.execute("""
        INSERT INTO appointments (id, patient_name, patient_username, appointment_date, appointment_time, appointment_type, notes, status, session_id, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        appt_id,
        data.get("patient_name", "").strip(),
        data.get("patient_username"),
        appt_date,
        appt_time,
        data.get("appointment_type", "Therapy Session"),
        data.get("notes", ""),
        data.get("status", "scheduled"),
        data.get("session_id"),
        now,
        now
    ))
    conn.commit()
    cursor.execute("SELECT * FROM appointments WHERE id = ?", (appt_id,))
    row = cursor.fetchone()
    conn.close()
    return dict(row)

def db_update_appointment(appt_id: str, data: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM appointments WHERE id = ?", (appt_id,))
    row = cursor.fetchone()
    target_date = data.get("appointment_date") or row["appointment_date"]
    target_time = data.get("appointment_time") or row["appointment_time"]
    target_status = data.get("status") or row["status"]
    if target_status != 'cancelled' and (data.get("appointment_date") or data.get("appointment_time")):
        if not db_check_slot_available(target_date, target_time, exclude_id=appt_id):
            conn.close()
            raise ValueError(f"The slot at {target_time} on {target_date} is already booked by another appointment.")

    fields = []
    values = []
    for k in ["patient_name", "appointment_date", "appointment_time", "appointment_type", "notes", "status", "session_id"]:
        if k in data and data[k] is not None:
            fields.append(f"{k} = ?")
            values.append(data[k])

    if fields:
        fields.append("updated_at = ?")
        values.append(datetime.utcnow().isoformat())
        values.append(appt_id)
        cursor.execute(f"UPDATE appointments SET {', '.join(fields)} WHERE id = ?", values)
        conn.commit()

    cursor.execute("SELECT * FROM appointments WHERE id = ?", (appt_id,))
    updated = cursor.fetchone()
    conn.close()
    return dict(updated) if updated else None

def db_delete_appointment(appt_id: str) -> bool:
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM appointments WHERE id = ?", (appt_id,))
    affected = cursor.rowcount
    conn.commit()
    conn.close()
    return affected > 0
