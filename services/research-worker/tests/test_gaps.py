"""A gap appears in no paper, so it is the first output that could be invented
outright. These tests are about the grounding that stops that."""

from __future__ import annotations

from eurepraxis_research.gaps import GapContext, build_prompt, verify

FINDING = {
    "_id": "f1",
    "statement": "Hydroxyurea raises fetal hemoglobin.",
    "scope": "children with sickle cell anaemia",
    "dissent": "One paper reports no change in crisis frequency.",
    "paper_ids": ["p1", "p2"],
    "derived_from": ["c1", "c2"],
}
LIMITATIONS = [
    {"_id": "l1", "statement": "The sample was drawn from a single centre."},
    {"_id": "l2", "statement": "Follow-up did not exceed twelve months."},
]
DISAGREEMENTS = [{"_id": "r1", "reasoning": "One reports no effect on crises."}]

CONTEXT = GapContext(finding=FINDING, limitations=LIMITATIONS, disagreements=DISAGREEMENTS)


def gap(**overrides):
    base = {
        "gap": "Whether the effect persists beyond a year is unestablished.",
        "follows_from": [2],
        "would_close_it": "A longer prospective cohort.",
        "confidence": 0.8,
    }
    return verify(base | overrides, CONTEXT, "identify_gaps@0.2.0 via m/n")


def test_a_grounded_gap_keeps_the_limitation_it_cites():
    result = gap()

    assert result is not None
    assert result.limitation_ids == ["l2"]
    assert result.relation_ids == []
    assert result.would_close_it == "A longer prospective cohort."


def test_a_gap_citing_nothing_is_refused():
    # However plausible it sounds, an ungrounded gap is invention.
    assert gap(follows_from=[]) is None
    assert gap(follows_from=None) is None


def test_a_gap_citing_grounds_that_were_not_supplied_is_refused():
    # Numbers outside the supplied range would make it look grounded while
    # pointing at nothing.
    assert gap(follows_from=[99]) is None


def test_a_gap_can_be_grounded_in_a_recorded_disagreement():
    # Disagreements are numbered after the limitations, so both are citable.
    result = gap(follows_from=[3])

    assert result is not None
    assert result.relation_ids == ["r1"]
    assert result.limitation_ids == []


def test_grounds_that_are_partly_valid_keep_only_the_valid_ones():
    result = gap(follows_from=[1, 99])

    assert result is not None
    assert result.limitation_ids == ["l1"]


def test_an_empty_gap_statement_is_refused():
    assert gap(gap="   ") is None


def test_confidence_is_clamped_and_defaulted():
    assert gap(confidence=9).confidence == 1.0
    assert gap(confidence="high").confidence == 0.5


def test_a_finding_with_no_grounds_produces_no_gap_prompt():
    # Nothing to reason from, so nothing may be claimed.
    barren = GapContext(finding=FINDING, limitations=[], disagreements=[])

    assert not barren.has_grounds
    assert CONTEXT.has_grounds


def test_the_prompt_numbers_limitations_then_disagreements():
    prompt = build_prompt(CONTEXT)

    assert "[1] The sample was drawn from a single centre." in prompt
    assert "[2] Follow-up did not exceed twelve months." in prompt
    assert "[3] One reports no effect on crises." in prompt


def test_the_prompt_carries_the_findings_scope_and_dissent():
    prompt = build_prompt(CONTEXT)

    assert "children with sickle cell anaemia" in prompt
    assert "One paper reports no change in crisis frequency." in prompt
