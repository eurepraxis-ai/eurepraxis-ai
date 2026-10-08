"""Judging how claims from different papers relate to one another.

This is the first operation that reasons across papers, and the first whose
input is chosen rather than given: every pair a model sees was selected by
similarity search, so the selection is as much a part of the result as the
judgement.

Similarity is not relatedness. Most retrieved pairs concern the same topic and
say nothing about one another, so the judge is told to expect that and given a
way to say it. A judge that cannot answer "unrelated" invents relationships.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any

from eurepraxis_llm import provider
from eurepraxis_prompts import FIND_CONTRADICTIONS
from eurepraxis_schemas import Stance

from .extract import parse_response

log = logging.getLogger("eurepraxis.research")

#: Stances worth storing. "Unrelated" is the common answer and recording every
#: instance would bury the findings in noise, so only the count is kept.
INTERESTING = (Stance.CONTRADICTS, Stance.QUALIFIES, Stance.SUPPORTS)


@dataclass(frozen=True, slots=True)
class Candidate:
    """A pair of claims retrieval thought worth comparing."""

    a: dict
    b: dict
    similarity: float
    #: "vector", "lexical", or "both". Kept because the two scores are not
    #: comparable — cosine is bounded, BM25 is not — so a reader of a stored
    #: relation needs to know which number they are looking at.
    source: str = "vector"

    @property
    def key(self) -> str:
        """Order-independent, so a pair is judged once however it was found."""
        first, second = sorted((self.a["_id"], self.b["_id"]))
        return f"{first}::{second}"


@dataclass(frozen=True, slots=True)
class Judgement:
    candidate: Candidate
    stance: Stance
    reasoning: str
    confidence: float
    judged_by: str


def build_prompt(candidates: list[Candidate]) -> str:
    """Render pairs, numbered by position within the batch."""
    rendered = "\n\n".join(
        f"[{index}]\n  A: {c.a['statement']}\n  B: {c.b['statement']}"
        for index, c in enumerate(candidates, start=1)
    )
    return FIND_CONTRADICTIONS.render(pairs=rendered)


def verify(
    raw: dict[str, Any],
    candidates: dict[int, Candidate],
    judged_by: str,
) -> Judgement | None:
    """Accept a judgement only if it names a pair that was in the batch."""
    number = raw.get("pair")
    if not isinstance(number, int) or number not in candidates:
        log.debug("judgement cites pair %r, which was not in the batch", number)
        return None

    try:
        stance = Stance(str(raw.get("stance", "")).strip().lower())
    except ValueError:
        log.debug("judgement carries an unrecognised stance %r", raw.get("stance"))
        return None

    confidence = raw.get("confidence")
    confidence = float(confidence) if isinstance(confidence, int | float) else 0.5

    return Judgement(
        candidate=candidates[number],
        stance=stance,
        reasoning=str(raw.get("reasoning", "")).strip(),
        confidence=min(max(confidence, 0.0), 1.0),
        judged_by=judged_by,
    )


async def judge_batch(candidates: list[Candidate], llm=None) -> list[Judgement]:
    """Judge one batch of candidate pairs."""
    llm = llm or provider(tier=FIND_CONTRADICTIONS.tier)

    completion = await llm.complete(
        build_prompt(candidates),
        tier=FIND_CONTRADICTIONS.tier,
        max_tokens=8192,
    )

    judged_by = f"{FIND_CONTRADICTIONS.ref} via {completion.ref}"
    by_number = {index: c for index, c in enumerate(candidates, start=1)}

    payload = parse_response(completion.text, key="judgements")
    judgements = [verify(raw, by_number, judged_by) for raw in payload]
    return [j for j in judgements if j is not None]
