"""Structured, model-recoverable MCP tool errors (not raw stack traces)."""

from __future__ import annotations

import json
from typing import Any


class McpToolError(Exception):
    """Raised inside tools; converted to a structured JSON error payload."""

    def __init__(
        self,
        code: str,
        message: str,
        *,
        details: dict[str, Any] | None = None,
        recoverable: bool = True,
    ) -> None:
        self.code = code
        self.message = message
        self.details = details or {}
        self.recoverable = recoverable
        super().__init__(message)

    def to_payload(self) -> dict[str, Any]:
        return {
            "error": {
                "code": self.code,
                "message": self.message,
                "recoverable": self.recoverable,
                "details": self.details,
            }
        }

    def to_json(self) -> str:
        return json.dumps(self.to_payload())


def shipment_not_found(shipment_id: str) -> McpToolError:
    return McpToolError(
        "shipment_not_found",
        f"Shipment {shipment_id!r} was not found in the TMS fixtures.",
        details={"shipment_id": shipment_id},
        recoverable=True,
    )


def invalid_argument(field: str, reason: str) -> McpToolError:
    return McpToolError(
        "invalid_argument",
        f"Invalid {field}: {reason}",
        details={"field": field, "reason": reason},
        recoverable=True,
    )


def carrier_not_found(carrier: str) -> McpToolError:
    return McpToolError(
        "carrier_not_found",
        f"No scorecard for carrier {carrier!r}.",
        details={"carrier": carrier, "known": ["dhl", "maersk", "regional_ground"]},
        recoverable=True,
    )
