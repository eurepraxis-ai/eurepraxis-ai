"""A proposed experiment has to cite the hypothesis it would test."""

from __future__ import annotations

from eurepraxis_research.experiments import ExperimentContext, build_prompt, verify

HYPOTHESIS = {
    "_id": "p1:hypothesis:0",
    "statement": "The rise falls back within two years of stopping.",
    "would_falsify": "Levels still elevated two years after stopping.",
}
CONTEXT = ExperimentContext(hypothesis=HYPOTHESIS)


def experiment(**overrides):
    base = {
        "design": "Measure fetal hemoglobin two years after hydroxyurea is stopped.",
        "follows_from": [1],
        "expected_outcome": "Levels no longer elevated.",
    }
    return verify(base | overrides, "design_experiments@0.1.0 via m/n")


def test_a_design_that_cites_the_hypothesis_is_kept():
    result = experiment()

    assert result is not None
    assert result.expected_outcome == "Levels no longer elevated."
    assert result.status == "PROPOSAL"


def test_a_design_that_cites_nothing_is_refused():
    assert experiment(follows_from=[]) is None
    assert experiment(follows_from=[2]) is None
    assert experiment(design="  ") is None


def test_the_prompt_numbers_the_hypothesis_and_shows_its_falsifier():
    prompt = build_prompt(CONTEXT)

    assert "[1] The rise falls back within two years of stopping." in prompt
    assert "Levels still elevated two years after stopping." in prompt
