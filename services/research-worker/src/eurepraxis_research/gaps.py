"""Identify what the literature has not established.

A gap is the first output of this system that appears in no paper, which makes
it the first that can be invented outright. It is therefore constructed rather
than imagined: every gap must cite the stated limitation or recorded
disagreement it follows from, and one that cites nothing is discarded.

The inputs are deliberately the papers' own words. Authors say plainly that
their sample was small, their follow-up short, their design retrospective. A
gap built on those is defensible to the researchers who wrote them; one built
on a model's impression of a field is not.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any

from eurepraxis_llm import provider
from eurepraxis_prompts import IDENTIFY_GAPS
from eurepraxis_schemas import EpistemicStatus

from .extract import parse_response

log = logging.getLogger("eurepraxis.research")


@dataclass(frozen=True, slots=True)
class GapContext:
    """A finding, the limitations of the papers supporting it, and any dissent."""

    finding: dict
    limitations: list[dict]
    disagreements: list[dict]

    @property
    def has_grounds(self) -> bool:
        """Whether there is anything to ground a gap in at all."""
        return bool(self.limitations or self.disagreements)


@dataclass(frozen=True, slots=True)
class Gap:
    statement: str
    would_close_it: str | None
    confidence: float
    limitation_ids: list[str]
    relation_ids: list[str]
    identified_by: str
    status: str = EpistemicStatus.INFERENCE.value


def build_prompt(context: GapContext) -> str:
    finding = context.finding
    scope = f" (holds for: {finding['scope']})" if finding.get("scope") else ""
    dissent = f"\nDissent recorded: {finding['dissent']}" if finding.get("dissent") else ""

    limitations = (
        "\n".join(
            f"[{index}] {limit['statement']}"
            for index, limit in enumerate(context.limitations, start=1)
        )
        or "(none stated)"
    )

    # Numbered continuing from the limitations, so a gap can cite either.
    offset = len(context.limitations)
    disagreements = (
        "\n".join(
            f"[{offset + index}] {d['reasoning']}"
            for index, d in enumerate(context.disagreements, start=1)
        )
        or "(none recorded)"
    )

    return IDENTIFY_GAPS.render(
        finding=f"{finding['statement']}{scope}{dissent}",
        limitations=limitations,
        disagreements=disagreements,
    )


def verify(raw: dict[str, Any], context: GapContext, identified_by: str) -> Gap | None:
    """Accept a gap only if it cites grounds that were actually supplied."""
    statement = str(raw.get("gap") or "").strip()
    if not statement:
        return None

    cited = raw.get("follows_from")
    if not isinstance(cited, list) or not cited:
        log.debug("gap cites no grounds: %.60s", statement)
        return None

    limitation_ids: list[str] = []
    relation_ids: list[str] = []
    offset = len(context.limitations)

    for number in cited:
        if not isinstance(number, int):
            continue
        if 1 <= number <= offset:
            limitation_ids.append(context.limitations[number - 1]["_id"])
        elif offset < number <= offset + len(context.disagreements):
            relation_ids.append(context.disagreements[number - offset - 1]["_id"])

    # A gap whose citations all point outside what it was given is ungrounded,
    # whatever it says.
    if not limitation_ids and not relation_ids:
        log.debug("gap cites grounds that were not supplied: %.60s", statement)
        return None

    confidence = raw.get("confidence")
    confidence = float(confidence) if isinstance(confidence, int | float) else 0.5

    return Gap(
        statement=statement,
        would_close_it=(str(raw["would_close_it"]).strip() if raw.get("would_close_it") else None),
        confidence=min(max(confidence, 0.0), 1.0),
        limitation_ids=limitation_ids,
        relation_ids=relation_ids,
        identified_by=identified_by,
    )


async def identify(context: GapContext, llm=None) -> list[Gap]:
    """Identify the gaps a finding's limitations imply."""
    if not context.has_grounds:
        # Nothing to ground a gap in. Inventing one here is exactly the failure
        # this layer must not have.
        return []

    llm = llm or provider(tier=IDENTIFY_GAPS.tier)
    completion = await llm.complete(
        build_prompt(context),
        tier=IDENTIFY_GAPS.tier,
        max_tokens=4096,
    )

    identified_by = f"{IDENTIFY_GAPS.ref} via {completion.ref}"
    gaps = [
        verify(raw, context, identified_by) for raw in parse_response(completion.text, key="gaps")
    ]
    return [g for g in gaps if g is not None]
