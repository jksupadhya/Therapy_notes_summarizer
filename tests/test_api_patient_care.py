"""Prescriptions, homework, check-ins, appointments, chat and billing."""
import random

import pytest

from tests.conftest import make_username

pytestmark = pytest.mark.integration


# ---- medication tracking

def test_prescription_crud(client, patient):
    r = client.post("/api/prescriptions", json={"username": patient["username"], "medication_name": "Sertraline",
                                                "dosage": "50 mg", "frequency": "Once daily", "prescribed_by": "Dr. Pytest"})
    assert r.status_code == 200
    med_id = r.json()["id"]
    mine = client.get("/api/patient/medications", params={"username": patient["username"]}).json()["medications"]
    assert any(m["id"] == med_id for m in mine)

    r = client.put(f"/api/prescriptions/{med_id}", json={"dosage": "100 mg"})
    assert r.status_code == 200 and r.json()["dosage"] == "100 mg"
    assert client.delete(f"/api/prescriptions/{med_id}").status_code == 200
    assert client.delete(f"/api/prescriptions/{med_id}").status_code == 404


def test_prescription_requires_name(client, patient):
    assert client.post("/api/prescriptions", json={"username": patient["username"], "medication_name": ""}).status_code == 400


def test_auto_assign_prescriptions(client, patient):
    session = ("Client: I took ibuprofen last night.\n"
               "Therapist: Stop the ibuprofen. I am prescribing benzana-tate 100 mg three times a day.\n"
               "Therapist: Also take dolo 650 when fever comes and vomikind md 4 for vomiting.")
    r = client.post("/api/prescriptions/auto-assign", json={"transcript": session, "patient_username": patient["username"]})
    names = sorted(m["medication_name"] for m in r.json()["assigned"])
    assert names == ["Benzonatate", "Dolo 650 (Paracetamol)", "Vomikind-MD 4 (Ondansetron)"]
    again = client.post("/api/prescriptions/auto-assign", json={"transcript": session, "patient_username": patient["username"]})
    assert again.json()["count"] == 0  # no duplicates


def test_auto_assign_empty_transcript(client, patient):
    assert client.post("/api/prescriptions/auto-assign", json={"transcript": " ", "patient_username": patient["username"]}).json()["count"] == 0


def test_prescription_for_unknown_patient(client, db):
    r = client.post("/api/prescriptions", json={"username": make_username("ghost"), "medication_name": "Sertraline"})
    assert r.status_code == 404


# ---- homework

def test_homework_assign_toggle_delete(client, patient):
    r = client.post("/api/patient/goals", json={"username": patient["username"], "title": "Practice 4-7-8 breathing twice a day",
                                                "due_date": "2099-01-01"})
    assert r.status_code == 200 and r.json()["category"] == "Mindfulness"
    gid = r.json()["id"]
    r = client.post(f"/api/patient/goals/{gid}/toggle", params={"username": patient["username"]})
    assert r.json()["status"] == "completed"
    assert client.delete(f"/api/patient/goals/{gid}").status_code == 200


@pytest.mark.parametrize("payload,status", [({"title": " "}, 400), ({"title": "Walk daily", "due_date": "01/01/2099"}, 400)])
def test_homework_validation(client, patient, payload, status):
    assert client.post("/api/patient/goals", json={"username": patient["username"], **payload}).status_code == status


def test_homework_unknown_patient(client):
    assert client.post("/api/patient/goals", json={"username": "pytest_nobody", "title": "Walk daily"}).status_code == 404


def test_homework_auto_assign(client, patient, sample_session):
    r = client.post("/api/homework/auto-assign", json={"transcript": sample_session, "patient_username": patient["username"]})
    assert r.json()["count"] == 3
    assert client.post("/api/homework/auto-assign", json={"transcript": sample_session,
                                                          "patient_username": patient["username"]}).json()["count"] == 0


# ---- check-ins

def test_checkin_submit_and_list(client, patient):
    r = client.post("/api/patient/checkins", json={"username": patient["username"], "patient_name": patient["name"],
                                                   "mood_score": 7, "sleep_quality": "fair", "stress_level": "low"})
    assert r.status_code == 200 and r.json()["mood_score"] == 7
    listed = client.get("/api/patient/checkins", params={"username": patient["username"]}).json()["checkins"]
    assert listed and listed[0]["mood_score"] == 7


