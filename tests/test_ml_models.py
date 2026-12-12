"""ml/ - training helpers, the live Random Forest note models, and the speaker-role model."""
import json

import pytest

from ml import train_models as tm
from ml.inference import EMPTY, MLClinicalSummarizer, get_summarizer

pytestmark = pytest.mark.ml


# ---- training helpers (ml/train_models.py)

def test_split_utterances_on_speaker_labels():
    parts = tm.split_utterances("Doctor: How are you feeling today? Patient: I have had a headache for days.")
    assert parts == ["How are you feeling today?", "I have had a headache for days."]


def test_split_utterances_drops_tiny_pieces_and_non_text():
    assert tm.split_utterances("Doctor: Hi. Patient: Ok.") == []
    assert tm.split_utterances(None) == []


def test_section_headers_map_to_soap_and_birp():
    assert tm.LABEL_MAPS["SOAP"]["cc"] == "Subjective"
    assert tm.LABEL_MAPS["SOAP"]["exam"] == "Objective"
    assert tm.LABEL_MAPS["SOAP"]["medications"] == "Plan"
    assert tm.LABEL_MAPS["BIRP"]["exam"] == "Intervention"


def test_to_sentences_labels_each_sentence():
    import pandas as pd
    df = pd.DataFrame({"section_header": ["CC", "EXAM", "UNKNOWN"],
                       "dialogue": ["Doctor: What brings you in? Patient: Chest pain since morning.",
                                    "Doctor: Your blood pressure is fine.", "Doctor: ignored header row"]})
    out = tm.to_sentences(df, "SOAP")
    assert set(out["label"]) == {"Subjective", "Objective"} and len(out) == 3


def test_build_model_random_forest_config():
    model = tm.build_model("rf")
    tfidf, rf = model[0], model[-1]
    assert tfidf.ngram_range == (1, 2) and tfidf.max_features == 10000
    assert rf.n_estimators == 300 and rf.class_weight == "balanced_subsample" and rf.min_samples_leaf == 2


def test_evaluate_reports_accuracy_and_macro_f1():
    import pandas as pd
    class Echo:  # predicts the true label for half the rows
        def predict(self, texts):
            return ["Plan", "Plan", "Subjective", "Subjective"]
    df = pd.DataFrame({"text": list("abcd"), "label": ["Plan", "Subjective", "Subjective", "Plan"]})
    scores, _ = tm.evaluate(Echo(), df)
    assert scores == {"accuracy": 0.5, "balanced_f1": 0.5}


# ---- live models (ml/models + ml/inference.py)

@pytest.fixture(scope="module")
def summarizer():
    s = get_summarizer()
    assert s.is_ready(), "train first: python ml/train_models.py"
    return s


def test_random_forest_is_live(summarizer):
    active = json.loads((tm.MODEL_DIR / "active_models.json").read_text())
    assert active == {"soap": "soap_random_forest.joblib", "birp": "birp_random_forest.joblib"}
    for scheme in ("soap", "birp"):
        assert type(summarizer.models[scheme][-1]).__name__ == "RandomForestClassifier"


def test_shared_instance_is_reused():
    assert get_summarizer() is get_summarizer()


def test_prediction_probabilities(summarizer):
    p = summarizer.predict_utterance_category("I have not been sleeping well and I feel anxious.")
    assert p["category"] == "Subjective"
    assert sum(p["all_scores"].values()) == pytest.approx(1.0)


def test_soap_note_sections(summarizer):
    note = summarizer.summarize_to_soap(
        "Patient: I have not been sleeping well at night.\nDoctor: BP is 122/80.\n"
        "Doctor: I recommend ten minutes of mindfulness meditation every morning.")
    assert "sleeping well" in note["subjective"]
    assert "122/80" in note["objective"]
    assert "meditation" in note["plan"]
    assert note["assessment"] == EMPTY  # nothing invented


def test_therapist_question_is_not_a_finding(summarizer):
    note = summarizer.summarize_to_soap("Doctor: How have you been sleeping?\nPatient: Not great, I wake up a lot.")
    assert "How have you been" not in note["soap_note"]


def test_birp_patient_words_are_behavior(summarizer):
    note = summarizer.summarize_to_birp("Patient: I have not been sleeping well at night.\nDoctor: Let us try a breathing exercise.")
    assert "sleeping well" in note["behavior"]


def test_empty_transcript(summarizer):
    note = summarizer.summarize_to_soap("")
    assert note["soap_note"] == "No transcript available." and note["total_utterances"] == 0


def test_combined_note(summarizer, sample_session):
    out = summarizer.summarize_combined(sample_session)
    assert "### 5. PLAN & ACTION ITEMS" in out["clinical_note"] and "Random Forest" in out["model_used"]


@pytest.mark.parametrize("scheme,test_set,floor", [("SOAP", 2, 0.80), ("BIRP", 2, 0.66)])
def test_held_out_accuracy(scheme, test_set, floor):
    """Accuracy on the external MEDIQA-Chat test set must not drop below the reported level."""
    data = tm.prepare_data(scheme)
    model = get_summarizer().models[scheme.lower()]
    scores, _ = tm.evaluate(model, data[test_set])
    assert scores["accuracy"] >= floor, scores


def test_model_path_helper():
    assert MLClinicalSummarizer.path("soap").name == "soap_random_forest.joblib"


# ---- speaker roles (ml/speaker_roles.py)

def test_speaker_labels_kept_and_filled_in():
    from ml.speaker_roles import get_role_labeler
    lines = get_role_labeler().label_lines(
        "Therapist: Hi, how have you been since our last session?\r\n"
        "[00:00:06] Client: A bit more anxious than usual.\r\n"
        "[00:00:15] I'm sorry to hear that. Can you tell me what felt most stressful?\r\n"
        "There is a new project with a tight deadline and I keep worrying.\r\n"
        "— end of transcript —")
    assert [(l["role"], l["source"]) for l in lines] == [
        ("Therapist", "label"), ("Client", "label"), ("Therapist", "model"), ("Client", "model")]
    assert lines[1]["offset"] == "00:00:06"


def test_speaker_model_accuracy():
    from ml import speaker_roles
    m = speaker_roles.status()["metrics"]
    assert m["acc_text_plus_sequence"] >= 0.95 and m["acc_text_plus_sequence"] > m["acc_alternating_baseline"]
