"""The evidence chain.

Eurepraxis is deliberately *not* modelled as ``Paper -> Summary``. The value of
the system lies in the chain between a source passage and a testable hypothesis,
and that chain is structured data, not generated prose::

    Source -> Document -> Passage -> Claim -> Evidence -> Finding
           -> ResearchGap -> Problem -> Hypothesis -> Experiment

Each link records what it was derived from, so a report can answer
"Why did Eurepraxis identify this as a research gap?" by traversal.
See docs/DOMAIN-MODEL.md.
"""

from __future__ import annotations

from enum import StrEnum
from uuid import UUID, uuid4

from pydantic import BaseModel, Field

from .provenance import EpistemicStatus, Provenance


class Stance(StrEnum):
    """How one statement relates to another."""

    SUPPORTS = "supports"
    CONTRADICTS = "contradicts"
    QUALIFIES = "qualifies"
    INCONCLUSIVE = "inconclusive"
    #: Retrieval surfaces similar claims, and similar is not the same as
    #: related. Most candidate pairs are about the same topic and say nothing
    #: about one another, and a judge with no way to say so will invent a
    #: relationship instead.
    UNRELATED = "unrelated"


class _Derived(BaseModel):
    """Base for every node in the chain: it knows what it came from."""

    id: UUID = Field(default_factory=uuid4)
    statement: str
    status: EpistemicStatus
    derived_from: list[UUID] = Field(
        default_factory=list,
        description="Ids of the upstream nodes this was derived from",
    )

    def render(self) -> str:
        """Render with its epistemic label, as a report would show it."""
        return f"{self.status.label} {self.statement}"


class Claim(_Derived):
    """An assertion made by a paper, anchored to the passage that states it."""

    status: EpistemicStatus = EpistemicStatus.EVIDENCE
    passage_id: UUID
    provenance: Provenance


class Evidence(_Derived):
    """Support for or against a claim, with its own provenance."""

    status: EpistemicStatus = EpistemicStatus.EVIDENCE
    claim_id: UUID
    stance: Stance
    provenance: Provenance


class Method(_Derived):
    status: EpistemicStatus = EpistemicStatus.EVIDENCE
    paper_id: UUID


class Finding(_Derived):
    """A conclusion corroborated by one or more pieces of evidence."""

    status: EpistemicStatus = EpistemicStatus.ESTABLISHED_FINDING
    evidence_ids: list[UUID] = Field(min_length=1)


class Limitation(_Derived):
    status: EpistemicStatus = EpistemicStatus.EVIDENCE
    finding_id: UUID | None = None
    paper_id: UUID | None = None


class ResearchGap(_Derived):
    """Something the literature does not yet establish."""

    status: EpistemicStatus = EpistemicStatus.INFERENCE
    limitation_ids: list[UUID] = Field(default_factory=list)


class Problem(_Derived):
    """An unresolved problem implied by a gap."""

    status: EpistemicStatus = EpistemicStatus.INFERENCE
    gap_id: UUID


class ExistingSolution(_Derived):
    status: EpistemicStatus = EpistemicStatus.EVIDENCE
    problem_id: UUID
    unresolved_limitations: list[str] = Field(default_factory=list)


class Hypothesis(_Derived):
    """A proposed, testable, unverified explanation."""

    status: EpistemicStatus = EpistemicStatus.HYPOTHESIS
    problem_id: UUID
    testable: bool = True


class Experiment(_Derived):
    """A design that would test a hypothesis."""

    status: EpistemicStatus = EpistemicStatus.PROPOSAL
    hypothesis_id: UUID
    design: str
    expected_outcome: str | None = None


class ResearchProject(BaseModel):
    """The aggregate root."""

    id: UUID = Field(default_factory=uuid4)
    question: str
    paper_ids: list[UUID] = Field(default_factory=list)
    evidence_ids: list[UUID] = Field(default_factory=list)
    finding_ids: list[UUID] = Field(default_factory=list)
    gap_ids: list[UUID] = Field(default_factory=list)
    problem_ids: list[UUID] = Field(default_factory=list)
    hypothesis_ids: list[UUID] = Field(default_factory=list)
    experiment_ids: list[UUID] = Field(default_factory=list)


ChainNode = (
    Claim
    | Evidence
    | Method
    | Finding
    | Limitation
    | ResearchGap
    | Problem
    | ExistingSolution
    | Hypothesis
    | Experiment
)


def trace(node_id: UUID, nodes: dict[UUID, ChainNode]) -> list[ChainNode]:
    """Walk the evidence chain backwards from ``node_id`` to its sources.

    This is what makes "Why did Eurepraxis propose this?" answerable. Returns
    the reachable ancestry in breadth-first order; cycles are tolerated.
    """
    seen: set[UUID] = set()
    order: list[ChainNode] = []
    queue: list[UUID] = [node_id]

    while queue:
        current = queue.pop(0)
        if current in seen:
            continue
        seen.add(current)
        node = nodes.get(current)
        if node is None:
            continue
        order.append(node)
        queue.extend(node.derived_from)

    return order
