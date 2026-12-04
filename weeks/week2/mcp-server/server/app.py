"""Build the MCP server instance (tools + resources + optional HTTP auth)."""

from __future__ import annotations

import os

from . import resources, tools


def create_server(*, with_http_auth: bool = False, host: str = "127.0.0.1", port: int = 8000):
    """Create FastMCP / MCPServer with shipment tools + carrier resources."""
    try:
        from mcp.server import MCPServer as ServerCls
    except ImportError:
        from mcp.server.fastmcp import FastMCP as ServerCls

    kwargs: dict = {
        "name": "shipment-mcp",
        "instructions": (
            "Shipment exception tools for Week 2 multi-carrier triage. "
            "Use get_shipment_history and check_customs_calendar for lookups; "
            "read carrier://{carrier}/scorecard for specialist context. "
            "Structured error JSON uses error.code values like shipment_not_found."
        ),
    }

    # FastMCP takes host/port on the constructor; MCPServer v2 takes them on run().
    if ServerCls.__name__ == "FastMCP":
        kwargs["host"] = host
        kwargs["port"] = port
        kwargs["stateless_http"] = True
        kwargs["json_response"] = True
        kwargs["streamable_http_path"] = "/mcp"

    if with_http_auth:
        from .auth import build_auth_settings, build_token_verifier, load_auth_config

        config = load_auth_config()
        kwargs["token_verifier"] = build_token_verifier(config)
        kwargs["auth"] = build_auth_settings(config)

    mcp = ServerCls(**kwargs)

    @mcp.tool()
    def get_shipment_history(shipment_id: str) -> str:
        """Fetch scan history and metadata for a shipment by ID."""
        return tools.get_shipment_history(shipment_id)

    @mcp.tool()
    def check_customs_calendar(country_code: str, date: str) -> str:
        """Check whether a country/date is a customs holiday or known delay window."""
        return tools.check_customs_calendar(country_code, date)

    @mcp.resource("carrier://{carrier}/scorecard")
    def get_carrier_scorecard(carrier: str) -> str:
        """Read-only carrier scorecard (reliability, quirks, data quality)."""
        return resources.carrier_scorecard(carrier)

    @mcp.resource("carrier://list")
    def carriers() -> str:
        """List known carriers with scorecards."""
        return resources.list_carriers()

    return mcp
