"""Import Week 1 fixture tools without packaging ceremony."""

from __future__ import annotations

from .schemas import SUBMIT_TRIAGE_TOOL
from .week1_path import ensure_week1_on_path

ensure_week1_on_path()

from tools import (  # type: ignore[import-not-found]  # noqa: E402
    DISPATCH,
    check_customs_calendar,
    get_shipment_history,
)

LOOKUP_TOOLS = [
    {
        "name": "get_shipment_history",
        "description": "Fetch scan history and metadata for a shipment by ID.",
        "input_schema": {
            "type": "object",
            "properties": {"shipment_id": {"type": "string"}},
            "required": ["shipment_id"],
        },
    },
    {
        "name": "check_customs_calendar",
        "description": (
            "Check whether a given country/date falls on a customs holiday "
            "or known processing delay window."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "country_code": {"type": "string"},
                "date": {"type": "string", "description": "ISO 8601 date"},
            },
            "required": ["country_code", "date"],
        },
    },
]


def openai_tools(*, include_submit: bool = True) -> list[dict]:
    tool_defs = list(LOOKUP_TOOLS)
    if include_submit:
        tool_defs.append(SUBMIT_TRIAGE_TOOL)
    return [
        {
            "type": "function",
            "function": {
                "name": tool["name"],
                "description": tool["description"],
                "parameters": tool["input_schema"],
            },
        }
        for tool in tool_defs
    ]


def call_tool(name: str, args: dict) -> dict:
    from . import governance

    try:
        governance.authorize(governance.current_desk.get(), name)
        governance.check_kill()
    except governance.ToolDenied as exc:
        return {"error": "tool_denied", "message": str(exc), "name": name}
    except governance.KillSwitchEngaged:
        return {"error": "halted", "message": "kill switch engaged", "name": name}
    fn = DISPATCH.get(name)
    if fn is None:
        return {"error": "unknown_tool", "name": name}
    try:
        return fn(**(args or {}))
    except Exception as exc:  # noqa: BLE001
        return {"error": type(exc).__name__, "message": str(exc)}


__all__ = [
    "DISPATCH",
    "LOOKUP_TOOLS",
    "call_tool",
    "check_customs_calendar",
    "get_shipment_history",
    "openai_tools",
]
