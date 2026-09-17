"""Embeddings, selected from the environment like everything else.

Retrieval is what makes anything above a single claim tractable. Comparing 959
claims pairwise is nearly half a million comparisons; embedding them first
reduces that to a few thousand candidates worth a model's attention.

Configured separately from completions, because the right vendor for embedding
is not always the right vendor for reasoning::

    DEFAULT_EMBEDDING_PROVIDER=gemini
    DEFAULT_GEMINI_EMBEDDING_MODEL=gemini-embedding-001
    EMBEDDING_DIMENSIONS=768
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field

from .base import LLMError, with_retries
from .config import API_KEY_VARS, ConfigError, normalise, provider_name

#: Vendors that serve embeddings. Not every completion vendor does.
EMBEDDING_PROVIDERS = ("gemini", "openai")

#: Default model per vendor.
DEFAULT_EMBEDDING_MODELS = {
    "gemini": "gemini-embedding-001",
    "openai": "text-embedding-3-small",
}

#: 768 is ample for claim similarity and a quarter the storage of 3072. The
#: number is fixed per collection, so changing it means re-embedding.
DEFAULT_DIMENSIONS = 768


class EmbeddingError(LLMError):
    pass


@dataclass(frozen=True, slots=True)
class EmbeddingConfig:
    provider: str
    model: str
    # Excluded from repr: a config object reaches logs, tracebacks and casual
    # prints, and a credential that can be printed by accident eventually is.
    api_key: str | None = field(repr=False)
    dimensions: int = DEFAULT_DIMENSIONS


def embedding_provider_name() -> str:
    """Which vendor serves embeddings, falling back to the completion vendor."""
    explicit = os.getenv("DEFAULT_EMBEDDING_PROVIDER")
    name = normalise(explicit) if explicit else provider_name("cheap")

    if name not in EMBEDDING_PROVIDERS:
        raise ConfigError(
            f"{name} does not serve embeddings; set DEFAULT_EMBEDDING_PROVIDER to "
            f"one of {', '.join(EMBEDDING_PROVIDERS)}"
        )
    return name


def embedding_config() -> EmbeddingConfig:
    name = embedding_provider_name()
    model = os.getenv(f"DEFAULT_{name.upper()}_EMBEDDING_MODEL") or DEFAULT_EMBEDDING_MODELS[name]
    dimensions = int(os.getenv("EMBEDDING_DIMENSIONS") or DEFAULT_DIMENSIONS)

    return EmbeddingConfig(
        provider=name,
        model=model,
        api_key=os.getenv(API_KEY_VARS[name]) or None,
        dimensions=dimensions,
    )


class GeminiEmbeddings:
    name = "gemini"

    def __init__(self, config: EmbeddingConfig) -> None:
        from google import genai

        self.config = config
        self.dimensions = config.dimensions
        self.client = genai.Client(api_key=config.api_key)

    async def embed(self, texts: list[str], task: str = "SEMANTIC_SIMILARITY") -> list[list[float]]:
        from google.genai import types

        if not texts:
            return []

        response = await with_retries(
            lambda: self.client.aio.models.embed_content(
                model=self.config.model,
                contents=texts,
                config=types.EmbedContentConfig(
                    task_type=task,
                    output_dimensionality=self.dimensions,
                ),
            )
        )

        vectors = [list(e.values or []) for e in (response.embeddings or [])]
        if len(vectors) != len(texts):
            # A silent length mismatch would misalign every vector with its
            # claim, which is worse than failing.
            raise EmbeddingError(f"asked for {len(texts)} embeddings, received {len(vectors)}")
        return vectors


class OpenAIEmbeddings:
    name = "openai"

    def __init__(self, config: EmbeddingConfig) -> None:
        from openai import AsyncOpenAI

        self.config = config
        self.dimensions = config.dimensions
        self.client = AsyncOpenAI(api_key=config.api_key)

    async def embed(self, texts: list[str], task: str = "SEMANTIC_SIMILARITY") -> list[list[float]]:
        if not texts:
            return []

        response = await with_retries(
            lambda: self.client.embeddings.create(
                model=self.config.model,
                input=texts,
                dimensions=self.dimensions,
            )
        )

        # The API does not guarantee response order, so vectors are placed by
        # the index each carries rather than by arrival.
        vectors: list[list[float]] = [[] for _ in texts]
        for item in response.data:
            vectors[item.index] = list(item.embedding)

        if any(not v for v in vectors):
            raise EmbeddingError("embedding response was incomplete")
        return vectors


def embeddings():
    """Build the configured embedding provider."""
    config = embedding_config()

    if config.api_key is None:
        raise ConfigError(
            f"{config.provider} is selected for embeddings but "
            f"{API_KEY_VARS[config.provider]} is not set"
        )

    match config.provider:
        case "gemini":
            return GeminiEmbeddings(config)
        case "openai":
            return OpenAIEmbeddings(config)

    raise ConfigError(f"no embedding adapter for {config.provider!r}")
