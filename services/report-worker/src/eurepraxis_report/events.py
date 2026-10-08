"""Domain events as documents in the `events` collection.

The CLI writes the same shape from `record_stage`. This module is the writer
for a Python caller. The collection is the bus that runs today. A NATS subject
is only the name a later publisher would use.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

_EVENTS = {
    "ingest": "DocumentRetrieved",
    "parse": "DocumentParsed",
    "extract": "EvidenceExtracted",
    "methods": "MethodsExtracted",
    "relate": "RelatedLiteratureFound",
    "gaps": "ResearchGapIdentified",
    "problems": "ProblemsExtracted",
    "hypotheses": "HypothesesGenerated",
    "experiments": "ExperimentProposed",
    "report": "ReportGenerated",
}


def stage_event(stage: str) -> str:
    """The domain event name for a pipeline stage."""
    return _EVENTS.get(stage, "StageCompleted")


def subject(stage: str) -> str:
    """The NATS subject this event would be published on."""
    return f"eurepraxis.{stage_event(stage)}"


def document(
    research_id: str,
    stage: str,
    status: str,
    detail: str | None = None,
    timestamp: datetime | None = None,
) -> dict[str, Any]:
    """One event, ready to insert."""
    return {
        "event": stage_event(stage),
        "research_id": research_id,
        "stage": stage,
        "status": status,
        "detail": detail,
        "timestamp": timestamp or datetime.now(UTC),
    }


def emit(db, research_id: str, stage: str, status: str, detail: str | None = None) -> dict:
    """Insert the event and return it."""
    doc = document(research_id, stage, status, detail)
    db.events.insert_one(dict(doc))
    return doc
