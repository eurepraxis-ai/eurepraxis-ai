"""Provenance and epistemic status.

Every important statement Eurepraxis produces must be traceable to a location in
a source document, and must declare how strongly it is grounded. See
docs/DOMAIN-MODEL.md sections 5 and 6.
"""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field


class EpistemicStatus(StrEnum):
    """How grounded a statement is.

    The system must never blur what is known into what is proposed. A reader
    should see at a glance which claims rest on evidence and which are
    speculation.
    """

    EVIDENCE = "EVIDENCE"
    """Directly extracted from a source passage."""

    ESTABLISHED_FINDING = "ESTABLISHED_FINDING"
    """Corroborated across sources."""

    INFERENCE = "INFERENCE"
    """Derived by the system from evidence."""

    HYPOTHESIS = "HYPOTHESIS"
    """Proposed, testable, unverified."""

    PROPOSAL = "PROPOSAL"
    """Suggested research direction."""

    @property
    def label(self) -> str:
        """The bracketed form used in rendered reports."""
        return f"[{self.value.replace('_', ' ')}]"

    @property
    def is_grounded(self) -> bool:
        """True when the statement rests on retrieved evidence rather than
        system-generated speculation."""
        return self in (EpistemicStatus.EVIDENCE, EpistemicStatus.ESTABLISHED_FINDING)


class EvidenceType(StrEnum):
    EXPERIMENTAL = "experimental"
    OBSERVATIONAL = "observational"
    COMPUTATIONAL = "computational"
    REVIEW = "review"
    THEORETICAL = "theoretical"


class Location(BaseModel):
    """Where in a document a statement was found.

    Section- and page-level granularity is precisely what parsing PDFs through
    GROBID (rather than handing them to an LLM) exists to make possible.
    """

    model_config = ConfigDict(frozen=True)

    section: str | None = None
    page: int | None = Field(default=None, ge=1)
    passage_ordinal: int | None = Field(default=None, ge=0)


class Provenance(BaseModel):
    """The audit record attached to a generated statement."""

    model_config = ConfigDict(frozen=True)

    source: str = Field(description="Provider-native identifier, e.g. 'PMID:12345678'")
    location: Location = Field(default_factory=Location)
    evidence_type: EvidenceType | None = None
    confidence: float = Field(ge=0.0, le=1.0)
    extracted_by: str | None = Field(
        default=None, description="Model or pipeline that produced this statement"
    )
