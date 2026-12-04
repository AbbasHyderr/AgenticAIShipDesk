"""Capstone alias for Week 3 OTel / Langfuse wiring."""

from .instrumentation import get_tracer, setup_tracing

__all__ = ["get_tracer", "setup_tracing"]
