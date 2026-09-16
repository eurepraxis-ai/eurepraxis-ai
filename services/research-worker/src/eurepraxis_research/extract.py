"""Claim extraction: passages become claims that know where they came from.

This is the first step that produces something the literature does not already
state outright, so it is also the first step that can be wrong in a way a reader
cannot see. Two guards exist for that reason:

- a claim must name a passage that was actually in the batch, and
- its quote must appear verbatim in that passage.

A claim failing either is discarded rather than stored. An extraction pipeline
that silently invents provenance is worse than one that extracts nothing.
"""

from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass
from typing import Any

from eurepraxis_llm import provider
from eurepraxis_prompts import EXTRACT_CLAIMS
from eurepraxis_schemas import EpistemicStatus, EvidenceType, Location, Provenance

log = logging.getLogger("eurepraxis.research")

#: Models wrap JSON in markdown fences despite being asked not to.
_FENCE = re.compile(r"^\s*```(?:json)?\s*|\s*```\s*$", re.MULTILINE)


@dataclass(frozen=True, slots=True)
class ExtractedClaim:
    """A claim and the provenance that survived verification."""

    passage_id: str
    document_id: str
    paper_id: str
    statement: str
    quote: str
    provenance: Provenance
    status: EpistemicStatus = EpistemicStatus.EVIDENCE


@dataclass(frozen=True, slots=True)
class Rejected:
    """A claim that failed verification, kept so the failure is visible."""

    reason: str
    detail: str


def normalise(text: str) -> str:
    """Collapse whitespace for quote matching.

    Models reflow whitespace when copying, which would otherwise fail an
    otherwise-faithful quote.
    """
    return " ".join(text.split()).lower()


def parse_response(text: str) -> list[dict[str, Any]]:
    """Pull the claims array out of a model response."""
    cleaned = _FENCE.sub("", text).strip()
    if not cleaned:
        return []

    try:
        payload = json.loads(cleaned)
    except json.JSONDecodeError:
        # Fall back to the outermost JSON object, for responses with stray prose.
        start, end = cleaned.find("{"), cleaned.rfind("}")
        if start == -1 or end <= start:
            raise
        payload = json.loads(cleaned[start : end + 1])

    claims = payload.get("claims", []) if isinstance(payload, dict) else payload
    return [c for c in claims if isinstance(c, dict)]


def build_prompt(passages: list[dict]) -> str:
    """Render a batch, addressing passages by ordinal so claims can cite them."""
    rendered = "\n\n".join(
        f"[{p['ordinal']}] (section: {p.get('section') or 'unknown'}, "
        f"page: {p.get('page') or 'unknown'})\n{p['text']}"
        for p in passages
    )
    return EXTRACT_CLAIMS.render(passages=rendered)


def verify(
    raw: dict[str, Any],
    passages: dict[int, dict],
    source: str,
    extracted_by: str,
) -> ExtractedClaim | Rejected:
    """Check a claim against the passage it names, before it can be stored."""
    ordinal = raw.get("passage")
    if not isinstance(ordinal, int) or ordinal not in passages:
        return Rejected("unknown-passage", f"claim cites passage {ordinal!r}")

    statement = (raw.get("claim") or "").strip()
    quote = (raw.get("quote") or "").strip()
    if not statement or not quote:
        return Rejected("empty", f"passage {ordinal}")

    passage = passages[ordinal]
    if normalise(quote) not in normalise(passage["text"]):
        # The model produced a quote the passage does not contain, so the
        # provenance would be fictional.
        return Rejected("quote-not-found", f"passage {ordinal}: {quote[:60]!r}")

    evidence_type = raw.get("evidence_type")
    try:
        evidence_type = EvidenceType(evidence_type) if evidence_type else None
    except ValueError:
        evidence_type = None

    confidence = raw.get("confidence")
    confidence = float(confidence) if isinstance(confidence, int | float) else 0.5

    return ExtractedClaim(
        passage_id=passage["_id"],
        document_id=passage["document_id"],
        paper_id=passage["paper_id"],
        statement=statement,
        quote=quote,
        provenance=Provenance(
            source=source,
            location=Location(
                section=passage.get("section"),
                page=passage.get("page"),
                passage_ordinal=ordinal,
            ),
            evidence_type=evidence_type,
            confidence=min(max(confidence, 0.0), 1.0),
            extracted_by=extracted_by,
        ),
    )


async def extract_batch(
    passages: list[dict],
    source: str,
    llm=None,
) -> tuple[list[ExtractedClaim], list[Rejected]]:
    """Extract claims from one batch of passages."""
    llm = llm or provider(tier=EXTRACT_CLAIMS.tier)

    completion = await llm.complete(
        build_prompt(passages),
        tier=EXTRACT_CLAIMS.tier,
        # Generous, because current models spend part of this budget thinking
        # and a starved budget produces no answer at all.
        max_tokens=8192,
    )

    # Provenance records both the prompt version and the model, so a statement
    # can be re-examined when either changes.
    extracted_by = f"{EXTRACT_CLAIMS.ref} via {completion.ref}"
    by_ordinal = {p["ordinal"]: p for p in passages}

    accepted: list[ExtractedClaim] = []
    rejected: list[Rejected] = []

    for raw in parse_response(completion.text):
        result = verify(raw, by_ordinal, source, extracted_by)
        if isinstance(result, ExtractedClaim):
            accepted.append(result)
        else:
            rejected.append(result)

    return accepted, rejected
