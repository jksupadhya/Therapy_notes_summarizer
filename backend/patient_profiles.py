"""Patient demographic profiles: validation, age, RAG documents, and QnA answers.

Profiles are captured at patient sign-up (and editable by clinicians), stored on the user
record in MongoDB under `profile`, and indexed into a dedicated ChromaDB collection
(see rag.sync_patient_profiles) so the QnA assistant can retrieve them by meaning.
"""
from __future__ import annotations

import re
from datetime import date, datetime
from typing import Any, Dict, List, Optional, Tuple

PROFILE_FIELDS = (
    "age", "date_of_birth", "gender", "phone", "address", "occupation", "marital_status",
    "blood_group", "allergies", "medical_conditions", "emergency_contact_name",
    "emergency_contact_phone", "profile_note",
)
GENDERS = {"male", "female", "non-binary", "other", "prefer not to say"}
BLOOD_GROUPS = {"A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-"}
_LABELS = {
    "age": "Age", "date_of_birth": "Date of birth", "gender": "Gender", "phone": "Phone",
    "address": "Address", "occupation": "Occupation", "marital_status": "Marital status",
    "blood_group": "Blood group", "allergies": "Allergies", "medical_conditions": "Medical conditions",
    "emergency_contact_name": "Emergency contact", "emergency_contact_phone": "Emergency phone",
    "profile_note": "Profile note",
}


def _clean(v: Any, max_len: int = 300) -> Optional[str]:
    if v is None:
        return None
    s = re.sub(r"\s+", " ", str(v)).strip()
    return s[:max_len] or None


def age_from_dob(dob: str, today: Optional[date] = None) -> int:
    d = datetime.strptime(dob, "%Y-%m-%d").date()
    t = today or date.today()
    return t.year - d.year - ((t.month, t.day) < (d.month, d.day))


def normalize_profile(raw: Optional[Dict[str, Any]], require_core: bool = False) -> Dict[str, Any]:
    """Validate and clean a profile dict. Raises ValueError with a user-facing message."""
    raw = dict(raw or {})
    out: Dict[str, Any] = {}

    dob = _clean(raw.get("date_of_birth"), 10)
    if dob:
        try:
            dob_age = age_from_dob(dob)
        except ValueError:
            raise ValueError("Date of birth must be in YYYY-MM-DD format")
        if not 0 <= dob_age <= 120:
            raise ValueError("Date of birth gives an age outside 0-120 years")
        out["date_of_birth"] = dob

    age = raw.get("age")
    if age not in (None, ""):
        try:
            age = int(age)
        except (TypeError, ValueError):
            raise ValueError("Age must be a whole number")
        if not 0 <= age <= 120:
            raise ValueError("Age must be between 0 and 120")
        out["age"] = age
    if dob:  # date of birth is authoritative; it keeps age correct over time
        out["age"] = age_from_dob(dob)

    gender = _clean(raw.get("gender"), 30)
    if gender:
        if gender.lower() not in GENDERS:
            raise ValueError(f"Gender must be one of: {', '.join(sorted(GENDERS))}")
        out["gender"] = gender.lower() if gender.lower() == "prefer not to say" else gender.title()

    phone = _clean(raw.get("phone"), 25)
    if phone:
        if not re.fullmatch(r"\+?[\d\s()\-]{7,20}", phone):
            raise ValueError("Phone number looks invalid (digits, spaces, +, -, brackets only)")
        out["phone"] = phone

    em_phone = _clean(raw.get("emergency_contact_phone"), 25)
    if em_phone:
        if not re.fullmatch(r"\+?[\d\s()\-]{7,20}", em_phone):
            raise ValueError("Emergency contact phone looks invalid")
        out["emergency_contact_phone"] = em_phone

    bg = _clean(raw.get("blood_group"), 4)
    if bg:
        if bg.upper() not in BLOOD_GROUPS:
            raise ValueError(f"Blood group must be one of: {', '.join(sorted(BLOOD_GROUPS))}")
        out["blood_group"] = bg.upper()

    for k in ("address", "occupation", "marital_status", "allergies", "medical_conditions",
              "emergency_contact_name", "profile_note"):
        v = _clean(raw.get(k), 500)
        if v:
            out[k] = v

    if require_core:
        missing = [lbl for k, lbl in (("age", "age or date of birth"), ("gender", "gender"), ("phone", "phone"))
                   if out.get(k) in (None, "")]
        if missing:
            raise ValueError("Please provide " + ", ".join(missing))
    return out


def current_age(profile: Optional[Dict[str, Any]]) -> Optional[int]:
    profile = profile or {}
    if profile.get("date_of_birth"):
        try:
            return age_from_dob(profile["date_of_birth"])
        except ValueError:
            pass
    return profile.get("age")


# RAG document

