"""Provider selection is the whole point of this package: switching vendors must
be one line in `.env`, and must never require touching code."""

from __future__ import annotations

import pytest
from eurepraxis_llm import (
    ConfigError,
    MissingCredentialError,
    config_for,
    model_for,
    normalise,
    provider,
    provider_name,
    status,
)


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    """Every test starts from an environment with no LLM settings at all."""
    for key in list(__import__("os").environ):
        if key.startswith(("DEFAULT_", "LLM_PROVIDER_")) or key.endswith("_API_KEY"):
            monkeypatch.delenv(key, raising=False)
    monkeypatch.delenv("AWS_ACCESS_KEY_ID", raising=False)


def test_the_default_provider_is_used_when_nothing_is_set():
    assert provider_name() == "anthropic"


def test_one_line_switches_every_tier(monkeypatch):
    monkeypatch.setenv("DEFAULT_LLM_PROVIDER", "gemini")

    assert provider_name("strong") == "gemini"
    assert provider_name("cheap") == "gemini"


def test_tiers_can_be_routed_to_different_vendors(monkeypatch):
    # Cheap work on one vendor, synthesis on another - the routing the
    # architecture calls for.
    monkeypatch.setenv("DEFAULT_LLM_PROVIDER", "anthropic")
    monkeypatch.setenv("LLM_PROVIDER_CHEAP", "gemini")

    assert provider_name("strong") == "anthropic"
    assert provider_name("cheap") == "gemini"


@pytest.mark.parametrize(
    ("written", "expected"),
    [
        ("claude", "anthropic"),
        ("Anthropic", "anthropic"),
        ("  GEMINI  ", "gemini"),
        ("google", "gemini"),
        ("amazon_nova", "nova"),
        ("aws", "bedrock"),
    ],
)
def test_provider_names_accept_what_people_actually_type(written, expected):
    assert normalise(written) == expected


def test_an_unknown_provider_names_the_valid_ones():
    with pytest.raises(ConfigError, match="anthropic"):
        normalise("llamafile")


def test_models_come_from_the_environment(monkeypatch):
    monkeypatch.setenv("DEFAULT_OPENAI_MODEL", "gpt-none")

    assert model_for("openai", "strong") == "gpt-none"


def test_the_cheap_tier_falls_back_to_the_one_model_that_is_set(monkeypatch):
    # A provider should be usable with a single variable set.
    monkeypatch.setenv("DEFAULT_GEMINI_MODEL", "gemini-custom")

    assert model_for("gemini", "strong") == "gemini-custom"
    assert model_for("gemini", "cheap") == "gemini-custom"


def test_an_explicit_cheap_model_wins(monkeypatch):
    monkeypatch.setenv("DEFAULT_GEMINI_MODEL", "gemini-strong")
    monkeypatch.setenv("DEFAULT_GEMINI_MODEL_CHEAP", "gemini-lite")

    assert model_for("gemini", "cheap") == "gemini-lite"


def test_config_reports_a_missing_credential_rather_than_pretending(monkeypatch):
    monkeypatch.setenv("DEFAULT_LLM_PROVIDER", "openai")

    assert config_for().api_key is None
    with pytest.raises(MissingCredentialError, match="OPENAI_API_KEY"):
        provider()


def test_amazons_two_routes_are_separate_providers(monkeypatch):
    """Nova API is a bearer-token OpenAI-compatible service; Bedrock is the
    AWS-native route. They need different credentials and different model ids,
    so conflating them would mean neither worked."""
    monkeypatch.setenv("NOVA_API_KEY", "test-key")

    nova = provider(name="nova")

    assert nova.name == "nova"
    assert "api.nova.amazon.com" in str(nova.client.base_url)
    assert model_for("nova", "strong") == "nova-2-lite-v1"
    # Bedrock ids require the region inference-profile prefix.
    assert model_for("bedrock", "strong").startswith("us.amazon.nova")


def test_deepseek_is_built_on_the_openai_protocol(monkeypatch):
    monkeypatch.setenv("DEFAULT_LLM_PROVIDER", "deepseek")
    monkeypatch.setenv("DEEPSEEK_API_KEY", "test-key")

    built = provider()

    assert built.name == "deepseek"
    assert "deepseek.com" in str(built.client.base_url)


def test_a_named_provider_overrides_the_environment(monkeypatch):
    monkeypatch.setenv("DEFAULT_LLM_PROVIDER", "gemini")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")

    assert provider(name="claude").name == "anthropic"


def test_status_covers_every_provider_without_calling_any_of_them():
    reported = status()

    assert {row[0] for row in reported} == {
        "anthropic",
        "openai",
        "gemini",
        "deepseek",
        "nova",
        "bedrock",
    }
    assert all(row[2] and row[3] for row in reported)


def test_credentials_are_never_in_a_config_repr(monkeypatch):
    """A config object reaches logs, tracebacks and casual prints. A credential
    that can be printed by accident eventually is."""
    monkeypatch.setenv("DEFAULT_LLM_PROVIDER", "gemini")
    monkeypatch.setenv("GEMINI_API_KEY", "sk-secret-value-12345")

    from eurepraxis_llm import embedding_config

    assert "sk-secret-value-12345" not in repr(config_for())
    assert "sk-secret-value-12345" not in str(config_for())
    assert "sk-secret-value-12345" not in repr(embedding_config())


def test_a_vendors_requested_retry_delay_is_honoured():
    """Guessing a shorter delay than the vendor asked for just spends another
    request against the same exhausted quota."""
    from eurepraxis_llm.base import retry_after

    gemini = Exception(
        "429 RESOURCE_EXHAUSTED. Please retry in 40.379110118s. {'retryDelay': '40s'}"
    )
    assert retry_after(gemini) == 40.379110118

    assert retry_after(Exception("'retryDelay': '19s'")) == 19.0
    assert retry_after(Exception("plain failure")) is None


def test_a_pathological_retry_hint_cannot_hang_a_run():
    from eurepraxis_llm.base import MAX_SERVER_DELAY, retry_after

    assert retry_after(Exception("retry in 99999s")) == MAX_SERVER_DELAY
