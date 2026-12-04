"""Load Week 1 fixture tools (or fall back to local copies of the same paths)."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Any, Callable

from .schemas import SUBMIT_TRIAGE_TOOL


def _week1_python() -> Path:
    env = os.environ.get("WEEK1_PYTHON_PATH", "").strip()
    if env:
        return Path(env)
    for parent in Path(__file__).resolve().parents:
        candidate = parent / "weeks" / "week1" / "raw-loop" / "python"
        if (candidate / "tools.py").is_file():
            return candidate
    raise FileNotFoundError("Set WEEK1_PYTHON_PATH")


def _import_week1():
    week1 = _week1_python()
    if str(week1) not in sys.path:
        sys.path.insert(0, str(week1))
    from tools import (  # type: ignore[import-not-found]
        check_customs_calendar,
        get_shipment_history,
    )

    return get_shipment_history, check_customs_calendar


get_shipment_history, check_customs_calendar = _import_week1()

DISPATCH = {
    "get_shipment_history": get_shipment_history,
    "check_customs_calendar": check_customs_calendar,
}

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


def call_tool(name: str, args: dict) -> dict:
    fn = DISPATCH.get(name)
    if fn is None:
        return {"error": "unknown_tool", "name": name}
    try:
        return fn(**(args or {}))
    except Exception as exc:  # noqa: BLE001
        return {"error": type(exc).__name__, "message": str(exc)}


def shipment_from_event(event: dict) -> dict:
    """Prefer inline snapshot (synthetic golden cases); else Week 1 fixtures."""
    snap = (event.get("raw_payload") or {}).get("shipment_snapshot")
    if isinstance(snap, dict) and snap:
        return snap
    return get_shipment_history(event["shipment_id"])


def openai_tools(*, include_submit: bool = True) -> list[dict]:
    """OpenAI/OpenRouter function-tool declarations."""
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


def make_event_tool_executor(
    event: dict,
    *,
    inject_wrong_country: bool = False,
) -> Callable[[str, dict], dict]:
    """Tool executor bound to one exception event (snapshots + optional bug)."""

    def execute(name: str, args: dict) -> dict:
        args = dict(args or {})
        if name == "get_shipment_history":
            snap = (event.get("raw_payload") or {}).get("shipment_snapshot")
            if isinstance(snap, dict) and snap:
                return snap
            return call_tool(name, args)

        if name == "check_customs_calendar":
            if inject_wrong_country:
                country = args.get("country_code")
                if country:
                    args["country_code"] = (
                        "XX" if str(country).upper() != "XX" else "YY"
                    )
            return call_tool(name, args)

        return call_tool(name, args)

    return execute


def redact_pii(value: object) -> object:
    """Strip common PII-ish fields before span logging."""
    if not isinstance(value, dict):
        return value
    blocked = {"customer_email", "customer_phone", "pii", "email", "phone"}
    return {k: ("[REDACTED]" if k.lower() in blocked else v) for k, v in value.items()}


def dump_json(obj: object) -> str:
    return json.dumps(obj, default=str)
