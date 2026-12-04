"""Schema tests — Week 1 TriageResult + ExceptionEvent + MCP error shapes."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest
from pydantic import ValidationError

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.mcp_server.errors import McpToolError, shipment_not_found
from app.schemas import ExceptionEvent, TriageResult


def test_triage_result_valid():
    r = TriageResult(
        shipment_id="SHIP-HE-001",
        exception_type="customs_hold",
        is_false_positive=True,
        confidence=0.9,
        recommended_action="notify_customer",
        reasoning="Holiday window",
    )
    assert r.shipment_id == "SHIP-HE-001"


def test_triage_result_rejects_bad_action():
    with pytest.raises(ValidationError):
        TriageResult(
            shipment_id="X",
            exception_type="other",
            is_false_positive=False,
            confidence=0.5,
            recommended_action="launch_missiles",  # type: ignore[arg-type]
            reasoning="nope",
        )


def test_exception_event_carriers():
    ev = ExceptionEvent(
        shipment_id="SHIP-AD-004",
        carrier="dhl",
        event_code="AD",
        raw_payload={"force_reroute": True},
    )
    assert ev.event_code == "AD"


def test_mcp_structured_error_json():
    err = shipment_not_found("MISSING")
    assert isinstance(err, McpToolError)
    payload = json.loads(err.to_json())
    assert payload["error"]["code"] == "shipment_not_found"
