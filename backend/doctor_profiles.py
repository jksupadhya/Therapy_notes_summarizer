"""Doctor / clinician professional profile: validation only (storage is in mongo_db.py).

Stored on the user document as `doctor_profile`. Only clinical staff fill it in, for
themselves; patients see a doctor's name, photo, title and specialty in the portal.
"""
import re
from typing import Any, Dict, Optional

# field -> max length
TEXT_FIELDS = {
    "title": 30,               # e.g. "Dr.", "Prof."
    "specialty": 120,          # e.g. "Clinical Psychologist"
    "qualifications": 300,     # e.g. "PhD Clinical Psychology, MSc Counselling"
    "license_number": 60,
    "clinic_name": 120,
    "languages": 200,
    "working_hours": 200,
    "bio": 1000,
}


def _clean(value: Any, limit: int) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip()[:limit]


def normalize_doctor_profile(raw: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """Validate and tidy the provided fields. Empty values are dropped; raises ValueError on bad input."""
    raw = raw or {}
    out: Dict[str, Any] = {}

    for key, limit in TEXT_FIELDS.items():
        v = _clean(raw.get(key), limit) if key != "bio" else str(raw.get(key) or "").strip()[:limit]
        if v:
            out[key] = v

    years = raw.get("experience_years")
    if years not in (None, ""):
        try:
            years = int(years)
        except (TypeError, ValueError):
            raise ValueError("Years of experience must be a whole number")
        if not 0 <= years <= 70:
            raise ValueError("Years of experience must be between 0 and 70")
        out["experience_years"] = years

    phone = _clean(raw.get("phone"), 25)
    if phone:
        if not re.fullmatch(r"\+?[\d\s()\-]{7,20}", phone):
            raise ValueError("Phone number looks invalid (digits, spaces, +, -, brackets only)")
        out["phone"] = phone

    return out
