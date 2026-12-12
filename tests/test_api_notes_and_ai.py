"""Summaries, SOAP/BIRP notes, saved patient notes, Q&A and speaker labelling."""
import pytest

pytestmark = pytest.mark.integration

SHORT = ("Patient: I have not been sleeping well at night.\nDoctor: BP is 122/80.\n"
         "Doctor: I recommend ten minutes of mindfulness meditation every morning.")


def test_soap_endpoint(client):
    r = client.post("/api/soap", json={"transcript": SHORT})
    assert r.status_code == 200
    soap = r.json()["soap"]
    assert "### SUBJECTIVE" in soap and "122/80" in soap


def test_birp_endpoint(client):
    r = client.post("/api/birp", json={"transcript": SHORT})
    assert r.status_code == 200 and "### BEHAVIOR" in r.json()["birp"]


def test_combined_and_summary_endpoints(client, sample_session):
    assert "PLAN" in client.post("/api/combined-note", json={"transcript": sample_session}).json()["combined_note"]
    summary = client.post("/api/summary", json={"transcript": sample_session}).json()["summary"]
    assert isinstance(summary, str) and len(summary) > 50


def test_entities_and_risk_endpoints(client, sample_session):
    assert client.post("/api/entities", json={"transcript": sample_session}).status_code == 200
    r = client.post("/api/risk-flags", json={"transcript": "Client: I think about ending my life."}).json()
    assert r["has_critical"] and r["alert_level"] == "critical"


def test_missing_transcript_field_is_422(client):
    assert client.post("/api/soap", json={}).status_code == 422


def test_patient_note_crud(client, patient):
    r = client.post("/api/patient-notes", json={"patient_username": patient["username"], "title": "Pytest note",
                                                "note_type": "soap", "soap": "### PLAN\n- Journal daily", "transcript": SHORT})
    assert r.status_code == 200
    note = r.json()["note"]
    note_id = note.get("note_id") or note["id"]

    assert client.get(f"/api/patient-notes/{note_id}").json()["note"]["title"] == "Pytest note"
    listed = client.get("/api/patient-notes", params={"patient_username": patient["username"]}).json()["notes"]
    assert any((n.get("note_id") or n["id"]) == note_id for n in listed)

    r = client.put(f"/api/patient-notes/{note_id}", json={"title": "Edited note"})
    assert r.status_code == 200 and r.json()["note"]["title"] == "Edited note"

    assert client.delete(f"/api/patient-notes/{note_id}").status_code == 200
    assert client.get(f"/api/patient-notes/{note_id}").status_code == 404


def test_patient_note_requires_patient(client):
    assert client.post("/api/patient-notes", json={"patient_username": ""}).status_code == 400


def test_unknown_note_is_404(client):
    assert client.get("/api/patient-notes/does-not-exist").status_code == 404
    assert client.delete("/api/patient-notes/does-not-exist").status_code == 404


def test_qna_over_ingested_session(client, sample_session):
    from backend import rag
    tid = client.post("/api/ingest", data={"text": sample_session}).json()["transcript_id"]
    try:
        ask = lambda q: client.post("/api/qna", json={"question": q, "transcript_id": tid, "use_cache": False}).json()
        a = ask("What did the therapist recommend for the mornings?")
        assert "meditation" in a["answer"].lower() and a["sources"]
        assert "not mentioned" in ask("What is the capital of Australia?")["answer"].lower()
    finally:
        rag.clear_transcript_embeddings(tid)


def test_ingest_without_text_is_400(client):
    assert client.post("/api/ingest", data={}).status_code == 400


def test_qna_finds_patient_by_profile(client, patient):
    a = client.post("/api/qna", json={"question": "Which patient works as a librarian?", "transcript_id": "none",
                                      "use_cache": False}).json()["answer"]
    assert patient["name"] in a


def test_qna_age_filter(client, patient):
    a = client.post("/api/qna", json={"question": "patients older than 40", "transcript_id": "none",
                                      "use_cache": False}).json()["answer"]
    assert patient["name"] in a


def test_speaker_label_endpoint(client):
    r = client.post("/api/ml/speaker-roles/label",
                    json={"text": "Therapist: How was your week?\r\nIt was hard, I could not sleep.\r\n— end of transcript —"})
    assert r.status_code == 200
    assert [l["role"] for l in r.json()["lines"]] == ["Therapist", "Client"] and r.json()["model_labelled"] == 1


def test_speaker_feedback_rejects_unknown_role(client):
    # invalid input is rejected before anything is saved or retrained
    assert client.post("/api/ml/speaker-roles/feedback", json={"text": "x", "role": "nurse"}).status_code == 400


def test_model_status_endpoints(client):
    assert client.get("/api/ml/speaker-roles/status").json()["model_exists"]
    assert client.get("/api/ml/realtime/status").json()["model"] == "Random Forest"
