"""utils/ai_integration.py - offline medication, homework and risk extraction, and the cloud-LLM switch."""
import pytest

from utils import ai_integration as ai

pytestmark = pytest.mark.unit


def meds(text):
    return {m["key"]: m for m in ai.extract_medications(text)}


def test_each_drug_gets_its_own_dose():
    m = meds("Therapist: Take Dolo 650 when fever comes and Vomikind-MD 4 for vomiting.")
    assert m["paracetamol"]["dosage"] == "650 mg"
    assert m["ondansetron"]["dosage"] == "4 mg"  # not 650 mg from the neighbouring drug


def test_misheard_names_are_corrected():
    m = meds("Therapist: I am prescribing benzana-tate 100 mg three times a day. Use the albutarol inhaler, 2 puffs every four to six hours as needed.")
    assert m["benzonatate"]["name"] == "Benzonatate" and m["benzonatate"]["frequency"] == "Three times a day"
    assert m["albuterol"]["dosage"] == "2 puffs" and m["albuterol"]["route"] == "Inhaled"


def test_stopped_drug_is_marked_discontinued():
    m = meds("Client: I took ibuprofen 400 mg last night.\nTherapist: Stop the ibuprofen. I am prescribing benzonatate 100 mg.")
    assert m["ibuprofen"]["status"] == "discontinued"
    assert m["benzonatate"]["status"] == "new"


def test_bare_count_is_not_a_dose():
    m = meds("Therapist: Take 1 capsule of sertraline daily.")
    assert m["sertraline"]["dosage"] is None  # "1 capsule" must not become "1 mg"


def test_no_text_no_medications():
    assert ai.extract_medications("") == []


@pytest.mark.parametrize("name,key", [("Vomikind-MD 4", "ondansetron"), ("ondansetron", "ondansetron"),
                                      ("Dolo 650", "paracetamol"), ("Benzana-tate", "benzonatate")])
def test_brand_and_misspelling_share_a_generic_key(name, key):
    assert ai.canonical_med_key(name) == key


def test_homework_only_from_therapist_directives():
    items = ai.extract_homework(
        "Therapist: I'd like you to keep a sleep diary every night this week.\n"
        "Client: I will try to walk every morning.\n"
        "Therapist: Do you journal every day?\n"
        "Therapist: Schedule a follow-up next week.")
    assert [h["title"] for h in items] == ["Keep a sleep diary every night this week"]


def test_homework_from_sample_session(sample_session):
    titles = " | ".join(h["title"] for h in ai.extract_homework(sample_session)).lower()
    assert "journal" in titles and "meditation" in titles and "james" in titles


def test_no_text_no_homework():
    assert ai.extract_homework("") == []


def test_risk_flag_for_suicidal_language():
    flags = ai.detect_risk_flags("Client: Sometimes I think about ending my life.\nTherapist: Thank you for telling me.")
    assert flags and flags[0]["severity"] == "critical" and flags[0]["text"] == "ending my life"


def test_no_risk_flags_for_neutral_session():
    assert ai.detect_risk_flags("Client: I had a good week and slept well.") == []


def test_risk_flag_context_contains_the_match():
    flags = ai.detect_risk_flags("Client: Sometimes I think about ending my life.\nTherapist: Thank you for telling me.")
    assert "ending my life" in flags[0]["context"]


def test_cloud_llm_is_off_even_with_keys(monkeypatch):
    monkeypatch.setenv("AZURE_OPENAI_ENDPOINT", "https://example.invalid/")
    monkeypatch.setenv("AZURE_OPENAI_KEY", "x")
    monkeypatch.setenv("OPENAI_API_KEY", "x")
    monkeypatch.delenv("USE_CLOUD_LLM", raising=False)
    assert not ai.cloud_llm_enabled() and not ai.validate_api_key() and ai._openai_key() is None


def test_cloud_llm_switch(monkeypatch):
    monkeypatch.setenv("USE_CLOUD_LLM", "true")
    assert ai.cloud_llm_enabled()
