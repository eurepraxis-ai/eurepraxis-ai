"""Research request and response models."""

from __future__ import annotations

from typing import Literal, Self

from pydantic import BaseModel, Field, field_validator, model_validator


class StartResearch(BaseModel):
    """A Europe PMC query, or any question the CLI search accepts."""

    seed: str = Field(min_length=1, max_length=2000)
    #: Omitted means the caller's personal workspace, so a client that predates
    #: workspaces behaves exactly as it did.
    workspace_id: str | None = None
    limit: int = Field(default=15, ge=1, le=100)

    @field_validator("seed", mode="before")
    @classmethod
    def _question(cls, value: object) -> object:
        if not isinstance(value, str):
            return value
        trimmed = value.strip()
        if not trimmed:
            raise ValueError("Enter a question.")
        return trimmed


class ResearchHandle(BaseModel):
    research_id: str
    status: str
    stages: list[dict] = Field(default_factory=list)


class ResearchAccepted(ResearchHandle):
    tokens_charged: int


class EstimateOut(BaseModel):
    """A planning range, revised once stages have had time to finish."""

    low_minutes: int
    high_minutes: int
    label: str
    stages_done: int
    stages_total: int


class StageOut(BaseModel):
    name: str
    label: str
    work: str
    status: str
    detail: str | None = None


class EventOut(BaseModel):
    event: str
    stage: str | None = None
    status: str | None = None
    detail: str | None = None
    timestamp: str | None = None
    sentence: str


class InvestigationSummary(BaseModel):
    research_id: str
    seed: str
    status: str
    limit: int
    created_at: str | None = None
    estimate: EstimateOut


class InvestigationList(BaseModel):
    investigations: list[InvestigationSummary]


class InvestigationLive(InvestigationSummary):
    """One investigation as the workspace reads it while the pipeline runs."""

    tokens_charged: int
    papers: int
    stages: list[StageOut]
    events: list[EventOut]
    report_ready: bool
    snapshot: bool = False
    resumable: bool = False
    elapsed_minutes: int | None = None


class BriefMessage(BaseModel):
    """One turn in the conversation that settles a question before search."""

    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=2000)

    @field_validator("content", mode="before")
    @classmethod
    def _text(cls, value: object) -> object:
        if not isinstance(value, str):
            return value
        trimmed = value.strip()
        if not trimmed:
            raise ValueError("Enter a message.")
        return trimmed


class BriefIn(BaseModel):
    """The draft so far. The first message is the researcher's question."""

    messages: list[BriefMessage] = Field(min_length=1, max_length=16)
    limit: int = Field(default=15, ge=1, le=100)

    @model_validator(mode="after")
    def _opens_with_the_question(self) -> Self:
        if self.messages[0].role != "user":
            raise ValueError("The first message is the question.")
        return self


class BriefOut(BaseModel):
    """A reply, and the query to search once the researcher confirms it."""

    reply: str
    ready: bool
    seed: str | None = None
    limit: int
    notes: list[str] = Field(default_factory=list)
    title: str | None = None
    suggestions: list[str] = Field(default_factory=list)
    source: Literal["model", "script"]


class SuggestOut(BaseModel):
    """Research questions for an empty briefing. They do not start a search."""

    suggestions: list[str]
    source: Literal["model", "script"]


class ChatTurnIn(BaseModel):
    """The next thing the researcher says. The stored thread is kept on the server."""

    content: str = Field(min_length=1, max_length=2000)
    limit: int = Field(default=15, ge=1, le=100)

    @field_validator("content", mode="before")
    @classmethod
    def _text(cls, value: object) -> object:
        if not isinstance(value, str):
            return value
        trimmed = value.strip()
        if not trimmed:
            raise ValueError("Enter a message.")
        return trimmed


class ChatSummary(BaseModel):
    """One saved briefing, named once the question is clear."""

    chat_id: str
    title: str | None = None
    preview: str
    updated_at: str
    research_id: str | None = None


class ChatList(BaseModel):
    chats: list[ChatSummary]


class ChatOut(BaseModel):
    """A briefing the researcher can leave and open again."""

    chat_id: str
    title: str | None = None
    messages: list[BriefMessage]
    limit: int
    ready: bool
    seed: str | None = None
    notes: list[str] = Field(default_factory=list)
    suggestions: list[str] = Field(default_factory=list)
    source: Literal["model", "script"]
    research_id: str | None = None
    updated_at: str


class ChatResearchIn(BaseModel):
    """The investigation that was started from this briefing."""

    research_id: str = Field(min_length=1, max_length=80)


class AskIn(BaseModel):
    """A question about one stage of an investigation that is already running."""

    stage: str = Field(min_length=1, max_length=40)
    messages: list[BriefMessage] = Field(min_length=1, max_length=16)

    @model_validator(mode="after")
    def _opens_with_the_question(self) -> Self:
        if self.messages[0].role != "user":
            raise ValueError("The first message is the question.")
        return self


class AskOut(BaseModel):
    """An answer about a stage. It does not start or change the investigation."""

    reply: str
    source: Literal["model", "script"]
