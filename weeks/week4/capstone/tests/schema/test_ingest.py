"""MCP / HTTP ingest smoke tests."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.ingest_store import ingest_event
from app.mcp_server import tools as mcp_tools


def test_ingest_store_roundtrip():
    record = ingest_event(
        {
            "shipment_id": "SHIP-HE-001",
            "carrier": "dhl",
            "event_code": "HE",
            "raw_payload": {"location_country": "CN"},
        }
    )
    assert record["ingest_id"].startswith("ing-")
    assert record["event"]["event_code"] == "HE"


def test_mcp_ingest_tool_json():
    raw = mcp_tools.ingest_exception_event(
        "SHIP-XL-003",
        "regional_ground",
        "XL",
        '{"force_reroute": true}',
    )
    payload = json.loads(raw)
    assert "ingest_id" in payload
    assert payload["event"]["carrier"] == "regional_ground"
