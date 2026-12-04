"""Same fixture events as week2-langgraph for apples-to-apples comparison."""

from __future__ import annotations

from typing import Any, Literal, TypedDict


class ExceptionEvent(TypedDict):
    shipment_id: str
    carrier: Literal["dhl", "maersk", "regional_ground"]
    event_code: str
    raw_payload: dict[str, Any]


SAMPLES: dict[str, ExceptionEvent] = {
    "customs": {
        "shipment_id": "SHIP-HE-001",
        "carrier": "dhl",
        "event_code": "HE",
        "raw_payload": {
            "location_country": "CN",
            "occurred_at": "2026-02-17T09:30:00Z",
        },
    },
    "cold_chain": {
        "shipment_id": "SHIP-CC-002",
        "carrier": "maersk",
        "event_code": "XL",
        "raw_payload": {
            "location_country": "NL",
            "occurred_at": "2026-03-04T11:15:00Z",
            "kind": "cold_chain",
        },
    },
    "missed_scan": {
        "shipment_id": "SHIP-XL-003",
        "carrier": "regional_ground",
        "event_code": "XL",
        "raw_payload": {
            "location_country": "US",
            "occurred_at": "2026-04-09T18:00:00Z",
        },
    },
    "missing": {
        "shipment_id": "SHIP-MISSING",
        "carrier": "dhl",
        "event_code": "HE",
        "raw_payload": {
            "location_country": "US",
            "occurred_at": "2026-01-01T00:00:00Z",
        },
    },
    "reroute_demo": {
        "shipment_id": "SHIP-XL-003",
        "carrier": "regional_ground",
        "event_code": "XL",
        "raw_payload": {
            "location_country": "US",
            "occurred_at": "2026-04-09T18:00:00Z",
            "force_reroute": True,
        },
    },
}
