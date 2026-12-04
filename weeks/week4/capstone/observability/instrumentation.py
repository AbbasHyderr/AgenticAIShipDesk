"""OpenTelemetry setup — Console by default; OTLP when endpoint is configured.

Langfuse Cloud / self-host: set OTEL_EXPORTER_OTLP_ENDPOINT (and auth headers
via OTEL_EXPORTER_OTLP_HEADERS) to the Langfuse OTLP ingest URL. Example:

  OTEL_EXPORTER_OTLP_ENDPOINT=https://cloud.langfuse.com/api/public/otel
  OTEL_EXPORTER_OTLP_HEADERS=Authorization=Basic%20<base64(public:secret)>

See https://langfuse.com/docs/opentelemetry
"""

from __future__ import annotations

import os
from typing import Optional

from opentelemetry import trace
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor, ConsoleSpanExporter, SimpleSpanProcessor

_PROVIDER: Optional[TracerProvider] = None


def setup_tracing(
    *,
    service_name: str = "shipment-triage",
    force_console: bool | None = None,
) -> TracerProvider:
    global _PROVIDER
    if _PROVIDER is not None:
        return _PROVIDER

    resource = Resource.create(
        {
            "service.name": service_name,
            "service.version": "capstone-1.0.0",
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
            # Fall back to console if OTLP deps/config fail
            provider.add_span_processor(SimpleSpanProcessor(ConsoleSpanExporter()))
    elif use_console:
        provider.add_span_processor(SimpleSpanProcessor(ConsoleSpanExporter()))

    trace.set_tracer_provider(provider)
    _PROVIDER = provider
    return provider


def get_tracer(name: str = "shipment-triage"):
    setup_tracing()
    return trace.get_tracer(name)
