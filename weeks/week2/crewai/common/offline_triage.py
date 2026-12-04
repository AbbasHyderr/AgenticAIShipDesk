"""Fixture-aware triage (same rules as week2-langgraph offline mode)."""

from __future__ import annotations

from .samples import ExceptionEvent
from .week1_bridge import TriageResult, check_customs_calendar, get_shipment_history


def triage_offline(event: ExceptionEvent) -> TriageResult:
    carrier_key = event["carrier"]
    shipment_id = event["shipment_id"]
    history = get_shipment_history(shipment_id)
    if history.get("error") == "not_found":
        return TriageResult(
            shipment_id=shipment_id,
            exception_type="other",
            is_false_positive=False,
            confidence=0.9,
            recommended_action="needs_human_review",
            reasoning="Shipment not found in fixtures.",
        )

    if event.get("raw_payload", {}).get("force_reroute"):
        return TriageResult(
            shipment_id=shipment_id,
            exception_type="carrier_delay",
            is_false_positive=False,
            confidence=0.85,
            recommended_action="recommend_reroute",
            reasoning="Demo forced recommend_reroute for HITL checkpoint test.",
        )

    country = event.get("raw_payload", {}).get("location_country") or history.get(
        "current_exception", {}
    ).get("location_country")
    occurred = (
        event.get("raw_payload", {}).get("occurred_at")
        or history.get("current_exception", {}).get("occurred_at")
        or ""
    )
    date = occurred[:10] if occurred else ""

    if carrier_key == "dhl" and country and date:
        cal = check_customs_calendar(str(country), date)
        if cal.get("is_holiday") and cal.get("known_delay_window"):
            return TriageResult(
                shipment_id=shipment_id,
                exception_type="customs_hold",
                is_false_positive=True,
                confidence=0.9,
                recommended_action="notify_customer",
                reasoning=cal.get("note") or "Known holiday delay window.",
            )

    if carrier_key == "maersk" and history.get("cold_chain"):
        cc = history["cold_chain"]
        reading = cc.get("latest_reading_celsius")
        lo, hi = cc.get("required_celsius_min"), cc.get("required_celsius_max")
        if (
            reading is not None
            and lo is not None
            and hi is not None
            and not (lo <= reading <= hi)
        ):
            return TriageResult(
                shipment_id=shipment_id,
                exception_type="cold_chain",
                is_false_positive=False,
                confidence=0.95,
                recommended_action="escalate_carrier",
                reasoning=f"Temperature {reading}C outside {lo}-{hi}C band.",
            )

    if carrier_key == "regional_ground":
        return TriageResult(
            shipment_id=shipment_id,
            exception_type="missed_scan",
            is_false_positive=False,
            confidence=0.8,
            recommended_action="escalate_carrier",
            reasoning="Missed scan past SLA with no holiday explanation on calendar.",
        )

    return TriageResult(
        shipment_id=shipment_id,
        exception_type="other",
        is_false_positive=False,
        confidence=0.5,
        recommended_action="needs_human_review",
        reasoning=f"Offline heuristic had no strong rule for carrier={carrier_key}.",
    )
