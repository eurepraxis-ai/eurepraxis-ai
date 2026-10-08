"""Draw a sample worth judging.

Sampling is seeded and recorded, so the same items can be judged again after a
prompt changes. Without that, a measurement says only that two runs differed,
not that one improved.

Samples are stratified across the papers or findings items came from. Two
hundred claims drawn at random from a corpus dominated by one long review would
mostly measure that review.
"""

from __future__ import annotations

import hashlib
import random
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True, slots=True)
class Item:
    """One thing to judge, with everything needed to judge it."""

    kind: str
    id: str
    statement: str
    #: What the reviewer must see to decide: the quote, the supporting claims,
    #: the limitations a gap rests on.
    evidence: tuple[str, ...]
    context: dict[str, Any] = field(default_factory=dict)
    #: Recorded so a measurement can be attributed to what produced it.
    produced_by: str | None = None


def sample_id(kind: str, size: int, seed: int) -> str:
    """A stable name for this sample, so judgements can be filed against it."""
    digest = hashlib.sha256(f"{kind}:{size}:{seed}".encode()).hexdigest()[:8]
    return f"{kind}-{size}-{digest}"


def stratified(items: list[dict], key: str, size: int, seed: int) -> list[dict]:
    """Take a sample spread across `key` rather than concentrated in it."""
    if len(items) <= size:
        return sorted(items, key=lambda i: i["_id"])

    groups: dict[Any, list[dict]] = defaultdict(list)
    for item in items:
        groups[item.get(key)].append(item)

    rng = random.Random(seed)
    for group in groups.values():
        group.sort(key=lambda i: i["_id"])
        rng.shuffle(group)

    # Round-robin across groups, so a large paper cannot crowd out a small one.
    drawn: list[dict] = []
    order = sorted(groups, key=lambda k: str(k))
    while len(drawn) < size and any(groups[k] for k in order):
        for k in order:
            if groups[k] and len(drawn) < size:
                drawn.append(groups[k].pop())

    return drawn


def claims(db, size: int, seed: int) -> list[Item]:
    found = list(db.claims.find({}, {"statement": 1, "quote": 1, "paper_id": 1, "provenance": 1}))
    drawn = stratified(found, "paper_id", size, seed)

    items = []
    for claim in drawn:
        provenance = claim.get("provenance") or {}
        location = provenance.get("location") or {}
        paper = db.papers.find_one({"_id": claim["paper_id"]}, {"title": 1})

        items.append(
            Item(
                kind="claim",
                id=claim["_id"],
                statement=claim["statement"],
                evidence=(f'The passage states, verbatim: "{claim["quote"]}"',),
                context={
                    "paper": (paper or {}).get("title", "unknown"),
                    "section": location.get("section"),
                    "page": location.get("page"),
                },
                produced_by=provenance.get("extracted_by"),
            )
        )

    return items


def findings(db, size: int, seed: int) -> list[Item]:
    found = list(db.findings.find({}))
    drawn = stratified(found, "agreement", size, seed)

    items = []
    for finding in drawn:
        supporting = list(
            db.claims.find({"_id": {"$in": finding.get("derived_from", [])}}, {"statement": 1})
        )
        evidence = tuple(f"- {c['statement']}" for c in supporting[:8])

        items.append(
            Item(
                kind="finding",
                id=finding["_id"],
                statement=finding["statement"],
                evidence=("It rests on these claims:", *evidence),
                context={
                    "papers": finding.get("papers"),
                    "scope": finding.get("scope"),
                    "dissent": finding.get("dissent"),
                    "shared_authors": finding.get("shared_authors") or [],
                },
                produced_by=finding.get("synthesised_by"),
            )
        )

    return items


def gaps(db, size: int, seed: int) -> list[Item]:
    found = list(db.gaps.find({}))
    drawn = stratified(found, "finding_id", size, seed)

    items = []
    for gap in drawn:
        grounds = list(
            db.limitations.find({"_id": {"$in": gap.get("limitation_ids", [])}}, {"statement": 1})
        )
        finding = db.findings.find_one({"_id": gap["finding_id"]}, {"statement": 1})

        items.append(
            Item(
                kind="gap",
                id=gap["_id"],
                statement=gap["statement"],
                evidence=(
                    "The papers state these limitations:",
                    *(f"- {g['statement']}" for g in grounds),
                ),
                context={
                    "against": (finding or {}).get("statement"),
                    "would_close_it": gap.get("would_close_it"),
                },
                produced_by=gap.get("identified_by"),
            )
        )

    return items


def problems(db, size: int, seed: int) -> list[Item]:
    found = list(db.problems.find({}))
    drawn = stratified(found, "gap_id", size, seed)

    items = []
    for problem in drawn:
        gap = db.gaps.find_one({"_id": problem.get("gap_id")}, {"statement": 1})
        items.append(
            Item(
                kind="problem",
                id=problem["_id"],
                statement=problem["statement"],
                evidence=(
                    "The gap it addresses:",
                    (gap or {}).get("statement") or "(the gap is no longer stored)",
                ),
                context={"would_address": problem.get("would_address")},
                produced_by=problem.get("formulated_by"),
            )
        )
    return items


def hypotheses(db, size: int, seed: int) -> list[Item]:
    found = list(db.hypotheses.find({}))
    drawn = stratified(found, "problem_id", size, seed)

    items = []
    for hypothesis in drawn:
        problem = db.problems.find_one({"_id": hypothesis.get("problem_id")}, {"statement": 1})
        items.append(
            Item(
                kind="hypothesis",
                id=hypothesis["_id"],
                statement=hypothesis["statement"],
                evidence=(
                    "The problem it answers:",
                    (problem or {}).get("statement") or "(the problem is no longer stored)",
                    f"Would falsify it: {hypothesis.get('would_falsify') or '(none recorded)'}",
                ),
                context={},
                produced_by=hypothesis.get("hypothesised_by"),
            )
        )
    return items


def experiments(db, size: int, seed: int) -> list[Item]:
    found = list(db.experiments.find({}))
    drawn = stratified(found, "hypothesis_id", size, seed)

    items = []
    for experiment in drawn:
        hypothesis = db.hypotheses.find_one(
            {"_id": experiment.get("hypothesis_id")}, {"statement": 1}
        )
        items.append(
            Item(
                kind="experiment",
                id=experiment["_id"],
                statement=experiment.get("design") or "",
                evidence=(
                    "The hypothesis it would test:",
                    (hypothesis or {}).get("statement") or "(the hypothesis is no longer stored)",
                ),
                context={"expected_outcome": experiment.get("expected_outcome")},
                produced_by=experiment.get("designed_by"),
            )
        )
    return items


DRAW = {
    "claim": claims,
    "finding": findings,
    "gap": gaps,
    "problem": problems,
    "hypothesis": hypotheses,
    "experiment": experiments,
}
