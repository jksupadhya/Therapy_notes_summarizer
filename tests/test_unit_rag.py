"""backend/rag.py - chunking, scoring, guardrails and the offline answer step."""
import pytest

from backend import rag

pytestmark = pytest.mark.unit

TRANSCRIPT = """Therapist: Hi, welcome. How have you been?
Client: Work has been very hectic, and I have not been sleeping well at night.
Therapist: I recommend adding ten minutes of mindfulness meditation every morning.
Client: Even when I am exhausted, I feel guilty taking a break.
Therapist: For this week, let us focus on three action items: daily journaling, ten minutes of morning meditation, and speaking openly with James."""


def test_short_text_is_one_chunk():
    assert rag.split_into_chunks("A short session.") == ["A short session."]


def test_long_text_is_split_with_overlap():
    text = " ".join(f"word{i}" for i in range(1500))
    chunks = rag.split_into_chunks(text, chunk_size=512, overlap=64)
    assert len(chunks) >= 3
    assert all(rag.count_tokens(c) <= 512 for c in chunks)
    # the last 64 tokens of chunk 0 start chunk 1
    assert chunks[0].split()[-1] in chunks[1]


def test_empty_text_has_no_chunks():
    assert rag.split_into_chunks("   ") == []


def test_rerank_formula():
    (chunk, score), = rag.rerank_chunks("sleep problems at night", [("I have sleep problems at night.", 0.5)])
    q, c = {"sleep", "problems", "night"}, {"have", "sleep", "problems", "night."}
    assert score == pytest.approx(0.5 * 0.7 + len(q & c) / len(q | c) * 0.3 + 0.03)


def test_rerank_orders_by_score():
    out = rag.rerank_chunks("medication dose", [("Unrelated small talk about weather today.", 0.3),
                                                 ("The medication dose is 50 mg.", 0.3)])
    assert out[0][0].startswith("The medication")


def test_guardrails():
    _, w = rag.apply_guardrails("What is her phone number?", "Not mentioned.")
    assert any("PII" in x for x in w) and any("limited session information" in x for x in w)
    _, w = rag.apply_guardrails("What is the plan?", "Daily journaling.")
    assert w == []


def test_strip_timestamps_and_labels():
    assert rag.strip_timestamps_and_labels("[00:00:06] Client: I feel tired.") == "I feel tired."


def test_build_context_prompt_numbers_sources():
    prompt, sources = rag.build_context_prompt([("first", 0.9), ("second", 0.5)])
    assert "[Source 1] first" in prompt and "[Source 2] second" in prompt
    assert [s["index"] for s in sources] == [1, 2] and sources[0]["confidence"] == 0.9


@pytest.mark.parametrize("question,expected", [
    ("What did the therapist recommend for the mornings?", 'The therapist said: "I recommend adding ten minutes'),
    ("Why is the client not sleeping well?", 'The client said: "Work has been very hectic'),
    ("What homework was given?", "action items"),
])
def test_offline_answer_quotes_the_right_sentence(question, expected):
    answer = rag.answer_from_chunks(question, [(TRANSCRIPT, 0.3)])
    assert expected in answer


def test_offline_answer_is_empty_for_unrelated_question():
    assert rag.answer_from_chunks("What is the capital of Australia?", [(TRANSCRIPT, 0.3)], min_score=0.35) == ""


def test_offline_answer_with_no_chunks():
    assert rag.answer_from_chunks("anything", []) == ""
