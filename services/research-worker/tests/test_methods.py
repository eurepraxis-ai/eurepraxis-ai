"""Method sections are the only passages the method extractor is shown."""

from __future__ import annotations

from eurepraxis_research.mentions import mentions
from eurepraxis_research.methods import batches_for, method_passages, pending_method_passages
from eurepraxis_research.outcomes import record


def test_only_method_sections_are_selected():
    passages = [
        {"_id": "a", "section": "Methods", "text": "We enrolled 40 children."},
        {"_id": "b", "section": "Results", "text": "Hemoglobin rose."},
        {"_id": "c", "section": "Statistical methods", "text": "We used a t-test."},
    ]

    assert [passage["_id"] for passage in method_passages(passages)] == ["a", "c"]


def test_passages_already_scanned_are_not_sent_again():
    passages = [
        {"_id": "new", "section": "Methods", "text": "We enrolled 40 children."},
        {"_id": "stored", "section": "Methods", "text": "We used a t-test."},
        {"_id": "empty", "section": "Methods", "methods_scanned_at": "yesterday"},
        {"_id": "results", "section": "Results", "text": "Hemoglobin rose."},
    ]

    pending = pending_method_passages(passages, {"stored"})

    assert [passage["_id"] for passage in pending] == ["new"]


def test_a_batch_stays_inside_one_paper():
    passages = [
        {"_id": "a2", "paper_id": "a", "ordinal": 2},
        {"_id": "b1", "paper_id": "b", "ordinal": 1},
        {"_id": "a1", "paper_id": "a", "ordinal": 1},
    ]

    batches = batches_for(passages, batch_size=10)

    assert [[passage["_id"] for passage in batch] for batch in batches] == [["a1", "a2"], ["b1"]]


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