def profile_document(p: Dict[str, Any]) -> str:
    """Plain-text patient record used as the RAG document (one per patient)."""
    prof = p.get("profile") or {}
    age = current_age(prof)
    parts = [f"Patient profile for {p.get('name')} (username {p.get('username')})."]
    if age is not None:
        parts.append(f"Age: {age} years old.")
    for k in PROFILE_FIELDS:
        if k != "age" and prof.get(k):
            parts.append(f"{_LABELS[k]}: {prof[k]}.")
    if p.get("email"):
        parts.append(f"Email: {p['email']}.")
    meds = p.get("medications") or []
    if meds:
        parts.append("Medications: " + "; ".join(
            f"{m.get('medication_name')} {m.get('dosage', '')} {m.get('frequency', '')}".strip() for m in meds) + ".")
    appt = p.get("next_appointment")
    if appt:
        parts.append(f"Next appointment: {appt.get('appointment_type')} on {appt.get('appointment_date')} "
                     f"at {appt.get('appointment_time')}.")
    if p.get("registered_at"):
        parts.append(f"Registered on {str(p['registered_at'])[:10]}.")
    return " ".join(parts)


# QnA

_PROFILE_INTENT = re.compile(
    r"\b(age|aged|ages|how old|years old|older|younger|born|birth|dob|birthday|gender|sex|male|female|"
    r"phone|contact|mobile|address|lives|occupation|job|works? as|profession|"
    r"married|marital|blood group|blood type|allergy|allergies|allergic|medical conditions?|medical history|"
    r"emergency|details?|profile|demographics?|personal info\w*|tell me about|who is)\b", re.I)

_FIELD_QUESTION = [
    ("age", re.compile(r"\b(age|aged|how old|years old|born|birth|dob|birthday)\b", re.I)),
    ("gender", re.compile(r"\b(gender|sex)\b", re.I)),
    ("phone", re.compile(r"\b(phone|mobile|contact number|number)\b", re.I)),
    ("address", re.compile(r"\b(address|lives?|living|where .* stay)\b", re.I)),
    ("occupation", re.compile(r"\b(occupation|job|profession|work(?:s|ing)? as)\b", re.I)),
    ("marital_status", re.compile(r"\b(married|marital|single)\b", re.I)),
    ("blood_group", re.compile(r"\bblood\b", re.I)),
    ("allergies", re.compile(r"\b(allerg\w*)\b", re.I)),
    ("medical_conditions", re.compile(r"\b(conditions?|medical history|diagnos\w*)\b", re.I)),
    ("emergency_contact_name", re.compile(r"\bemergency\b", re.I)),
]

_NUM = r"(\d{1,3})"
_AGE_FILTERS = [
    (re.compile(rf"\bbetween\s+{_NUM}\s+(?:and|to|-)\s+{_NUM}\b", re.I), "between"),
    (re.compile(rf"\b{_NUM}\s*(?:years?\s*(?:old\s*)?|yrs?\s*)?(?:or|and)\s+(?:older|above|over|more)\b", re.I), "ge"),
    (re.compile(rf"\b{_NUM}\s*(?:years?\s*(?:old\s*)?|yrs?\s*)?(?:or|and)\s+(?:younger|below|under|less)\b", re.I), "le"),
    (re.compile(rf"\b(?:older than|above|over|more than|greater than|>\s*=?|at least|aged? {_NUM}\s*\+)\s*(?:the\s+age\s+of\s+)?{_NUM}?", re.I), "gt"),
    (re.compile(rf"\b(?:younger than|below|under|less than|<\s*=?|at most)\s*(?:the\s+age\s+of\s+)?{_NUM}\b", re.I), "lt"),
    (re.compile(rf"\b(?:aged?|age (?:is|of)?|who (?:is|are))\s*{_NUM}\b(?!\s*(?:\+|and|to))", re.I), "eq"),
    (re.compile(rf"\b{_NUM}\s*(?:years? old|yrs? old|-year-old)\b", re.I), "eq"),
]
_ALL_PATIENTS = re.compile(r"\b(all|every|list|each|which|how many|show)\b.*\bpatients?\b|\bpatients?\b.*\b(list|all)\b", re.I)


def is_profile_question(question: str) -> bool:
    return bool(_PROFILE_INTENT.search(question or ""))


def asked_fields(question: str) -> List[str]:
    return [f for f, rx in _FIELD_QUESTION if rx.search(question or "")]


def parse_age_filter(question: str) -> Optional[Tuple[str, int, Optional[int]]]:
    """('gt'|'lt'|'eq'|'between', a, b) from e.g. 'patients older than 30'. Only when the
    question is about ages (avoids reading '50 mg' as an age)."""
    q = question or ""
    if not re.search(r"\b(age|aged|old|older|younger|years?|yrs?)\b|\b(above|over|under|below|between)\b.*\bpatients?\b|\bpatients?\b.*\b(above|over|under|below|between)\b", q, re.I):
        return None
    for rx, op in _AGE_FILTERS:
        m = rx.search(q)
        if not m:
            continue
        nums = [int(g) for g in m.groups() if g]
        if not nums:
            continue
        if op == "between":
            lo, hi = sorted(nums[:2])
            return ("between", lo, hi)
        if op == "ge":  # "30 or older" -> older than 29 (ages are whole numbers)
            return ("gt", nums[0] - 1, None)
        if op == "le":
            return ("lt", nums[0] + 1, None)
        return (op, nums[0], None)
    return None


