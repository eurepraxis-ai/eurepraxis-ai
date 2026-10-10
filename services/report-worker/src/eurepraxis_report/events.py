"""Domain events as documents in the `events` collection.

The CLI writes the same shape from `record_stage`. This module is the writer
for a Python caller.

The collection is the record; NATS is the notification. `emit` writes the
document and then announces it, in that order, because a subscriber told about
an event it cannot then read in MongoDB is worse than a subscriber told late.
"""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime
from typing import Any

from eurepraxis_bus import enabled, publish
from eurepraxis_bus import subject as bus_subject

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


def subject(stage: str, research_id: str | None = None) -> str:
    """The NATS subject this event is published on."""
    return bus_subject(stage_event(stage), research_id)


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
    """Record the event, announce it, and return it."""
    doc = document(research_id, stage, status, detail)
    db.events.insert_one(dict(doc))
    _announce(doc)
    return doc


async def emit_async(db, research_id: str, stage: str, status: str, detail: str | None = None):
    """`emit` for a caller that already has an event loop."""
    doc = document(research_id, stage, status, detail)
    db.events.insert_one(dict(doc))
    await publish(doc)
    return doc


def _announce(doc: dict[str, Any]) -> None:
    """Publish from synchronous code.

    A caller inside a running loop cannot be blocked on this, so the publish is
    scheduled and the recorded event is returned either way. `emit_async` is
    the version that waits.
    """
    if not enabled():
        # No bus configured, which is the ordinary single-machine case. Worth
        # checking first: otherwise every event spins up an event loop to
        # discover there is nowhere to publish to.
        return
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        asyncio.run(publish(doc))
        return
    loop.create_task(publish(doc))
