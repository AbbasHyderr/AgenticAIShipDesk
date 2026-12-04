"""Parse / coerce LLM JSON into Week 1 TriageResult (free models drift from enums)."""

from __future__ import annotations

import json
import re
from typing import Any

from .week1_bridge import TriageResult

_EXCEPTION_TYPES = frozenset(
    {"customs_hold", "missed_scan", "cold_chain", "carrier_delay", "other"}
)
_ACTIONS = frozenset(
    {
        "no_action",
        "notify_customer",
        "escalate_carrier",
        "recommend_reroute",
        "needs_human_review",
    }
)
_CONFIDENCE_LABELS = {
    "high": 0.9,
    "medium": 0.6,
    "med": 0.6,
    "moderate": 0.6,
    "low": 0.3,
}


def _normalize_exception_type(value: Any) -> str:
    if not isinstance(value, str):
        return "other"
    v = value.strip().lower()
    if v in _EXCEPTION_TYPES:
        return v
    if "customs" in v or "held" in v or v.startswith("he") or "holiday" in v:
        return "customs_hold"
    if "cold" in v or "temp" in v or "reefer" in v:
        return "cold_chain"
    if "miss" in v or "scan" in v:
        return "missed_scan"
    if "delay" in v:
        return "carrier_delay"
    return "other"


def _normalize_confidence(value: Any) -> float:
    if isinstance(value, bool):
        return 0.5
    if isinstance(value, (int, float)):
        return max(0.0, min(1.0, float(value)))
    if isinstance(value, str):
        s = value.strip().lower()
        if s in _CONFIDENCE_LABELS:
            return _CONFIDENCE_LABELS[s]
        try:
            return max(0.0, min(1.0, float(s)))
        except ValueError:
            return 0.5
    return 0.5


def _normalize_action(value: Any) -> str:
    if isinstance(value, str):
        v = value.strip().lower().replace(" ", "_")
        if v in _ACTIONS:
            return v
        if "reroute" in v:
            return "recommend_reroute"
        if "notify" in v or "customer" in v:
            return "notify_customer"
        if "escalat" in v:
            return "escalate_carrier"
        if "human" in v or "review" in v:
            return "needs_human_review"
        if "no_action" in v or v in {"none", "noop", "no-action"}:
            return "no_action"
    return "needs_human_review"


def _normalize_payload(data: dict[str, Any]) -> dict[str, Any]:
    return {
        "shipment_id": str(data.get("shipment_id") or ""),
        "exception_type": _normalize_exception_type(data.get("exception_type")),
        "is_false_positive": bool(data.get("is_false_positive", False)),
        "confidence": _normalize_confidence(data.get("confidence")),
        "recommended_action": _normalize_action(data.get("recommended_action")),
        "reasoning": str(data.get("reasoning") or ""),
    }


def parse_triage_result(raw: Any, *, require_complete: bool = False) -> TriageResult:
    text = raw if isinstance(raw, str) else str(raw)
    match = re.search(r"\{[\s\S]*\}", text)
    if not match:
        raise ValueError(f"No JSON object in crew output: {text[:500]}")
    data = json.loads(match.group(0))
    if not isinstance(data, dict):
        raise ValueError(f"Expected JSON object, got {type(data).__name__}")
    result = TriageResult.model_validate(_normalize_payload(data))
    if require_complete and (
        not result.shipment_id.strip() or not result.reasoning.strip()
    ):
        raise ValueError("Incomplete TriageResult: missing shipment_id or reasoning")
    return result
