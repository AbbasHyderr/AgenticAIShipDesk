"""Read-only MCP resources (vs tools = actions)."""

from __future__ import annotations

import json

from . import data
from .errors import McpToolError


def carrier_scorecard(carrier: str) -> str:
    """Read-only carrier reliability scorecard for specialist routing context."""
    try:
        return json.dumps(data.get_carrier_scorecard(carrier), indent=2)
    except McpToolError as exc:
        return exc.to_json()


def list_carriers() -> str:
    """List carriers that have scorecards."""
    return json.dumps({"carriers": sorted(data.CARRIER_SCORECARDS.keys())}, indent=2)
