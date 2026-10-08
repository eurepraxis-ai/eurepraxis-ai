"""A solution is only as good as the claim it cites."""

from __future__ import annotations

from eurepraxis_research.solutions import SolutionContext, build_prompt, none_in_corpus, verify

PROBLEM = {"_id": "g1:problem:0", "statement": "Does the rise persist past a year?"}
CLAIMS = [
    {"_id": "c1", "statement": "Hydroxyurea raised fetal hemoglobin at twelve months."},
    {"_id": "c2", "statement": "The cohort was recruited at one hospital."},
]
CONTEXT = SolutionContext(problem=PROBLEM, claims=CLAIMS)


def solution(**overrides):
    base = {
        "solution": "Extended hydroxyurea dosing has been followed to twelve months.",
        "follows_from": [1],
        "unresolved": "Nothing is reported past that point.",
    }
    return verify(base | overrides, CONTEXT, "survey_solutions@0.1.0 via m/n")


def test_a_solution_keeps_the_claim_it_cites():
    result = solution()

    assert result is not None
    assert result.claim_ids == ["c1"]
    assert result.in_corpus is True
    assert result.unresolved == "Nothing is reported past that point."


def test_a_solution_citing_nothing_is_refused():
    assert solution(follows_from=[]) is None
    assert solution(follows_from=[99]) is None
    assert solution(solution="  ") is None


def test_partial_citations_keep_only_real_claims():
    result = solution(follows_from=[2, 99])

    assert result is not None
    assert result.claim_ids == ["c2"]


def test_no_claims_is_recorded_as_none_in_this_corpus():
    recorded = none_in_corpus("survey_solutions@0.1.0")

    assert recorded.statement == "none in this corpus"
    assert recorded.in_corpus is False
    assert recorded.claim_ids == []


def test_the_prompt_numbers_only_the_claims_it_was_given():
    prompt = build_prompt(CONTEXT)

    assert "[1] Hydroxyurea raised fetal hemoglobin at twelve months." in prompt
    assert "Does the rise persist past a year?" in prompt
