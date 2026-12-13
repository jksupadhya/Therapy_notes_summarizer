"""GET /api/notifications with real tokens (integration: needs MongoDB)."""
from datetime import timedelta

import pytest

from backend import reminders
from tests.conftest import make_username

pytestmark = pytest.mark.integration


@pytest.fixture(scope="module")
def patient(client, db):
    """A fresh patient only this file touches (the shared session patient is changed by other tests)."""
    username, password = make_username("notif"), "TestPass123!"
    r = client.post("/api/register", json={
        "username": username, "password": password, "name": "Notif Patient", "role": "patient",
        "profile": {"age": 33, "gender": "Female", "phone": "+1 555-0111"}})
    assert r.status_code == 200, r.text
    return {"username": username, "name": "Notif Patient", "token": r.json()["token"]}


def auth(token):
    return {"Authorization": f"Bearer {token}"}


def test_requires_sign_in(client):
    assert client.get("/api/notifications").status_code == 401
    assert client.get("/api/notifications", headers=auth("garbage")).status_code == 401


def test_new_patient_gets_checkin_reminder(client, patient):
    r = client.get("/api/notifications", headers=auth(patient["token"]))
    assert r.status_code == 200
    kinds = [n["kind"] for n in r.json()["notifications"]]
    assert "checkin" in kinds and r.json()["count"] == len(kinds)


def test_upcoming_appointment_and_homework_show_up_then_checkin_clears(client, patient):
    soon = reminders.now_local() + timedelta(minutes=30)
    a = client.post("/api/patient/appointments", json={
        "patient_name": patient["name"], "patient_username": patient["username"],
        "appointment_date": soon.strftime("%Y-%m-%d"), "appointment_time": soon.strftime("%H:%M"),
        "appointment_type": "Therapy Session", "notes": "pytest"})
    assert a.status_code == 200, a.text
    g = client.post("/api/patient/goals", json={"username": patient["username"], "title": "Pytest walk",
                                                  "due_date": (reminders.now_local() - timedelta(days=1)).strftime("%Y-%m-%d")})
    assert g.status_code == 200, g.text
    items = client.get("/api/notifications", headers=auth(patient["token"])).json()["notifications"]
    kinds = {i["kind"]: i for i in items}
    assert kinds["appointment"]["level"] == "now" and "min" in kinds["appointment"]["detail"]
    assert kinds["homework"]["detail"].startswith("overdue")
    assert items[0]["level"] == "now"

    c = client.post("/api/patient/checkins", json={"username": patient["username"], "patient_name": patient["name"],
                                                     "mood_score": 6, "sleep_quality": "Good", "stress_level": "Low", "notes": "pytest"})
    assert c.status_code == 200, c.text
    after = client.get("/api/notifications", headers=auth(patient["token"])).json()["notifications"]
    assert not any(i["kind"] == "checkin" for i in after)


def test_patient_sees_only_own_appointments(client, patient):
    soon = reminders.now_local() + timedelta(minutes=90)
    client.post("/api/patient/appointments", json={
        "patient_name": "Someone Else", "patient_username": make_username("other"),
        "appointment_date": soon.strftime("%Y-%m-%d"), "appointment_time": soon.strftime("%H:%M"), "appointment_type": "Other"})
    titles = [i["title"] for i in client.get("/api/notifications", headers=auth(patient["token"])).json()["notifications"]]
    assert not any("Other" in t for t in titles)
