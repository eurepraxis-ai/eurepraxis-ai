"""Formulate the research problems a gap implies.

A gap says what the literature has not established. A problem says what a
researcher would have to resolve. It is still an inference, and it is the
second output that appears in no paper, so the same rule applies: every
problem must cite a gap it was actually given, and one that cites nothing is
discarded.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any

from eurepraxis_llm import provider
from eurepraxis_prompts import FORMULATE_PROBLEMS
from eurepraxis_schemas import EpistemicStatus

from .extract import parse_response

log = logging.getLogger("eurepraxis.research")


@dataclass(frozen=True, slots=True)
class ProblemContext:
    """A finding and the gaps already grounded in its papers."""

    finding: dict
    gaps: list[dict]

    @property
    def has_gaps(self) -> bool:
        """Whether there is anything a problem could follow from."""
        return bool(self.gaps)


@dataclass(frozen=True, slots=True)
class Problem:
    statement: str
    would_address: str | None
    gap_ids: list[str]
    formulated_by: str
    status: str = EpistemicStatus.INFERENCE.value


def build_prompt(context: ProblemContext) -> str:
    finding = context.finding
    scope = f" (holds for: {finding['scope']})" if finding.get("scope") else ""
    lines = []
    for index, gap in enumerate(context.gaps, start=1):
        line = f"[{index}] {gap['statement']}"
        if gap.get("would_close_it"):
            line += f" (would close it: {gap['would_close_it']})"
        lines.append(line)

    return FORMULATE_PROBLEMS.render(
        finding=f"{finding['statement']}{scope}",
        gaps="\n".join(lines) or "(none)",
    )


def verify(raw: dict[str, Any], context: ProblemContext, formulated_by: str) -> Problem | None:
    """Accept a problem only if it cites a gap that was actually supplied."""
    statement = str(raw.get("problem") or "").strip()
    if not statement:
        return None

    cited = raw.get("follows_from")
    if not isinstance(cited, list) or not cited:
        log.debug("problem cites no gap: %.60s", statement)
        return None

    gap_ids: list[str] = []
    for number in cited:
        if isinstance(number, int) and 1 <= number <= len(context.gaps):
            gap_ids.append(context.gaps[number - 1]["_id"])

    if not gap_ids:
        log.debug("problem cites gaps that were not supplied: %.60s", statement)
        return None

    would_address = raw.get("would_address")
    return Problem(
        statement=statement,
        would_address=str(would_address).strip() if would_address else None,
        gap_ids=gap_ids,
        formulated_by=formulated_by,
    )


async def formulate(context: ProblemContext, llm=None) -> list[Problem]:
    """Formulate the problems a finding's gaps imply."""
    if not context.has_gaps:
        return []

    llm = llm or provider(tier=FORMULATE_PROBLEMS.tier)
    completion = await llm.complete(
        build_prompt(context),
        tier=FORMULATE_PROBLEMS.tier,
        max_tokens=4096,
    )

    formulated_by = f"{FORMULATE_PROBLEMS.ref} via {completion.ref}"
    problems = [
        verify(raw, context, formulated_by)
        for raw in parse_response(completion.text, key="problems")
    ]
    return [problem for problem in problems if problem is not None]
