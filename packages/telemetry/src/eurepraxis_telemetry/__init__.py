"""Tracing for the research pipeline.

The architecture asks for a trace that reaches from a research id through an
agent decision, a tool call and a model step to the evidence produced, so that
"why did Eurepraxis propose this?" is answerable about the run as well as about
the record. Collectors and dashboards were configured months ago and nothing
ever emitted a span.

Unconfigured is the normal case. With no endpoint set this installs a tracer
that does nothing, because a pipeline that will not start without a collector
is worse than one that runs untraced.
"""

from __future__ import annotations

import os
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from opentelemetry import trace
from opentelemetry.trace import Span, Status, StatusCode

_configured = False

#: Attribute names follow the OpenTelemetry generative-AI convention where one
#: exists, so a backend that already understands model spans understands these.
GEN_AI_SYSTEM = "gen_ai.system"
GEN_AI_MODEL = "gen_ai.request.model"
GEN_AI_INPUT_TOKENS = "gen_ai.usage.input_tokens"
GEN_AI_OUTPUT_TOKENS = "gen_ai.usage.output_tokens"
GEN_AI_REASONING_TOKENS = "gen_ai.usage.reasoning_tokens"


def endpoint() -> str | None:
    return os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT") or None


def configure(service: str) -> bool:
    """Install the exporter once per process. Returns whether tracing is live."""
    global _configured
    if _configured:
        return endpoint() is not None

    _configured = True
    target = endpoint()
    if not target:
        # The default tracer is a no-op, so every span call below stays valid
        # and costs almost nothing.
        return False

    from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
    from opentelemetry.sdk.resources import Resource
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import BatchSpanProcessor

    provider = TracerProvider(
        resource=Resource.create(
            {
                "service.name": service,
                "service.namespace": "eurepraxis",
            }
        )
    )
    provider.add_span_processor(
        BatchSpanProcessor(OTLPSpanExporter(endpoint=f"{target.rstrip('/')}/v1/traces"))
    )
    trace.set_tracer_provider(provider)
    return True


def tracer(name: str = "eurepraxis"):
    return trace.get_tracer(name)


@contextmanager
def span(name: str, **attributes: Any) -> Iterator[Span]:
    """A span that records the exception that ended it.

    A stage that failed is the one worth finding in a trace, so the error is
    attached rather than left to be inferred from a missing child.
    """
    with tracer().start_as_current_span(name) as current:
        for key, value in attributes.items():
            if value is not None:
                current.set_attribute(key, value)
        try:
            yield current
        except Exception as error:
            current.record_exception(error)
            current.set_status(Status(StatusCode.ERROR, str(error)[:200]))
            raise


def record_completion(current: Span, completion: Any) -> None:
    """Attach what a model call cost.

    Token counts are the part of a run that can be audited after the fact
    against a bill, which is why they are on the span rather than only in a log.
    """
    provider = getattr(completion, "provider", None)
    model = getattr(completion, "model", None)

    if provider:
        current.set_attribute(GEN_AI_SYSTEM, provider)
    if model:
        current.set_attribute(GEN_AI_MODEL, model)

    for attribute, name in (
        (GEN_AI_INPUT_TOKENS, "input_tokens"),
        (GEN_AI_OUTPUT_TOKENS, "output_tokens"),
        (GEN_AI_REASONING_TOKENS, "reasoning_tokens"),
    ):
        value = getattr(completion, name, None)
        if isinstance(value, int):
            current.set_attribute(attribute, value)


def shutdown() -> None:
    """Flush pending spans.

    A batching exporter loses whatever it is holding when a short-lived worker
    exits, which is most of them.
    """
    provider = trace.get_tracer_provider()
    if hasattr(provider, "shutdown"):
        provider.shutdown()
