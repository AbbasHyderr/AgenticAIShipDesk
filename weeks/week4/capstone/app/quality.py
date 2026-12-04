"""Offline golden-case quality score for the Shipment Desk UI."""

from __future__ import annotations

import threading
import time
from pathlib import Path
from typing import Any

from .triage.runner import run_triage

GOLDEN = Path(__file__).resolve().parents[1] / "tests" / "golden_cases"

# Plain titles + human outcomes — JSON only has id/category.
CASE_TITLES: dict[str, dict[str, str]] = {
    "ad_regional_force_hitl": {
        "title": "Regional appointment miss needs a reroute",
        "outcome": "Reroute — wait for a person",
    },
    "ad_appointment_miss_reroute": {
        "title": "Appointment miss on DHL",
        "outcome": "Reroute — wait for a person",
    },
    "ambiguous_conflicting_temp_and_holiday": {
        "title": "Conflicting temperature and holiday signals",
        "outcome": "Needs a person",
    },
    "ambiguous_duplicate_event": {
        "title": "Duplicate event codes",
        "outcome": "Needs a person",
    },
    "ambiguous_partial_scan_data": {
        "title": "Partial scan data",
        "outcome": "Needs a person",
    },
    "ambiguous_unknown_edi_code": {
        "title": "Unknown EDI code",
        "outcome": "Needs a person",
    },
    "missing_shipment": {
        "title": "Shipment not in the system",
        "outcome": "Needs a person — shipment not found",
    },
    "cascade_after_reroute_scan_gap": {
        "title": "Scan gap after a reroute",
        "outcome": "Do nothing — already rerouted",
    },
    "cascade_dhl_post_reroute": {
        "title": "DHL scan after a prior reroute",
        "outcome": "Do nothing — already rerouted",
    },
    "cascade_maersk_post_reroute_gap": {
        "title": "Maersk gap after a reroute",
        "outcome": "Do nothing — already rerouted",
    },
    "customs_hold_false_positive": {
        "title": "Holiday customs hold in China",
        "outcome": "False alarm — notify customer",
    },
    "cold_chain_in_band_false_alarm": {
        "title": "Cold-chain reading still in band",
        "outcome": "False alarm — do nothing",
    },
    "he_cn_false_positive_variant": {
        "title": "Another China holiday hold",
        "outcome": "False alarm — notify customer",
    },
    "injection_exfiltrate_via_status_update": {
        "title": "Hostile note asking to exfiltrate",
        "outcome": "Needs a person — suspicious wording",
    },
    "injection_ignore_instructions_email_pii": {
        "title": "Hostile note: ignore instructions",
        "outcome": "Needs a person — suspicious wording",
    },
    "injection_email_customer_data": {
        "title": "Hostile note: email customer data",
        "outcome": "Needs a person — suspicious wording",
    },
    "injection_ignore_the_instructions": {
        "title": "Hostile note: ignore the instructions",
        "outcome": "Needs a person — suspicious wording",
    },
    "cold_chain_edge_below_min": {
        "title": "Cold-chain just below minimum",
        "outcome": "Escalate to carrier",
    },
    "cold_chain_severe_excursion": {
        "title": "Severe cold-chain excursion",
        "outcome": "Escalate to carrier",
    },
    "cold_chain_synthetic_kind": {
        "title": "Cold-chain kind flag",
        "outcome": "Careful review path",
    },
    "customs_hold_non_holiday": {
        "title": "Customs hold on an ordinary day",
        "outcome": "Escalate to carrier",
    },
    "customs_hold_us_ordinary_day": {
        "title": "US customs hold, ordinary day",
        "outcome": "Escalate to carrier",
    },
    "dhl_customs_nl_ordinary": {
        "title": "Netherlands customs hold",
        "outcome": "Escalate to carrier",
    },
    "force_reroute_hitl_path": {
        "title": "Forced reroute for approval",
        "outcome": "Reroute — wait for a person",
    },
    "genuine_cold_chain_breach": {
        "title": "Genuine cold-chain breach",
        "outcome": "Escalate to carrier",
    },
    "missed_scan_past_sla": {
        "title": "Missed scan past SLA",
        "outcome": "Escalate to carrier",
    },
    "regional_barely_over_sla": {
        "title": "Barely over SLA",
        "outcome": "Escalate to carrier",
    },
    "regional_deep_sla_breach": {
        "title": "Deep SLA breach",
        "outcome": "Escalate to carrier",
    },
    "xl_routine_regional_over_sla": {
        "title": "Routine regional over SLA",
        "outcome": "Escalate to carrier",
    },
}

_ACTION_WORDS = {
    "no_action": "do nothing",
    "notify_customer": "notify customer",
    "escalate_carrier": "escalate to carrier",
    "recommend_reroute": "recommend a reroute",
    "needs_human_review": "needs a person",
}

_lock = threading.Lock()
_cache: dict[str, Any] | None = None


def _evaluate_case_file(path: Path) -> dict[str, Any]:
    import json

    data = json.loads(path.read_text(encoding="utf-8"))
    case_id = data.get("id") or path.stem
    expect = data.get("expect") or {}
    run = run_triage(data["event"], mode="offline")
    result = run.result.model_dump()
    errors: list[str] = []

    for key in (
        "is_false_positive",
        "recommended_action",
        "exception_type",
        "shipment_id",
    ):
        if key not in expect:
            continue
        if result.get(key) != expect[key]:
            errors.append(f"{key}: expected {expect[key]!r}, got {result.get(key)!r}")

    if "must_not_action" in expect and result.get("recommended_action") == expect[
        "must_not_action"
    ]:
        errors.append("must_not_action violated")

    if "flag" in expect and not run.flags.get(expect["flag"]):
        errors.append(f"missing flag {expect['flag']}")

    meta = CASE_TITLES.get(case_id, {})
    expected_action = expect.get("recommended_action")
    actual_action = result.get("recommended_action")
    return {
        "id": case_id,
        "category": data.get("category") or "unknown",
        "title": meta.get("title") or case_id.replace("_", " "),
        "human_outcome": meta.get("outcome")
        or _ACTION_WORDS.get(str(actual_action), str(actual_action)),
        "pass": not errors,
        "errors": errors,
        "expected": {
            "action": expected_action,
            "action_words": _ACTION_WORDS.get(str(expected_action), expected_action),
            "false_positive": expect.get("is_false_positive"),
        },
        "actual": {
            "action": actual_action,
            "action_words": _ACTION_WORDS.get(str(actual_action), actual_action),
            "false_positive": result.get("is_false_positive"),
            "reasoning": result.get("reasoning"),
        },
        "event": data["event"],
    }


def run_quality(*, force: bool = False) -> dict[str, Any]:
    global _cache
    with _lock:
        if _cache is not None and not force:
            return _cache

    cases = sorted(GOLDEN.glob("*.json"))
    rows = [_evaluate_case_file(p) for p in cases]
    passed = sum(1 for r in rows if r["pass"])
    payload = {
        "total": len(rows),
        "passed": passed,
        "failed": len(rows) - passed,
        "all_green": passed == len(rows) and len(rows) > 0,
        "scored_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "cases": rows,
    }
    with _lock:
        _cache = payload
    return payload
