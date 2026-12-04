"""Unit tests for tool/resource logic (no network)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from server import data, tools
from server.auth import validate_issuer_claim
from server.errors import McpToolError


def test_get_shipment_history_ok():
    payload = json.loads(tools.get_shipment_history("SHIP-HE-001"))
    assert payload["shipment_id"] == "SHIP-HE-001"
    assert payload["carrier"] == "dhl"


def test_get_shipment_history_not_found_is_structured():
    payload = json.loads(tools.get_shipment_history("SHIP-MISSING"))
    assert payload["error"]["code"] == "shipment_not_found"
    assert payload["error"]["recoverable"] is True


def test_customs_calendar_holiday():
    payload = json.loads(tools.check_customs_calendar("CN", "2026-02-17"))
    assert payload["is_holiday"] is True
    assert payload["known_delay_window"] is True


def test_carrier_scorecard():
    card = data.get_carrier_scorecard("maersk")
    assert card["carrier"] == "maersk"
    assert "known_quirks" in card


def test_carrier_scorecard_missing():
    try:
        data.get_carrier_scorecard("fedex")
        assert False, "expected error"
    except McpToolError as exc:
        assert exc.code == "carrier_not_found"


def test_iss_validation_helper():
    assert validate_issuer_claim("https://auth.example/oauth", "https://auth.example/oauth")
    assert not validate_issuer_claim("https://evil.example", "https://auth.example/oauth")
    assert not validate_issuer_claim(None, "https://auth.example/oauth")
