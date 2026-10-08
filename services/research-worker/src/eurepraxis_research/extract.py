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
import unicodedata
from dataclasses import dataclass
from typing import Any

from eurepraxis_llm import provider
from eurepraxis_prompts import EXTRACT_CLAIMS
from eurepraxis_schemas import EpistemicStatus, EvidenceType, Location, Provenance

from .limiter import acquire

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


#: Typographic characters publishers use and models do not reproduce.
#:
#: Publisher XML is full of these — U+2010 HYPHEN rather than ASCII "-", curly
#: quotes, en and em dashes. A model copying a quote faithfully renders them as
#: their ASCII equivalents, so comparing raw text rejects the quote as
#: fabricated. Folding them is what makes the grounding check measure fidelity
#: rather than typography.
_PUNCTUATION = {
    **dict.fromkeys(map(ord, "\u2010\u2011\u2012\u2013\u2014\u2015\u2212"), "-"),
    **dict.fromkeys(map(ord, "\u2018\u2019\u201a\u201b\u2032\u00b4\u0060"), "'"),
    **dict.fromkeys(map(ord, "\u201c\u201d\u201e\u201f\u2033"), '"'),
    ord("\u2026"): "...",
}


def normalise(text: str) -> str:
    """Fold a quote to the form a faithful copy would share with its source.

    Whitespace is collapsed because models reflow when copying, and typographic
    punctuation is folded to ASCII because they substitute it. Neither is
    infidelity, and treating either as such discards real claims: on one corpus
    this check rejected 79% of extractions, almost all of them genuine.
    """
    folded = unicodedata.normalize("NFKC", text).translate(_PUNCTUATION)
    return " ".join(folded.split()).lower()


def parse_object(text: str) -> dict[str, Any] | None:
    """Pull a single JSON object out of a model response."""
    cleaned = _FENCE.sub("", text).strip()
    if not cleaned:
        return None

    start, end = cleaned.find("{"), cleaned.rfind("}")
    if start == -1 or end <= start:
        return None

    try:
        payload = json.loads(cleaned[start : end + 1])
    except json.JSONDecodeError:
        return None

    return payload if isinstance(payload, dict) else None


def parse_response(text: str, key: str = "claims") -> list[dict[str, Any]]:
    """Pull an array of objects out of a model response."""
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

    items = payload.get(key, []) if isinstance(payload, dict) else payload
    return [item for item in items if isinstance(item, dict)]


def build_prompt(passages: list[dict], prompt=EXTRACT_CLAIMS) -> str:
    """Render a batch, numbering passages by their position within it.

    Deliberately *not* numbered by the passage's own ordinal: ordinals are
    per-document, so any batch spanning more than one paper contains several
    passage 0s. Labelling by ordinal made those indistinguishable to the model
    and collapsed them to one entry on the way back, so faithful quotes were
    checked against a different paper's text and discarded.
    """
    rendered = "\n\n".join(
        f"[{index}] (section: {p.get('section') or 'unknown'}, "
        f"page: {p.get('page') or 'unknown'})\n{p['text']}"
        for index, p in enumerate(passages, start=1)
    )
    return prompt.render(passages=rendered)


def verify(
    raw: dict[str, Any],
    passages: dict[int, dict],
    source: str,
    extracted_by: str,
) -> ExtractedClaim | Rejected:
    """Check a claim against the passage it names, before it can be stored.

    `passages` is keyed by position within the batch, matching the numbering in
    the prompt, not by the passage's own ordinal.
    """
    number = raw.get("passage")
    if not isinstance(number, int) or number not in passages:
        return Rejected("unknown-passage", f"claim cites passage {number!r}")

    statement = (raw.get("claim") or "").strip()
    quote = (raw.get("quote") or "").strip()
    if not statement or not quote:
        return Rejected("empty", f"passage {number}")

    passage = passages[number]
    if normalise(quote) not in normalise(passage["text"]):
        # The model produced a quote the passage does not contain, so the
        # provenance would be fictional.
        return Rejected("quote-not-found", f"passage {number}: {quote[:60]!r}")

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
                # The passage's own ordinal, not its position in the batch.
                passage_ordinal=passage.get("ordinal"),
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
    prompt=EXTRACT_CLAIMS,
) -> tuple[list[ExtractedClaim], list[Rejected]]:
    """Extract statements from one batch of passages.

    The prompt decides what is being looked for — assertions, or the
    limitations a paper states about its own work. Everything else is the same,
    including the guard that a quote must appear verbatim in the passage it
    cites, which is what any extraction must satisfy to be storable.
    """
    llm = llm or provider(tier=prompt.tier)
    acquire()

    completion = await llm.complete(
        build_prompt(passages, prompt),
        tier=prompt.tier,
        # Generous, because current models spend part of this budget thinking
        # and a starved budget produces no answer at all.
        max_tokens=8192,
    )

    # Provenance records both the prompt version and the model, so a statement
    # can be re-examined when either changes.
    extracted_by = f"{prompt.ref} via {completion.ref}"
    by_number = {index: p for index, p in enumerate(passages, start=1)}

    accepted: list[ExtractedClaim] = []
    rejected: list[Rejected] = []

    for raw in parse_response(completion.text):
        result = verify(raw, by_number, source, extracted_by)
        if isinstance(result, ExtractedClaim):
            accepted.append(result)
        else:
            rejected.append(result)

    return accepted, rejected
