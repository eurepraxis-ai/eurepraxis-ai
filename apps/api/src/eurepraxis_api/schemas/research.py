"""Research request and response models."""

from __future__ import annotations

from pydantic import BaseModel, Field


class StartResearch(BaseModel):
    """A Europe PMC query, or any question the CLI search accepts."""

    seed: str
    limit: int = Field(default=15, ge=1, le=100)


class ResearchHandle(BaseModel):
    research_id: str
    status: str
    stages: list[dict] = Field(default_factory=list)


class ResearchAccepted(ResearchHandle):
    tokens_charged: int