def age_matches(age: Optional[int], flt: Tuple[str, int, Optional[int]]) -> bool:
    if age is None:
        return False
    op, a, b = flt
    return {"gt": age > a, "lt": age < a, "eq": age == a, "between": b is not None and a <= age <= b}[op]


def describe_filter(flt: Tuple[str, int, Optional[int]]) -> str:
    op, a, b = flt
    return {"gt": f"older than {a}", "lt": f"younger than {a}", "eq": f"aged {a}",
            "between": f"aged {a}-{b}"}[op]


def is_all_patients_question(question: str) -> bool:
    return bool(_ALL_PATIENTS.search(question or ""))


def _fmt_age(prof: Dict[str, Any]) -> str:
    age = current_age(prof)
    if age is None:
        return "not provided"
    return f"{age} years" + (f" (born {prof['date_of_birth']})" if prof.get("date_of_birth") else "")


def details_card(p: Dict[str, Any]) -> str:
    """Markdown card with every detail on file for one patient."""
    prof = p.get("profile") or {}
    na = "_not provided_"
    lines = [f"### 🧾 {p.get('name')} (Patient ID: `{p.get('username')}`)",
             f"• **Age:** {_fmt_age(prof) if current_age(prof) is not None else na}"]
    for k in ("gender", "phone", "address", "occupation", "marital_status", "blood_group",
              "allergies", "medical_conditions"):
        lines.append(f"• **{_LABELS[k]}:** {prof.get(k) or na}")
    em = prof.get("emergency_contact_name")
    em_p = prof.get("emergency_contact_phone")
    lines.append(f"• **Emergency contact:** {(em or '') + (f' ({em_p})' if em_p else '') or na}")
    lines.append(f"• **Email:** {p.get('email') or na}")
    meds = p.get("medications") or []
    lines.append("• **Current medications:** " + (", ".join(
        f"{m.get('medication_name')} {m.get('dosage', '')}".strip() for m in meds) if meds else "none on file"))
    appt = p.get("next_appointment")
    lines.append("• **Next appointment:** " + (
        f"{appt.get('appointment_type')} on {appt.get('appointment_date')} at {appt.get('appointment_time')}"
        if appt else "none scheduled"))
    goals = p.get("goals") or {}
    if goals.get("total"):
        lines.append(f"• **Therapy goals:** {goals.get('pending', 0)} pending, {goals.get('completed', 0)} completed")
    chk = p.get("latest_checkin")
    if chk:
        lines.append(f"• **Latest check-in:** mood {chk.get('mood_score')}/10, sleep {chk.get('sleep_quality')}, "
                     f"stress {chk.get('stress_level')}")
    if p.get("registered_at"):
        lines.append(f"• **Registered:** {str(p['registered_at'])[:10]}")
    if prof.get("profile_note"):
        lines.append(f"\n⚠️ _{prof['profile_note']}_")
    if not prof:
        lines.append("\n_This patient registered before profile details were collected. "
                     "A clinician can add them from the patient record._")
    return "\n".join(lines)


def field_sentence(p: Dict[str, Any], fields: List[str]) -> Optional[str]:
    """Direct one-line answer for the specific fields asked about (e.g. age)."""
    prof = p.get("profile") or {}
    name = p.get("name") or p.get("username")
    bits = []
    for f in fields:
        if f == "age":
            age = current_age(prof)
            bits.append(f"**{name}** is **{age} years old**" if age is not None
                        else f"**{name}**'s age is not on file")
        elif f == "emergency_contact_name":
            em, emp = prof.get("emergency_contact_name"), prof.get("emergency_contact_phone")
            bits.append(f"emergency contact: **{em}{f' ({emp})' if emp else ''}**" if em else "no emergency contact on file")
        else:
            v = prof.get(f)
            bits.append(f"{_LABELS[f].lower()}: **{v}**" if v else f"{_LABELS[f].lower()} not on file")
    return ("; ".join(bits) + ".") if bits else None


def patients_table(patients: List[Dict[str, Any]]) -> str:
    rows = ["| Patient | ID | Age | Gender | Phone |", "|---|---|---|---|---|"]
    for p in patients:
        prof = p.get("profile") or {}
        age = current_age(prof)
        rows.append(f"| {p.get('name')} | `{p.get('username')}` | {age if age is not None else '—'} | "
                    f"{prof.get('gender') or '—'} | {prof.get('phone') or '—'} |")
    return "\n".join(rows)
