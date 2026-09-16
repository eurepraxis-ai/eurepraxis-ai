"""Domain events.

A research investigation is a workflow, not a function. Workers subscribe to
these rather than being called directly, which is what keeps the system from
collapsing into one enormous ResearchService.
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
)
