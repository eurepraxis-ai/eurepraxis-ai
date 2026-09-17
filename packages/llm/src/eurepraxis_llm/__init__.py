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

            return AnthropicProvider(config)
        case "openai":
            from .providers.openai_provider import OpenAIProvider

            return OpenAIProvider(config)
        case "deepseek":
            from .providers.openai_provider import DeepSeekProvider

            return DeepSeekProvider(config)
        case "gemini":
            from .providers.gemini_provider import GeminiProvider

            return GeminiProvider(config)
        case "nova":
            from .providers.openai_provider import NovaProvider

            return NovaProvider(config)
        case "bedrock":
            from .providers.bedrock_provider import BedrockProvider

            return BedrockProvider(config)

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
