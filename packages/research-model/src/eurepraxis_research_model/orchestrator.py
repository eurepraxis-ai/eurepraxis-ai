"""The research orchestrator contract.

Deliberately *not* a swarm of agents. One orchestrator over mostly
deterministic pipelines; autonomous decision-making is used only where it
genuinely adds value. See docs/ARCHITECTURE.md section 8.

The long-running stages below are what make a durable workflow engine
(Temporal) valuable: an investigation may take minutes, hours, days or weeks,
and a FastAPI request cannot sit open for three hours.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from .ports import (
    DocumentParser,
    DocumentStore,
    EmbeddingProvider,
    EventBus,
    LiteratureProvider,
    LLMProvider,
    ObjectStorage,
    SearchProvider,
)


class Stage(StrEnum):
    """Stages of an investigation, in order."""

    RESOLVE_PAPER = "resolve_paper"
    RETRIEVE_FULL_TEXT = "retrieve_full_text"
    SEARCH_LITERATURE = "search_literature"
    DEDUPLICATE = "deduplicate"
    PARSE_DOCUMENTS = "parse_documents"
    ANALYZE_EVIDENCE = "analyze_evidence"
    FIND_CONTRADICTIONS = "find_contradictions"
    IDENTIFY_GAPS = "identify_gaps"
    GENERATE_PROBLEMS = "generate_problems"
    ANALYZE_EXISTING_SOLUTIONS = "analyze_existing_solutions"
    GENERATE_HYPOTHESES = "generate_hypotheses"
    DESIGN_EXPERIMENTS = "design_experiments"
    VALIDATE = "validate"
    GENERATE_REPORT = "generate_report"


@dataclass(slots=True)
class Dependencies:
    """Everything the orchestrator needs, injected as ports.

    Nothing here names a concrete provider. Swapping PubMed for OpenAlex, or
    OpenAI for Anthropic, is an adapter change and nothing more.
    """

    literature: list[LiteratureProvider]
    documents: DocumentStore
    storage: ObjectStorage
    parser: DocumentParser
    embeddings: EmbeddingProvider
    search: SearchProvider
    llm: LLMProvider
    events: EventBus
