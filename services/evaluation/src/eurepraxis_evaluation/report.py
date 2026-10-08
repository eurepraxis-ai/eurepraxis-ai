"""Turn judgements into a rate, with the uncertainty that rate actually has.

A proportion from a sample of fifty is not a number, it is a range. Reporting
"82% faithful" without saying it could be 69% understates the uncertainty in
exactly the direction that flatters the system, which is the direction a claim
about your own work must never be wrong in.

Rates are broken down by what produced each item, so a prompt change can be
measured rather than assumed to have helped.
"""

from __future__ import annotations

import math
from collections import Counter, defaultdict
from dataclasses import dataclass

from .review import Judgement
from .rubric import RUBRICS

#: 1.96 standard deviations: the conventional 95% interval.
Z = 1.959964


@dataclass(frozen=True, slots=True)
class Rate:
    good: int
    judged: int
    low: float
    high: float

    @property
    def point(self) -> float:
        return self.good / self.judged if self.judged else 0.0

    def describe(self) -> str:
        if not self.judged:
            return "no judgements"
        return (
            f"{self.point:.0%} ({self.good}/{self.judged}), 95% CI {self.low:.0%}–{self.high:.0%}"
        )


def wilson(good: int, judged: int) -> Rate:
    """The Wilson score interval.

    Used rather than the textbook normal approximation because that one is
    badly wrong for small samples and for proportions near 0 or 1 — exactly the
    cases this harness will produce, since a sample of fifty is the point.
    """
    if judged == 0:
        return Rate(0, 0, 0.0, 0.0)

    p = good / judged
    denominator = 1 + Z**2 / judged
    centre = (p + Z**2 / (2 * judged)) / denominator
    spread = Z * math.sqrt(p * (1 - p) / judged + Z**2 / (4 * judged**2)) / denominator

    return Rate(good, judged, max(0.0, centre - spread), min(1.0, centre + spread))


def rate_of(judgements: list[Judgement]) -> Rate:
    """The proportion that did their job, excluding those a reviewer could not
    call.

    `unclear` is excluded from both numerator and denominator rather than
    counted as a failure: it measures the reviewer's information, not the
    system's output. The count is reported separately so a sample that was
    mostly unclear cannot look like a confident result.
    """
    good = judged = 0

    for judgement in judgements:
        rubric = RUBRICS.get(judgement.kind)
        if rubric is None:
            continue
        verdict = rubric.is_good(judgement.verdict)
        if verdict is None:
            continue
        judged += 1
        good += int(verdict)

    return wilson(good, judged)


def render(sample: str, judgements: list[Judgement], unjudged: list[str]) -> str:
    """Report what the sample measured."""
    lines: list[str] = []
    add = lines.append

    add(f"# Evaluation: {sample}")
    add("")

    if not judgements:
        add("No judgements recorded.")
        return "\n".join(lines)

    kind = judgements[0].kind
    rubric = RUBRICS.get(kind)
    rate = rate_of(judgements)

    add(f"**{rubric.question if rubric else kind}**")
    add("")
    add(f"- Rate: **{rate.describe()}**")

    unclear = sum(1 for j in judgements if j.verdict == "unclear")
    invalid = [j for j in judgements if j.verdict.startswith("invalid:")]
    if unclear:
        add(f"- Excluded as unclear: {unclear}")
    if unjudged:
        add(f"- Left unjudged: {len(unjudged)}")
    if invalid:
        add(f"- Unrecognised verdicts: {len(invalid)} (not counted)")

    add("")
    add("## Verdicts")
    add("")
    for verdict, count in Counter(j.verdict for j in judgements).most_common():
        add(f"- {verdict}: {count}")

    by_producer: dict[str, list[Judgement]] = defaultdict(list)
    for judgement in judgements:
        by_producer[judgement.produced_by or "unrecorded"].append(judgement)

    if len(by_producer) > 1:
        add("")
        add("## By what produced it")
        add("")
        for producer, group in sorted(by_producer.items()):
            add(f"- `{producer}`: {rate_of(group).describe()}")

    notes = [j for j in judgements if j.notes]
    if notes:
        add("")
        add("## Reviewer notes")
        add("")
        for judgement in notes[:20]:
            add(f"- `{judgement.item_id[:8]}` ({judgement.verdict}) {judgement.notes}")

    add("")
    add(
        "*A proportion from a sample this size is a range, not a number. The "
        "interval is what the sample supports; the point estimate alone is not.*"
    )

    return "\n".join(lines)
