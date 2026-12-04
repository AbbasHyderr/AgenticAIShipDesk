"""Import Week 1 fixture tools without packaging ceremony."""

from __future__ import annotations

import os
import sys
from pathlib import Path


def _default_week1() -> Path:
    for parent in Path(__file__).resolve().parents:
        candidate = parent / "weeks" / "week1" / "raw-loop" / "python"
        if (candidate / "tools.py").is_file():
            return candidate
    raise FileNotFoundError("Set WEEK1_PYTHON_PATH")


_WEEK1 = Path(os.environ.get("WEEK1_PYTHON_PATH", str(_default_week1())))

if str(_WEEK1) not in sys.path:
    sys.path.insert(0, str(_WEEK1))

from tools import (  # type: ignore[import-not-found]  # noqa: E402
    DISPATCH,
    check_customs_calendar,
    get_shipment_history,
)

from .schemas import SUBMIT_TRIAGE_TOOL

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
