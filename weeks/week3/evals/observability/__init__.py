"""OTel GenAI-style instrumentation for multi-hop triage."""

from .instrumentation import get_tracer, setup_tracing
from .traced_pipeline import run_traced_triage

__all__ = ["setup_tracing", "get_tracer", "run_traced_triage"]
