"""Shared fixtures.

Integration tests talk to the real MongoDB Atlas database configured in .env, so every record
they create belongs to a username starting with ``pytest_`` and is removed at the end of the
session (users, meds, goals, notes, chats, invoices, appointments, check-ins, audit rows and the
patient's ChromaDB profile).
"""
import sys
import uuid
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

SAMPLES = ROOT / "samples"
RUN_ID = uuid.uuid4().hex[:6]


def make_username(tag: str) -> str:
    return f"pytest_{RUN_ID}_{tag}"


@pytest.fixture(scope="session")
def app():
    from backend import app as fastapi_app
    return fastapi_app


@pytest.fixture(scope="session")
def client(app):
    from fastapi.testclient import TestClient
    with TestClient(app) as c:
        yield c


@pytest.fixture(scope="session")
def db():
    from backend import database
    if not database.is_connected():
        database.init_mongo()
    if not database.is_connected():
        pytest.skip("MongoDB Atlas is not reachable (check MONGODB_URI in .env)")
    yield database
    _cleanup(database)


def _cleanup(database):
    d = database.get_db()
    prefix = {"$regex": f"^pytest_{RUN_ID}_"}
    for coll, field in [("users", "username"), ("patient_goals", "username"), ("patient_medications", "username"),
                        ("patient_checkins", "username"), ("password_resets", "username"),
                        ("patient_notes", "patient_username"), ("direct_messages", "patient_username"),
                        ("transactions", "patient_username"), ("appointments", "patient_username"),
                        ("security_audit_logs", "username")]:
        d[coll].delete_many({field: prefix})
    try:
        from backend import rag
        col = rag.get_patient_collection()
        ids = [i for i in (col.get().get("ids") or []) if i.startswith(f"patient::pytest_{RUN_ID}_")]
        if ids:
            col.delete(ids=ids)
    except Exception:
        pass


@pytest.fixture(scope="session")
def patient(client, db):
    """A registered test patient: {username, password, name, token}."""
    username, password = make_username("patient"), "TestPass123!"
    r = client.post("/api/register", json={
        "username": username, "password": password, "name": "Pytest Patient", "role": "patient",
        "profile": {"age": 41, "gender": "Female", "phone": "+1 555-0100", "occupation": "Librarian",
                    "allergies": "Latex"}})
    assert r.status_code == 200, r.text
    return {"username": username, "password": password, "name": "Pytest Patient", "token": r.json()["token"]}


@pytest.fixture(scope="session")
def sample_session():
    return (SAMPLES / "sample_therapy_anxiety_session.txt").read_text(encoding="utf-8")


@pytest.fixture(scope="session")
def medication_session():
    return (SAMPLES / "sample_therapy_medication_session.txt").read_text(encoding="utf-8")
