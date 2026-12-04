"""Deterministic carrier routing — no model call."""

from typing import Any, Literal

from .beats import desk_label, make_beat
from .state import TriageState

CarrierNode = Literal["dhl", "maersk", "regional"]

_CARRIER_TO_NODE: dict[str, CarrierNode] = {
    "dhl": "dhl",
    "maersk": "maersk",
    "regional_ground": "regional",
}


def route_node(state: TriageState) -> dict[str, Any]:
    """Passthrough node that records which carrier was selected."""
    carrier = state["event"]["carrier"]
    node = _CARRIER_TO_NODE.get(carrier)
    event = state["event"]
    beat = make_beat(
        "case_accepted",
        shipment_id=event.get("shipment_id"),
        carrier=carrier,
        desk=desk_label(carrier),
        event_code=event.get("event_code"),
    )
    return {
        "beats": [beat],
        "carrier_findings": [
            {
                "step": "route",
                "carrier": carrier,
                "next_node": node,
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
