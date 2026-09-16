"""The normalized schema every connector must produce.

Telegram, PubMed, PMC, NCBI, ScienceDirect, Crossref, OpenAlex, arXiv, Semantic
Scholar, news and web connectors all normalize into these types, so no provider
gets to shape the core. See docs/ARCHITECTURE.md section 3.2.
"""

from __future__ import annotations

import hashlib
from datetime import datetime
from enum import StrEnum
from uuid import UUID, uuid4

from pydantic import BaseModel, Field


class SourceKind(StrEnum):
    PUBMED = "pubmed"
    PMC = "pmc"
    NCBI = "ncbi"
    SCIENCEDIRECT = "sciencedirect"
    CROSSREF = "crossref"
    OPENALEX = "openalex"
    ARXIV = "arxiv"
    SEMANTIC_SCHOLAR = "semantic_scholar"
    DATACITE = "datacite"
    TELEGRAM = "telegram"
    NEWS = "news"
    WEB = "web"


class Source(BaseModel):
    id: UUID = Field(default_factory=uuid4)
    kind: SourceKind
    external_id: str
    retrieved_at: datetime


class Author(BaseModel):
    id: UUID = Field(default_factory=uuid4)
    full_name: str
    affiliations: list[str] = Field(default_factory=list)
    orcid: str | None = None


class Publication(BaseModel):
    id: UUID = Field(default_factory=uuid4)
    venue: str
    year: int | None = None
    issn: str | None = None


class Paper(BaseModel):
    id: UUID = Field(default_factory=uuid4)
    title: str
    abstract: str | None = None
    doi: str | None = None
    authors: list[Author] = Field(default_factory=list)
    publication: Publication | None = None
    sources: list[Source] = Field(default_factory=list)


class Document(BaseModel):
    """A retrieved artifact backing a paper, typically a PDF in object storage."""

    id: UUID = Field(default_factory=uuid4)
    paper_id: UUID
    location: str
    content_hash: str = Field(description="sha256 of the raw bytes, for cross-provider dedup")
    media_type: str = "application/pdf"

    @staticmethod
    def hash_bytes(data: bytes) -> str:
        return hashlib.sha256(data).hexdigest()


class Citation(BaseModel):
    """A directed edge in the citation graph."""

    id: UUID = Field(default_factory=uuid4)
    citing: UUID
    cited: UUID


class Passage(BaseModel):
    """An addressable span of a parsed document: the anchor of the evidence chain."""

    id: UUID = Field(default_factory=uuid4)
    document_id: UUID
    ordinal: int = Field(ge=0)
    text: str
    section: str | None = None
    page: int | None = Field(default=None, ge=1)


class SearchQuery(BaseModel):
    text: str
    limit: int = Field(default=25, ge=1, le=500)
    year_from: int | None = None
    year_to: int | None = None
