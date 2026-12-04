"""MCP tool registrations — lookups + EDI-214-style exception ingest."""

from __future__ import annotations

import json
from typing import Any

from ..ingest_store import get_ingest, ingest_event, list_ingests
from . import data
from .errors import McpToolError


def get_shipment_history(shipment_id: str) -> str:
    """Fetch scan history and metadata for a shipment by ID.

    Returns JSON. On unknown ids returns a structured shipment_not_found error
    the model can recover from (not a raw 500).
    """
    try:
        return json.dumps(data.get_shipment_history(shipment_id))
    except McpToolError as exc:
        return exc.to_json()


def check_customs_calendar(country_code: str, date: str) -> str:
    """Check whether a country/date is a customs holiday or known delay window.

    country_code: ISO 3166-1 alpha-2 (e.g. CN)
    date: ISO 8601 date YYYY-MM-DD
    """
    try:
        return json.dumps(data.check_customs_calendar(country_code, date))
    except McpToolError as exc:
        return exc.to_json()


def ingest_exception_event(
    shipment_id: str,
    carrier: str,
    event_code: str,
    raw_payload_json: str = "{}",
) -> str:
    """Ingest an EDI-214-style shipment exception event for triage.

    event_code: PU/DE/AR/DL/RT/HE/AD/XL (and synthetic cold-chain via payload.kind).
    raw_payload_json: JSON object string with optional location_country, occurred_at, notes.
    Returns ingest receipt JSON including ingest_id and normalized event.
    """
    try:
        raw = json.loads(raw_payload_json or "{}")
        if not isinstance(raw, dict):
            raise ValueError("raw_payload_json must be a JSON object")
        record = ingest_event(
            {
                "shipment_id": shipment_id,
                "carrier": carrier,
                "event_code": event_code,
                "raw_payload": raw,
            }
        )
        return json.dumps(record)
    except (ValueError, json.JSONDecodeError) as exc:
        return json.dumps({"error": {"code": "invalid_argument", "message": str(exc)}})


def get_ingested_event(ingest_id: str) -> str:
    """Fetch a previously ingested exception by ingest_id."""
    record = get_ingest(ingest_id)
    if record is None:
        return json.dumps(
            {"error": {"code": "ingest_not_found", "message": f"unknown {ingest_id}"}}
        )
    return json.dumps(record)


def tool_specs() -> list[dict[str, Any]]:
    """Documented schemas for README / Inspector."""
    from .schemas import (
        CHECK_CUSTOMS_CALENDAR_SCHEMA,
        GET_SHIPMENT_HISTORY_SCHEMA,
        INGEST_EXCEPTION_EVENT_SCHEMA,
    )

    return [
        {
            "name": "get_shipment_history",
            "description": get_shipment_history.__doc__,
            "input_schema": GET_SHIPMENT_HISTORY_SCHEMA,
        },
        {
            "name": "check_customs_calendar",
            "description": check_customs_calendar.__doc__,
            "input_schema": CHECK_CUSTOMS_CALENDAR_SCHEMA,
        },
        {
            "name": "ingest_exception_event",
            "description": ingest_exception_event.__doc__,
            "input_schema": INGEST_EXCEPTION_EVENT_SCHEMA,
        },
        {
            "name": "get_ingested_event",
            "description": get_ingested_event.__doc__,
            "input_schema": {
                "type": "object",
                "properties": {"ingest_id": {"type": "string"}},
                "required": ["ingest_id"],
            },
        },
        {
            "name": "list_ingested_events",
            "description": "List recent ingested exceptions (capstone debug helper).",
            "input_schema": {
                "type": "object",
                "properties": {"limit": {"type": "integer"}},
            },
        },
    ]


def list_ingested_events(limit: int = 20) -> str:
    """List recent ingested exceptions."""
    return json.dumps({"events": list_ingests(limit=limit)})
