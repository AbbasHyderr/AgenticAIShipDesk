"""Deterministic carrier routing — no model call."""

from typing import Literal

from observability.instrumentation import format_trace_id, get_tracer

from .state import TriageState

CarrierNode = Literal["dhl", "maersk", "regional"]

_CARRIER_TO_NODE: dict[str, CarrierNode] = {
    "dhl": "dhl",
    "maersk": "maersk",
    "regional_ground": "regional",
}


def route_node(state: TriageState) -> dict:
    """Passthrough node that records which carrier was selected."""
    tracer = get_tracer()
    event = state["event"]
    carrier = event["carrier"]
    node = _CARRIER_TO_NODE.get(carrier)
    with tracer.start_as_current_span("agent.supervisor") as span:
        span.set_attribute("gen_ai.agent.id", "supervisor")
        span.set_attribute("gen_ai.agent.name", "carrier-router")
        span.set_attribute("gen_ai.agent.version", "week2")
        span.set_attribute("exception.shipment_id", event.get("shipment_id", ""))
        span.set_attribute("exception.carrier", carrier)
        span.set_attribute("exception.event_code", event.get("event_code", ""))
        span.set_attribute("routing.next_node", node or "")
        trace_id = format_trace_id(span)
        return {
            "trace_id": trace_id,
            "carrier_findings": [
                {
                    "step": "route",
                    "carrier": carrier,
                    "next_node": node,
                    "trace_id": trace_id,
                }
            ],
        }


def route_to_carrier(state: TriageState) -> CarrierNode:
    """Conditional-edge function: map event.carrier → specialist node name."""
    carrier = state["event"]["carrier"]
    try:
        return _CARRIER_TO_NODE[carrier]
    except KeyError as exc:
        raise ValueError(
            f"Unknown carrier {carrier!r}. Expected one of {sorted(_CARRIER_TO_NODE)}."
        ) from exc
