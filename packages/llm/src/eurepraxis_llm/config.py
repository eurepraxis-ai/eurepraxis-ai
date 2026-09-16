"""Provider selection, driven entirely by the environment.

Switching the whole system from one vendor to another is a single line in
`.env`::

    DEFAULT_LLM_PROVIDER=gemini

Each provider names its own models, so switching provider does not require
rewriting model ids elsewhere::

    DEFAULT_GEMINI_MODEL=gemini-2.0-flash
    DEFAULT_GEMINI_MODEL_CHEAP=gemini-2.0-flash-lite

Tiers may also be routed to *different* vendors, which is the point of the
routing described in docs/ARCHITECTURE.md: a cheap model for classification and
deduplication, a strong one for synthesis and hypothesis generation::

    LLM_PROVIDER_CHEAP=gemini
    LLM_PROVIDER_STRONG=anthropic
"""

from __future__ import annotations

import os
from dataclasses import dataclass

#: Canonical provider names, as written in `DEFAULT_LLM_PROVIDER`.
PROVIDERS = ("anthropic", "openai", "gemini", "deepseek", "nova")

#: Aliases people reasonably type instead of the canonical name.
ALIASES = {
    "claude": "anthropic",
    "google": "gemini",
    "google-genai": "gemini",
    "gpt": "openai",
    "amazon": "nova",
    "bedrock": "nova",
    "amazon-nova": "nova",
}

DEFAULT_PROVIDER = "anthropic"

#: Fallback models per provider, as (strong, cheap).
#:
#: Model ids move quickly; these are starting points, and every one is
#: overridable from the environment precisely so the code never has to be the
#: place you go to change a model.
DEFAULT_MODELS: dict[str, tuple[str, str]] = {
    "anthropic": ("claude-sonnet-5", "claude-haiku-4-5-20251001"),
    "openai": ("gpt-4o", "gpt-4o-mini"),
    "gemini": ("gemini-2.0-flash", "gemini-2.0-flash-lite"),
    "deepseek": ("deepseek-chat", "deepseek-chat"),
    "nova": ("amazon.nova-pro-v1:0", "amazon.nova-lite-v1:0"),
}

#: Where each provider's credential is read from.
API_KEY_VARS = {
    "anthropic": "ANTHROPIC_API_KEY",
    "openai": "OPENAI_API_KEY",
    "gemini": "GEMINI_API_KEY",
    "deepseek": "DEEPSEEK_API_KEY",
    # Nova authenticates through the ambient AWS credential chain.
    "nova": "AWS_ACCESS_KEY_ID",
}


class ConfigError(RuntimeError):
    pass


@dataclass(frozen=True, slots=True)
class ProviderConfig:
    provider: str
    model: str
    api_key: str | None
    base_url: str | None = None
    region: str | None = None


def normalise(name: str) -> str:
    """Resolve a provider name, accepting the obvious aliases."""
    key = name.strip().lower().replace("_", "-")
    key = ALIASES.get(key, key)
    if key not in PROVIDERS:
        raise ConfigError(f"unknown LLM provider {name!r}; expected one of {', '.join(PROVIDERS)}")
    return key


def provider_name(tier: str = "strong") -> str:
    """Which provider serves this tier.

    A tier-specific setting wins, so cheap and strong work can be routed to
    different vendors without touching any code.
    """
    specific = os.getenv(f"LLM_PROVIDER_{tier.upper()}")
    return normalise(specific or os.getenv("DEFAULT_LLM_PROVIDER") or DEFAULT_PROVIDER)


def model_for(provider: str, tier: str = "strong") -> str:
    """The model id for a provider and tier.

    `DEFAULT_<PROVIDER>_MODEL_CHEAP` falls back to `DEFAULT_<PROVIDER>_MODEL`,
    so a provider only needs one variable set to be usable.
    """
    provider = normalise(provider)
    prefix = f"DEFAULT_{provider.upper()}_MODEL"

    strong = os.getenv(prefix) or DEFAULT_MODELS[provider][0]
    if tier != "cheap":
        return strong

    return os.getenv(f"{prefix}_CHEAP") or os.getenv(prefix) or DEFAULT_MODELS[provider][1]


def config_for(tier: str = "strong", provider: str | None = None) -> ProviderConfig:
    resolved = normalise(provider) if provider else provider_name(tier)

    return ProviderConfig(
        provider=resolved,
        model=model_for(resolved, tier),
        api_key=os.getenv(API_KEY_VARS[resolved]) or None,
        base_url=os.getenv(f"{resolved.upper()}_BASE_URL") or None,
        region=os.getenv("AWS_REGION") or os.getenv("AWS_DEFAULT_REGION") or None,
    )


def configured(provider: str) -> bool:
    """Whether this provider has the credential it needs to run."""
    return bool(os.getenv(API_KEY_VARS[normalise(provider)]))
