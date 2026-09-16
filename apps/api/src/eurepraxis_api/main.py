"""FastAPI HTTP surface.

Investigations are started here but never *run* here — a research investigation
can take hours or weeks, so the API hands off to a durable workflow and returns
a handle. See docs/ROADMAP.md, Phase 3.
"""

from __future__ import annotations

from uuid import UUID, uuid4

from fastapi import FastAPI
from pydantic import BaseModel

app = FastAPI(
    title="Eurepraxis",
    version="0.1.0",
    summary="Research operating system: evidence, gaps, hypotheses, experiments",
)


class StartResearch(BaseModel):
    """A seed reference (DOI, PMID, URL) or a research question."""

    seed: str


class ResearchHandle(BaseModel):
    research_id: UUID
    status: str


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/research", status_code=202)
async def start_research(request: StartResearch) -> ResearchHandle:
    """Accept an investigation and return immediately with a handle.

    202, not 200: the work is durable and asynchronous by design.
    """
    return ResearchHandle(research_id=uuid4(), status="accepted")


@app.get("/research/{research_id}")
async def research_status(research_id: UUID) -> ResearchHandle:
    return ResearchHandle(research_id=research_id, status="pending")
