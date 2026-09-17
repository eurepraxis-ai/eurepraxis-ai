"""Findings: what several independent papers jointly establish.

A claim is what one paper says. A finding is what the literature holds, and the
difference is corroboration — which is why this reads the `supports` relations
rather than the claims directly.

Independence is the load-bearing word. Three papers sharing an author are not
three witnesses, and a count that ignores that overstates how well established
something is. Author overlap is computed and recorded rather than assumed away.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any

from eurepraxis_llm import provider
from eurepraxis_prompts import SYNTHESISE_FINDING
from eurepraxis_schemas import EpistemicStatus

from .extract import parse_object

log = logging.getLogger("eurepraxis.research")

#: A finding needs corroboration from more than one paper. One paper repeating
#: itself is a claim, however many times it says it.
MIN_PAPERS = 2


class Components:
    """Union-find over claims linked by agreement.

    Corroboration is transitive in practice: if A agrees with B and B with C,
    the three describe one finding even when A and C were never compared,
    because retrieval only ever proposed some of the pairs.
    """

    def __init__(self) -> None:
        self._parent: dict[str, str] = {}

    def find(self, item: str) -> str:
        self._parent.setdefault(item, item)
        while self._parent[item] != item:
            self._parent[item] = self._parent[self._parent[item]]
            item = self._parent[item]
        return item

    def union(self, a: str, b: str) -> None:
        root_a, root_b = self.find(a), self.find(b)
        if root_a != root_b:
            self._parent[root_b] = root_a

    def groups(self) -> dict[str, list[str]]:
        grouped: dict[str, list[str]] = {}
        for item in self._parent:
            grouped.setdefault(self.find(item), []).append(item)
        return grouped


@dataclass(slots=True)
class Cluster:
    """Claims from different papers that agree with one another."""

    claims: list[dict]
    relation_ids: list[str] = field(default_factory=list)

    @property
    def paper_ids(self) -> set[str]:
        return {c["paper_id"] for c in self.claims}

    @property
    def key(self) -> str:
        """Stable across runs, so re-running updates rather than duplicates."""
        return "finding:" + ":".join(sorted(c["_id"] for c in self.claims))


@dataclass(frozen=True, slots=True)
class Independence:
    """How independent the corroborating papers actually are."""

    papers: int
    shared_authors: list[str]

    @property
    def independent(self) -> bool:
        return not self.shared_authors

    def describe(self) -> str:
        if self.independent:
            return f"{self.papers} papers, no shared authors"
        # Say how many authors recur rather than implying the whole set is
        # compromised: five recurring names across fifteen papers still leaves
        # substantial independence, and three across three does not.
        return (
            f"{self.papers} papers, {len(self.shared_authors)} author(s) appearing in more than one"
        )


def assess_independence(papers: list[dict]) -> Independence:
    """Find authors common to more than one of the corroborating papers.

    Papers sharing an author are not independent witnesses, and treating them
    as such is how a system overstates what the literature establishes.
    """
    seen: dict[str, int] = {}
    for paper in papers:
        for author in {a for a in paper.get("authors", []) if a}:
            seen[author] = seen.get(author, 0) + 1

    return Independence(
        papers=len(papers),
        shared_authors=[author for author, count in seen.items() if count > 1],
    )


def cluster(relations: list[dict], claims_by_id: dict[str, dict]) -> list[Cluster]:
    """Group claims into corroborated sets from `supports` relations."""
    components = Components()
    for relation in relations:
        components.union(relation["claim_a"], relation["claim_b"])

    clusters: list[Cluster] = []
    for members in components.groups().values():
        found = [claims_by_id[m] for m in members if m in claims_by_id]
        if len({c["paper_id"] for c in found}) < MIN_PAPERS:
            continue

        member_set = set(members)
        clusters.append(
            Cluster(
                claims=found,
                relation_ids=[
                    r["_id"]
                    for r in relations
                    if r["claim_a"] in member_set and r["claim_b"] in member_set
                ],
            )
        )

    return clusters


def build_prompt(group: Cluster) -> str:
    statements = "\n".join(f"- {c['statement']}" for c in group.claims)
    return SYNTHESISE_FINDING.render(statements=statements)


def verify(raw: dict[str, Any]) -> dict[str, Any] | None:
    """Accept a synthesis only if it actually states a finding.

    A null answer is expected, not a failure: claims agreeing about how studies
    were run cluster just as readily as claims about the subject, and "several
    papers used a retrospective design" is not a finding about a disease.
    """
    statement = str(raw.get("finding") or "").strip()
    if not statement or statement.lower() in ("null", "none"):
        return None

    agreement = str(raw.get("agreement") or "").strip().lower()
    if agreement not in ("full", "partial"):
        # Unstated agreement is treated as partial, the weaker reading.
        agreement = "partial"

    return {
        "statement": statement,
        "scope": (str(raw.get("scope")).strip() if raw.get("scope") else None),
        "agreement": agreement,
        "dissent": (str(raw.get("dissent")).strip() if raw.get("dissent") else None),
    }


async def synthesise(group: Cluster, llm=None) -> dict[str, Any] | None:
    """Turn a corroborated cluster into a single finding."""
    llm = llm or provider(tier=SYNTHESISE_FINDING.tier)

    completion = await llm.complete(
        build_prompt(group),
        tier=SYNTHESISE_FINDING.tier,
        max_tokens=4096,
    )

    raw = parse_object(completion.text)
    if raw is None:
        return None

    result = verify(raw)
    if result is None:
        return None

    result["synthesised_by"] = f"{SYNTHESISE_FINDING.ref} via {completion.ref}"
    result["status"] = EpistemicStatus.ESTABLISHED_FINDING.value
    return result
