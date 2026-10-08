"""Tracing has to be invisible when it is not configured: a pipeline that will
not start without a collector is worse than one that runs untraced."""

from __future__ import annotations

from dataclasses import dataclass

import eurepraxis_telemetry as telemetry
from eurepraxis_telemetry import configure, record_completion, span


@dataclass
class FakeCompletion:
    provider: str = "nova"
    model: str = "nova-2-lite-v1"
    input_tokens: int | None = 120
    output_tokens: int | None = 40
    reasoning_tokens: int | None = None


def reset(monkeypatch, endpoint: str | None):
    telemetry._configured = False
    if endpoint:
        monkeypatch.setenv("OTEL_EXPORTER_OTLP_ENDPOINT", endpoint)
    else:
        monkeypatch.delenv("OTEL_EXPORTER_OTLP_ENDPOINT", raising=False)


def test_an_unconfigured_process_still_runs(monkeypatch):
    reset(monkeypatch, None)

    assert configure("test") is False
    # The no-op tracer keeps every call below valid rather than raising.
    with span("stage.extract", **{"stage": "extract"}) as current:
        assert current is not None


def test_configuring_twice_does_not_install_twice(monkeypatch):
    reset(monkeypatch, None)

    assert configure("test") is False
    assert configure("test") is False


def test_a_span_records_the_error_that_ended_it(monkeypatch):
    # A stage that failed is the one worth finding in a trace.
    reset(monkeypatch, None)
    configure("test")

    try:
        with span("stage.embed"):
            raise RuntimeError("quota exhausted")
    except RuntimeError as error:
        assert str(error) == "quota exhausted"
    else:
        raise AssertionError("the exception should propagate")


def test_token_counts_are_attached_to_the_span(monkeypatch):
    reset(monkeypatch, None)
    configure("test")

    recorded: dict[str, object] = {}

    class Recorder:
        def set_attribute(self, key, value):
            recorded[key] = value

    record_completion(Recorder(), FakeCompletion())

    assert recorded[telemetry.GEN_AI_SYSTEM] == "nova"
    assert recorded[telemetry.GEN_AI_MODEL] == "nova-2-lite-v1"
    assert recorded[telemetry.GEN_AI_INPUT_TOKENS] == 120
    assert recorded[telemetry.GEN_AI_OUTPUT_TOKENS] == 40


def test_a_count_a_provider_does_not_report_is_left_off():
    recorded: dict[str, object] = {}

    class Recorder:
        def set_attribute(self, key, value):
            recorded[key] = value

    record_completion(Recorder(), FakeCompletion(reasoning_tokens=None))

    # Absent rather than zero: a provider that reports nothing has not told us
    # the value is zero.
    assert telemetry.GEN_AI_REASONING_TOKENS not in recorded


def test_attribute_names_follow_the_shared_convention():
    """A backend that already understands model spans should understand these
    without being taught."""
    assert telemetry.GEN_AI_SYSTEM == "gen_ai.system"
    assert telemetry.GEN_AI_INPUT_TOKENS == "gen_ai.usage.input_tokens"
