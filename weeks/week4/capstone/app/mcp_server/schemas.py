"""JSON Schema 2020-12 shapes with shared $defs (curriculum schema discipline)."""

from __future__ import annotations

from typing import Any

# Shared definitions reused by tools — mirrors "ShipmentID type referenced by three tools".
DEFS: dict[str, Any] = {
    "ShipmentID": {
        "type": "string",
        "minLength": 1,
        "description": "Shipment identifier, e.g. SHIP-HE-001",
        "pattern": "^[A-Za-z0-9_-]+$",
    },
    "CountryCode": {
        "type": "string",
        "minLength": 2,
        "maxLength": 2,
        "description": "ISO 3166-1 alpha-2 country code",
    },
    "ISODate": {
        "type": "string",
        "format": "date",
        "description": "ISO 8601 date YYYY-MM-DD",
    },
    "CarrierCode": {
        "type": "string",
        "enum": ["dhl", "maersk", "regional_ground"],
        "description": "Carrier key used by Week 2 routing",
    },
}


def with_defs(schema: dict[str, Any]) -> dict[str, Any]:
    """Attach $defs / $schema for documentation and Inspector display."""
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "$defs": DEFS,
        **schema,
    }


GET_SHIPMENT_HISTORY_SCHEMA = with_defs(
    {
        "type": "object",
        "properties": {
            "shipment_id": {"$ref": "#/$defs/ShipmentID"},
        },
        "required": ["shipment_id"],
        "additionalProperties": False,
    }
)

CHECK_CUSTOMS_CALENDAR_SCHEMA = with_defs(
    {
        "type": "object",
        "properties": {
            "country_code": {"$ref": "#/$defs/CountryCode"},
            "date": {"$ref": "#/$defs/ISODate"},
        },
        "required": ["country_code", "date"],
        "additionalProperties": False,
    }
)

DEFS["EventCode"] = {
    "type": "string",
    "description": "EDI-214-style exception code (PU/DE/AR/DL/RT/HE/AD/XL)",
    "minLength": 1,
    "maxLength": 8,
}

INGEST_EXCEPTION_EVENT_SCHEMA = with_defs(
    {
        "type": "object",
        "properties": {
            "shipment_id": {"$ref": "#/$defs/ShipmentID"},
            "carrier": {"$ref": "#/$defs/CarrierCode"},
            "event_code": {"$ref": "#/$defs/EventCode"},
            "raw_payload_json": {
                "type": "string",
                "description": "JSON object string for freeform EDI payload fields",
            },
        },
        "required": ["shipment_id", "carrier", "event_code"],
        "additionalProperties": False,
    }
)
