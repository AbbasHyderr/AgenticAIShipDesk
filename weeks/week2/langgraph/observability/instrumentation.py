"""OpenTelemetry setup for Week 2 LangGraph — Console or Langfuse OTLP.

Langfuse Cloud / self-host via Compose profile `langfuse`:

  OTEL_EXPORTER_OTLP_ENDPOINT=http://localhost:3000/api/public/otel
  OTEL_EXPORTER_OTLP_HEADERS=Authorization=Basic%20<base64(public:secret)>
  OTEL_CONSOLE=0
"""

from __future__ import annotations

import os
from typing import Optional

from opentelemetry import trace
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import (
    BatchSpanProcessor,
    ConsoleSpanExporter,
    SimpleSpanProcessor,
)

_PROVIDER: Optional[TracerProvider] = None


def setup_tracing(
    *,
    service_name: str = "week2-langgraph-triage",
    force_console: bool | None = None,
) -> TracerProvider:
    global _PROVIDER
    if _PROVIDER is not None:
        return _PROVIDER

    resource = Resource.create(
        {
            "service.name": service_name,
            "service.version": "week2-langgraph",
        }
    )
    provider = TracerProvider(resource=resource)

    endpoint = os.environ.get("OTEL_EXPORTER_OTLP_ENDPOINT", "").strip()
    use_console = force_console
    if use_console is None:
        use_console = os.environ.get("OTEL_CONSOLE", "1").lower() not in {
            "0",
            "false",
            "no",
        }

    if endpoint:
        try:
            from opentelemetry.exporter.otlp.proto.http.trace_exporter import (
                OTLPSpanExporter,
            )

            provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter()))
        except Exception:
            provider.add_span_processor(SimpleSpanProcessor(ConsoleSpanExporter()))
    elif use_console:
        provider.add_span_processor(SimpleSpanProcessor(ConsoleSpanExporter()))

    trace.set_tracer_provider(provider)
    _PROVIDER = provider
    return provider


def get_tracer(name: str = "week2-langgraph"):
    setup_tracing()
    return trace.get_tracer(name)


def format_trace_id(span) -> str:
    return format(span.get_span_context().trace_id, "032x")