def test_checkin_mood_must_be_a_number(client, patient):
    r = client.post("/api/patient/checkins", json={"username": patient["username"], "patient_name": "x", "mood_score": "great"})
    assert r.status_code == 422


def test_checkin_mood_out_of_range(client, patient):
    r = client.post("/api/patient/checkins", json={"username": patient["username"], "patient_name": "x", "mood_score": 99})
    assert r.status_code in (400, 422)


# ---- appointments

@pytest.fixture
def slot():
    return f"2099-{random.randint(1, 12):02d}-{random.randint(1, 28):02d}", f"{random.randint(8, 17):02d}:{random.choice(['00', '30'])}"


def test_appointment_create_conflict_delete(client, patient, slot):
    date, time_ = slot
    body = {"patient_name": patient["name"], "patient_username": patient["username"], "appointment_date": date,
            "appointment_time": time_, "appointment_type": "Therapy Session"}
    r = client.post("/api/appointments", json=body)
    assert r.status_code == 200
    appt_id = r.json()["id"]
    assert client.post("/api/appointments", json=body).status_code == 409  # same slot
    assert time_ in client.get("/api/appointments/booked-slots", params={"date": date}).json()["booked_slots"]
    assert client.delete(f"/api/appointments/{appt_id}").status_code == 200
    assert client.delete(f"/api/appointments/{appt_id}").status_code == 404


def test_booked_slots_requires_date(client):
    assert client.get("/api/appointments/booked-slots", params={"date": ""}).status_code == 400
    assert client.get("/api/appointments/booked-slots").status_code == 422


def test_booked_slots_bad_date_format(client):
    assert client.get("/api/appointments/booked-slots", params={"date": "tomorrow"}).status_code == 400


# ---- patient chat

def test_chat_send_read_list(client, patient):
    base = {"sender_username": "doctor", "sender_name": "Dr. Pytest", "sender_role": "therapist",
            "recipient_username": patient["username"], "recipient_name": patient["name"], "patient_username": patient["username"]}
    r = client.post("/api/chat/message", json={**base, "message": "How are you feeling today?"})
    assert r.status_code == 200
    msgs = client.get("/api/chat/messages", params={"patient_username": patient["username"]}).json()["messages"]
    assert msgs[-1]["message"] == "How are you feeling today?"
    assert client.post("/api/chat/read", json={"patient_username": patient["username"], "reader_role": "patient"}).json()["marked_read"] >= 1


def test_chat_empty_message(client, patient):
    r = client.post("/api/chat/message", json={"sender_username": "doctor", "sender_name": "Dr", "sender_role": "therapist",
                                               "recipient_username": patient["username"], "recipient_name": "P",
                                               "patient_username": patient["username"], "message": "   "})
    assert r.status_code == 400


# ---- billing

def test_invoice_lifecycle(client, patient):
    r = client.post("/api/transactions", json={"patient_username": patient["username"], "patient_name": patient["name"],
                                               "service_description": "Therapy session (50 min)", "amount": 120.0,
                                               "payment_status": "pending"})
    assert r.status_code == 200
    tx = r.json()
    assert tx["invoice_number"] and tx["amount"] == 120.0
    assert client.get(f"/api/transactions/{tx['id']}").status_code == 200
    r = client.put(f"/api/transactions/{tx['id']}", json={"payment_status": "paid", "payment_method": "UPI"})
    assert r.status_code == 200 and r.json()["payment_status"] == "paid"
    listed = client.get("/api/transactions", params={"patient_username": patient["username"]}).json()["transactions"]
    assert any(t["id"] == tx["id"] for t in listed)
    assert client.delete(f"/api/transactions/{tx['id']}").status_code == 200
    assert client.get(f"/api/transactions/{tx['id']}").status_code == 404


def test_invoice_amount_must_be_number(client, patient):
    r = client.post("/api/transactions", json={"patient_username": patient["username"], "patient_name": "x",
                                               "service_description": "x", "amount": "lots"})
    assert r.status_code == 422


def test_invoice_negative_amount(client, patient):
    r = client.post("/api/transactions", json={"patient_username": patient["username"], "patient_name": "x",
                                               "service_description": "x", "amount": -50})
    assert r.status_code in (400, 422)


def test_audit_log_records_actions(db, patient):
    events = {e["event_type"] for e in db.get_db().security_audit_logs.find({"username": patient["username"]})}
    assert "REGISTRATION" in events
