"""backend/patient_profiles.py - validation and the age logic used by QnA."""
import pytest

from backend import patient_profiles as pp

pytestmark = pytest.mark.unit

CORE = {"age": 30, "gender": "Male", "phone": "+1 555-0100"}


def test_core_fields_required_at_sign_up():
    with pytest.raises(ValueError, match="age or date of birth, gender, phone"):
        pp.normalize_profile({}, require_core=True)


def test_core_fields_optional_when_editing():
    assert pp.normalize_profile({}, require_core=False) == {}


def test_valid_profile_is_kept():
    assert pp.normalize_profile(CORE, require_core=True) == CORE


@pytest.mark.parametrize("field,value,message", [
    ("age", 130, "between 0 and 120"),
    ("age", -1, "between 0 and 120"),
    ("gender", "Robot", "Gender must be one of"),
    ("phone", "abc", "Phone number looks invalid"),
    ("blood_group", "Z+", "Blood group must be one of"),
    ("date_of_birth", "2000-02-30", "YYYY-MM-DD"),
    ("date_of_birth", "01/05/1990", "YYYY-MM-DD"),
])
def test_invalid_values_are_rejected(field, value, message):
    with pytest.raises(ValueError, match=message):
        pp.normalize_profile({**CORE, field: value}, require_core=True)


def test_date_of_birth_overrides_typed_age():
    out = pp.normalize_profile({**CORE, "age": 5, "date_of_birth": "1990-05-01"}, require_core=True)
    assert out["age"] == pp.age_from_dob("1990-05-01") > 30


@pytest.mark.parametrize("question,expected", [
    ("patients older than 30", ("gt", 30, None)),
    ("patients over 60", ("gt", 60, None)),
    ("patients younger than 30", ("lt", 30, None)),
    ("patients under 18", ("lt", 18, None)),
    ("patients between 40 and 20", ("between", 20, 40)),
    ("patients aged 41", ("eq", 41, None)),
])
def test_age_filters_are_parsed(question, expected):
    assert pp.parse_age_filter(question) == expected


@pytest.mark.parametrize("question", ["what is the plan", "take 50 mg twice a day", ""])
def test_non_age_questions_have_no_filter(question):
    assert pp.parse_age_filter(question) is None


def test_under_the_age_of():
    assert pp.parse_age_filter("patients under the age of 18") == ("lt", 18, None)


def test_or_older():
    assert pp.parse_age_filter("patients 30 or older") == ("gt", 29, None)


def test_age_matching():
    flt = pp.parse_age_filter("patients older than 30")
    assert pp.age_matches(41, flt) and not pp.age_matches(30, flt)
    assert not pp.age_matches(None, flt)  # unknown age never matches
    between = pp.parse_age_filter("patients between 20 and 40")
    assert pp.age_matches(20, between) and pp.age_matches(40, between) and not pp.age_matches(41, between)


def test_all_patients_question():
    assert pp.is_all_patients_question("list all patients with their ages")
    assert not pp.is_all_patients_question("what is the plan")


def test_profile_document_is_searchable_text():
    doc = pp.profile_document({"name": "Asha Rao", "username": "asha",
                               "profile": {"age": 41, "allergies": "Penicillin", "occupation": "Teacher"},
                               "medications": [{"medication_name": "Sertraline", "dosage": "50 mg", "frequency": "daily"}]})
    for part in ("Asha Rao", "41 years old", "Penicillin", "Teacher", "Sertraline 50 mg daily"):
        assert part in doc


@pytest.mark.parametrize("question,expected", [
    ("patients 30 or younger", ("lt", 31, None)),
    ("patients over the age of 60", ("gt", 60, None)),
])
def test_more_age_phrasings(question, expected):
    assert pp.parse_age_filter(question) == expected
