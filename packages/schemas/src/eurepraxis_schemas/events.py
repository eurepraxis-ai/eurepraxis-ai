"""Domain events.

A research investigation is a workflow, not a function. Workers subscribe to
these rather than being called directly, which is what keeps the system from
collapsing into one enormous ResearchService.

`research_id` is a UUID, and run ids are now UUIDs so that it can be. Runs
recorded before that change carry `run-%Y%m%d-%H%M%S` ids and will not
validate here; they are read through the API's own schemas, which take a
string, because a historical id cannot be made into a UUID after the fact.

`StageCompleted` is the one the pipeline actually publishes today. The others
describe payloads the stages do not yet emit, and are kept because they say
what the chain is meant to carry, not because anything sends them. The test
suite pins the published shape to `StageCompleted` so that claim stays true.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field


class _Event(BaseModel):
    research_id: UUID
    timestamp: datetime = Field(default_factory=lambda: datetime.now(UTC))


class PaperReceived(_Event):
    event: Literal["PaperReceived"] = "PaperReceived"
    reference: str


class PaperResolved(_Event):
    event: Literal["PaperResolved"] = "PaperResolved"
    paper_id: UUID


class DocumentRetrieved(_Event):
    event: Literal["DocumentRetrieved"] = "DocumentRetrieved"
    document_id: UUID


class DocumentParsed(_Event):
    event: Literal["DocumentParsed"] = "DocumentParsed"
    document_id: UUID
    passages: int


class EvidenceExtracted(_Event):
    event: Literal["EvidenceExtracted"] = "EvidenceExtracted"
    evidence_ids: list[UUID]


class RelatedLiteratureFound(_Event):
    event: Literal["RelatedLiteratureFound"] = "RelatedLiteratureFound"
    paper_ids: list[UUID]


class ResearchGapIdentified(_Event):
    event: Literal["ResearchGapIdentified"] = "ResearchGapIdentified"
    gap_id: UUID
    source_ids: list[UUID] = Field(default_factory=list)


class ProblemsExtracted(_Event):
    event: Literal["ProblemsExtracted"] = "ProblemsExtracted"
    problem_ids: list[UUID]


class HypothesesGenerated(_Event):
    event: Literal["HypothesesGenerated"] = "HypothesesGenerated"
    hypothesis_ids: list[UUID]


class ReportGenerated(_Event):
    event: Literal["ReportGenerated"] = "ReportGenerated"
    report_id: UUID


class StageCompleted(_Event):
    """What a pipeline stage publishes as it finishes.

    The envelope the CLI and the report worker both write: the domain event
    name, the stage that produced it, and how it went. `event` is a plain
    string rather than a Literal because the name is derived from the stage,
    and a stage added to the pipeline must not make its own event unparseable.
    """

    event: str
    stage: str
    status: str
    detail: str | None = None


ResearchEvent = (
    PaperReceived
    | PaperResolved
    | DocumentRetrieved
    | DocumentParsed
    | EvidenceExtracted
    | RelatedLiteratureFound
    | ResearchGapIdentified
    | ProblemsExtracted
    | HypothesesGenerated
    | ReportGenerated
    | StageCompleted
)
