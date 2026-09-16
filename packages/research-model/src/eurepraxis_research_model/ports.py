"""Ports.

The domain depends on these protocols; adapters implement them. This boundary
matters more to Eurepraxis than DDD itself, because the system has an unusually
large external-dependency surface (PubMed, NCBI, PMC, ScienceDirect, Crossref,
OpenAlex, arXiv, Semantic Scholar, news, web, MongoDB, S3, Redis, Telegram, and
several LLM providers) and all of them change without warning.

The domain must not know that PubMed exists.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol, runtime_checkable
from uuid import UUID

from eurepraxis_schemas import (
    Citation,
    Document,
    Paper,
    Passage,
    ResearchEvent,
    SearchQuery,
)


@runtime_checkable
class LiteratureProvider(Protocol):
    """Implemented by PubMedAdapter, OpenAlexAdapter, ElsevierAdapter, ..."""

    name: str

    async def search(self, query: SearchQuery) -> list[Paper]: ...

    async def resolve(self, reference: str) -> Paper | None:
        """Resolve a free-form reference (DOI, PMID, title, URL) to a paper."""
        ...

    async def citations(self, paper_id: UUID) -> list[Citation]: ...


@runtime_checkable
class DocumentStore(Protocol):
    """Implemented by MongoRepository."""

    async def upsert_paper(self, paper: Paper) -> UUID: ...
    async def upsert_document(self, document: Document) -> UUID: ...
    async def passages(self, document_id: UUID) -> list[Passage]: ...


@runtime_checkable
class ObjectStorage(Protocol):
    """Implemented by S3Storage / MinioStorage."""

    async def put(self, key: str, data: bytes) -> None: ...
    async def get(self, key: str) -> bytes: ...


@runtime_checkable
class DocumentParser(Protocol):
    """GROBID-backed: PDF -> TEI/XML -> structured paper -> passages."""

    async def parse(self, document: Document, data: bytes) -> list[Passage]: ...


@runtime_checkable
class EmbeddingProvider(Protocol):
    """BGE / E5 / provider embeddings behind one interface."""

    dimensions: int

    async def embed(self, texts: list[str]) -> list[list[float]]: ...


@runtime_checkable
class SearchProvider(Protocol):
    """Lexical (OpenSearch) or vector (Qdrant) retrieval."""

    async def index(self, passages: list[Passage]) -> None: ...
    async def query(self, text: str, limit: int) -> list[Passage]: ...


@dataclass(frozen=True, slots=True)
class Completion:
    """What a model returned, and what it cost.

    The provider and model are not diagnostics: they are recorded in
    `Provenance.extracted_by`, so a reader can tell which model produced a
    statement and re-examine it when that model is superseded.
    """

    text: str
    provider: str
    model: str
    input_tokens: int | None = None
    output_tokens: int | None = None
    #: Thinking/reasoning tokens, where the model reports them. They are billed
    #: and they count against the output budget, so omitting them understates
    #: both cost and the risk of truncation.
    reasoning_tokens: int | None = None

    @property
    def ref(self) -> str:
        """The form recorded in provenance, e.g. `anthropic/claude-sonnet-5`."""
        return f"{self.provider}/{self.model}"


@runtime_checkable
class LLMProvider(Protocol):
    """One interface over every model vendor, so no vendor shapes the system.

    Route by task: cheap models for classification, metadata extraction and
    deduplication; strong models for synthesis, contradiction analysis and
    hypothesis generation; specialized models for biological analysis.
    """

    name: str

    async def complete(
        self,
        prompt: str,
        *,
        tier: str = "strong",
        system: str | None = None,
        max_tokens: int = 4096,
    ) -> Completion: ...


@runtime_checkable
class EventBus(Protocol):
    """Domain events fan out to workers rather than calling them directly."""

    async def publish(self, event: ResearchEvent) -> None: ...
