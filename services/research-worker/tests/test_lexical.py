"""BM25 reaches every claim, including the nine in ten this corpus has never
embedded. What it reaches has to be addressed correctly."""

from __future__ import annotations

import json

from eurepraxis_research.lexical import INDEX, bulk_body, query_body


def test_a_claim_is_indexed_under_its_own_id():
    # The id is the document id, so re-indexing replaces rather than duplicates.
    body = bulk_body([{"_id": "c1", "paper_id": "p1", "statement": "x", "quote": "y"}])
    action = json.loads(body.splitlines()[0])

    assert action["index"]["_id"] == "c1"
    assert action["index"]["_index"] == INDEX


def test_the_indexed_document_carries_what_search_filters_on():
    body = bulk_body(
        [
            {
                "_id": "c1",
                "paper_id": "p1",
                "statement": "Hydroxyurea raises fetal hemoglobin.",
                "quote": "HbF rose",
                "provenance": {"location": {"section": "Results"}},
            }
        ]
    )
    doc = json.loads(body.splitlines()[1])

    assert doc["paper_id"] == "p1"
    assert doc["section"] == "Results"
    assert "fetal hemoglobin" in doc["statement"]


def test_a_claim_with_no_provenance_still_indexes():
    doc = json.loads(bulk_body([{"_id": "c1", "statement": "x"}]).splitlines()[1])

    assert doc["section"] is None
    assert doc["quote"] == ""


def test_the_bulk_body_ends_in_a_newline():
    # OpenSearch rejects a bulk body that does not.
    assert bulk_body([{"_id": "c1", "statement": "x"}]).endswith("\n")


def test_search_excludes_the_paper_the_claim_came_from():
    # A paper agreeing with itself is not a finding.
    body = query_body("hydroxyurea", exclude_paper="p1", limit=5)

    assert body["query"]["bool"]["must_not"] == [{"term": {"paper_id": "p1"}}]


def test_search_without_a_paper_excludes_nothing():
    assert "must_not" not in query_body("hydroxyurea", exclude_paper=None, limit=5)["query"]["bool"]


def test_the_statement_outweighs_the_quote():
    """The quote is the source's own wording, so matching it rewards papers
    that happen to share phrasing. The statement is what the claim asserts."""
    fields = query_body("x", None, 5)["query"]["bool"]["must"][0]["multi_match"]["fields"]

    assert fields == ["statement^2", "quote"]
