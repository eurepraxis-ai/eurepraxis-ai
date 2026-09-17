"""Judging pairs has the same failure mode as extracting claims: the model can
name something that was not in front of it. The same guard applies."""

from __future__ import annotations

from eurepraxis_research.relate import Candidate, build_prompt, verify
from eurepraxis_schemas import Stance

A = {"_id": "a", "paper_id": "p1", "statement": "Hydroxyurea raises fetal hemoglobin."}
B = {"_id": "b", "paper_id": "p2", "statement": "Hydroxyurea does not raise fetal hemoglobin."}
CANDIDATES = {1: Candidate(a=A, b=B, similarity=0.93)}


def judge(**overrides):
    base = {
        "pair": 1,
        "stance": "contradicts",
        "reasoning": "one denies the other",
        "confidence": 0.9,
    }
    return verify(base | overrides, CANDIDATES, "p@1 via m/n")


def test_a_judgement_keeps_the_pair_it_was_made_about():
    result = judge()

    assert result is not None
    assert result.stance == Stance.CONTRADICTS
    assert result.candidate.a["_id"] == "a"
    assert result.candidate.similarity == 0.93


def test_a_judgement_citing_a_pair_outside_the_batch_is_dropped():
    assert judge(pair=99) is None
    assert judge(pair="one") is None


def test_an_unrecognised_stance_is_dropped_rather_than_guessed():
    assert judge(stance="disagrees-ish") is None


def test_unrelated_is_a_valid_answer():
    # Retrieval surfaces similar claims, and most similar claims say nothing
    # about one another. A judge unable to say so invents relationships.
    result = judge(stance="unrelated")

    assert result is not None
    assert result.stance == Stance.UNRELATED


def test_stance_casing_and_padding_are_tolerated():
    assert judge(stance="  CONTRADICTS ").stance == Stance.CONTRADICTS


def test_confidence_is_clamped_and_defaulted():
    assert judge(confidence=7).confidence == 1.0
    assert judge(confidence=None).confidence == 0.5


def test_a_pair_has_one_key_whichever_end_it_was_found_from():
    # Otherwise a pair reachable from both claims is judged twice, at double
    # the cost, with no guarantee the answers agree.
    forward = Candidate(a=A, b=B, similarity=0.9)
    backward = Candidate(a=B, b=A, similarity=0.9)

    assert forward.key == backward.key


def test_the_prompt_numbers_pairs_by_position():
    prompt = build_prompt([Candidate(a=A, b=B, similarity=0.9)])

    assert "[1]" in prompt
    assert "A: Hydroxyurea raises fetal hemoglobin." in prompt
    assert "B: Hydroxyurea does not raise fetal hemoglobin." in prompt
