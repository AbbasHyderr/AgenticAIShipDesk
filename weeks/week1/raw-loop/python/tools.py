import json
from pathlib import Path

FIXTURES = Path(__file__).resolve().parent / "fixtures"

TOOLS = [
    {
        "name": "get_shipment_history",
        "description": "Fetch scan history and metadata for a shipment by ID.",
        "input_schema": {
            "type": "object",
            "properties": {
                "shipment_id": {"type": "string"}
            },
            "required": ["shipment_id"],
        },
    },
    {
        "name": "check_customs_calendar",
        "description": "Check whether a given country/date falls on a customs holiday or known processing delay window.",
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


def _load(name: str) -> dict:
    with open(FIXTURES / name, encoding="utf-8") as f:
        return json.load(f)


def get_shipment_history(shipment_id: str) -> dict:
    data = _load("shipments.json")
    return data.get(shipment_id, {"error": "not_found"})


def check_customs_calendar(country_code: str, date: str) -> dict:
    calendar = _load("customs_calendar.json")
    entry = calendar.get(country_code.upper(), {}).get(date)
    if entry is None:
        return {
            "is_holiday": False,
            "known_delay_window": False,
            "note": "Date is not on the customs calendar.",
        }
    return {
        "is_holiday": bool(entry["is_holiday"]),
        "known_delay_window": bool(entry["known_delay_window"]),
        "note": entry.get("note", ""),
    }


DISPATCH = {
    "get_shipment_history": get_shipment_history,
    "check_customs_calendar": check_customs_calendar,
}


def openai_tools(*, include_submit: bool = False) -> list[dict]:
    """Convert TOOLS schemas into OpenAI/OpenRouter function-tool declarations.

    When include_submit is True, also expose submit_triage_result (Phase 5 Path A).
    """
    from schemas import SUBMIT_TRIAGE_TOOL

    tool_defs = list(TOOLS)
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
