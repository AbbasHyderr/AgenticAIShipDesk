"""Fixture access + carrier scorecards (new Week 2 resource)."""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Any


def _week1_python() -> Path:
    env = os.environ.get("WEEK1_PYTHON_PATH", "").strip()
    if env:
        return Path(env)
    for parent in Path(__file__).resolve().parents:
        candidate = parent / "weeks" / "week1" / "raw-loop" / "python"
        if (candidate / "tools.py").is_file():
            return candidate
    raise FileNotFoundError("Set WEEK1_PYTHON_PATH")


_WEEK1 = _week1_python()
if str(_WEEK1) not in sys.path:
    sys.path.insert(0, str(_WEEK1))

from tools import check_customs_calendar as _check_calendar  # noqa: E402
from tools import get_shipment_history as _get_history  # noqa: E402

from .errors import carrier_not_found, invalid_argument, shipment_not_found

CARRIER_SCORECARDS: dict[str, dict[str, Any]] = {
    "dhl": {
        "carrier": "dhl",
        "reliability_score": 0.91,
        "avg_customs_clear_hours": 18,
        "known_quirks": [
            "HE around Lunar New Year in CN is often a known delay window",
            "EDI HE means held pending customs clearance",
        ],
        "data_quality": "high",
    },
    "maersk": {
        "carrier": "maersk",
        "reliability_score": 0.88,
        "avg_customs_clear_hours": 30,
        "known_quirks": [
            "Reefer telematics can lag 15–30 minutes behind physical reading",
            "Cold-chain XL should be treated as genuine until proven otherwise",
        ],
        "data_quality": "medium_high",
    },
    "regional_ground": {
        "carrier": "regional_ground",
        "reliability_score": 0.76,
        "avg_customs_clear_hours": None,
        "known_quirks": [
            "Missed scans past SLA are common on rural last-mile routes",
            "Holiday calendars rarely explain domestic ground gaps",
        ],
        "data_quality": "medium",
    },
}


def get_shipment_history(shipment_id: str) -> dict[str, Any]:
    if not shipment_id or not str(shipment_id).strip():
        raise invalid_argument("shipment_id", "must be a non-empty string")
    result = _get_history(str(shipment_id).strip())
    if result.get("error") == "not_found":
        raise shipment_not_found(shipment_id)
    return result


def check_customs_calendar(country_code: str, date: str) -> dict[str, Any]:
    if not country_code or len(country_code.strip()) != 2:
        raise invalid_argument("country_code", "must be a 2-letter ISO code")
    if not date or len(date) < 10:
        raise invalid_argument("date", "must be ISO date YYYY-MM-DD")
    return _check_calendar(country_code.strip(), date.strip()[:10])


def get_carrier_scorecard(carrier: str) -> dict[str, Any]:
    key = (carrier or "").strip().lower()
    if key not in CARRIER_SCORECARDS:
        raise carrier_not_found(carrier)
    return CARRIER_SCORECARDS[key]
