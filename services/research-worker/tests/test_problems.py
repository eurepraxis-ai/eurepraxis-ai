"""A problem is implied by a gap, so it can be invented outright. These tests
are about the citation check that stops that."""

from __future__ import annotations

from eurepraxis_research.problems import ProblemContext, build_prompt, verify

FINDING = {
    "_id": "f1",
    "statement": "Hydroxyurea raises fetal hemoglobin.",
    "scope": "children with sickle cell anaemia",
    "paper_ids": ["p1", "p2"],
}
GAPS = [
    {
        "_id": "g1",
        "statement": "Whether the rise persists beyond a year is unestablished.",
        "would_close_it": "Follow-up past twelve months.",
    },
    {
        "_id": "g2",
        "statement": "Whether the rise holds outside a single centre is unestablished.",
        "would_close_it": "A multi-centre cohort.",
    },
]

CONTEXT = ProblemContext(finding=FINDING, gaps=GAPS)


def problem(**overrides):
    base = {
        "problem": "Does the fetal-hemoglobin rise from hydroxyurea persist past a year?",
        "follows_from": [1],
        "would_address": "Whether the rise is still present after twelve months.",
    }
    return verify(base | overrides, CONTEXT, "formulate_problems@0.1.0 via m/n")


def test_a_grounded_problem_keeps_the_gap_it_cites():
    result = problem()

    assert result is not None
    assert result.gap_ids == ["g1"]
    assert result.would_address == "Whether the rise is still present after twelve months."
    assert result.status == "INFERENCE"


def test_an_empty_problem_statement_is_refused():
    assert problem(problem="   ") is None


def test_a_problem_citing_nothing_is_refused():
    assert problem(follows_from=[]) is None
    assert problem(follows_from=None) is None


def test_a_problem_citing_gaps_that_were_not_supplied_is_refused():
    assert problem(follows_from=[99]) is None


def test_citations_that_are_partly_valid_keep_only_the_valid_ones():
    result = problem(follows_from=[2, 99])

    assert result is not None
    assert result.gap_ids == ["g2"]


def test_a_finding_with_no_gaps_produces_no_problem_prompt():
    barren = ProblemContext(finding=FINDING, gaps=[])

    assert not barren.has_gaps
    assert CONTEXT.has_gaps


def test_the_prompt_numbers_the_gaps_it_was_given():
    prompt = build_prompt(CONTEXT)

    assert "[1] Whether the rise persists beyond a year is unestablished." in prompt
    assert "[2] Whether the rise holds outside a single centre is unestablished." in prompt
    assert "children with sickle cell anaemia" in prompt
