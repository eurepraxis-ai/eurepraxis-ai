"""A hypothesis must cite its problem and must not repeat the finding."""

from __future__ import annotations

from eurepraxis_research.hypotheses import HypothesisContext, build_prompt, verify

PROBLEM = {"_id": "g1:problem:0", "statement": "Does the rise persist past a year?"}
CONTEXT = HypothesisContext(
    problem=PROBLEM,
    solutions=[{"statement": "none in this corpus", "in_corpus": False}],
    finding_statement="Hydroxyurea raises fetal hemoglobin.",
)


def hypothesis(**overrides):
    base = {
        "hypothesis": "The fetal-hemoglobin rise falls back within two years of stopping.",
        "follows_from": [1],
        "would_falsify": "Levels still elevated two years after stopping.",
        "testable": True,
    }
    return verify(base | overrides, CONTEXT, "generate_hypotheses@0.2.0 via m/n")


def test_a_hypothesis_cites_the_problem_and_names_a_falsifier():
    result = hypothesis()

    assert result is not None
    assert result.would_falsify == "Levels still elevated two years after stopping."
    assert result.status == "HYPOTHESIS"
    assert result.testable is True


def test_a_hypothesis_that_cites_no_problem_is_refused():
    assert hypothesis(follows_from=[]) is None
    assert hypothesis(follows_from=[2]) is None


def test_a_hypothesis_without_a_falsifier_is_refused():
    assert hypothesis(would_falsify="  ") is None
    assert hypothesis(testable=False) is None


def test_a_hypothesis_that_copies_the_finding_is_refused():
    assert hypothesis(hypothesis="  Hydroxyurea raises fetal hemoglobin. ") is None


def test_the_prompt_says_when_the_corpus_has_no_solution():
    prompt = build_prompt(CONTEXT)

    assert "none in this corpus" in prompt
    assert "[1] Does the rise persist past a year?" in prompt
    assert "Hydroxyurea raises fetal hemoglobin." in prompt
