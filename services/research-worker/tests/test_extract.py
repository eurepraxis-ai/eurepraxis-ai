"""Extraction is the first step that can invent something, so the guards that
stop it inventing provenance are what these tests are about."""

from __future__ import annotations

from eurepraxis_research.extract import (
    ExtractedClaim,
    Rejected,
    build_prompt,
    parse_response,
    verify,
)
from eurepraxis_schemas import EvidenceType

PASSAGE = {
    "_id": "p-1",
    "document_id": "d-1",
    "paper_id": "paper-1",
    "ordinal": 53,
    "text": "An attention function can be described as mapping a query and a set of "
    "key-value pairs to an output.",
    "section": "3.2 Attention",
    "page": 3,
}
PASSAGES = {53: PASSAGE}


def claim(**overrides):
    base = {
        "passage": 53,
        "claim": "Attention maps a query and key-value pairs to an output.",
        "quote": "mapping a query and a set of key-value pairs to an output",
        "evidence_type": "theoretical",
        "confidence": 0.9,
    }
    return base | overrides


def run(raw):
    return verify(raw, PASSAGES, source="doi:10.48550/arxiv.1706.03762", extracted_by="p@1 via m/n")


def test_a_grounded_claim_keeps_the_passage_provenance():
    result = run(claim())

    assert isinstance(result, ExtractedClaim)
    assert result.passage_id == "p-1"
    assert result.provenance.location.section == "3.2 Attention"
    assert result.provenance.location.page == 3
    assert result.provenance.location.passage_ordinal == 53
    assert result.provenance.evidence_type == EvidenceType.THEORETICAL
    assert result.provenance.extracted_by == "p@1 via m/n"


def test_a_quote_the_passage_does_not_contain_is_rejected():
    # The failure that matters: provenance pointing at text that was never there.
    result = run(claim(quote="attention is all you need"))

    assert isinstance(result, Rejected)
    assert result.reason == "quote-not-found"


def test_a_claim_citing_a_passage_outside_the_batch_is_rejected():
    result = run(claim(passage=999))

    assert isinstance(result, Rejected)
    assert result.reason == "unknown-passage"


def test_reflowed_whitespace_in_a_quote_is_still_a_match():
    # Models reflow whitespace when copying; that is faithful, not fabricated.
    result = run(claim(quote="mapping a query   and a set\nof key-value pairs"))

    assert isinstance(result, ExtractedClaim)


def test_confidence_is_clamped_and_defaulted():
    assert run(claim(confidence=5)).provenance.confidence == 1.0
    assert run(claim(confidence=-2)).provenance.confidence == 0.0
    assert run(claim(confidence="high")).provenance.confidence == 0.5


def test_an_unrecognised_evidence_type_does_not_fail_the_claim():
    result = run(claim(evidence_type="vibes"))

    assert isinstance(result, ExtractedClaim)
    assert result.provenance.evidence_type is None


def test_empty_statements_are_rejected():
    assert isinstance(run(claim(claim="  ")), Rejected)
    assert isinstance(run(claim(quote="")), Rejected)


def test_json_is_parsed_through_markdown_fences():
    fenced = '```json\n{"claims": [{"passage": 1, "claim": "c", "quote": "q"}]}\n```'

    assert parse_response(fenced) == [{"passage": 1, "claim": "c", "quote": "q"}]


def test_json_is_recovered_from_surrounding_prose():
    noisy = 'Here you go:\n{"claims": [{"passage": 2}]}\nHope that helps!'

    assert parse_response(noisy) == [{"passage": 2}]


def test_an_empty_response_yields_no_claims():
    assert parse_response("") == []
    assert parse_response("```json\n\n```") == []


def test_extracting_nothing_is_a_valid_answer():
    # A heading or figure caption asserts nothing, and must not be forced to.
    assert parse_response('{"claims": []}') == []


def test_the_prompt_addresses_passages_by_ordinal():
    # Claims cite these numbers, so they must be what the model sees.
    prompt = build_prompt([PASSAGE])

    assert "[53]" in prompt
    assert "3.2 Attention" in prompt
    assert "page: 3" in prompt
