"""MCP tool registrations — Week 1 lookups with structured errors."""

from __future__ import annotations

import json
from typing import Any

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


def tool_specs() -> list[dict[str, Any]]:
    """Documented schemas for README / Inspector (SDK also infers from type hints)."""
    from .schemas import CHECK_CUSTOMS_CALENDAR_SCHEMA, GET_SHIPMENT_HISTORY_SCHEMA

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
    ]
