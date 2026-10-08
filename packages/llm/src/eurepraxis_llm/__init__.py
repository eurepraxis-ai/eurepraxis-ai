"""One interface over every model vendor, selected from the environment.

Nothing above this package names a vendor. Switching the whole system is one
line in `.env`::

    DEFAULT_LLM_PROVIDER=gemini

Usage::

    from eurepraxis_llm import provider

    llm = provider(tier="cheap")
    result = await llm.complete("...")
    result.ref          # 'gemini/gemini-2.0-flash', recorded in provenance
"""

from __future__ import annotations

import os

from eurepraxis_research_model import Completion, LLMProvider

from .config import (
    API_KEY_VARS,
    DEFAULT_MODELS,
    PROVIDERS,
    ConfigError,
    ProviderConfig,
    config_for,
    configured,
    model_for,
    normalise,
    provider_name,
)
from .embeddings import (
    DEFAULT_DIMENSIONS,
    EMBEDDING_PROVIDERS,
    EmbeddingConfig,
    EmbeddingError,
    embedding_config,
    embedding_provider_name,
    embeddings,
)


class MissingCredentialError(ConfigError):
    """Raised when the selected provider has no credential configured."""


def _ensure_tracing() -> None:
    from eurepraxis_telemetry import configure

    configure(os.getenv("EUREPRAXIS_SERVICE") or "eurepraxis-worker")


class _Traced:
    """Wraps a provider so every model call becomes a span.

    Applied once at the factory rather than inside each adapter: a provider
    added later is traced without anyone remembering to do it, and the adapters
    stay about their vendor.
    """

    def __init__(self, inner) -> None:
        self._inner = inner
        self.name = inner.name
        self.config = getattr(inner, "config", None)

    def __getattr__(self, attribute: str):
        return getattr(self._inner, attribute)

    async def complete(self, prompt: str, **kwargs):
        from eurepraxis_telemetry import record_completion, span

        # Configured here rather than at every entry point: each stage is its
        # own short-lived process, and the one thing they all do is call a
        # model. Configuring is idempotent and a no-op without an endpoint.
        _ensure_tracing()

        model = getattr(self.config, "model", None)
        with span(
            f"model.complete {self.name}",
            **{"gen_ai.system": self.name, "gen_ai.request.model": model},
        ) as current:
            completion = await self._inner.complete(prompt, **kwargs)
            record_completion(current, completion)
            return completion


def provider(tier: str = "strong", name: str | None = None) -> LLMProvider:
    """Build the provider for a tier, or for an explicitly named vendor.

    SDKs are imported only when their provider is actually selected, so a
    missing or slow-to-import vendor library never costs anything to a run that
    does not use it.
    """
    config = config_for(tier, name)

    if config.api_key is None:
        raise MissingCredentialError(
            f"{config.provider} is selected but {API_KEY_VARS[config.provider]} is not set"
        )

    match config.provider:
        case "anthropic":
            from .providers.anthropic_provider import AnthropicProvider

            return _Traced(AnthropicProvider(config))
        case "openai":
            from .providers.openai_provider import OpenAIProvider

            return _Traced(OpenAIProvider(config))
        case "deepseek":
            from .providers.openai_provider import DeepSeekProvider

            return _Traced(DeepSeekProvider(config))
        case "gemini":
            from .providers.gemini_provider import GeminiProvider

            return _Traced(GeminiProvider(config))
        case "nova":
            from .providers.openai_provider import NovaProvider

            return _Traced(NovaProvider(config))
        case "bedrock":
            from .providers.bedrock_provider import BedrockProvider

            return _Traced(BedrockProvider(config))

    raise ConfigError(f"no adapter for provider {config.provider!r}")


def status() -> list[tuple[str, bool, str, str]]:
    """Every provider, whether it is configured, and the models it would use.

    Used by `python -m eurepraxis_llm` to answer "what would run right now?"
    without making a single API call.
    """
    return [
        (name, configured(name), model_for(name, "strong"), model_for(name, "cheap"))
        for name in PROVIDERS
    ]


__all__ = [
    "API_KEY_VARS",
    "DEFAULT_DIMENSIONS",
    "EMBEDDING_PROVIDERS",
    "EmbeddingConfig",
    "EmbeddingError",
    "embedding_config",
    "embedding_provider_name",
    "embeddings",
    "DEFAULT_MODELS",
    "PROVIDERS",
    "Completion",
    "ConfigError",
    "LLMProvider",
    "MissingCredentialError",
    "ProviderConfig",
    "config_for",
    "configured",
    "model_for",
    "normalise",
    "provider",
    "provider_name",
    "status",
]
