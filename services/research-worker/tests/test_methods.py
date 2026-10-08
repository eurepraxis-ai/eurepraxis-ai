"""Method sections are the only passages the method extractor is shown."""

from __future__ import annotations

from eurepraxis_research.mentions import mentions
from eurepraxis_research.methods import method_passages
from eurepraxis_research.outcomes import record


def test_only_method_sections_are_selected():
    passages = [
        {"_id": "a", "section": "Methods", "text": "We enrolled 40 children."},
        {"_id": "b", "section": "Results", "text": "Hemoglobin rose."},
        {"_id": "c", "section": "Statistical methods", "text": "We used a t-test."},
    ]

    assert [passage["_id"] for passage in method_passages(passages)] == ["a", "c"]


def test_an_outcome_must_cite_its_experiment_and_take_a_side():
    kept = record(
        {
            "observation": "Levels were still elevated.",
            "follows_from": [1],
            "supports_hypothesis": False,
        },
        "e1",
    )
    assert kept is not None
    assert kept["supports_hypothesis"] is False
    assert kept["status"] == "EVIDENCE"

    assert record({"observation": "Something.", "follows_from": [1]}, "e1") is None
    rejected = record(
        {"observation": "Something.", "follows_from": [2], "supports_hypothesis": True},
        "e1",
    )
    assert rejected is None


def test_mentions_keep_gene_like_tokens_and_skip_ordinary_words():
    text = (
        "HBB expression rose after hydroxyurea. "
        "The Study enrolled children. TNF-alpha was unchanged."
    )
    found = mentions(text)

    assert "HBB" in found
    assert "TNF-alpha" in found
    assert "The" not in found
    assert "Study" not in found
