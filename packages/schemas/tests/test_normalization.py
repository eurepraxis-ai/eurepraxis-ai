"""Connectors normalize into one schema, so no provider shapes the core."""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import uuid4

import pytest
from eurepraxis_schemas import Document, Paper, Source, SourceKind
from pydantic import ValidationError


def test_same_content_from_two_providers_hashes_identically():
    """Cross-provider deduplication depends on this."""
    pdf = b"%PDF-1.7 identical bytes"
    paper_id = uuid4()

    from_pubmed = Document(
        paper_id=paper_id, location="s3://a", content_hash=Document.hash_bytes(pdf)
    )
    from_openalex = Document(
        paper_id=paper_id, location="s3://b", content_hash=Document.hash_bytes(pdf)
    )

    assert from_pubmed.content_hash == from_openalex.content_hash
    assert from_pubmed.id != from_openalex.id


def test_a_paper_carries_every_source_it_was_seen_in():
    now = datetime.now(UTC)
    paper = Paper(
        title="On X and Y",
        sources=[
            Source(kind=SourceKind.PUBMED, external_id="PMID:1", retrieved_at=now),
            Source(kind=SourceKind.OPENALEX, external_id="W1", retrieved_at=now),
        ],
    )

    assert {s.kind for s in paper.sources} == {SourceKind.PUBMED, SourceKind.OPENALEX}


def test_confidence_is_bounded():
    from eurepraxis_schemas import Provenance

    with pytest.raises(ValidationError):
        Provenance(source="PMID:1", confidence=1.4)
