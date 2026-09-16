"""Extraction is the first step that can invent something, so the guards that
stop it inventing provenance are what these tests are about."""

from __future__ import annotations

from eurepraxis_research.extract import (
    ExtractedClaim,
    Rejected,
    build_prompt,
    normalise,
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
PASSAGES = {1: PASSAGE}  # keyed by position in the batch, not by ordinal


def claim(**overrides):
    base = {
        "passage": 1,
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
    result = run(claim(passage=99))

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


def test_the_prompt_numbers_passages_by_position_not_ordinal():
    # Ordinals are per-document, so a batch spanning papers would show several
    # "passage 0"s. Numbering by position keeps every passage addressable.
    prompt = build_prompt([PASSAGE])

    assert "[1]" in prompt
    assert "[53]" not in prompt
    assert "3.2 Attention" in prompt
    assert "page: 3" in prompt


def test_passages_sharing_an_ordinal_stay_distinguishable():
    """The bug that discarded 79% of a corpus: batches sorted globally by
    ordinal put many papers' passage 0 together, and keying on ordinal
    collapsed them, so faithful quotes were checked against another paper."""
    first = PASSAGE | {"_id": "a", "ordinal": 0, "text": "Alpha states one thing."}
    second = PASSAGE | {"_id": "b", "ordinal": 0, "text": "Beta states another."}

    prompt = build_prompt([first, second])
    assert "[1]" in prompt and "[2]" in prompt

    batch = {1: first, 2: second}
    result = verify(claim(passage=2, quote="Beta states another"), batch, "doi:x", "p@1 via m/n")

    assert isinstance(result, ExtractedClaim)
    assert result.passage_id == "b"


def test_typographic_punctuation_does_not_fail_a_faithful_quote():
    """Publisher XML uses U+2010 HYPHEN and curly quotes; a model copying the
    text renders them as ASCII. That is fidelity, not fabrication — and treating
    it as fabrication rejected 79% of real claims on the first large corpus."""
    passage = PASSAGE | {
        "text": "A 67‐year‐old man’s “vaso–occlusive” crisis resolved.",
        "ordinal": 7,
    }

    result = verify(
        claim(passage=7, quote='67-year-old man\'s "vaso-occlusive" crisis'),
        {7: passage},
        source="doi:x",
        extracted_by="p@1 via m/n",
    )

    assert isinstance(result, ExtractedClaim)


def test_normalise_folds_dashes_quotes_and_ellipses():
    assert normalise("a—b") == normalise("a-b")
    assert normalise("“x”") == normalise('"x"')
    assert normalise("y…") == normalise("y...")
    assert normalise("non breaking") == normalise("non breaking")


def test_a_genuinely_fabricated_quote_is_still_rejected():
    # The fold must not become a way for invented text to slip through.
    result = run(claim(quote="attention is all you need"))

    assert isinstance(result, Rejected)
